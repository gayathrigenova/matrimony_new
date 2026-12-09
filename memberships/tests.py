import hashlib
import hmac
import io
import json
import os
from datetime import date
from unittest.mock import patch
from urllib.error import HTTPError

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from registrations.models import Registration

from .models import ContactCreditBalance, ContactUnlock, RazorpayOrder


User = get_user_model()


class MembershipContactCreditTests(APITestCase):
    def setUp(self):
        self.member = User.objects.create_user(
            email="member@example.com",
            password="test-password",
        )
        Registration.objects.create(
            user=self.member,
            full_name="Contact Credit Member",
            gender="Male",
            date_of_birth=date(1998, 1, 1),
        )
        self.profile_owner = User.objects.create_user(
            email="profile@example.com",
            password="test-password",
        )
        self.profile = Registration.objects.create(
            user=self.profile_owner,
            full_name="Published Member",
            gender="Female",
            date_of_birth=date(2000, 1, 1),
            status=Registration.Status.PUBLISHED,
            phone="9876543210",
        )
        self.client.force_authenticate(self.member)

    def test_credit_balance_is_persisted_after_verified_purchase(self):
        order = RazorpayOrder.objects.create(
            user=self.member,
            provider_order_id="order_contact_test",
            amount=149900,
        )
        payment_id = "pay_contact_test"
        secret = "test-razorpay-secret"
        signature = hmac.new(
            secret.encode(),
            f"{order.provider_order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        payload = {
            "razorpay_order_id": order.provider_order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        }
        captured_payment = {
            "id": payment_id,
            "order_id": order.provider_order_id,
            "amount": 149900,
            "currency": "INR",
            "status": "captured",
        }

        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "test-key",
            "RAZORPAY_KEY_SECRET": secret,
        }), patch(
            "memberships.views._razorpay_request",
            return_value=captured_payment,
        ):
            first_response = self.client.post(
                reverse("razorpay-payment-verify"),
                payload,
                format="json",
            )
            duplicate_response = self.client.post(
                reverse("razorpay-payment-verify"),
                payload,
                format="json",
            )

        self.assertEqual(first_response.status_code, status.HTTP_200_OK)
        self.assertEqual(first_response.data["contacts_remaining"], 20)
        self.assertEqual(duplicate_response.status_code, status.HTTP_200_OK)
        self.assertEqual(duplicate_response.data["contacts_remaining"], 20)
        balance = ContactCreditBalance.objects.get(user=self.member)
        self.assertEqual(balance.remaining_contacts, 20)
        self.assertEqual(balance.total_contacts_purchased, 20)

    def test_contact_unlock_consumes_one_credit_once_and_persists(self):
        ContactCreditBalance.objects.create(
            user=self.member,
            remaining_contacts=20,
            total_contacts_purchased=20,
        )

        first_response = self.client.post(
            reverse("contact-unlock", args=[self.profile.pk]),
        )
        repeated_response = self.client.post(
            reverse("contact-unlock", args=[self.profile.pk]),
        )

        self.assertEqual(first_response.status_code, status.HTTP_200_OK)
        self.assertEqual(first_response.data["contact"]["phone"], "9876543210")
        self.assertEqual(first_response.data["contact"]["email"], "profile@example.com")
        self.assertEqual(first_response.data["contacts_remaining"], 19)
        self.assertTrue(repeated_response.data["already_unlocked"])
        self.assertEqual(repeated_response.data["contacts_remaining"], 19)
        self.assertEqual(ContactUnlock.objects.count(), 1)

        self.client.force_authenticate(self.member)
        profile_response = self.client.get(reverse("my-profile"))
        self.assertEqual(profile_response.data["contacts_remaining"], 19)

    def test_contact_unlock_requires_credit(self):
        response = self.client.post(
            reverse("contact-unlock", args=[self.profile.pk]),
        )

        self.assertEqual(response.status_code, status.HTTP_402_PAYMENT_REQUIRED)
        self.assertEqual(ContactUnlock.objects.count(), 0)

    def test_order_creation_returns_razorpay_order_and_prefill(self):
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "rzp_test_unit_key",
            "RAZORPAY_KEY_SECRET": "unit-secret",
        }), patch(
            "memberships.views._razorpay_request",
            return_value={
                "id": "order_unit_diamond",
                "amount": 299900,
                "currency": "INR",
            },
        ) as mock_request:
            response = self.client.post(
                reverse("razorpay-order-create"),
                {"plan": "diamond"},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["key_id"], "rzp_test_unit_key")
        self.assertEqual(response.data["order_id"], "order_unit_diamond")
        self.assertEqual(response.data["amount"], 299900)
        self.assertEqual(response.data["contacts"], 50)
        self.assertEqual(response.data["prefill"]["email"], "member@example.com")
        self.assertEqual(response.data["prefill"]["name"], "Contact Credit Member")
        mock_request.assert_called_once()
        self.assertTrue(
            RazorpayOrder.objects.filter(
                user=self.member,
                provider_order_id="order_unit_diamond",
                amount=299900,
            ).exists()
        )

    def test_order_creation_returns_503_when_credentials_missing(self):
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "",
            "RAZORPAY_KEY_SECRET": "",
        }):
            response = self.client.post(
                reverse("razorpay-order-create"),
                {"plan": "gold"},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)

    def test_order_creation_logs_razorpay_error_and_returns_503_on_http_error(self):
        http_error = HTTPError(
            url="https://api.razorpay.com/v1/orders",
            code=401,
            msg="Unauthorized",
            hdrs=None,
            fp=io.BytesIO(
                b'{"error":{"code":"BAD_REQUEST_ERROR","description":"Authentication failed"}}'
            ),
        )
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "rzp_test_unit_key",
            "RAZORPAY_KEY_SECRET": "expired-secret",
        }), patch(
            "memberships.views.urlopen",
            side_effect=http_error,
        ), self.assertLogs("memberships.views", level="ERROR") as logs:
            response = self.client.post(
                reverse("razorpay-order-create"),
                {"plan": "gold"},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertTrue(any("Authentication failed" in msg for msg in logs.output))

    def test_webhook_records_captured_payment_and_rejects_invalid_signature(self):
        order = RazorpayOrder.objects.create(
            user=self.member,
            provider_order_id="order_webhook_test",
            amount=149900,
        )
        webhook_secret = "webhook-test-secret"
        payload = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_webhook_test",
                        "order_id": order.provider_order_id,
                        "amount": 149900,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }).encode()
        signature = hmac.new(
            webhook_secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()

        self.client.force_authenticate(user=None)
        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": webhook_secret}):
            bad_response = self.client.post(
                reverse("razorpay-webhook"),
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE="0" * 64,
            )
            good_response = self.client.post(
                reverse("razorpay-webhook"),
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE=signature,
            )
            duplicate_response = self.client.post(
                reverse("razorpay-webhook"),
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE=signature,
            )

        self.assertEqual(bad_response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(good_response.status_code, status.HTTP_200_OK)
        self.assertEqual(duplicate_response.status_code, status.HTTP_200_OK)
        balance = ContactCreditBalance.objects.get(user=self.member)
        self.assertEqual(balance.remaining_contacts, 20)
        self.assertEqual(balance.total_contacts_purchased, 20)
