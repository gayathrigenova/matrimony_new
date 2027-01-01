from django.test import TestCase

from datetime import date
import base64

from django.core.files.uploadedfile import SimpleUploadedFile

from rest_framework.test import APIClient

from accounts.models import User
from adminpanel.models import ProfileChange, ProfileVerification
from registrations.models import Registration


class AdminRegistrationDeletionTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            email="client@example.com",
            password="test-password",
        )
        self.admin_user = User.objects.create_user(
            email="admin@example.com",
            password="test-password",
            role=User.Role.ADMIN,
        )
        self.registration = Registration.objects.create(
            user=self.client_user,
            full_name="Client User",
            gender="Female",
            date_of_birth=date(1998, 1, 1),
        )
        self.client_api = APIClient()
        self.client_api.force_authenticate(self.client_user)
        self.admin_api = APIClient()
        self.admin_api.force_authenticate(self.admin_user)

    def test_admin_can_delete_profile_and_related_records(self):
        ProfileVerification.objects.create(client=self.client_user)
        ProfileChange.objects.create(
            registration=self.registration,
            user=self.client_user,
        )

        response = self.admin_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(
            Registration.objects.filter(pk=self.registration.pk).exists()
        )
        self.assertFalse(
            ProfileVerification.objects.filter(client=self.client_user).exists()
        )
        self.assertFalse(
            ProfileChange.objects.filter(user=self.client_user).exists()
        )
        self.assertFalse(User.objects.filter(pk=self.client_user.pk).exists())

    def test_client_cannot_delete_profile(self):
        response = self.client_api.delete(
            f"/api/adminpanel/registrations/{self.registration.pk}/"
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            Registration.objects.filter(pk=self.registration.pk).exists()
        )

    def test_deleting_profile_keeps_account_with_another_profile(self):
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
        self.assertFalse(
            Registration.objects.filter(pk=self.registration.pk).exists()
        )
        self.assertTrue(
            Registration.objects.filter(pk=other_registration.pk).exists()
        )
        self.assertTrue(User.objects.filter(pk=self.client_user.pk).exists())


class ProfileEditApprovalWorkflowTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            email="published-client@example.com",
            password="test-password",
        )
        self.admin_user = User.objects.create_user(
            email="review-admin@example.com",
            password="test-password",
            role=User.Role.ADMIN,
        )
        self.registration = Registration.objects.create(
            user=self.client_user,
            full_name="Approved Name",
            gender="Female",
            date_of_birth=date(1998, 1, 1),
            city="Approved City",
            status=Registration.Status.PUBLISHED,
        )
        ProfileVerification.objects.create(
            client=self.client_user,
            status=ProfileVerification.Status.APPROVED,
        )
        self.client_api = APIClient()
        self.client_api.force_authenticate(self.client_user)
        self.admin_api = APIClient()
        self.admin_api.force_authenticate(self.admin_user)

    def submit_change(self, **data):
        return self.client_api.patch(
            "/api/registrations/my-profile/",
            data,
            format="multipart",
        )

    def test_pending_edits_keep_public_profile_and_login_active(self):
        response = self.submit_change(full_name="Pending Name", city="Pending City")
        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Name")
        self.assertEqual(self.registration.city, "Approved City")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)
        public = self.client_api.get(
            f"/api/registrations/published/{self.registration.pk}/"
        )
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.data["full_name"], "Approved Name")
        login = APIClient().post(
            "/api/accounts/login/",
            {"username": self.client_user.email, "password": "test-password"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)

    def test_admin_approval_applies_pending_fields(self):
        self.submit_change(full_name="Approved Update")
        response = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Update")
        self.assertEqual(self.registration.status, Registration.Status.PUBLISHED)

    def test_reject_and_client_cancel_keep_approved_fields(self):
        self.submit_change(full_name="Rejected Update")
        rejected = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/reject/",
            {"rejection_reason": "Please retain the current information."},
            format="json",
        )
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Name")

    def test_pending_profile_photo_is_private_until_approval(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
            "l9sAAAAASUVORK5CYII="
        )
        response = self.client_api.patch(
            "/api/registrations/my-profile/",
            {"profile_photo": SimpleUploadedFile("pending.png", png, content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200, response.data)
        change = ProfileChange.objects.get(registration=self.registration)
        self.assertTrue(change.pending_profile_photo.name.startswith("profiles/pending_edits/"))
        self.registration.refresh_from_db()
        self.assertFalse(self.registration.profile_photo)
        public = self.client_api.get(
            f"/api/registrations/published/{self.registration.pk}/"
        )
        self.assertIsNone(public.data["profile_photo_url"])
        approved = self.admin_api.post(
            f"/api/adminpanel/registrations/{self.registration.pk}/approve/"
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        self.registration.refresh_from_db()
        self.assertTrue(self.registration.profile_photo.name.startswith("profiles/"))

        self.submit_change(full_name="Cancelled Update")
        cancelled = self.client_api.post(
            "/api/registrations/my-profile/cancel-pending-changes/"
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.registration.refresh_from_db()
        self.assertEqual(self.registration.full_name, "Approved Name")
