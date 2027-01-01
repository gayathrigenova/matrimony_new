import os
import re
from smtplib import SMTPServerDisconnected
from io import BytesIO
import tempfile
from datetime import date
from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from adminpanel.models import ProfileChange, ProfileVerification
from notifications.models import Notification
from registrations.models import (
    ClientPhoto,
    ProfileLifecycleEvent,
    Registration,
)


class ProfileReviewWorkflowTests(TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.media_override = override_settings(
            MEDIA_ROOT=self.media_dir.name,
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        )
        self.media_override.enable()
        self.client_user = User.objects.create_user(
            email="client@example.com", password="good-password", full_name="Client User"
        )
        self.admin_user = User.objects.create_user(
            email="admin@example.com", password="good-password", full_name="Admin User", role=User.Role.ADMIN
        )
        self.registration = Registration.objects.create(
            user=self.client_user,
            full_name="Client User",
            gender="Female",
            date_of_birth=date(1998, 1, 1),
            status=Registration.Status.PUBLISHED,
        )
        self.client_api = APIClient()
        self.client_api.force_authenticate(self.client_user)
        self.admin_api = APIClient()
        self.admin_api.force_authenticate(self.admin_user)

    def tearDown(self):
        self.media_override.disable()
        self.media_dir.cleanup()

    def test_admin_can_hold_profile_and_release_while_preserving_reason(self):
        reason = "Waiting for identity document review."
        hold_response = self.admin_api.post(
            f"/api/registrations/{self.registration.pk}/hold/",
            {"hold_reason": reason},
            format="json",
        )

        self.assertEqual(hold_response.status_code, 200, hold_response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.ON_HOLD)
        self.assertEqual(self.registration.hold_reason, reason)
        self.assertEqual(self.registration.held_by, self.admin_user)
        self.assertIsNotNone(self.registration.held_at)

        detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(
            detail.data["registration"]["status"], Registration.Status.ON_HOLD
        )
        self.assertEqual(detail.data["registration"]["hold_reason"], reason)

        release_response = self.admin_api.post(
            f"/api/registrations/{self.registration.pk}/release-hold/"
        )
        self.assertEqual(release_response.status_code, 200, release_response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(self.registration.hold_reason, reason)

    def test_non_admin_cannot_hold_or_release_profile(self):
        hold_response = self.client_api.post(
            f"/api/registrations/{self.registration.pk}/hold/",
            {"hold_reason": "Unauthorized attempt."},
            format="json",
        )
        release_response = self.client_api.post(
            f"/api/registrations/{self.registration.pk}/release-hold/"
        )

        self.assertEqual(hold_response.status_code, 403)
        self.assertEqual(release_response.status_code, 403)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertFalse(self.registration.hold_reason)

    def test_admin_deactivation_approval_sends_branded_confirmation(self):
        self.client_user.deactivation_requested = True
        self.client_user.deactivation_requested_at = timezone.now()
        self.client_user.deactivation_reason = "Requested by member."
        self.client_user.save(update_fields=[
            "deactivation_requested",
            "deactivation_requested_at",
            "deactivation_reason",
            "updated_at",
        ])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.admin_api.post(
                f"/api/adminpanel/registrations/{self.registration.pk}/deactivation/approve/"
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            mail.outbox[0].subject,
            "Your Keralakkara Matrimony Account Has Been Deactivated",
        )
        self.assertEqual(mail.outbox[0].to, [self.client_user.email])
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Account Deactivation Approved", html)
        self.assertIn("support@keralakkaramatrimony.com", html)

    def test_published_profile_update_notifies_client_and_admin_and_stays_pending(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        with patch.dict(
            os.environ,
            {
                "ADMIN_NOTIFICATION_EMAIL": "admin@example.com",
                "ADMIN_DASHBOARD_URL": "https://matrimony.example.com",
            },
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client_api.patch(
                    "/api/registrations/my-profile/",
                    {
                        "about": "Updated biography",
                        "phone": "9111111111",
                        "profile_photo": SimpleUploadedFile(
                            "new-profile.png",
                            image_bytes.getvalue(),
                            content_type="image/png",
                        ),
                    },
                    format="multipart",
                )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], Registration.Status.PUBLISHED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Matrimony profile update requires review")
        self.assertIn("About", mail.outbox[0].body)
        self.assertIn("Phone", mail.outbox[0].body)
        self.assertIn("Profile Photo", mail.outbox[0].body)
        self.assertIn("re-approval", mail.outbox[0].body)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertFalse(
            ProfileVerification.objects.filter(client=self.client_user).exists()
        )

    def test_repeating_the_same_pending_update_does_not_send_duplicate_emails(self):
        with patch.dict(os.environ, {"ADMIN_NOTIFICATION_EMAIL": "admin@example.com"}):
            with self.captureOnCommitCallbacks(execute=True):
                first = self.client_api.patch(
                    "/api/registrations/my-profile/",
                    {"about": "Pending biography"},
                    format="json",
                )
                second = self.client_api.patch(
                    "/api/registrations/my-profile/",
                    {"about": "Pending biography"},
                    format="json",
                )

        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(len(mail.outbox), 1)

    def test_client_edit_is_staged_until_admin_approval(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        with patch.dict(os.environ, {"ADMIN_NOTIFICATION_EMAIL": "admin@example.com"}):
            response = self.client_api.patch(
                "/api/registrations/my-profile/",
                {
                    "full_name": "Updated Client",
                    "date_of_birth": "1998-01-01",
                    "profile_photo": SimpleUploadedFile("profile.png", image_bytes.getvalue(), content_type="image/png"),
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Client User")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertFalse(self.registration.profile_photo)
        self.assertEqual(response.data["status"], Registration.Status.PUBLISHED)
        self.assertEqual(response.data["pending_data"]["full_name"], "Updated Client")
        name_change = next(
            item
            for item in response.data["changed_fields"]
            if item["field_name"] == "full_name"
        )
        self.assertEqual(name_change["old_value"], "Client User")
        self.assertEqual(name_change["new_value"], "Updated Client")
        self.assertFalse(ProfileVerification.objects.filter(client=self.client_user).exists())
        self.assertTrue(ProfileChange.objects.filter(registration=self.registration, status="PENDING_REVIEW").exists())

        detail = self.admin_api.get(f"/api/adminpanel/registrations/{self.registration.pk}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["registration"]["full_name"], "Updated Client")
        self.assertEqual(detail.data["registration"]["profile_change_status"], "PENDING_REVIEW")
        self.assertEqual(detail.data["pending_change"]["changed_fields"][0]["old_value"], "Client User")

        public_reader = APIClient()
        public_reader.force_authenticate(User.objects.create_user(
            email="reader@example.com", password="reader-password"
        ))
        public_before_approval = public_reader.get(
            f"/api/registrations/published/{self.registration.pk}/"
        )
        self.assertEqual(public_before_approval.status_code, 200)
        self.assertEqual(public_before_approval.data["full_name"], "Client User")

        login_client = APIClient()
        login = login_client.post(
            "/api/accounts/login/",
            {"username": self.client_user.email, "password": "good-password"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        login_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        dashboard = login_client.get("/api/registrations/my-profile/")
        self.assertEqual(dashboard.status_code, 200, dashboard.data)
        self.assertEqual(dashboard.data["full_name"], "Client User")
        self.assertEqual(dashboard.data["profile_change_status"], "PENDING_REVIEW")

        approve = self.admin_api.post(f"/api/adminpanel/registrations/{self.registration.pk}/approve/")
        self.assertEqual(approve.status_code, 200)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Updated Client")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        public_after_approval = public_reader.get(
            f"/api/registrations/published/{self.registration.pk}/"
        )
        self.assertEqual(public_after_approval.data["full_name"], "Updated Client")
        self.assertTrue(self.registration.profile_photo)
        self.assertNotIn("pending_changes", self.registration.profile_photo.name)
        main_photo = ClientPhoto.objects.get(registration=self.registration, slot_index=1)
        self.assertEqual(main_photo.status, ClientPhoto.Status.APPROVED)

    def test_email_change_is_staged_highlighted_and_applied_on_approval(self):
        response = self.client_api.patch(
            "/api/registrations/my-profile/",
            {"email": "updated@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], Registration.Status.PUBLISHED)
        self.assertEqual(self.client_user.email, "client@example.com")
        email_change = next(
            item
            for item in response.data["changed_fields"]
            if item["field_name"] == "email"
        )
        self.assertEqual(email_change["old_value"], "client@example.com")
        self.assertEqual(email_change["new_value"], "updated@example.com")

        detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertTrue(
            any(
                item["field_name"] == "email"
                for item in detail.data["pending_change"]["changed_fields"]
            )
        )

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.email, "updated@example.com")

    def test_email_change_rejects_an_address_owned_by_another_account(self):
        User.objects.create_user(email="taken@example.com")

        response = self.client_api.patch(
            "/api/registrations/my-profile/",
            {"email": "taken@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.email, "client@example.com")

    def test_pending_gallery_photo_is_private_and_published_on_approval(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image_bytes, format="PNG")
        image = SimpleUploadedFile("portrait.png", image_bytes.getvalue(), content_type="image/png")
        response = self.client_api.post(
            "/api/registrations/photos/upload/",
            {"slot_index": "1", "photo": image},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["photo"]["status"], ClientPhoto.Status.PENDING)
        self.assertEqual(response.data["photo"]["rejection_reason"], "")
        photo = ClientPhoto.objects.get(registration=self.registration, slot_index=1)
        self.assertTrue(photo.pending_photo)

        pending_url = response.data["photo"]["pending_photo_url"]
        admin_detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(
            admin_detail.data["pending_photos"][0]["slot_index"],
            1,
        )
        stranger = User.objects.create_user(email="other@example.com", password="good-password")
        stranger_api = APIClient()
        stranger_api.force_authenticate(stranger)
        self.assertEqual(stranger_api.get(pending_url).status_code, 403)

        self.assertEqual(self.admin_api.post(f"/api/adminpanel/registrations/{self.registration.pk}/approve/").status_code, 200)
        photo.refresh_from_db()
        self.assertEqual(photo.status, ClientPhoto.Status.APPROVED)
        self.assertEqual(photo.rejection_reason, "")
        self.assertFalse(photo.pending_photo)
        self.assertNotIn("pending_gallery", photo.photo.name)

    def test_photo_gallery_loads_when_no_profile_change_exists(self):
        response = self.client_api.get("/api/registrations/photos/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data), 4)
        self.assertEqual(
            [photo["status"] for photo in response.data],
            ["EMPTY"] * 4,
        )

    def test_gallery_photo_uploads_do_not_send_email_for_single_or_multiple_photos(self):
        def upload(slot_index):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), "green").save(image_bytes, format="PNG")
            return self.client_api.post(
                "/api/registrations/photos/upload/",
                {
                    "slot_index": str(slot_index),
                    "photo": SimpleUploadedFile(
                        f"photo-{slot_index}.png",
                        image_bytes.getvalue(),
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )

        with patch("notifications.emailing.send_profile_email") as send_email:
            with self.captureOnCommitCallbacks(execute=True):
                single_response = upload(1)
            self.assertEqual(single_response.status_code, 200, single_response.data)

            with self.captureOnCommitCallbacks(execute=True):
                multiple_responses = [upload(slot_index) for slot_index in (2, 3)]

            self.assertTrue(
                all(response.status_code == 200 for response in multiple_responses),
                [response.data for response in multiple_responses],
            )
            send_email.assert_not_called()

    def test_rejected_gallery_photo_keeps_its_status_and_reason_per_slot(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "red").save(image_bytes, format="PNG")
        first_upload = self.client_api.post(
            "/api/registrations/photos/upload/",
            {
                "slot_index": "1",
                "photo": SimpleUploadedFile(
                    "approved.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )
        self.assertEqual(first_upload.status_code, 200, first_upload.data)
        self.assertEqual(
            self.admin_api.post(
                f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
            ).status_code,
            200,
        )

        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        second_upload = self.client_api.post(
            "/api/registrations/photos/upload/",
            {
                "slot_index": "2",
                "photo": SimpleUploadedFile(
                    "rejected.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )
        self.assertEqual(second_upload.status_code, 200, second_upload.data)
        admin_detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(
            [photo["slot_index"] for photo in admin_detail.data["pending_photos"]],
            [2],
        )

        reason = "The uploaded photo is not clear."
        rejection = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/reject/",
            {"rejection_reason": reason},
            format="json",
        )
        self.assertEqual(rejection.status_code, 200, rejection.data)

        gallery = self.client_api.get("/api/registrations/photos/")
        self.assertEqual(gallery.status_code, 200)
        self.assertEqual(gallery.data[0]["status"], ClientPhoto.Status.APPROVED)
        self.assertEqual(gallery.data[1]["status"], ClientPhoto.Status.REJECTED)
        self.assertEqual(gallery.data[1]["rejection_reason"], reason)
        self.assertTrue(gallery.data[1]["pending_photo_url"])
        rejected_file = self.client_api.get(gallery.data[1]["pending_photo_url"])
        self.assertEqual(rejected_file.status_code, 200)
        rejected_file.close()

        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "yellow").save(image_bytes, format="PNG")
        replacement = self.client_api.post(
            "/api/registrations/photos/upload/",
            {
                "slot_index": "2",
                "photo": SimpleUploadedFile(
                    "replacement.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )
        self.assertEqual(replacement.status_code, 200, replacement.data)
        self.assertEqual(replacement.data["photo"]["status"], ClientPhoto.Status.PENDING)
        self.assertEqual(replacement.data["photo"]["rejection_reason"], "")

    def test_missing_pending_photo_can_be_reuploaded_before_approval(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        update = self.client_api.patch(
            "/api/registrations/my-profile/",
            {
                "profile_photo": SimpleUploadedFile(
                    "profile.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                )
            },
            format="multipart",
        )
        self.assertEqual(update.status_code, 200, update.data)
        change = ProfileChange.objects.get(
            registration=self.registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        )
        change.pending_profile_photo.storage.delete(change.pending_profile_photo.name)

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )

        self.assertEqual(approval.status_code, 409, approval.data)
        self.assertIn("pending upload files are missing", approval.data["detail"])
        self.assertIn("re-upload the missing files", approval.data["detail"])
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(change.status, ProfileChange.Status.PENDING_REVIEW)

        client_profile = self.client_api.get("/api/registrations/my-profile/")
        self.assertEqual(client_profile.status_code, 200, client_profile.data)
        self.assertTrue(client_profile.data["profile_photo_missing"])

        replacement = self.client_api.patch(
            "/api/registrations/my-profile/",
            {
                "profile_photo": SimpleUploadedFile(
                    "replacement-profile.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                )
            },
            format="multipart",
        )
        self.assertEqual(replacement.status_code, 200, replacement.data)
        change.refresh_from_db()
        self.assertTrue(
            change.pending_profile_photo.storage.exists(
                change.pending_profile_photo.name
            )
        )
        self.assertEqual(change.status, ProfileChange.Status.PENDING_REVIEW)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)

        client_profile = self.client_api.get("/api/registrations/my-profile/")
        self.assertFalse(client_profile.data["profile_photo_missing"])
        self.assertIn(
            f"/pending-files/profile-photo/{change.pk}/",
            client_profile.data["profile_photo_url"],
        )
        client_pending_photo = self.client_api.get(
            f"/api/registrations/pending-files/profile-photo/{change.pk}/"
        )
        self.assertEqual(client_pending_photo.status_code, 200)
        client_pending_photo.close()
        admin_detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(admin_detail.status_code, 200, admin_detail.data)
        self.assertIn(
            f"/pending-files/profile-photo/{change.pk}/",
            admin_detail.data["registration"]["profile_photo"],
        )
        pending_photo = self.admin_api.get(
            f"/api/registrations/pending-files/profile-photo/{change.pk}/"
        )
        self.assertEqual(pending_photo.status_code, 200)
        pending_photo.close()

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(change.status, ProfileChange.Status.APPROVED)
        self.assertTrue(
            self.registration.profile_photo.storage.exists(
                self.registration.profile_photo.name
            )
        )

    def test_profile_photo_upload_reports_missing_railway_volume_without_saving_reference(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "green").save(image_bytes, format="PNG")
        with patch.dict(
            os.environ,
            {
                "RAILWAY_ENVIRONMENT": "production",
                "RAILWAY_VOLUME_MOUNT_PATH": "",
            },
        ):
            response = self.client_api.patch(
                "/api/registrations/my-profile/",
                {
                    "profile_photo": SimpleUploadedFile(
                        "profile.png",
                        image_bytes.getvalue(),
                        content_type="image/png",
                    )
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 503, response.data)
        self.assertIn("Railway Volume is not attached", response.data["detail"])
        self.assertFalse(
            ProfileChange.objects.filter(
                registration=self.registration,
                status=ProfileChange.Status.PENDING_REVIEW,
            ).exists()
        )

    def test_approval_skips_gallery_photos_without_pending_uploads(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "green").save(image_bytes, format="PNG")
        photo = ClientPhoto.objects.create(
            registration=self.registration,
            slot_index=1,
            is_main=True,
            status=ClientPhoto.Status.APPROVED,
        )
        photo.photo.save(
            "approved.png",
            SimpleUploadedFile("approved.png", image_bytes.getvalue(), content_type="image/png"),
        )
        profile_photo = SimpleUploadedFile(
            "updated-profile.png",
            image_bytes.getvalue(),
            content_type="image/png",
        )
        update = self.client_api.patch(
            "/api/registrations/my-profile/",
            {"full_name": "Updated Client", "profile_photo": profile_photo},
            format="multipart",
        )
        self.assertEqual(update.status_code, 200, update.data)

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )

        self.assertEqual(approval.status_code, 200, approval.data)
        detail = self.admin_api.get(f"/api/adminpanel/registrations/{self.registration.pk}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["pending_photos"], [])
        photo.refresh_from_db()
        self.registration.refresh_from_db()
        self.assertEqual(photo.status, ClientPhoto.Status.APPROVED)
        self.assertEqual(photo.photo.name, self.registration.profile_photo.name)
        self.assertFalse(photo.pending_photo)
        self.assertEqual(self.registration.full_name, "Updated Client")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)

    def test_approval_rejects_pending_change_for_another_user(self):
        update = self.client_api.patch(
            "/api/registrations/my-profile/",
            {"full_name": "Updated Client"},
            format="json",
        )
        self.assertEqual(update.status_code, 200, update.data)
        change = ProfileChange.objects.get(
            registration=self.registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        )
        change.user = self.admin_user
        change.save(update_fields=["user"])

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )

        self.assertEqual(approval.status_code, 409, approval.data)
        self.assertEqual(approval.data["code"], "invalid_pending_change")
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Client User")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(change.status, ProfileChange.Status.PENDING_REVIEW)

    def test_published_profile_approval_sends_success_email_after_database_commit(self):
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Approved Client"},
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.admin_api.post(
                f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            mail.outbox[0].subject,
            "Your Updated Matrimony Profile Has Been Approved",
        )
        html_body = mail.outbox[0].alternatives[0][0]
        self.assertIn("Hello Approved Client,", html_body)
        self.assertIn("published on your profile.", html_body)
        self.assertIn("View Your Profile", html_body)
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Client")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(change.status, ProfileChange.Status.APPROVED)

    def test_field_level_review_applies_only_approved_changes(self):
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={
                "full_name": "Rejected Name",
                "phone": "9111111111",
            },
            changed_fields=[
                {
                    "field_name": "full_name",
                    "old_value": "Client User",
                    "new_value": "Rejected Name",
                },
                {
                    "field_name": "phone",
                    "old_value": "",
                    "new_value": "9111111111",
                },
            ],
        )

        reject_name = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/review-field/",
            {
                "field_name": "full_name",
                "action": "REJECTED",
            },
            format="json",
        )
        approve_phone = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/review-field/",
            {
                "field_name": "phone",
                "action": "APPROVED",
            },
            format="json",
        )

        self.assertEqual(reject_name.status_code, 200, reject_name.data)
        self.assertEqual(approve_phone.status_code, 200, approve_phone.data)
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Client User")
        self.assertEqual(self.registration.user.phone, "9111111111")
        self.assertEqual(change.status, ProfileChange.Status.APPROVED)
        self.assertEqual(change.pending_data, {"phone": "9111111111"})

    def test_admin_can_replace_pending_profile_photo(self):
        image_bytes = BytesIO()
        Image.new("RGB", (120, 120), "blue").save(image_bytes, format="PNG")
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={},
            changed_fields=[
                {
                    "field_name": "profile_photo",
                    "old_value": "Current photo",
                    "new_value": "Pending photo",
                }
            ],
        )
        change.pending_profile_photo.save(
            "original.png",
            SimpleUploadedFile("original.png", image_bytes.getvalue(), content_type="image/png"),
        )

        replacement_bytes = BytesIO()
        Image.new("RGB", (80, 80), "red").save(replacement_bytes, format="JPEG")
        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/replace-pending-photo/",
            {
                "field_name": "profile_photo",
                "photo": SimpleUploadedFile(
                    "corrected.jpg",
                    replacement_bytes.getvalue(),
                    content_type="image/jpeg",
                ),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        change.refresh_from_db()
        self.assertTrue(change.pending_profile_photo.name.endswith("corrected.jpg"))

    def test_admin_replacement_photo_rejects_files_over_two_megabytes(self):
        image_bytes = BytesIO()
        Image.new("RGB", (40, 40), "blue").save(image_bytes, format="PNG")
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={},
            changed_fields=[
                {
                    "field_name": "profile_photo",
                    "old_value": "Current photo",
                    "new_value": "Pending photo",
                }
            ],
        )
        change.pending_profile_photo.save(
            "original.png",
            SimpleUploadedFile("original.png", image_bytes.getvalue(), content_type="image/png"),
        )

        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/replace-pending-photo/",
            {
                "field_name": "profile_photo",
                "photo": SimpleUploadedFile(
                    "too-large.jpg",
                    b"x" * (2 * 1024 * 1024 + 1),
                    content_type="image/jpeg",
                ),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("2 MB or smaller", response.data["detail"])

    def test_admin_registration_list_counts_pending_photos(self):
        image_bytes = BytesIO()
        Image.new("RGB", (40, 40), "green").save(image_bytes, format="PNG")
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={},
            changed_fields=[
                {
                    "field_name": "profile_photo",
                    "old_value": "Current photo",
                    "new_value": "Pending photo",
                }
            ],
        )
        change.pending_profile_photo.save(
            "pending.png",
            SimpleUploadedFile("pending.png", image_bytes.getvalue(), content_type="image/png"),
        )

        response = self.admin_api.get("/api/adminpanel/registrations/")

        self.assertEqual(response.status_code, 200, response.data)
        item = next(
            row for row in response.data
            if row["registration"]["id"] == self.registration.id
        )
        self.assertEqual(item["pending_photo_count"], 1)

    def test_profile_update_submission_does_not_email_the_client(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client_api.patch(
                "/api/registrations/my-profile/",
                {"full_name": "Submitted Client"},
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(mail.outbox, [])
        change = ProfileChange.objects.get(
            registration=self.registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        )
        self.assertEqual(change.changed_fields[0]["field_name"], "full_name")

    def test_published_profile_approval_succeeds_when_recipient_email_is_missing(self):
        self.client_user.email = ""
        self.client_user.save(update_fields=["email"])
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Approved Client"},
        )

        with self.assertLogs("notifications.emailing", level="WARNING") as captured:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.admin_api.post(
                    f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
                )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(any("recipient email is missing" in record.getMessage() for record in captured.records))
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Client")
        self.assertEqual(change.status, ProfileChange.Status.APPROVED)
        self.assertEqual(mail.outbox, [])

    def test_published_profile_approval_survives_smtp_failure(self):
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Approved Client"},
        )

        with patch(
            "notifications.emailing.EmailMultiAlternatives.send",
            side_effect=SMTPServerDisconnected("please run connect() first"),
        ):
            with self.assertLogs("notifications.emailing", level="ERROR") as captured:
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.admin_api.post(
                        f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
                    )

        self.assertEqual(response.status_code, 200, response.data)
        log_output = "\n".join(captured.output)
        self.assertIn("exception=SMTPServerDisconnected", log_output)
        self.assertIn("please run connect() first", log_output)
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Client")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(change.status, ProfileChange.Status.APPROVED)

    def test_database_error_during_approval_is_not_reported_as_success(self):
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Should Not Be Saved"},
        )

        with patch(
            "adminpanel.views.Registration.save",
            side_effect=IntegrityError("simulated database constraint failure"),
        ):
            with self.assertLogs("adminpanel.views", level="ERROR") as captured:
                response = self.admin_api.post(
                    f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
                )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data["code"], "approval_failed")
        self.assertNotIn("simulated database constraint failure", str(response.data))
        self.assertTrue(any(record.exc_info for record in captured.records))
        self.registration.refresh_from_db()
        change.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Client User")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertEqual(change.status, ProfileChange.Status.PENDING_REVIEW)

    def test_unexpected_approval_error_is_logged_and_returns_safe_json(self):
        with patch(
            "adminpanel.views.pending_change",
            side_effect=RuntimeError("internal database failure details"),
        ):
            with self.assertLogs("adminpanel.views", level="ERROR") as captured:
                response = self.admin_api.post(
                    f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
                )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data["code"], "approval_failed")
        self.assertNotIn("internal database failure details", str(response.data))
        self.assertTrue(any(record.exc_info for record in captured.records))

    def test_multiple_published_gallery_uploads_are_saved_and_leave_profile_published(self):
        for slot_index, color in ((1, "red"), (2, "green")):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), color).save(image_bytes, format="PNG")
            response = self.client_api.post(
                "/api/registrations/photos/upload/",
                {
                    "slot_index": str(slot_index),
                    "photo": SimpleUploadedFile(
                        f"photo-{slot_index}.png",
                        image_bytes.getvalue(),
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )
            self.assertEqual(response.status_code, 200, response.data)
            self.assertTrue(response.data["photo"]["pending_photo_url"])

        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertFalse(
            ProfileVerification.objects.filter(client=self.client_user).exists()
        )
        self.assertEqual(ClientPhoto.objects.filter(registration=self.registration).count(), 2)

        gallery = self.client_api.get("/api/registrations/photos/")
        self.assertEqual(gallery.status_code, 200)
        self.assertEqual(len(gallery.data), 4)
        self.assertTrue(gallery.data[0]["pending_photo_url"])
        self.assertTrue(gallery.data[1]["pending_photo_url"])
        self.assertEqual(gallery.data[2]["status"], "EMPTY")

    def test_gallery_replacement_updates_existing_slot_and_survives_gallery_reload(self):
        uploaded_ids = []
        for color in ("red", "blue"):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), color).save(image_bytes, format="PNG")
            response = self.client_api.post(
                "/api/registrations/photos/upload/",
                {
                    "slot_index": "1",
                    "photo": SimpleUploadedFile(
                        f"{color}.png",
                        image_bytes.getvalue(),
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )
            self.assertEqual(response.status_code, 200, response.data)
            uploaded_ids.append(response.data["photo"]["id"])

        self.assertEqual(uploaded_ids[0], uploaded_ids[1])
        self.assertEqual(
            ClientPhoto.objects.filter(registration=self.registration).count(),
            1,
        )
        gallery = self.client_api.get("/api/registrations/photos/")
        self.assertEqual(gallery.status_code, 200)
        self.assertTrue(gallery.data[0]["pending_photo_url"])
        self.assertEqual(gallery.data[0]["id"], uploaded_ids[0])

    def test_gallery_upload_is_limited_to_four_slots(self):
        for slot_index in range(1, 5):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), "red").save(image_bytes, format="PNG")
            response = self.client_api.post(
                "/api/registrations/photos/upload/",
                {
                    "slot_index": str(slot_index),
                    "photo": SimpleUploadedFile(
                        f"slot-{slot_index}.png",
                        image_bytes.getvalue(),
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )
            self.assertEqual(response.status_code, 200, response.data)

        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        response = self.client_api.post(
            "/api/registrations/photos/upload/",
            {
                "slot_index": "5",
                "photo": SimpleUploadedFile(
                    "slot-5.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            ClientPhoto.objects.filter(registration=self.registration).count(),
            4,
        )

    def test_gallery_main_photo_selection_uses_admin_review_workflow(self):
        photos = []
        for slot_index, color in ((1, "red"), (2, "green")):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), color).save(image_bytes, format="PNG")
            photo = ClientPhoto.objects.create(
                registration=self.registration,
                slot_index=slot_index,
                is_main=slot_index == 1,
                status=ClientPhoto.Status.APPROVED,
            )
            photo.photo.save(
                f"main-photo-{slot_index}.png",
                SimpleUploadedFile(
                    f"main-photo-{slot_index}.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            )
            photos.append(photo)

        self.registration.profile_photo = photos[0].photo
        self.registration.save(update_fields=["profile_photo", "updated_at"])

        response = self.client_api.post(
            "/api/registrations/photos/2/set-main/",
        )
        self.assertEqual(response.status_code, 200, response.data)
        change = ProfileChange.objects.get(
            registration=self.registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        )
        self.assertTrue(change.pending_profile_photo)

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.registration.refresh_from_db()
        main_photo = ClientPhoto.objects.get(
            registration=self.registration,
            slot_index=1,
        )
        self.assertTrue(main_photo.is_main)
        self.assertEqual(
            self.registration.profile_photo.name,
            main_photo.photo.name,
        )

    def test_gallery_delete_waits_for_review_and_keeps_next_main_photo_in_sync(self):
        photos = []
        for slot_index, color in ((1, "red"), (2, "green")):
            image_bytes = BytesIO()
            Image.new("RGB", (2, 2), color).save(image_bytes, format="PNG")
            photo = ClientPhoto.objects.create(
                registration=self.registration,
                slot_index=slot_index,
                is_main=slot_index == 1,
                status=ClientPhoto.Status.APPROVED,
            )
            photo.photo.save(
                f"photo-{slot_index}.png",
                SimpleUploadedFile(
                    f"photo-{slot_index}.png",
                    image_bytes.getvalue(),
                    content_type="image/png",
                ),
            )
            photos.append(photo)

        self.registration.profile_photo = photos[0].photo
        self.registration.save(update_fields=["profile_photo", "updated_at"])

        response = self.client_api.delete("/api/registrations/photos/1/delete/")
        self.assertEqual(response.status_code, 200, response.data)
        first_photo = ClientPhoto.objects.get(registration=self.registration, slot_index=1)
        self.assertTrue(first_photo.pending_delete)
        self.assertTrue(first_photo.photo)

        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.assertFalse(
            ClientPhoto.objects.filter(
                registration=self.registration,
                slot_index=1,
            ).exists()
        )
        self.registration.refresh_from_db()
        next_photo = ClientPhoto.objects.get(registration=self.registration, slot_index=2)
        self.assertEqual(self.registration.profile_photo.name, next_photo.photo.name)
        self.assertTrue(next_photo.is_main)

    def test_gallery_delete_can_remove_legacy_main_profile_photo_without_a_gallery_record(self):
        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        self.registration.profile_photo.save(
            "legacy-main.png",
            SimpleUploadedFile("legacy-main.png", image_bytes.getvalue(), content_type="image/png"),
            save=True,
        )

        response = self.client_api.delete("/api/registrations/photos/1/delete/")

        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertTrue(self.registration.profile_photo)
        self.assertTrue(
            ClientPhoto.objects.get(
                registration=self.registration,
                slot_index=1,
            ).pending_delete
        )
        approval = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approval.status_code, 200, approval.data)
        self.registration.refresh_from_db()
        self.assertFalse(self.registration.profile_photo)

    def test_client_cannot_approve_registration(self):
        response = self.client_api.post(f"/api/adminpanel/registrations/{self.registration.pk}/approve/")
        self.assertEqual(response.status_code, 403)

    def test_client_cannot_delete_registration(self):
        response = self.client_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Registration.objects.filter(pk=self.registration.pk).exists())

    def test_admin_archives_profile_and_retains_related_records_and_files(self):
        ProfileVerification.objects.create(client=self.client_user)
        ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
        )
        notification = Notification.objects.create(
            recipient=self.admin_user,
            sender=self.client_user,
            registration=self.registration,
            notification_type=Notification.NotificationType.PROFILE_UPDATED,
            title="Profile updated",
            message="The profile was updated.",
        )
        self.registration.photos.create(slot_index=1)

        image_bytes = BytesIO()
        Image.new("RGB", (2, 2), "blue").save(image_bytes, format="PNG")
        self.registration.profile_photo.save(
            "profile.png",
            SimpleUploadedFile(
                "profile.png",
                image_bytes.getvalue(),
                content_type="image/png",
            ),
            save=True,
        )
        profile_photo_storage = self.registration.profile_photo.storage
        profile_photo_name = self.registration.profile_photo.name

        with self.captureOnCommitCallbacks(execute=True):
            response = self.admin_api.delete(
                f"/api/adminpanel/registrations/{self.registration.pk}/"
            )

        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.client_user.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.ARCHIVED)
        self.assertTrue(self.registration.matrimony_id.startswith("KM1258"))
        self.assertFalse(self.client_user.is_active)
        self.assertTrue(Registration.objects.filter(pk=self.registration.pk).exists())
        self.assertTrue(ClientPhoto.objects.filter(registration=self.registration).exists())
        self.assertTrue(ProfileChange.objects.filter(user=self.client_user).exists())
        self.assertTrue(ProfileVerification.objects.filter(client=self.client_user).exists())
        self.assertTrue(User.objects.filter(pk=self.client_user.pk).exists())
        notification.refresh_from_db()
        self.assertEqual(notification.registration_id, self.registration.pk)
        self.assertTrue(profile_photo_storage.exists(profile_photo_name))
        delete_event = ProfileLifecycleEvent.objects.get(
            registration=self.registration,
            action=ProfileLifecycleEvent.Action.PROFILE_ARCHIVED,
        )
        self.assertEqual(delete_event.performed_by, self.admin_user)
        self.assertIsNotNone(delete_event.performed_at)
        self.assertEqual(
            ProfileLifecycleEvent.objects.get(
                user=self.client_user,
                registration__isnull=True,
                action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED,
            ).performed_by,
            self.admin_user,
        )

    def test_archiving_one_profile_keeps_account_active_with_other_profiles(self):
        other_registration = Registration.objects.create(
            user=self.client_user,
            full_name="Another Profile",
            gender="Female",
            date_of_birth=date(1997, 1, 1),
        )

        response = self.admin_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.ARCHIVED)
        self.assertTrue(Registration.objects.filter(pk=other_registration.pk).exists())
        self.assertTrue(User.objects.filter(pk=self.client_user.pk).exists())
        self.client_user.refresh_from_db()
        self.assertTrue(self.client_user.is_active)

    def test_admin_can_recover_archived_profile_for_review_without_publishing(self):
        original_matrimony_id = self.registration.matrimony_id
        self.registration.profile_photo = "profiles/retained.jpg"
        self.registration.save(update_fields=["profile_photo", "updated_at"])
        archived = self.admin_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(archived.status_code, 200, archived.data)

        client_recovery = self.client_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/recover/"
        )
        self.assertEqual(client_recovery.status_code, 403)

        recovered = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/recover/"
        )
        self.assertEqual(recovered.status_code, 200, recovered.data)
        self.registration.refresh_from_db()
        self.client_user.refresh_from_db()
        self.assertTrue(self.client_user.is_active)
        self.assertEqual(
            self.registration.status,
            Registration.Status.UNDER_REVIEW,
        )
        self.assertEqual(self.registration.matrimony_id, original_matrimony_id)
        self.assertEqual(recovered.data["matrimony_id"], original_matrimony_id)
        self.assertFalse(
            Registration.objects.filter(
                pk=self.registration.pk,
                status=Registration.Status.PUBLISHED,
            ).exists()
        )
        recovery_event = ProfileLifecycleEvent.objects.get(
            registration=self.registration,
            action=ProfileLifecycleEvent.Action.PROFILE_RECOVERED,
        )
        self.assertEqual(recovery_event.performed_by, self.admin_user)
        self.assertIsNotNone(recovery_event.performed_at)
        details = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        self.assertEqual(details.status_code, 200, details.data)
        self.assertEqual(len(details.data["lifecycle_events"]), 4)

    def test_recovering_inactive_account_returns_all_published_profiles_to_review(self):
        sibling = Registration.objects.create(
            user=self.client_user,
            full_name="Sibling Profile",
            gender="Female",
            date_of_birth=date(1997, 1, 1),
            status=Registration.Status.PUBLISHED,
        )
        self.client_user.is_active = False
        self.client_user.save(update_fields=["is_active"])

        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/recover/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.client_user.refresh_from_db()
        self.registration.refresh_from_db()
        sibling.refresh_from_db()
        self.assertTrue(self.client_user.is_active)
        self.assertEqual(
            self.registration.status,
            Registration.Status.UNDER_REVIEW,
        )
        self.assertEqual(sibling.status, Registration.Status.UNDER_REVIEW)
        self.assertEqual(
            ProfileLifecycleEvent.objects.filter(
                user=self.client_user,
                action=ProfileLifecycleEvent.Action.ACCOUNT_REACTIVATED,
                performed_by=self.admin_user,
            ).count(),
            1,
        )

    def test_admin_registration_list_keeps_archived_records_searchable(self):
        self.admin_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )
        response = self.admin_api.get("/api/adminpanel/registrations/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data), 1)
        row = response.data[0]["registration"]
        self.assertEqual(row["id"], self.registration.pk)
        self.assertEqual(row["status"], Registration.Status.ARCHIVED)
        self.assertEqual(row["matrimony_id"], self.registration.matrimony_id)
        self.assertEqual(row["email"], self.client_user.email)
        self.assertFalse(row["account_active"])

    def test_registration_list_is_available_to_admin_but_forbidden_to_client(self):
        client_response = self.client_api.get("/api/adminpanel/registrations/")
        admin_response = self.admin_api.get("/api/adminpanel/registrations/")

        self.assertEqual(client_response.status_code, 403)
        self.assertEqual(admin_response.status_code, 200, admin_response.data)
        self.assertEqual(len(admin_response.data), 1)

    def test_initial_profile_email_is_sent_after_publication(self):
        self.client_user.email = "client-user-with-a-long-address@example.com"
        self.client_user.save(update_fields=["email"])
        self.registration.status = Registration.Status.PENDING
        self.registration.save(update_fields=["status"])
        self.client_user.set_unusable_password()
        self.client_user.save(update_fields=["password"])
        self.assertFalse(
            ProfileVerification.objects.filter(client=self.client_user).exists()
        )
        with self.captureOnCommitCallbacks(execute=True):
            approved = self.admin_api.post(f"/api/adminpanel/registrations/{self.registration.pk}/approve/")
            self.assertEqual(approved.status_code, 200)
            self.assertEqual(approved.data["status"], Registration.Status.APPROVED)
            self.assertEqual(approved.data["matrimony_id"], self.registration.matrimony_id)
            self.assertEqual(mail.outbox, [])
            self.assertEqual(
                ProfileVerification.objects.get(client=self.client_user).status,
                ProfileVerification.Status.APPROVED,
            )
            published = self.admin_api.post(f"/api/adminpanel/registrations/{self.registration.pk}/publish/")
            self.assertEqual(published.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        welcome = mail.outbox[0]
        self.assertEqual(welcome.to, [self.client_user.email])
        self.assertIn("Welcome to Keralakkara Matrimony", welcome.subject)
        self.assertIn(self.registration.matrimony_id, welcome.body)
        self.assertIn(self.registration.matrimony_id, welcome.alternatives[0][0])
        self.assertIn("Client User", welcome.body)
        temporary_password = re.search(
            r"Temporary Password\s*:\s*(\S+)", welcome.body
        ).group(1)
        self.assertRegex(temporary_password, r"^\d{6}$")
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.username, self.client_user.email)
        self.assertIn(self.client_user.email, welcome.body)
        self.assertTrue(self.client_user.check_password(temporary_password))
        self.assertNotEqual(self.client_user.password, temporary_password)
        welcome_html = welcome.alternatives[0][0]
        self.assertIn("Welcome to Keralakkara Matrimony", welcome_html)
        self.assertIn("Your Matrimony ID", welcome_html)
        self.assertIn(self.registration.matrimony_id, welcome_html)
        self.assertNotIn("Your Matrimony Profile ID", welcome_html)
        self.assertNotIn("Nest ID", welcome_html)
        self.assertNotIn(temporary_password, str(published.data))

        login_api = APIClient()
        login = login_api.post(
            "/api/accounts/login/",
            {
                "username": self.client_user.username,
                "password": temporary_password,
            },
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        login_api.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['access']}"
        )
        changed = login_api.post(
            "/api/accounts/change-password/",
            {
                "old_password": temporary_password,
                "new_password": "updated-secure-password-91",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        self.client_user.refresh_from_db()
        self.assertTrue(
            self.client_user.check_password("updated-secure-password-91")
        )

        password_before_repeat = self.client_user.password
        repeated = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/publish/"
        )
        self.assertEqual(repeated.status_code, 400)
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.password, password_before_repeat)
        self.assertEqual(len(mail.outbox), 1)

    def test_publishing_succeeds_when_welcome_email_delivery_fails(self):
        self.registration.status = Registration.Status.APPROVED
        self.registration.save(update_fields=["status"])
        self.client_user.set_unusable_password()
        self.client_user.save(update_fields=["password"])

        with patch(
            "notifications.emailing.EmailMultiAlternatives.send",
            side_effect=SMTPServerDisconnected("mail provider unavailable"),
        ):
            with self.assertLogs("notifications.emailing", level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.admin_api.post(
                        f"/api/adminpanel/registrations/{self.registration.pk}/publish/"
                    )

        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.client_user.refresh_from_db()
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        self.assertTrue(self.client_user.has_usable_password())

    def test_admin_can_regenerate_credentials_for_published_profile(self):
        ProfileVerification.objects.create(
            client=self.client_user,
            status=ProfileVerification.Status.APPROVED,
        )
        old_password_hash = self.client_user.password
        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/credentials/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertNotIn("password", str(response.data).lower())
        self.assertEqual(len(mail.outbox), 1)
        welcome = mail.outbox[0]
        self.assertIn(self.registration.matrimony_id, welcome.body)
        temporary_password = re.search(
            r"Temporary Password\s*:\s*(\S+)", welcome.body
        ).group(1)
        self.assertRegex(temporary_password, r"^\d{6}$")
        self.client_user.refresh_from_db()
        self.assertNotEqual(self.client_user.password, old_password_hash)
        self.assertEqual(self.client_user.username, self.client_user.email)
        self.assertTrue(self.client_user.check_password(temporary_password))

        login = APIClient().post(
            "/api/accounts/login/",
            {
                "username": self.client_user.username,
                "password": temporary_password,
            },
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)

    def test_failed_credential_regeneration_preserves_existing_password(self):
        old_password_hash = self.client_user.password
        old_username = self.client_user.username
        with patch(
            "registrations.services._new_temporary_password",
            return_value="sensitive-test-password",
        ):
            with patch(
                "notifications.emailing.EmailMultiAlternatives.send",
                side_effect=SMTPServerDisconnected("mail provider unavailable"),
            ):
                with self.assertLogs("notifications.emailing", level="ERROR"):
                    response = self.admin_api.post(
                        f"/api/adminpanel/registrations/{self.registration.pk}/credentials/"
                    )

        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive-test-password", str(response.data))
        self.client_user.refresh_from_db()
        self.assertEqual(self.client_user.password, old_password_hash)
        self.assertEqual(self.client_user.username, old_username)
        self.assertEqual(mail.outbox, [])

    def test_client_cannot_regenerate_published_credentials(self):
        response = self.client_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/credentials/"
        )

        self.assertEqual(response.status_code, 403)

    def test_credentials_cannot_be_regenerated_before_publication(self):
        self.registration.status = Registration.Status.APPROVED
        self.registration.save(update_fields=["status"])

        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/credentials/"
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_rejected_published_profile_edit_keeps_approved_version_live(self):
        with self.captureOnCommitCallbacks(execute=True):
            changed = self.client_api.patch(
                "/api/registrations/my-profile/",
                {"full_name": "Unapproved Name"},
                format="multipart",
            )
            self.assertEqual(changed.status_code, 200)
            rejected = self.admin_api.post(
                f"/api/adminpanel/registrations/{self.registration.pk}/reject/",
                {"rejection_reason": "Please correct the profile details."},
                format="json",
            )
            self.assertEqual(rejected.status_code, 200)

        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Client User")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        change = ProfileChange.objects.get(registration=self.registration)
        self.assertEqual(change.status, ProfileChange.Status.REJECTED)
        self.assertEqual(
            change.rejection_reason,
            "Please correct the profile details.",
        )
        login_client = APIClient()
        login = login_client.post(
            "/api/accounts/login/",
            {"username": self.client_user.email, "password": "good-password"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        login_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        dashboard = login_client.get("/api/registrations/my-profile/")
        self.assertEqual(dashboard.status_code, 200, dashboard.data)
        self.assertEqual(dashboard.data["profile_change_status"], "REJECTED")
        self.assertEqual(
            dashboard.data["profile_change_rejection_reason"],
            "Please correct the profile details.",
        )
        self.assertEqual(mail.outbox[-1].subject, "Update about your Matrimony profile")
        self.assertIn("Please correct the profile details.", mail.outbox[-1].body)


class AdminEditRegistrationTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            email="admin-edit-client@example.com",
            password="good-password",
        )
        self.admin_user = User.objects.create_user(
            email="admin-editor@example.com",
            password="good-password",
            role=User.Role.ADMIN,
        )
        self.registration = Registration.objects.create(
            user=self.client_user,
            full_name="Before Edit",
            gender="Male",
            date_of_birth=date(1998, 1, 7),
            caste=Registration.Caste.THIYYA,
            birth_star=Registration.BirthStar.ASHWATHI,
            phone="9876543210",
            phone_country_code="+91",
            status=Registration.Status.PUBLISHED,
        )
        self.admin_api = APIClient()
        self.admin_api.force_authenticate(self.admin_user)

    def test_admin_can_save_full_form_with_existing_email_and_phone(self):
        detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/edit/"
        )
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["registration"]["full_name"], "Before Edit")

        response = self.admin_api.patch(
            f"/api/adminpanel/registrations/{self.registration.pk}/edit/",
            {
                "full_name": "After Edit",
                "email": self.client_user.email,
                "gender": "Male",
                "date_of_birth": "1998-01-07",
                "caste": Registration.Caste.EZHAVA,
                "birth_star": Registration.BirthStar.BHARANI,
                "marital_status": "Single",
                "height": "5 ft 6 in",
                "disability": "No",
                "phone": "9876543210",
                "phone_country_code": "+91",
                "income": "",
                "brothers": "0",
                "married_brothers": "0",
                "sisters": "0",
                "married_sisters": "0",
                "about": "",
                "about_family": "",
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "After Edit")
        self.assertEqual(self.registration.date_of_birth, date(1998, 1, 7))
        self.assertEqual(self.registration.caste, Registration.Caste.EZHAVA)
        self.assertEqual(self.registration.birth_star, Registration.BirthStar.BHARANI)
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)

    def test_admin_edit_keeps_pending_client_changes_separate(self):
        change = ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
            pending_data={"full_name": "Client Proposed Name"},
            previous_status=Registration.Status.PUBLISHED,
        )
        detail = self.admin_api.get(
            f"/api/adminpanel/registrations/{self.registration.pk}/edit/"
        )
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["registration"]["full_name"], "Before Edit")
        self.assertEqual(change.pending_data["full_name"], "Client Proposed Name")

    def test_admin_edit_still_rejects_another_clients_email_and_phone(self):
        other_user = User.objects.create_user(
            email="other-client@example.com",
            password="good-password",
        )
        Registration.objects.create(
            user=other_user,
            full_name="Other Client",
            gender="Female",
            date_of_birth=date(1997, 4, 5),
            phone="9123456780",
        )
        response = self.admin_api.patch(
            f"/api/adminpanel/registrations/{self.registration.pk}/edit/",
            {
                "email": other_user.email,
                "phone": "9123456780",
                "phone_country_code": "+91",
            },
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.data)
        self.assertIn("phone", response.data)
