from datetime import date, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs

from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone

from memberships.models import Membership, RazorpayOrder
from registrations.models import Registration
from registrations.verification import _genova_auth_signature
from registrations.sms_notifications import (
    DIAMOND_PAYMENT_MESSAGE,
    GOLD_ACTIVATION_MESSAGE,
    GOLD_PAYMENT_MESSAGE,
    NEW_INTEREST_MESSAGE,
    send_interest_received_sms,
    send_membership_payment_sms,
)


User = get_user_model()


@override_settings(
    DEBUG=False,
    GENOVA_SMS_ACCESS_TOKEN="test-token",
    GENOVA_SMS_ACCESS_TOKEN_KEY="test-token-key",
    GENOVA_SMS_API_URL="https://sms.genovatechnologies.com/api/sms/v1.0/send-sms",
    GENOVA_SMS_ROUTE="transactional",
    GENOVA_SMS_HEADER="KRLMTY",
    GENOVA_SMS_ENTITY_ID="1701173856253719483",
    GENOVA_SMS_CONTENT_TYPE="text",
    GENOVA_NEW_INTEREST_TEMPLATE_ID="1777179500781294749",
    GENOVA_GOLD_PAYMENT_TEMPLATE_ID="1777179500817205234",
    GENOVA_DIAMOND_PAYMENT_TEMPLATE_ID="1777179506547905980",
    GENOVA_GOLD_ACTIVATION_TEMPLATE_ID="1777179506713808487",
    GENOVA_SMS_WEBHOOK_ID="",
    SMS_TIMEOUT=10,
)
class GenovaNotificationTemplateTests(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            email="sms-sender@example.com",
            password="test-password",
        )
        self.sender_profile = Registration.objects.create(
            user=self.sender,
            full_name="Interest Sender",
            gender="Male",
            date_of_birth=date(1995, 1, 1),
            matrimony_id="KMTEST1001",
            status=Registration.Status.PUBLISHED,
        )
        self.receiver = User.objects.create_user(
            email="sms-receiver@example.com",
            password="test-password",
        )
        self.receiver_profile = Registration.objects.create(
            user=self.receiver,
            full_name="Interest Receiver",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            matrimony_id="KMTEST1002",
            phone="9876500002",
            phone_country_code="+91",
            phone_verified=True,
            status=Registration.Status.PUBLISHED,
        )

    def _provider_response(self, mock_urlopen):
        response = mock_urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"status":"success"}'

    def _payload(self, mock_urlopen):
        request = mock_urlopen.call_args.args[0]
        payload = parse_qs(request.data.decode("ascii"))
        self.assertEqual(payload["RequestFor"], ["send-sms"])
        self.assertEqual(payload["route"], ["transactional"])
        self.assertEqual(payload["smsHeader"], ["KRLMTY"])
        self.assertEqual(payload["entityId"], ["1701173856253719483"])
        self.assertEqual(payload["contentType"], ["text"])
        self.assertEqual(payload["accessToken"], ["test-token"])
        self.assertEqual(
            payload["authSignature"],
            [_genova_auth_signature(
                "test-token",
                "test-token-key",
                int(payload["expire"][0]),
            )],
        )
        return payload

    def test_interest_sms_uses_receiver_and_sender_member_id_template_variable(self):
        with patch("registrations.sms_notifications.urlopen") as mock_urlopen:
            self._provider_response(mock_urlopen)
            result = send_interest_received_sms(
                self.receiver_profile.pk,
                self.sender.pk,
            )

        self.assertTrue(result)
        payload = self._payload(mock_urlopen)
        self.assertEqual(payload["recipients"], ["+919876500002"])
        self.assertEqual(payload["templateId"], ["1777179500781294749"])
        self.assertEqual(payload["messageContent"], [
            NEW_INTEREST_MESSAGE.format(member_id="KMTEST1001")
        ])
        self.assertIn("KMTEST1001", payload["messageContent"][0])
        self.assertNotIn("KMTEST1002", payload["messageContent"][0])

    def _make_membership(self, plan, amount, suffix):
        user = User.objects.create_user(
            email=f"{plan}-{suffix}@example.com",
            password="test-password",
        )
        registration = Registration.objects.create(
            user=user,
            full_name=f"{plan.title()} Member",
            gender="Male",
            date_of_birth=date(1994, 1, 1),
            matrimony_id=f"KMTEST{suffix}",
            phone=f"987650{suffix}",
            phone_country_code="+91",
            status=Registration.Status.PUBLISHED,
        )
        order = RazorpayOrder.objects.create(
            user=user,
            provider_order_id=f"order_sms_{suffix}",
            payment_id=f"pay_sms_{suffix}",
            plan=plan,
            amount=amount,
            status=RazorpayOrder.Status.PAID,
        )
        now = timezone.now()
        membership = Membership.objects.create(
            user=user,
            order=order,
            plan=plan,
            payment_id=order.payment_id,
            status=Membership.Status.ACTIVE,
            activated_at=now,
            expires_at=now + timedelta(days=90 if plan == "gold" else 180),
            contact_limit=20 if plan == "gold" else 50,
        )
        return registration, membership

    def test_gold_payment_uses_member_id_then_rupee_amount(self):
        registration, membership = self._make_membership("gold", 149900, "1003")
        with patch("registrations.sms_notifications.urlopen") as mock_urlopen:
            self._provider_response(mock_urlopen)
            result = send_membership_payment_sms(membership.pk)

        self.assertTrue(result)
        payload = self._payload(mock_urlopen)
        self.assertEqual(payload["templateId"], ["1777179500817205234"])
        self.assertEqual(payload["recipients"], ["+919876501003"])
        self.assertEqual(payload["messageContent"], [
            GOLD_PAYMENT_MESSAGE.format(member_id=registration.matrimony_id, amount=1499)
        ])

    def test_diamond_payment_uses_static_zero_variable_template(self):
        _, membership = self._make_membership("diamond", 299900, "1004")
        with patch("registrations.sms_notifications.urlopen") as mock_urlopen:
            self._provider_response(mock_urlopen)
            result = send_membership_payment_sms(membership.pk)

        self.assertTrue(result)
        payload = self._payload(mock_urlopen)
        self.assertEqual(payload["templateId"], ["1777179506547905980"])
        self.assertEqual(payload["messageContent"], [DIAMOND_PAYMENT_MESSAGE])
        self.assertEqual(
            DIAMOND_PAYMENT_MESSAGE,
            "Dear Member, your payment has been received successfully. "
            "Your Keralakkara Matrimony Diamond Plan is now active.",
        )

    def test_gold_activation_template_is_confirmed_but_not_double_sent(self):
        self.assertEqual(
            GOLD_ACTIVATION_MESSAGE,
            "Your Keralakkara Matrimony membership has been successfully upgraded to the "
            "Gold Plan. Your plan is now active. Thank you for choosing Keralakkara Matrimony.",
        )
        self.assertEqual(
            settings.GENOVA_GOLD_ACTIVATION_TEMPLATE_ID,
            "1777179506713808487",
        )

        registration, membership = self._make_membership("gold", 149900, "1005")
        with patch("registrations.sms_notifications.urlopen") as mock_urlopen:
            self._provider_response(mock_urlopen)
            self.assertTrue(send_membership_payment_sms(membership.pk))

        payload = self._payload(mock_urlopen)
        self.assertEqual(payload["templateId"], ["1777179500817205234"])
        self.assertNotEqual(payload["messageContent"], [GOLD_ACTIVATION_MESSAGE])
        self.assertEqual(mock_urlopen.call_count, 1)

    def test_http_failure_is_logged_and_does_not_escape_notification_handler(self):
        from urllib.error import HTTPError

        error = HTTPError("https://sms.genovatechnologies.com", 503, "Unavailable", {}, None)
        with patch("registrations.sms_notifications.urlopen", side_effect=error), self.assertLogs(
            "registrations.sms_notifications", level="WARNING"
        ):
            result = send_interest_received_sms(
                self.receiver_profile.pk,
                self.sender.pk,
            )

        self.assertFalse(result)

    def test_provider_level_rejection_is_logged_and_not_reported_as_sent(self):
        with patch("registrations.sms_notifications.urlopen") as mock_urlopen:
            self._provider_response(mock_urlopen)
            mock_urlopen.return_value.__enter__.return_value.read.return_value = (
                b'{"status":"failed","errorCode":"TEMPORARY_FAILURE"}'
            )
            with self.assertLogs(
                "registrations.sms_notifications", level="WARNING"
            ):
                result = send_interest_received_sms(
                    self.receiver_profile.pk,
                    self.sender.pk,
                )

        self.assertFalse(result)
