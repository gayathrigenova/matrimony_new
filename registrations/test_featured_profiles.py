from datetime import date
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from registrations.models import ClientPhoto, Registration


class FeaturedProfileListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        user = User.objects.create_user(
            email="featured@example.com",
            password="test-password",
            full_name="Featured Member",
        )
        self.profile = Registration.objects.create(
            user=user,
            full_name="Featured Member",
            gender="Female",
            date_of_birth=date(1998, 1, 1),
            birth_star="Rohini",
            occupation="Software Developer",
            caste="Thiyya",
            district="Kollam",
            state="Kerala",
            phone="9999999999",
            status=Registration.Status.PUBLISHED,
        )

    def test_anonymous_visitor_gets_only_featured_profile_fields(self):
        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        profile = response.data[0]
        self.assertEqual(profile["id"], self.profile.pk)
        self.assertEqual(profile["full_name"], "Featured Member")
        self.assertEqual(profile["gender"], "Female")
        self.assertEqual(profile["occupation"], "Software Developer")
        self.assertEqual(profile["birth_star"], "Rohini")
        self.assertEqual(profile["caste"], "Thiyya")
        self.assertEqual(profile["district"], "Kollam")
        self.assertEqual(profile["state"], "Kerala")
        self.assertNotIn("phone", profile)
        self.assertNotIn("email", profile)
        self.assertNotIn("profile_photo_url", profile)
        self.assertIsNone(profile["blurred_photo_url"])

    def test_same_name_profiles_are_visible_to_each_other_but_not_the_owner(self):
        second_user = User.objects.create_user(
            email="featured-second@example.com",
            password="test-password",
            full_name="Featured Member",
        )
        second_profile = Registration.objects.create(
            user=second_user,
            full_name="Featured Member",
            gender="Male",
            date_of_birth=date(1997, 1, 1),
            phone="9999999998",
            status=Registration.Status.PUBLISHED,
        )
        self.assertNotEqual(self.profile.matrimony_id, second_profile.matrimony_id)

        self.client.force_authenticate(user=self.profile.user)
        first_response = self.client.get("/api/registrations/featured/")

        self.assertEqual(first_response.status_code, 200)
        first_ids = [item["id"] for item in first_response.data]
        self.assertNotIn(self.profile.pk, first_ids)
        self.assertIn(second_profile.pk, first_ids)
        self.assertEqual(
            {item["gender"] for item in first_response.data}, {"Male"}
        )

        self.client.force_authenticate(user=second_user)
        second_response = self.client.get("/api/registrations/featured/")

        self.assertEqual(second_response.status_code, 200)
        second_ids = [item["id"] for item in second_response.data]
        self.assertNotIn(second_profile.pk, second_ids)
        self.assertIn(self.profile.pk, second_ids)
        self.assertEqual(
            {item["gender"] for item in second_response.data}, {"Female"}
        )

        self.client.force_authenticate(user=None)
        guest_response = self.client.get("/api/registrations/featured/")

        self.assertEqual(guest_response.status_code, 200)
        guest_ids = [item["id"] for item in guest_response.data]
        self.assertIn(self.profile.pk, guest_ids)
        self.assertIn(second_profile.pk, guest_ids)

    def test_published_profile_gender_takes_precedence_over_newer_draft(self):
        newer_draft = Registration.objects.create(
            user=self.profile.user,
            full_name="Newer Draft",
            gender="Male",
            date_of_birth=date(1998, 1, 1),
            status=Registration.Status.PENDING,
        )
        self.client.force_authenticate(user=self.profile.user)

        male_user = User.objects.create_user(
            email="featured-match-male@example.com",
            password="test-password",
            full_name="Eligible Male",
        )
        male_profile = Registration.objects.create(
            user=male_user,
            full_name="Eligible Male",
            gender="Male",
            date_of_birth=date(1998, 1, 1),
            status=Registration.Status.PUBLISHED,
        )
        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [male_profile.pk])
        self.assertNotIn(newer_draft.pk, [item["id"] for item in response.data])

    def test_featured_photo_uses_guest_blurred_endpoint_without_exposing_original(self):
        Registration.objects.filter(pk=self.profile.pk).update(
            profile_photo="profiles/featured.jpg"
        )

        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        profile = response.data[0]
        self.assertNotIn("profile_photo_url", profile)
        self.assertRegex(
            profile["blurred_photo_url"],
            rf"^http://testserver/api/registrations/guest-photo/{self.profile.pk}/\?v=[0-9a-f]{{12}}$",
        )

        first_photo_url = profile["blurred_photo_url"]
        Registration.objects.filter(pk=self.profile.pk).update(
            profile_photo="profiles/featured-updated.jpg"
        )
        updated_response = self.client.get("/api/registrations/featured/")
        self.assertNotEqual(
            first_photo_url,
            updated_response.data[0]["blurred_photo_url"],
        )

    def test_featured_photo_uses_approved_gallery_photo_when_no_legacy_photo_exists(self):
        gallery_photo = ClientPhoto.objects.create(
            registration=self.profile,
            slot_index=1,
            is_main=False,
            status=ClientPhoto.Status.APPROVED,
        )
        image_bytes = BytesIO()
        Image.new("RGB", (20, 20), "blue").save(image_bytes, format="PNG")
        gallery_photo.photo.save(
            "featured-gallery.png",
            SimpleUploadedFile(
                "featured-gallery.png",
                image_bytes.getvalue(),
                content_type="image/png",
            ),
        )
        self.addCleanup(lambda: gallery_photo.photo.delete(save=False))

        response = self.client.get("/api/registrations/featured/")
        self.assertEqual(response.status_code, 200)
        profile = response.data[0]
        self.assertNotIn("profile_photo_url", profile)
        self.assertIsNotNone(profile["blurred_photo_url"])

        photo_path = profile["blurred_photo_url"].replace("http://testserver", "")
        photo_response = self.client.get(photo_path)
        self.assertEqual(photo_response.status_code, 200)
        self.assertEqual(photo_response["Content-Type"], "image/jpeg")

        old_storage = gallery_photo.photo.storage
        old_name = gallery_photo.photo.name
        image_bytes = BytesIO()
        Image.new("RGB", (20, 20), "green").save(image_bytes, format="PNG")
        gallery_photo.photo.save(
            "featured-gallery-updated.png",
            SimpleUploadedFile(
                "featured-gallery-updated.png",
                image_bytes.getvalue(),
                content_type="image/png",
            ),
        )
        self.addCleanup(old_storage.delete, old_name)

        updated_response = self.client.get("/api/registrations/featured/")
        self.assertNotEqual(
            profile["blurred_photo_url"],
            updated_response.data[0]["blurred_photo_url"],
        )
        updated_photo_path = updated_response.data[0]["blurred_photo_url"].replace(
            "http://testserver", ""
        )
        self.assertEqual(self.client.get(updated_photo_path).status_code, 200)

    def test_featured_profiles_include_gender_values_used_by_registration(self):
        male_user = User.objects.create_user(
            email="featured-male@example.com",
            password="test-password",
            full_name="Featured Male Member",
        )
        Registration.objects.create(
            user=male_user,
            full_name="Featured Male Member",
            gender="Male",
            date_of_birth=date(1998, 1, 1),
            status=Registration.Status.PUBLISHED,
        )

        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {profile["gender"] for profile in response.data},
            {"Female", "Male"},
        )

    def test_unpublished_profiles_are_not_featured(self):
        self.profile.status = Registration.Status.APPROVED
        self.profile.save(update_fields=["status"])

        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_inactive_accounts_are_not_featured(self):
        self.profile.user.is_active = False
        self.profile.user.save(update_fields=["is_active"])

        response = self.client.get("/api/registrations/featured/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    def test_full_profile_details_still_require_authentication(self):
        response = self.client.get(
            f"/api/registrations/published/{self.profile.pk}/"
        )

        self.assertEqual(response.status_code, 401)
