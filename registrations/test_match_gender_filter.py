from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User
from registrations.models import Registration


class MatchGenderFilterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.male_user = User.objects.create_user(
            email="match-male@example.com", password="test-password"
        )
        self.female_user = User.objects.create_user(
            email="match-female@example.com", password="test-password"
        )
        self.male_profile = self.create_profile(self.male_user, "Male", "Male profile")
        self.female_profile = self.create_profile(
            self.female_user, "Female", "Female profile"
        )

    def create_profile(self, user, gender, name):
        return Registration.objects.create(
            user=user,
            full_name=name,
            gender=gender,
            date_of_birth=date(1995, 1, 1),
            status=Registration.Status.PUBLISHED,
        )

    def names(self, response):
        results = (
            response.data.get("results", response.data)
            if isinstance(response.data, dict)
            else response.data
        )
        return [item["full_name"] for item in results]

    def test_male_only_gets_female_profiles_from_featured_and_search(self):
        self.client.force_authenticate(self.male_user)

        featured = self.client.get("/api/registrations/featured/")
        searched = self.client.get(
            "/api/registrations/published/",
            {"matching_only": "1", "gender": "Male"},
        )

        self.assertEqual(self.names(featured), ["Female profile"])
        self.assertEqual(self.names(searched), ["Female profile"])

    def test_female_only_gets_male_profiles_from_featured_and_search(self):
        self.client.force_authenticate(self.female_user)

        featured = self.client.get("/api/registrations/featured/")
        searched = self.client.get(
            "/api/registrations/published/",
            {"matching_only": "1", "gender": "Female"},
        )

        self.assertEqual(self.names(featured), ["Male profile"])
        self.assertEqual(self.names(searched), ["Male profile"])

    def test_missing_or_invalid_account_gender_returns_no_matches(self):
        unknown_user = User.objects.create_user(
            email="match-unknown@example.com", password="test-password"
        )
        self.create_profile(unknown_user, "Other", "Unknown profile")
        self.client.force_authenticate(unknown_user)

        self.assertEqual(self.names(self.client.get("/api/registrations/featured/")), [])
        self.assertEqual(
            self.names(
                self.client.get(
                    "/api/registrations/published/", {"matching_only": "1"}
                )
            ),
            [],
        )

    def test_anonymous_featured_stays_available_for_guests(self):
        response = self.client.get("/api/registrations/featured/")

        self.assertCountEqual(
            self.names(response), ["Male profile", "Female profile"]
        )
