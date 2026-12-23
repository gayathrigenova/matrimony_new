from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Interest, Registration, Shortlist


User = get_user_model()


class InterestWorkflowTests(TestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            email="interest-sender@example.com",
            password="test-password",
        )
        self.receiver = User.objects.create_user(
            email="interest-receiver@example.com",
            password="test-password",
        )
        self.other_client = User.objects.create_user(
            email="interest-other@example.com",
            password="test-password",
        )
        self.sender_profile = self.create_profile(
            self.sender,
            "Sender",
            "9876500001",
        )
        self.receiver_profile = self.create_profile(
            self.receiver,
            "Receiver",
            "9876500002",
            phone_verified=True,
        )
        self.other_profile = self.create_profile(
            self.other_client,
            "Other Client",
            "9876500003",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.sender)

    @staticmethod
    def create_profile(user, name, phone, phone_verified=False):
        return Registration.objects.create(
            user=user,
            full_name=name,
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            phone=phone,
            phone_country_code="+91",
            phone_verified=phone_verified,
            status=Registration.Status.PUBLISHED,
        )

    @staticmethod
    def response_list(response):
        if isinstance(response.data, dict):
            return response.data.get("results", response.data)
        return response.data

    def test_shortlist_add_remove_and_independence_from_interest(self):
        url = f"/api/registrations/{self.receiver_profile.pk}/shortlist/"

        initial = self.client.get(url)
        self.assertEqual(initial.status_code, 200)
        self.assertFalse(initial.data["is_shortlisted"])

        added = self.client.post(url, format="json")
        self.assertEqual(added.status_code, 201)
        self.assertEqual(Shortlist.objects.filter(user=self.sender).count(), 1)
        self.assertFalse(Interest.objects.exists())

        duplicate = self.client.post(url, format="json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertTrue(duplicate.data["is_shortlisted"])
        self.assertEqual(Shortlist.objects.filter(user=self.sender).count(), 1)

        refreshed = self.client.get(url)
        self.assertTrue(refreshed.data["is_shortlisted"])

        removed = self.client.delete(
            f"/api/registrations/{self.receiver_profile.pk}/shortlist/remove/"
        )
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(Shortlist.objects.filter(user=self.sender).exists())
        self.assertFalse(Interest.objects.exists())

    def test_send_duplicate_cancel_and_receiver_history(self):
        profile_url = f"/api/registrations/{self.receiver_profile.pk}/interest/"
        sent = self.client.post(profile_url, format="json")
        self.assertEqual(sent.status_code, 201)
        interest_id = sent.data["interest_id"]
        self.assertEqual(sent.data["status"], Interest.Status.PENDING)

        duplicate = self.client.post(profile_url, format="json")
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.data["interest_id"], interest_id)
        self.assertEqual(Interest.objects.count(), 1)

        state = self.client.get(profile_url)
        self.assertEqual(state.data["interest_id"], interest_id)
        self.assertEqual(state.data["status"], Interest.Status.PENDING)

        cancelled = self.client.post(
            f"/api/registrations/interest/{interest_id}/cancel/",
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.data["status"], Interest.Status.WITHDRAWN)

        state_after_cancel = self.client.get(profile_url)
        self.assertIsNone(state_after_cancel.data["interest_id"])
        self.assertEqual(
            Interest.objects.get(pk=interest_id).status,
            Interest.Status.WITHDRAWN,
        )

        self.client.force_authenticate(self.receiver)
        unread = self.client.get("/api/registrations/interests/unread-count/")
        self.assertEqual(unread.data["unread_count"], 0)
        received = self.client.get("/api/registrations/interests/received/")
        received_list = self.response_list(received)
        self.assertEqual(len(received_list), 1)
        self.assertEqual(received_list[0]["status"], Interest.Status.WITHDRAWN)
        self.assertFalse(received_list[0]["is_read"])

        marked = self.client.post(
            "/api/registrations/interests/received/mark-read/",
            format="json",
        )
        self.assertEqual(marked.status_code, 200)
        self.assertEqual(marked.data["updated_count"], 1)
        self.assertTrue(Interest.objects.filter(pk=interest_id).exists())
        self.assertTrue(Interest.objects.get(pk=interest_id).is_read)

    def test_profile_interest_status_is_scoped_to_the_logged_in_sender(self):
        interest = Interest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            status=Interest.Status.PENDING,
        )
        profile_url = f"/api/registrations/{self.receiver_profile.pk}/interest/"

        own_status = self.client.get(profile_url)
        self.assertEqual(own_status.data["interest_id"], interest.pk)
        self.assertEqual(own_status.data["status"], Interest.Status.PENDING)

        self.client.force_authenticate(self.other_client)
        other_status = self.client.get(profile_url)
        self.assertIsNone(other_status.data["interest_id"])
        self.assertIsNone(other_status.data["status"])

    def test_withdrawn_interest_allows_a_new_request_without_erasing_history(self):
        profile_url = f"/api/registrations/{self.receiver_profile.pk}/interest/"
        original = self.client.post(profile_url, format="json")
        self.assertEqual(original.status_code, 201)
        self.client.post(
            f"/api/registrations/interest/{original.data['interest_id']}/cancel/",
            format="json",
        )

        replacement = self.client.post(profile_url, format="json")
        self.assertEqual(replacement.status_code, 201)
        self.assertNotEqual(replacement.data["interest_id"], original.data["interest_id"])
        self.assertEqual(
            list(
                Interest.objects.filter(
                    sender=self.sender,
                    receiver=self.receiver,
                )
                .order_by("created_at")
                .values_list("status", flat=True)
            ),
            [Interest.Status.WITHDRAWN, Interest.Status.PENDING],
        )

    def test_unread_count_is_receiver_scoped_and_excludes_terminal_requests(self):
        incoming = Interest.objects.create(
            sender=self.other_client,
            receiver=self.receiver,
        )
        Interest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
            is_read=True,
        )
        Interest.objects.create(
            sender=self.receiver,
            receiver=self.other_client,
        )
        Interest.objects.create(
            sender=self.other_client,
            receiver=self.receiver,
            status=Interest.Status.WITHDRAWN,
        )
        Interest.objects.create(
            sender=self.sender,
            receiver=self.other_client,
            status=Interest.Status.ACCEPTED,
        )

        self.client.force_authenticate(self.receiver)
        count = self.client.get("/api/registrations/interests/unread-count/")
        self.assertEqual(count.data["unread_count"], 1)

        marked = self.client.post(
            "/api/registrations/interests/received/mark-read/",
            format="json",
        )
        self.assertEqual(marked.data["updated_count"], 2)
        self.assertTrue(Interest.objects.filter(pk=incoming.pk, is_read=True).exists())
        self.assertEqual(Interest.objects.count(), 5)
        self.assertEqual(
            self.client.get(
                "/api/registrations/interests/unread-count/"
            ).data["unread_count"],
            0,
        )

    def test_only_receiver_can_update_and_sender_can_cancel_pending_interest(self):
        interest = Interest.objects.create(
            sender=self.sender,
            receiver=self.receiver,
        )

        self.client.force_authenticate(self.other_client)
        self.assertEqual(
            self.client.post(
                f"/api/registrations/interest/{interest.pk}/cancel/",
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                f"/api/registrations/interest/{interest.pk}/update/",
                {"action": "accept"},
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(
            len(self.response_list(
                self.client.get("/api/registrations/interests/sent/")
            )),
            0,
        )

        self.client.force_authenticate(self.receiver)
        accepted = self.client.post(
            f"/api/registrations/interest/{interest.pk}/update/",
            {"action": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], Interest.Status.ACCEPTED)

        self.client.force_authenticate(self.sender)
        cancelled = self.client.post(
            f"/api/registrations/interest/{interest.pk}/cancel/",
            format="json",
        )
        self.assertEqual(cancelled.status_code, 409)
        self.assertEqual(cancelled.data["status"], Interest.Status.ACCEPTED)

        state = self.client.get(
            f"/api/registrations/{self.receiver_profile.pk}/interest/"
        )
        self.assertEqual(state.data["status"], Interest.Status.ACCEPTED)

        self.client.force_authenticate(self.receiver)
        overwritten = self.client.post(
            f"/api/registrations/interest/{interest.pk}/update/",
            {"action": "decline"},
            format="json",
        )
        self.assertEqual(overwritten.status_code, 409)
        interest.refresh_from_db()
        self.assertEqual(interest.status, Interest.Status.ACCEPTED)
        self.assertTrue(interest.is_read)

        declined_interest = Interest.objects.create(
            sender=self.other_client,
            receiver=self.receiver,
        )
        self.client.force_authenticate(self.receiver)
        declined = self.client.post(
            f"/api/registrations/interest/{declined_interest.pk}/update/",
            {"action": "decline"},
            format="json",
        )
        self.assertEqual(declined.status_code, 200)

        self.client.force_authenticate(self.other_client)
        cancelled_declined = self.client.post(
            f"/api/registrations/interest/{declined_interest.pk}/cancel/",
            format="json",
        )
        self.assertEqual(cancelled_declined.status_code, 409)
        self.assertEqual(cancelled_declined.data["status"], Interest.Status.DECLINED)

    def test_non_client_cannot_access_interest_workflow(self):
        broker = User.objects.create_user(
            email="interest-broker@example.com",
            password="test-password",
            role=User.Role.BROKER,
        )
        self.client.force_authenticate(broker)
        response = self.client.get("/api/registrations/interests/unread-count/")

        self.assertEqual(response.status_code, 403)

    def test_self_interest_and_shortlisting_are_rejected(self):
        interest = self.client.post(
            f"/api/registrations/{self.sender_profile.pk}/interest/",
            format="json",
        )
        shortlist = self.client.post(
            f"/api/registrations/{self.sender_profile.pk}/shortlist/",
            format="json",
        )

        self.assertEqual(interest.status_code, 400)
        self.assertEqual(shortlist.status_code, 400)
        self.assertTrue(
            self.client.get(
                f"/api/registrations/{self.sender_profile.pk}/shortlist/"
            ).data["is_self"]
        )
        self.assertFalse(Interest.objects.exists())
        self.assertFalse(Shortlist.objects.exists())

    def test_new_interest_schedules_only_one_receiver_notification(self):
        with patch("registrations.views.send_interest_received_sms") as send_sms:
            with self.captureOnCommitCallbacks(execute=True) as callbacks:
                response = self.client.post(
                    f"/api/registrations/{self.receiver_profile.pk}/interest/",
                    format="json",
                )
                duplicate = self.client.post(
                    f"/api/registrations/{self.receiver_profile.pk}/interest/",
                    format="json",
                )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(duplicate.status_code, 409)
        self.assertTrue(
            Interest.objects.filter(
                sender=self.sender,
                receiver=self.receiver,
                status=Interest.Status.PENDING,
            ).exists()
        )
        self.assertEqual(len(callbacks), 1)
        send_sms.assert_called_once_with(self.receiver_profile.pk, self.sender.pk)

    def test_new_interest_emails_verified_receiver_once_and_preserves_sms(self):
        self.receiver_profile.email_verified = True
        self.receiver_profile.save(update_fields=["email_verified"])
        with (
            patch("registrations.views.send_interest_received_sms") as send_sms,
            patch("registrations.views.notify_client_interest_received") as send_email,
            self.captureOnCommitCallbacks(execute=True) as callbacks,
        ):
            response = self.client.post(
                f"/api/registrations/{self.receiver_profile.pk}/interest/",
                format="json",
            )
            duplicate = self.client.post(
                f"/api/registrations/{self.receiver_profile.pk}/interest/",
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(len(callbacks), 2)
        send_sms.assert_called_once_with(self.receiver_profile.pk, self.sender.pk)
        send_email.assert_called_once_with(
            self.receiver.email,
            self.receiver_profile.full_name,
            self.sender_profile.full_name,
        )

    def test_accepting_interest_emails_sender_once_after_successful_acceptance(self):
        with patch("registrations.views.send_interest_received_sms"):
            with self.captureOnCommitCallbacks(execute=True):
                sent = self.client.post(
                    f"/api/registrations/{self.receiver_profile.pk}/interest/",
                    format="json",
                )

        self.assertEqual(sent.status_code, 201)
        interest = Interest.objects.get(sender=self.sender, receiver=self.receiver)
        self.client.force_authenticate(self.receiver)

        with self.captureOnCommitCallbacks(execute=True):
            accepted = self.client.post(
                f"/api/registrations/interest/{interest.pk}/update/",
                {"action": "accept"},
                format="json",
            )

        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], Interest.Status.ACCEPTED)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.sender.email])
        self.assertEqual(
            message.subject,
            "Your Interest Has Been Accepted – Keralakkara Matrimony",
        )
        self.assertIn("Dear Sender", message.body)
        self.assertIn("Receiver has accepted your interest request", message.body)
        self.assertIn("interest-sender@example.com", message.to)
        self.assertEqual(len(message.alternatives), 1)
        self.assertIn("Keralakkara Matrimony Team", message.alternatives[0][0])
        self.assertIn("Verified Profiles", message.alternatives[0][0])

        duplicate = self.client.post(
            f"/api/registrations/interest/{interest.pk}/update/",
            {"action": "accept"},
            format="json",
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(len(mail.outbox), 1)

    def test_declining_interest_does_not_send_acceptance_email(self):
        interest = Interest.objects.create(sender=self.sender, receiver=self.receiver)
        self.client.force_authenticate(self.receiver)

        with self.captureOnCommitCallbacks(execute=True):
            declined = self.client.post(
                f"/api/registrations/interest/{interest.pk}/update/",
                {"action": "decline"},
                format="json",
            )

        self.assertEqual(declined.status_code, 200)
        self.assertEqual(declined.data["status"], Interest.Status.DECLINED)
        self.assertEqual(len(mail.outbox), 0)

    def test_email_failure_does_not_roll_back_accepted_interest(self):
        interest = Interest.objects.create(sender=self.sender, receiver=self.receiver)
        self.client.force_authenticate(self.receiver)

        with self.assertLogs("notifications.emailing", level="ERROR"):
            with patch(
                "notifications.emailing.EmailMultiAlternatives.send",
                side_effect=OSError("email backend unavailable"),
            ), self.captureOnCommitCallbacks(execute=True):
                accepted = self.client.post(
                    f"/api/registrations/interest/{interest.pk}/update/",
                    {"action": "accept"},
                    format="json",
                )

        self.assertEqual(accepted.status_code, 200)
        interest.refresh_from_db()
        self.assertEqual(interest.status, Interest.Status.ACCEPTED)
