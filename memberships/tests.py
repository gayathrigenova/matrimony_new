import hashlib
import hmac
import io
import json
import os
import shutil
import tempfile
from datetime import date, timedelta
from unittest.mock import patch
from urllib.error import HTTPError

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from registrations.models import Conversation, Message, Registration

from .models import ContactCreditBalance, ContactUnlock, Membership, RazorpayOrder
from .services import add_months, mark_order_paid


User = get_user_model()


class MessagingMembershipPermissionTests(APITestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            email="sender@example.com",
            password="test-password",
        )
        self.recipient = User.objects.create_user(
            email="recipient@example.com",
            password="test-password",
        )
        self.conversation = Conversation.objects.create(
            participant1=self.sender,
            participant2=self.recipient,
        )
        self.client.force_authenticate(self.sender)

    def create_membership(self, plan, status=Membership.Status.ACTIVE, expires_at=None):
        now = timezone.now()
        payment_id = f"pay_{plan}_{self.sender.pk}"
        order = RazorpayOrder.objects.create(
            user=self.sender,
            provider_order_id=f"order_{plan}_{self.sender.pk}",
            payment_id=payment_id,
            plan=plan,
            amount=149900 if plan == Membership.Plan.GOLD else 299900,
            currency="INR",
            status=RazorpayOrder.Status.PAID,
            paid_at=now,
        )
        return Membership.objects.create(
            user=self.sender,
            order=order,
            plan=plan,
            payment_id=payment_id,
            status=status,
            activated_at=now - timedelta(days=1),
            expires_at=expires_at or now + timedelta(days=30),
            contact_limit=20,
        )

    def test_free_member_cannot_send_or_create_message(self):
        response = self.client.post(
            reverse("conversation-send", kwargs={"pk": self.conversation.pk}),
            {"content": "Hello"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Message.objects.filter(conversation=self.conversation).exists())

    def test_expired_member_cannot_send_message(self):
        membership = self.create_membership(
            Membership.Plan.GOLD,
            status=Membership.Status.ACTIVE,
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        membership.status = Membership.Status.ACTIVE
        membership.save(update_fields=["status"])

        response = self.client.post(
            reverse("conversation-send", kwargs={"pk": self.conversation.pk}),
            {"content": "Hello"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        membership.refresh_from_db()
        self.assertEqual(membership.status, Membership.Status.EXPIRED)
        self.assertFalse(Message.objects.filter(conversation=self.conversation).exists())

    def test_active_gold_member_can_send_message(self):
        self.create_membership(Membership.Plan.GOLD)

        response = self.client.post(
            reverse("conversation-send", kwargs={"pk": self.conversation.pk}),
            {"content": "Hello"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Message.objects.filter(
            conversation=self.conversation,
            sender=self.sender,
            content="Hello",
        ).exists())

    def test_free_member_cannot_send_first_message_when_starting_conversation(self):
        other = User.objects.create_user(
            email="other@example.com",
            password="test-password",
        )
        Registration.objects.create(
            user=other,
            full_name="Other Member",
            gender="Female",
            date_of_birth=date(2000, 1, 1),
        )

        response = self.client.post(
            reverse("conversation-start"),
            {"profile_id": Registration.objects.get(user=other).pk, "content": "Hi"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(Message.objects.filter(sender=self.sender).exists())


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

    def test_contact_unlock_404_is_limited_to_missing_or_unavailable_profiles(self):
        self.profile.status = Registration.Status.PENDING
        self.profile.save(update_fields=["status"])
        with self.assertLogs("memberships.views", level="WARNING") as logs:
            unpublished = self.client.post(
                reverse("contact-unlock", args=[self.profile.pk]),
            )

        self.assertEqual(unpublished.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(unpublished.data["detail"], "Published profile not found.")
        self.assertIn("reason=profile_not_published", logs.output[0])

        self.profile.status = Registration.Status.PUBLISHED
        self.profile.save(update_fields=["status"])
        self.profile_owner.is_active = False
        self.profile_owner.save(update_fields=["is_active"])
        with self.assertLogs("memberships.views", level="WARNING") as logs:
            inactive_owner = self.client.post(
                reverse("contact-unlock", args=[self.profile.pk]),
            )

        self.assertEqual(inactive_owner.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn("reason=profile_owner_inactive", logs.output[0])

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


class MembershipPlanCatalogTests(APITestCase):
    def setUp(self):
        self.member = User.objects.create_user(
            email="plan-catalog@example.com",
            password="test-password",
        )

    def test_public_catalog_contains_complete_gold_and_diamond_plans(self):
        response = self.client.get(reverse("membership-plans"))

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        plans = {plan["key"]: plan for plan in response.data["plans"]}
        self.assertEqual(set(plans), {"gold", "diamond"})

        expected = {
            "gold": {
                "name": "Gold Plan",
                "amount": 149900,
                "price": 1499,
                "duration_months": 3,
                "duration_label": "3 Months",
                "contact_limit": 20,
                "dedicated_manager": False,
                "premium_badge": False,
            },
            "diamond": {
                "name": "Diamond Plan",
                "amount": 299900,
                "price": 2999,
                "duration_months": 6,
                "duration_label": "6 Months",
                "contact_limit": 50,
                "dedicated_manager": False,
                "premium_badge": True,
            },
        }
        for key, values in expected.items():
            plan = plans[key]
            for field, value in values.items():
                if field in {"dedicated_manager", "premium_badge"}:
                    self.assertEqual(plan["features"][field], value)
                else:
                    self.assertEqual(plan[field], value)
            self.assertEqual(plan["currency"], "INR")
            self.assertEqual(
                set(plan["features"]),
                {
                    "unlimited_messaging",
                    "highlight_profile",
                    "priority_search",
                    "dedicated_manager",
                    "top_priority_placement",
                    "premium_badge",
                    "horoscope_access",
                },
            )
            self.assertTrue(plan["features"]["unlimited_messaging"])
            self.assertTrue(plan["features"]["highlight_profile"])
            self.assertTrue(plan["features"]["priority_search"])
            self.assertIn("benefits", plan)

    def test_razorpay_order_amounts_match_catalog(self):
        catalog_response = self.client.get(reverse("membership-plans"))
        amounts = {
            plan["key"]: plan["amount"]
            for plan in catalog_response.data["plans"]
        }
        self.client.force_authenticate(self.member)

        for plan_key in ("gold", "diamond"):
            with self.subTest(plan=plan_key), patch.dict(os.environ, {
                "RAZORPAY_KEY_ID": "rzp_test_catalog_key",
                "RAZORPAY_KEY_SECRET": "catalog-secret",
            }), patch(
                "memberships.views._razorpay_request",
                side_effect=lambda method, path, payload: {
                    "id": f"order_catalog_{payload['notes']['plan']}",
                    "amount": payload["amount"],
                    "currency": payload["currency"],
                },
            ):
                response = self.client.post(
                    reverse("razorpay-order-create"),
                    {"plan": plan_key},
                    format="json",
                )

            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(response.data["amount"], amounts[plan_key])


class MembershipActivationAndBenefitsTests(APITestCase):
    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        self.media_override = override_settings(MEDIA_ROOT=self.media_dir)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)
        self.addCleanup(shutil.rmtree, self.media_dir, True)

        self.member = User.objects.create_user(
            email="goldmember@example.com",
            password="test-password",
        )
        self.member_reg = Registration.objects.create(
            user=self.member,
            full_name="Active Member",
            gender="Male",
            date_of_birth=date(1996, 5, 10),
            status=Registration.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(days=2),
        )

        self.target_owner = User.objects.create_user(
            email="target@example.com",
            password="test-password",
        )
        self.target_profile = Registration.objects.create(
            user=self.target_owner,
            full_name="Target Profile",
            gender="Female",
            date_of_birth=date(1998, 4, 20),
            status=Registration.Status.PUBLISHED,
            phone="9876543211",
            horoscope_file=self._make_jpeg_upload("horoscope.jpg"),
            published_at=timezone.now() - timedelta(days=1),
        )
        self.client.force_authenticate(self.member)

    def _make_jpeg_upload(self, filename):
        buf = io.BytesIO()
        Image.new("RGB", (20, 20), color=(255, 0, 0)).save(buf, format="JPEG")
        return SimpleUploadedFile(filename, buf.getvalue(), content_type="image/jpeg")

    def _verify_payment(self, user, plan, amount, order_id, payment_id, secret="test-secret"):
        order = RazorpayOrder.objects.create(
            user=user,
            provider_order_id=order_id,
            plan=plan,
            amount=amount,
        )
        signature = hmac.new(
            secret.encode(),
            f"{order.provider_order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        captured_payment = {
            "id": payment_id,
            "order_id": order.provider_order_id,
            "amount": amount,
            "currency": "INR",
            "status": "captured",
        }
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "rzp_test_key",
            "RAZORPAY_KEY_SECRET": secret,
        }), patch(
            "memberships.views._razorpay_request",
            return_value=captured_payment,
        ):
            response = self.client.post(
                reverse("razorpay-payment-verify"),
                {
                    "razorpay_order_id": order.provider_order_id,
                    "razorpay_payment_id": payment_id,
                    "razorpay_signature": signature,
                },
                format="json",
            )
        return order, response

    def test_verified_payment_retry_schedules_one_membership_sms(self):
        order = RazorpayOrder.objects.create(
            user=self.member,
            provider_order_id="order_sms_retry_once",
            plan="gold",
            amount=149900,
        )
        with patch("memberships.services._send_membership_payment_notification") as send_sms:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                mark_order_paid(order, "pay_sms_retry_once")
                mark_order_paid(order, "pay_sms_retry_once")

        self.assertEqual(len(callbacks), 1)
        send_sms.assert_called_once_with(Membership.objects.get(order=order).pk)

    def test_gold_plan_activates_all_gold_benefits_and_3_month_expiry(self):
        order, response = self._verify_payment(
            self.member,
            "gold",
            149900,
            "order_gold_1",
            "pay_gold_1",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        membership = Membership.objects.get(user=self.member, order=order)
        self.assertEqual(membership.plan, Membership.Plan.GOLD)
        self.assertEqual(membership.status, Membership.Status.ACTIVE)
        self.assertEqual(membership.payment_id, "pay_gold_1")
        self.assertEqual(membership.contact_limit, 20)
        self.assertEqual(membership.contacts_used, 0)
        self.assertTrue(membership.unlimited_messaging)
        self.assertTrue(membership.highlight_profile)
        self.assertTrue(membership.priority_search)
        self.assertFalse(membership.dedicated_manager)
        self.assertFalse(membership.top_priority_placement)
        self.assertFalse(membership.premium_badge)
        self.assertTrue(membership.horoscope_access)
        self.assertEqual(membership.expires_at, add_months(membership.activated_at, 3))

        status_res = self.client.get(reverse("membership-status"))
        self.assertEqual(status_res.status_code, status.HTTP_200_OK)
        self.assertTrue(status_res.data["has_active_membership"])
        self.assertEqual(status_res.data["plan"], "gold")
        self.assertEqual(status_res.data["contact_limit"], 20)
        self.assertTrue(status_res.data["horoscope_access"])

    def test_diamond_plan_activates_all_diamond_benefits_and_6_month_expiry(self):
        order, response = self._verify_payment(
            self.member,
            "diamond",
            299900,
            "order_diamond_1",
            "pay_diamond_1",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        membership = Membership.objects.get(user=self.member, order=order)
        self.assertEqual(membership.plan, Membership.Plan.DIAMOND)
        self.assertEqual(membership.status, Membership.Status.ACTIVE)
        self.assertEqual(membership.contact_limit, 50)
        self.assertTrue(membership.unlimited_messaging)
        self.assertTrue(membership.highlight_profile)
        self.assertTrue(membership.priority_search)
        self.assertFalse(membership.dedicated_manager)
        self.assertTrue(membership.top_priority_placement)
        self.assertTrue(membership.premium_badge)
        self.assertTrue(membership.horoscope_access)
        self.assertEqual(membership.expires_at, add_months(membership.activated_at, 6))

    def test_duplicate_webhook_after_verify_does_not_duplicate_membership_or_credits(self):
        order, verify_res = self._verify_payment(
            self.member,
            "gold",
            149900,
            "order_dup_1",
            "pay_dup_1",
        )
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)

        webhook_secret = "whsec-dup-test"
        payload = json.dumps({
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_dup_1",
                        "order_id": order.provider_order_id,
                        "amount": 149900,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }).encode()
        sig = hmac.new(webhook_secret.encode(), payload, hashlib.sha256).hexdigest()

        self.client.force_authenticate(user=None)
        with patch.dict(os.environ, {"RAZORPAY_WEBHOOK_SECRET": webhook_secret}):
            wh_res = self.client.post(
                reverse("razorpay-webhook"),
                data=payload,
                content_type="application/json",
                HTTP_X_RAZORPAY_SIGNATURE=sig,
            )

        self.assertEqual(wh_res.status_code, status.HTTP_200_OK)
        self.assertEqual(Membership.objects.filter(user=self.member).count(), 1)
        balance = ContactCreditBalance.objects.get(user=self.member)
        self.assertEqual(balance.remaining_contacts, 20)
        self.assertEqual(balance.total_contacts_purchased, 20)

    def test_invalid_payment_signature_does_not_activate_membership(self):
        order = RazorpayOrder.objects.create(
            user=self.member,
            provider_order_id="order_bad_sig",
            plan="gold",
            amount=149900,
        )
        with patch.dict(os.environ, {
            "RAZORPAY_KEY_ID": "rzp_test_key",
            "RAZORPAY_KEY_SECRET": "real-secret",
        }):
            response = self.client.post(
                reverse("razorpay-payment-verify"),
                {
                    "razorpay_order_id": order.provider_order_id,
                    "razorpay_payment_id": "pay_bad_sig",
                    "razorpay_signature": "f" * 64,
                },
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Membership.objects.filter(user=self.member).exists())

    def test_horoscope_access_requires_active_gold_or_diamond_membership(self):
        detail_url = reverse("published-registration-detail", args=[self.target_profile.pk])
        horoscope_url = reverse("profile-horoscope", args=[self.target_profile.pk])

        # Free user cannot see private horoscope_url or fetch horoscope file
        free_detail = self.client.get(detail_url)
        self.assertEqual(free_detail.status_code, status.HTTP_200_OK)
        self.assertTrue(free_detail.data["horoscope_available"])
        self.assertIsNone(free_detail.data["horoscope_url"])

        free_file = self.client.get(horoscope_url)
        self.assertEqual(free_file.status_code, status.HTTP_403_FORBIDDEN)

        unpaid_order = RazorpayOrder.objects.create(
            user=self.member,
            provider_order_id="order_unpaid_membership",
            plan="gold",
            amount=149900,
        )
        unpaid_membership = Membership.objects.create(
            user=self.member,
            order=unpaid_order,
            plan="gold",
            payment_id="pay_unverified",
            activated_at=timezone.now(),
            expires_at=timezone.now() + timedelta(days=90),
            contact_limit=20,
            horoscope_access=True,
        )
        unpaid_status = self.client.get(reverse("membership-status"))
        self.assertFalse(unpaid_status.data["has_active_membership"])
        self.assertEqual(self.client.get(horoscope_url).status_code, status.HTTP_403_FORBIDDEN)

        unpaid_order.status = RazorpayOrder.Status.PAID
        unpaid_order.payment_id = unpaid_membership.payment_id
        unpaid_order.paid_at = timezone.now()
        unpaid_order.save(update_fields=["status", "payment_id", "paid_at"])
        unpaid_membership.activated_at = timezone.now() + timedelta(days=1)
        unpaid_membership.save(update_fields=["activated_at"])
        future_status = self.client.get(reverse("membership-status"))
        self.assertFalse(future_status.data["has_active_membership"])
        self.assertEqual(self.client.get(horoscope_url).status_code, status.HTTP_403_FORBIDDEN)

        unpaid_membership.activated_at = timezone.now()
        unpaid_membership.save(update_fields=["activated_at"])

        # Gold user can view horoscope
        self._verify_payment(self.member, "gold", 149900, "order_h_gold", "pay_h_gold")
        gold_detail = self.client.get(detail_url)
        self.assertIsNotNone(gold_detail.data["horoscope_url"])
        gold_file = self.client.get(horoscope_url)
        self.assertEqual(gold_file.status_code, status.HTTP_200_OK)
        gold_file.close()

        # Expired membership loses horoscope access
        Membership.objects.filter(user=self.member).update(
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        expired_detail = self.client.get(detail_url)
        self.assertIsNone(expired_detail.data["horoscope_url"])
        expired_file = self.client.get(horoscope_url)
        self.assertEqual(expired_file.status_code, status.HTTP_403_FORBIDDEN)

        # Diamond user can view horoscope
        self._verify_payment(self.member, "diamond", 299900, "order_h_diamond", "pay_h_diamond")
        diamond_detail = self.client.get(detail_url)
        self.assertIsNotNone(diamond_detail.data["horoscope_url"])
        diamond_file = self.client.get(horoscope_url)
        self.assertEqual(diamond_file.status_code, status.HTTP_200_OK)
        diamond_file.close()

    def test_featured_api_exposes_active_highlight_and_badge_only_for_published_profiles(self):
        _, response = self._verify_payment(
            self.member,
            "diamond",
            299900,
            "order_featured_diamond",
            "pay_featured_diamond",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        featured_url = reverse("featured-registrations")
        featured = self.client.get(featured_url)
        profile = next(item for item in featured.data if item["id"] == self.member_reg.pk)
        self.assertTrue(profile["is_highlighted"])
        self.assertTrue(profile["has_premium_badge"])
        self.assertEqual(profile["membership_tier"], "diamond")

        Membership.objects.filter(user=self.member).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        expired = self.client.get(featured_url)
        expired_profile = next(item for item in expired.data if item["id"] == self.member_reg.pk)
        self.assertFalse(expired_profile["is_highlighted"])
        self.assertFalse(expired_profile["has_premium_badge"])

        Registration.objects.filter(pk=self.member_reg.pk).update(status=Registration.Status.PENDING)
        unpublished = self.client.get(featured_url)
        self.assertNotIn(self.member_reg.pk, [item["id"] for item in unpublished.data])

    def test_contact_limits_enforce_gold_20_and_diamond_50_and_persist(self):
        self._verify_payment(self.member, "gold", 149900, "order_lim_gold", "pay_lim_gold")
        membership = Membership.objects.get(user=self.member, status=Membership.Status.ACTIVE)

        # Create 21 published profiles
        profiles = [self.target_profile]
        for idx in range(20):
            u = User.objects.create_user(email=f"p{idx}@example.com", password="pw")
            p = Registration.objects.create(
                user=u,
                full_name=f"Profile {idx}",
                gender="Female",
                date_of_birth=date(1999, 1, 1),
                status=Registration.Status.PUBLISHED,
                phone=f"9000000{idx:03d}",
            )
            profiles.append(p)

        for p in profiles[:20]:
            res = self.client.post(reverse("contact-unlock", args=[p.pk]))
            self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Revisiting an already-unlocked profile stays allowed
        revisit = self.client.post(reverse("contact-unlock", args=[profiles[0].pk]))
        self.assertEqual(revisit.status_code, status.HTTP_200_OK)
        self.assertTrue(revisit.data["already_unlocked"])
        self.assertEqual(revisit.data["contacts_remaining"], 0)

        # Exceeding 20 is blocked
        over_limit = self.client.post(reverse("contact-unlock", args=[profiles[20].pk]))
        self.assertEqual(over_limit.status_code, status.HTTP_402_PAYMENT_REQUIRED)

        # Usage persists across fresh authenticated session
        self.client.force_authenticate(user=None)
        self.client.force_authenticate(self.member)
        status_res = self.client.get(reverse("membership-status"))
        self.assertEqual(status_res.data["contacts_used"], 20)
        self.assertEqual(status_res.data["contacts_remaining"], 0)

        # Upgrade to Diamond -> 50 contact limit; simulate 49 used then verify 50th works and 51st fails
        self._verify_payment(self.member, "diamond", 299900, "order_lim_dia", "pay_lim_dia")
        diamond = Membership.objects.get(user=self.member, status=Membership.Status.ACTIVE)
        self.assertEqual(diamond.contact_limit, 50)
        self.assertEqual(diamond.contacts_used, 0)
        diamond.contacts_used = 49
        diamond.save(update_fields=["contacts_used"])

        u50 = User.objects.create_user(email="p50@example.com", password="pw")
        p50 = Registration.objects.create(
            user=u50, full_name="Profile 50", gender="Female",
            date_of_birth=date(1999, 1, 1), status=Registration.Status.PUBLISHED, phone="9111111150",
        )
        u51 = User.objects.create_user(email="p51@example.com", password="pw")
        p51 = Registration.objects.create(
            user=u51, full_name="Profile 51", gender="Female",
            date_of_birth=date(1999, 1, 1), status=Registration.Status.PUBLISHED, phone="9111111151",
        )
        res50 = self.client.post(reverse("contact-unlock", args=[p50.pk]))
        self.assertEqual(res50.status_code, status.HTTP_200_OK)
        self.assertEqual(res50.data["contacts_remaining"], 0)

        res51 = self.client.post(reverse("contact-unlock", args=[p51.pk]))
        self.assertEqual(res51.status_code, status.HTTP_402_PAYMENT_REQUIRED)

    def test_expiry_deactivates_messaging_priority_and_credits(self):
        # Free user cannot start conversation
        blocked = self.client.post(
            reverse("conversation-start"),
            {"profile_id": self.target_profile.pk, "content": "Hello"},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_403_FORBIDDEN)

        # Gold activation enables messaging & search priority
        self._verify_payment(self.member, "gold", 149900, "order_exp_1", "pay_exp_1")
        started = self.client.post(
            reverse("conversation-start"),
            {"profile_id": self.target_profile.pk, "content": "Hello"},
            format="json",
        )
        self.assertEqual(started.status_code, status.HTTP_200_OK)

        # Diamond user sorts ahead of Gold, and Gold sorts ahead of Free
        diamond_user = User.objects.create_user(email="dia@example.com", password="pw")
        diamond_reg = Registration.objects.create(
            user=diamond_user,
            full_name="Diamond Member",
            gender="Male",
            date_of_birth=date(1995, 1, 1),
            status=Registration.Status.PUBLISHED,
            published_at=timezone.now() - timedelta(days=10),
        )
        diamond_order = RazorpayOrder.objects.create(
            user=diamond_user,
            provider_order_id="order_dia_sort",
            plan="diamond",
            amount=299900,
            payment_id="pay_dia_sort",
            status=RazorpayOrder.Status.PAID,
            paid_at=timezone.now(),
        )
        Membership.objects.create(
            user=diamond_user,
            order=diamond_order,
            plan=Membership.Plan.DIAMOND,
            payment_id="pay_dia_sort",
            activated_at=timezone.now(),
            expires_at=timezone.now() + timedelta(days=180),
            contact_limit=50,
            top_priority_placement=True,
            premium_badge=True,
        )

        list_res = self.client.get(reverse("published-registrations"))
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in list_res.data]
        self.assertEqual(ids[0], diamond_reg.pk)
        self.assertTrue(list_res.data[0]["has_premium_badge"])
        self.assertTrue(list_res.data[0]["is_highlighted"])
        self.assertEqual(ids[1], self.member_reg.pk)
        self.assertEqual(ids[2], self.target_profile.pk)

        # Expire Gold membership -> messaging & credits deactivate automatically
        Membership.objects.filter(user=self.member).update(
            expires_at=timezone.now() - timedelta(seconds=1),
        )
        conv_id = started.data["id"]
        send_res = self.client.post(
            reverse("conversation-send", args=[conv_id]),
            {"content": "After expiry"},
            format="json",
        )
        self.assertEqual(send_res.status_code, status.HTTP_403_FORBIDDEN)

        unlock_res = self.client.post(reverse("contact-unlock", args=[self.target_profile.pk]))
        self.assertEqual(unlock_res.status_code, status.HTTP_402_PAYMENT_REQUIRED)

        status_res = self.client.get(reverse("membership-status"))
        self.assertEqual(status_res.data["status"], "EXPIRED")
        self.assertFalse(status_res.data["has_active_membership"])
        self.assertEqual(status_res.data["contacts_remaining"], 0)
        self.assertFalse(status_res.data["horoscope_access"])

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
