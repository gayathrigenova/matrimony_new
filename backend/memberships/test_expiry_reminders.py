from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs

from django.core.management import call_command
from django.test import override_settings
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from memberships.models import Membership, MembershipExpiryReminder, RazorpayOrder
from registrations.models import Registration


class MembershipExpiryReminderTests(TestCase):
    def setUp(self):
        self.phone_index = 0

    def create_membership(
        self,
        email,
        plan,
        order_status=RazorpayOrder.Status.PAID,
        expires_at=None,
        status=Membership.Status.ACTIVE,
    ):
        user = User.objects.create_user(email=email, password="test-password")
        self.phone_index += 1
        Registration.objects.create(
            user=user,
            full_name="Expiry Test Member",
            gender="Male",
            date_of_birth=timezone.localdate() - timedelta(days=30 * 365),
            phone=f"98765{self.phone_index:05d}",
            phone_country_code="+91",
            phone_verified=True,
        )
        payment_id = f"pay_{plan}_{email.split('@')[0]}"
        order = RazorpayOrder.objects.create(
            user=user,
            provider_order_id=f"order_{plan}_{email.split('@')[0]}",
            plan=plan,
            amount=149900 if plan == Membership.Plan.GOLD else 299900,
            status=order_status,
            payment_id=payment_id if order_status == RazorpayOrder.Status.PAID else None,
        )
        now = timezone.now()
        return Membership.objects.create(
            user=user,
            order=order,
            plan=plan,
            payment_id=payment_id if order_status == RazorpayOrder.Status.PAID else "",
            activated_at=now - timedelta(days=1),
            expires_at=expires_at or now + timedelta(days=6, hours=12),
            contact_limit=20 if plan == Membership.Plan.GOLD else 50,
            status=status,
        )

    @override_settings(
        DEBUG=False,
        GENOVA_SMS_ACCESS_TOKEN="test-token",
        GENOVA_SMS_ACCESS_TOKEN_KEY="test-key",
        GENOVA_SMS_API_URL="https://sms.genovatechnologies.com/api/sms/v1.0/send-sms",
        GENOVA_SMS_ROUTE="transactional",
        GENOVA_SMS_HEADER="KRLMTY",
        GENOVA_SMS_ENTITY_ID="1701173856253719483",
        GENOVA_SMS_CONTENT_TYPE="text",
        GENOVA_SMS_WEBHOOK_ID="",
        GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID="1777179696774762229",
        GENOVA_PLAN_EXPIRED_TEMPLATE_ID="1777179696784017086",
        SMS_TIMEOUT=10,
    )
    @patch("registrations.sms_notifications.urlopen")
    def test_queues_once_for_verified_gold_and_diamond(self, urlopen):
        gold = self.create_membership("gold-reminder@example.com", Membership.Plan.GOLD)
        diamond = self.create_membership("diamond-reminder@example.com", Membership.Plan.DIAMOND)
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"success":true}'

        call_command("queue_membership_expiry_reminders", stdout=None)
        call_command("queue_membership_expiry_reminders", stdout=None)

        reminders = MembershipExpiryReminder.objects.order_by("membership_id")
        self.assertEqual(reminders.count(), 2)
        self.assertEqual(
            set(reminders.values_list("membership_id", flat=True)),
            {gold.pk, diamond.pk},
        )
        self.assertTrue(all(reminder.attempt_count == 1 for reminder in reminders))
        self.assertTrue(
            all(reminder.status == MembershipExpiryReminder.Status.SENT for reminder in reminders)
        )
        self.assertEqual(urlopen.call_count, 2)
        self.assertTrue(
            all(
                reminder.scheduled_for == reminder.membership.expires_at - timedelta(days=7)
                for reminder in reminders
            )
        )

    def test_does_not_queue_unpaid_membership(self):
        self.create_membership(
            "unpaid-reminder@example.com",
            Membership.Plan.GOLD,
            order_status=RazorpayOrder.Status.PENDING,
        )

        call_command("queue_membership_expiry_reminders", stdout=None)

        self.assertEqual(MembershipExpiryReminder.objects.count(), 0)

    @override_settings(
        DEBUG=False,
        GENOVA_SMS_ACCESS_TOKEN="test-token",
        GENOVA_SMS_ACCESS_TOKEN_KEY="test-key",
        GENOVA_SMS_API_URL="https://sms.genovatechnologies.com/api/sms/v1.0/send-sms",
        GENOVA_SMS_ROUTE="transactional",
        GENOVA_SMS_HEADER="KRLMTY",
        GENOVA_SMS_ENTITY_ID="1701173856253719483",
        GENOVA_SMS_CONTENT_TYPE="text",
        GENOVA_SMS_WEBHOOK_ID="",
        GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID="1777179696774762229",
        GENOVA_PLAN_EXPIRED_TEMPLATE_ID="1777179696784017086",
        SMS_TIMEOUT=10,
    )
    @patch("registrations.sms_notifications.urlopen")
    def test_before_expiry_uses_exact_template_variables_and_registered_phone(self, urlopen):
        member = self.create_membership(
            "before-expiry@example.com",
            Membership.Plan.GOLD,
        )
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"success":true}'

        call_command("queue_membership_expiry_reminders", stdout=None)

        payload = parse_qs(urlopen.call_args.args[0].data.decode("ascii"))
        self.assertEqual(payload["templateId"], ["1777179696774762229"])
        self.assertEqual(payload["recipients"], ["+919876500001"])
        self.assertEqual(
            payload["messageContent"],
            [
                "Dear Expiry Test Member, your Keralakkara Matrimony membership plan will expire on "
                f"{member.expires_at.strftime('%d-%m-%Y')}. Renew your plan to continue enjoying "
                "premium benefits. - Keralakkara Matrimony"
            ],
        )
        reminder = MembershipExpiryReminder.objects.get(
            membership=member,
            notification_type=MembershipExpiryReminder.NotificationType.BEFORE_EXPIRY,
        )
        self.assertEqual(reminder.status, MembershipExpiryReminder.Status.SENT)
        self.assertEqual(reminder.attempt_count, 1)

    @override_settings(
        DEBUG=False,
        GENOVA_SMS_ACCESS_TOKEN="test-token",
        GENOVA_SMS_ACCESS_TOKEN_KEY="test-key",
        GENOVA_SMS_API_URL="https://sms.genovatechnologies.com/api/sms/v1.0/send-sms",
        GENOVA_SMS_ROUTE="transactional",
        GENOVA_SMS_HEADER="KRLMTY",
        GENOVA_SMS_ENTITY_ID="1701173856253719483",
        GENOVA_SMS_CONTENT_TYPE="text",
        GENOVA_SMS_WEBHOOK_ID="",
        GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID="1777179696774762229",
        GENOVA_PLAN_EXPIRED_TEMPLATE_ID="1777179696784017086",
        SMS_TIMEOUT=10,
    )
    @patch("registrations.sms_notifications.urlopen")
    def test_expired_event_is_sent_once_and_uses_member_name(self, urlopen):
        member = self.create_membership(
            "expired@example.com",
            Membership.Plan.DIAMOND,
            expires_at=timezone.now() - timedelta(hours=3),
            status=Membership.Status.EXPIRED,
        )
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"success":true}'

        call_command("queue_membership_expiry_reminders", stdout=None)
        call_command("queue_membership_expiry_reminders", stdout=None)

        self.assertEqual(urlopen.call_count, 1)
        payload = parse_qs(urlopen.call_args.args[0].data.decode("ascii"))
        self.assertEqual(payload["templateId"], ["1777179696784017086"])
        self.assertEqual(payload["recipients"], ["+919876500001"])
        self.assertEqual(
            payload["messageContent"],
            [
                "Dear Expiry Test Member, your Keralakkara Matrimony membership plan has expired. "
                "Renew your plan today to continue accessing premium features. - Keralakkara Matrimony"
            ],
        )
        reminder = MembershipExpiryReminder.objects.get(
            membership=member,
            notification_type=MembershipExpiryReminder.NotificationType.EXPIRED,
        )
        self.assertEqual(reminder.status, MembershipExpiryReminder.Status.SENT)

    @override_settings(
        DEBUG=False,
        GENOVA_SMS_ACCESS_TOKEN="test-token",
        GENOVA_SMS_ACCESS_TOKEN_KEY="test-key",
        GENOVA_SMS_API_URL="https://sms.genovatechnologies.com/api/sms/v1.0/send-sms",
        GENOVA_SMS_ROUTE="transactional",
        GENOVA_SMS_HEADER="KRLMTY",
        GENOVA_SMS_ENTITY_ID="1701173856253719483",
        GENOVA_SMS_CONTENT_TYPE="text",
        GENOVA_SMS_WEBHOOK_ID="",
        GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID="1777179696774762229",
        GENOVA_PLAN_EXPIRED_TEMPLATE_ID="1777179696784017086",
        SMS_TIMEOUT=10,
    )
    @patch("registrations.sms_notifications.urlopen")
    def test_definite_provider_failure_is_retried_then_marked_sent(self, urlopen):
        self.create_membership("retry-expiry@example.com", Membership.Plan.GOLD)
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.side_effect = [b'{"success":false}', b'{"success":true}']

        call_command("queue_membership_expiry_reminders", stdout=None)
        reminder = MembershipExpiryReminder.objects.get()
        self.assertEqual(reminder.status, MembershipExpiryReminder.Status.FAILED)
        self.assertEqual(reminder.attempt_count, 1)

        call_command("queue_membership_expiry_reminders", stdout=None)
        reminder.refresh_from_db()
        self.assertEqual(reminder.status, MembershipExpiryReminder.Status.SENT)
        self.assertEqual(reminder.attempt_count, 2)
        self.assertEqual(urlopen.call_count, 2)
