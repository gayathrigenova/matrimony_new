from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase

from registrations.models import Registration


class MatrimonyIdGenerationTests(TestCase):
    def create_registration(self, email, matrimony_id=None):
        user = get_user_model().objects.create_user(email=email)
        values = {
            "user": user,
            "full_name": "Test Profile",
            "gender": "Female",
            "date_of_birth": date(1998, 1, 1),
        }
        if matrimony_id:
            values["matrimony_id"] = matrimony_id
        return Registration.objects.create(**values)

    def test_new_ids_start_at_one_and_increment_with_the_configured_prefix(self):
        first = self.create_registration("first-new@example.com")
        second = self.create_registration("second-new@example.com")

        self.assertEqual(first.matrimony_id, "KM1258001")
        self.assertEqual(second.matrimony_id, "KM1258002")

    def test_new_ids_continue_after_existing_prefixed_ids_without_changing_old_ids(self):
        old_id = self.create_registration(
            "existing-legacy@example.com",
            "WN100001",
        )
        existing_prefixed = self.create_registration(
            "existing-prefixed@example.com",
            "KM1258001",
        )

        first = self.create_registration("first-new@example.com")
        second = self.create_registration("second-new@example.com")

        self.assertEqual(first.matrimony_id, "KM1258002")
        self.assertEqual(second.matrimony_id, "KM1258003")
        old_id.refresh_from_db()
        existing_prefixed.refresh_from_db()
        self.assertEqual(old_id.matrimony_id, "WN100001")
        self.assertEqual(existing_prefixed.matrimony_id, "KM1258001")
        self.assertEqual(
            Registration.objects.filter(
                matrimony_id__in=[
                    old_id.matrimony_id,
                    existing_prefixed.matrimony_id,
                    first.matrimony_id,
                    second.matrimony_id,
                ]
            ).count(),
            4,
        )
