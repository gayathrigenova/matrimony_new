"""
Tests for Guest Search functionality.

1. Guest can open Search without login (guest-search endpoint is AllowAny).
2. Guest can search using only one filter.
3. Matching published profiles appear.
4. Profile photos are blurred (served via guest-photo endpoint).
5. Only Name, Age, Education and Birth Star are visible in guest response.
6. View Profile redirects to Registration (frontend concern; API test: guest-photo
   endpoint exists and returns JPEG).
7. Private information is not exposed through API responses.
8. Logged-in user functionality remains unchanged (published/ still requires auth).
"""

from datetime import date
from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image, ImageStat
from rest_framework.test import APIClient

from .models import Registration
from .views import _load_indian_locations

User = get_user_model()

PRIVATE_FIELDS = {
    "phone", "alternate_phone", "contact_phone", "extra_phone",
    "address", "house_name", "bus_stop", "post_office", "taluk",
    "village", "place", "date_of_birth", "income", "company",
    "work_location", "working_place", "father_name", "father_occupation",
    "mother_name", "mother_occupation", "about_family",
}


def _make_jpeg_bytes():
    buf = BytesIO()
    Image.new("RGB", (10, 10), "red").save(buf, format="JPEG")
    return buf.getvalue()


class GuestSearchAccessTests(TestCase):
    """Test 1 & 2: guest access and single-filter search."""

    def setUp(self):
        self.client = APIClient()
        user = User.objects.create_user(email="gs-access@example.com", password="pass")
        Registration.objects.create(
            user=user,
            full_name="Priya Nair",
            gender="Female",
            date_of_birth=date(1997, 5, 10),
            birth_star="Ashwathi",
            education="B.Tech",
            status=Registration.Status.PUBLISHED,
        )

    def test_guest_can_access_search_without_login(self):
        response = self.client.get("/api/registrations/guest-search/")
        self.assertEqual(response.status_code, 200)

    def test_guest_search_with_single_filter_returns_results(self):
        response = self.client.get(
            "/api/registrations/guest-search/", {"birth_star": "Ashwathi"}
        )
        self.assertEqual(response.status_code, 200)
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        self.assertTrue(any(p["full_name"] == "Priya Nair" for p in results))


class GuestSearchResultsTests(TestCase):
    """Test 3: matching published profiles appear; non-published do not."""

    def setUp(self):
        self.client = APIClient()
        pub_user = User.objects.create_user(email="gs-pub@example.com", password="pass")
        pend_user = User.objects.create_user(email="gs-pend@example.com", password="pass")
        Registration.objects.create(
            user=pub_user,
            full_name="Anjali Menon",
            gender="Female",
            date_of_birth=date(1995, 3, 1),
            caste="Thiyya",
            status=Registration.Status.PUBLISHED,
        )
        Registration.objects.create(
            user=pend_user,
            full_name="Hidden Profile",
            gender="Female",
            date_of_birth=date(1995, 3, 1),
            caste="Thiyya",
            status=Registration.Status.PENDING,
        )

    def test_only_published_profiles_appear_in_guest_search(self):
        response = self.client.get(
            "/api/registrations/guest-search/", {"gender": "Female", "caste": "Thiyya"}
        )
        self.assertEqual(response.status_code, 200)
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        names = [p["full_name"] for p in results]
        self.assertIn("Anjali Menon", names)
        self.assertNotIn("Hidden Profile", names)


class SearchLocationFilteringTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.member = User.objects.create_user(
            email="location-member@example.com",
            password="pass",
            role=User.Role.CLIENT,
        )
        self._create_profile(
            "location-kollam@example.com",
            "Kollam City Profile",
            "Kerala",
            "Kollam",
            "Kollam",
            "Hindu",
        )
        self._create_profile(
            "location-kottarakkara@example.com",
            "Kottarakkara Profile",
            "Kerala",
            "Kollam",
            "Kottarakkara",
            "Christian",
        )
        self._create_profile(
            "location-kochi@example.com",
            "Kochi Profile",
            "Kerala",
            "Ernakulam",
            "Kochi",
        )
        self._create_profile(
            "location-pune@example.com",
            "Pune Profile",
            "Maharashtra",
            "Pune",
            "Pune",
        )
        self._create_profile(
            "location-hidden@example.com",
            "Unpublished Location",
            "Kerala",
            "Hidden District",
            "Hidden City",
            status=Registration.Status.PENDING,
        )

    def _create_profile(
        self,
        email,
        name,
        state,
        district,
        city,
        religion="",
        status=Registration.Status.PUBLISHED,
    ):
        user = User.objects.create_user(email=email, password="pass")
        return Registration.objects.create(
            user=user,
            full_name=name,
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            state=state,
            district=district,
            city=city,
            religion=religion,
            status=status,
        )

    @staticmethod
    def _names(response):
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        return {profile["full_name"] for profile in results}

    def test_guest_search_supports_optional_location_filters_and_ignores_religion(self):
        response = self.client.get(
            "/api/registrations/guest-search/",
            {"state": "kerala", "religion": "Buddhist"},
        )
        self.assertEqual(self._names(response), {
            "Kollam City Profile",
            "Kottarakkara Profile",
            "Kochi Profile",
        })

        response = self.client.get(
            "/api/registrations/guest-search/",
            {"state": "Kerala", "district_exact": "Kollam"},
        )
        self.assertEqual(self._names(response), {
            "Kollam City Profile",
            "Kottarakkara Profile",
        })

        response = self.client.get(
            "/api/registrations/guest-search/",
            {
                "state": "Kerala",
                "district_exact": "Kollam",
                "city": "Kottarakkara",
            },
        )
        self.assertEqual(self._names(response), {"Kottarakkara Profile"})

    def test_member_search_filters_by_location_without_changing_published_scope(self):
        self.client.force_authenticate(self.member)
        response = self.client.get(
            "/api/registrations/published/",
            {
                "state": "Maharashtra",
                "district_exact": "Pune",
                "city": "Pune",
                "religion": "Hindu",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._names(response), {"Pune Profile"})

    def test_guest_and_member_search_accept_multiple_states_districts_and_birth_stars(self):
        matching_profiles = (
            ("multi-kerala@example.com", "Kerala Match", "Kerala", "Kollam", "Ashwathi"),
            ("multi-maharashtra@example.com", "Maharashtra Match", "Maharashtra", "Pune", "Revathi"),
            ("multi-state-district@example.com", "Other District Match", "Kerala", "Ernakulam", "Ashwathi"),
            ("multi-wrong-state@example.com", "Wrong State Match", "Karnataka", "Kollam", "Ashwathi"),
        )
        for email, name, state, district, birth_star in matching_profiles:
            user = User.objects.create_user(email=email, password="pass")
            Registration.objects.create(
                user=user,
                full_name=name,
                gender="Female",
                date_of_birth=date(1995, 1, 1),
                state=state,
                district=district,
                birth_star=birth_star,
                status=Registration.Status.PUBLISHED,
            )

        selected_filters = {
            "state": ["Kerala", "Maharashtra"],
            "district_exact": ["Kollam", "Pune"],
            "birth_star": ["Ashwathi", "Revathi"],
        }
        guest_response = self.client.get(
            "/api/registrations/guest-search/",
            selected_filters,
        )
        expected_matches = {"Kerala Match", "Maharashtra Match"}
        self.assertEqual(guest_response.status_code, 200)
        self.assertEqual(self._names(guest_response), expected_matches)

        self.client.force_authenticate(self.member)
        member_response = self.client.get(
            "/api/registrations/published/",
            selected_filters,
        )
        self.assertEqual(member_response.status_code, 200)
        self.assertEqual(self._names(member_response), expected_matches)

        all_districts_response = self.client.get(
            "/api/registrations/guest-search/",
            {
                "state": ["Kerala", "Maharashtra"],
                "birth_star": ["Ashwathi", "Revathi"],
            },
        )
        self.assertEqual(
            self._names(all_districts_response),
            {
                "Kerala Match",
                "Maharashtra Match",
                "Other District Match",
            },
        )

    def test_location_options_include_verified_district_city_pairs(self):
        locations = _load_indian_locations()
        self.assertEqual(len(locations), 36)
        self.assertGreaterEqual(
            sum(len(districts) for districts in locations.values()),
            780,
        )

        response = self.client.get(
            "/api/registrations/search-locations/",
            {"state": "Kerala"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Kozhikode", response.data["districts"])
        self.assertIn("Ernakulam", response.data["districts"])
        self.assertEqual(response.data["cities"], [])

        response = self.client.get(
            "/api/registrations/search-locations/",
            {"state": "Kerala", "district": "Kozhikode"},
        )
        expected_kozhikode_locations = {
            "Kozhikode",
            "Koyilandy",
            "Vadakara",
            "Feroke",
            "Ramanattukara",
            "Mukkam",
            "Koduvally",
            "Payyoli",
            "Beypore",
            "Balussery",
            "Perambra",
            "Thamarassery",
        }
        self.assertTrue(expected_kozhikode_locations.issubset(set(response.data["cities"])))
        self.assertNotIn("Kochi", response.data["cities"])

        response = self.client.get(
            "/api/registrations/search-locations/",
            {"state": "Maharashtra", "district": "Pune"},
        )
        self.assertIn("Pune", response.data["cities"])
        self.assertNotIn("Koyilandy", response.data["cities"])

        response = self.client.get(
            "/api/registrations/search-locations/",
            {"state": "Karnataka"},
        )
        self.assertIn("Bengaluru South", response.data["districts"])

        response = self.client.get(
            "/api/registrations/search-locations/",
            {"state": "Puducherry"},
        )
        self.assertTrue({"Karaikal", "Mahe", "Puducherry", "Yanam"}.issubset(
            set(response.data["districts"])
        ))

    def test_search_matches_common_kerala_location_spelling_variants(self):
        self._create_profile(
            "location-spelling@example.com",
            "Kozhikode Spelling Variant",
            "Kerala",
            "Calicut",
            "Koyilandi",
        )

        response = self.client.get(
            "/api/registrations/guest-search/",
            {
                "state": "Kerala",
                "district_exact": "Kozhikode",
                "city": "Koyilandy",
            },
        )
        self.assertEqual(self._names(response), {"Kozhikode Spelling Variant"})


class GuestSearchPrivacyTests(TestCase):
    """Tests 5 & 7: limited fields only, no private data."""

    def setUp(self):
        self.client = APIClient()
        user = User.objects.create_user(email="gs-priv@example.com", password="pass")
        Registration.objects.create(
            user=user,
            full_name="Meera Krishnan",
            gender="Female",
            date_of_birth=date(1998, 7, 15),
            birth_star="Rohini",
            education="MBA",
            phone="9876543211",
            address="123 Private Street",
            income="5 LPA",
            status=Registration.Status.PUBLISHED,
        )

    def test_guest_response_contains_only_allowed_fields(self):
        response = self.client.get("/api/registrations/guest-search/")
        self.assertEqual(response.status_code, 200)
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        self.assertTrue(len(results) > 0)
        profile = results[0]
        # Required fields present
        self.assertIn("full_name", profile)
        self.assertIn("gender", profile)
        self.assertEqual(profile["gender"], "Female")
        self.assertIn("age", profile)
        self.assertIn("birth_star", profile)
        # Private fields absent
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, profile, f"Private field '{field}' exposed in guest response")

    def test_guest_response_does_not_expose_matrimony_id_or_contact(self):
        response = self.client.get("/api/registrations/guest-search/")
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        profile = results[0]
        self.assertNotIn("matrimony_id", profile)
        self.assertNotIn("phone", profile)
        self.assertNotIn("email", profile)

    def test_guest_response_does_not_expose_profile_photo_url(self):
        """Original unblurred photo URL must not appear; only blurred_photo_url."""
        response = self.client.get("/api/registrations/guest-search/")
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        profile = results[0]
        self.assertNotIn("profile_photo_url", profile)


class GuestPhotoBlurTests(TestCase):
    """Test 4: blurred photo endpoint returns JPEG."""

    def setUp(self):
        self.client = APIClient()
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)

    @override_settings(MEDIA_ROOT=None)
    def test_guest_photo_endpoint_returns_404_when_no_photo(self):
        user = User.objects.create_user(email="gs-nophoto@example.com", password="pass")
        reg = Registration.objects.create(
            user=user,
            full_name="No Photo",
            gender="Male",
            date_of_birth=date(1990, 1, 1),
            status=Registration.Status.PUBLISHED,
        )
        response = self.client.get(f"/api/registrations/guest-photo/{reg.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_guest_photo_endpoint_returns_404_for_non_published(self):
        user = User.objects.create_user(email="gs-notpub@example.com", password="pass")
        reg = Registration.objects.create(
            user=user,
            full_name="Not Published",
            gender="Male",
            date_of_birth=date(1990, 1, 1),
            status=Registration.Status.PENDING,
        )
        response = self.client.get(f"/api/registrations/guest-photo/{reg.pk}/")
        self.assertEqual(response.status_code, 404)

    def test_guest_photo_endpoint_is_accessible_without_auth(self):
        user = User.objects.create_user(email="gs-photo-anon@example.com", password="pass")
        reg = Registration.objects.create(
            user=user,
            full_name="Photo Test",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            status=Registration.Status.PUBLISHED,
        )
        # No photo — should return 404 without requiring auth
        response = self.client.get(f"/api/registrations/guest-photo/{reg.pk}/")
        # 404 is fine; the key assertion is it's NOT 401/403
        self.assertNotIn(response.status_code, [401, 403])

    def test_only_authenticated_request_can_get_unblurred_home_photo(self):
        source_image = Image.new("RGB", (64, 64))
        pixels = source_image.load()
        for y in range(64):
            for x in range(64):
                pixels[x, y] = (
                    (255, 255, 255)
                    if (x // 4 + y // 4) % 2
                    else (0, 0, 0)
                )
        image_buffer = BytesIO()
        source_image.save(image_buffer, format="PNG")
        image_bytes = image_buffer.getvalue()
        user = User.objects.create_user(
            email="gs-photo-auth@example.com",
            password="pass",
        )

        with override_settings(MEDIA_ROOT=self.media_dir.name):
            registration = Registration.objects.create(
                user=user,
                full_name="Photo Privacy Test",
                gender="Female",
                date_of_birth=date(1995, 1, 1),
                status=Registration.Status.PUBLISHED,
                profile_photo=SimpleUploadedFile(
                    "profile.png",
                    image_bytes,
                    content_type="image/png",
                ),
            )
            url = f"/api/registrations/guest-photo/{registration.pk}/"

            guest_client = APIClient()
            featured_response = guest_client.get(
                "/api/registrations/featured/",
            )
            featured_profiles = (
                featured_response.data
                if isinstance(featured_response.data, list)
                else featured_response.data.get("results", [])
            )
            featured_profile = next(
                profile
                for profile in featured_profiles
                if profile["id"] == registration.pk
            )
            self.assertNotIn("profile_photo_url", featured_profile)
            self.assertIn("guest-photo/", featured_profile["blurred_photo_url"])

            guest_response = guest_client.get(url)
            self.assertEqual(guest_response.status_code, 200)
            self.assertEqual(
                guest_response["Cache-Control"],
                "public, max-age=3600",
            )
            blurred_image = Image.open(BytesIO(guest_response.content)).convert("L")
            source_gray = source_image.convert("L")
            self.assertLess(
                ImageStat.Stat(blurred_image).var[0],
                ImageStat.Stat(source_gray).var[0],
            )

            guest_unblurred_attempt = guest_client.get(
                url,
                {"unblurred": "1"},
            )
            self.assertEqual(guest_unblurred_attempt.status_code, 200)
            self.assertNotEqual(guest_unblurred_attempt.content, image_bytes)

            authenticated_client = APIClient()
            authenticated_client.force_authenticate(user)

            still_blurred_response = authenticated_client.get(url)
            self.assertEqual(still_blurred_response.status_code, 200)
            self.assertLess(
                ImageStat.Stat(
                    Image.open(BytesIO(still_blurred_response.content)).convert("L")
                ).var[0],
                ImageStat.Stat(source_gray).var[0],
            )

            clear_response = authenticated_client.get(
                url,
                {"unblurred": "1"},
            )
            self.assertEqual(clear_response.status_code, 200)
            self.assertEqual(clear_response["Cache-Control"], "private, no-store")
            self.assertEqual(clear_response["Content-Type"], "image/png")
            self.assertEqual(
                b"".join(clear_response.streaming_content),
                image_bytes,
            )
            clear_response.close()


class AuthenticatedSearchUnchangedTests(TestCase):
    """Test 8: existing authenticated search still works and requires auth."""

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="gs-auth@example.com", password="pass", role=User.Role.CLIENT
        )
        Registration.objects.create(
            user=self.user,
            full_name="Auth Search Profile",
            gender="Female",
            date_of_birth=date(1996, 6, 6),
            status=Registration.Status.PUBLISHED,
        )
        peer_user = User.objects.create_user(
            email="gs-peer@example.com", password="pass", role=User.Role.CLIENT
        )
        Registration.objects.create(
            user=peer_user,
            full_name="Peer Search Profile",
            gender="Male",
            date_of_birth=date(1994, 4, 4),
            status=Registration.Status.PUBLISHED,
        )

    def test_published_endpoint_still_requires_authentication(self):
        response = self.client.get("/api/registrations/published/")
        self.assertEqual(response.status_code, 401)

    def test_authenticated_search_returns_full_profile_fields(self):
        self.client.force_authenticate(self.user)
        response = self.client.get("/api/registrations/published/")
        self.assertEqual(response.status_code, 200)
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        self.assertTrue(len(results) > 0)
        self.assertFalse(any(profile["full_name"] == "Auth Search Profile" for profile in results))
        profile = results[0]
        # Full profile has matrimony_id and profile_photo_url
        self.assertIn("matrimony_id", profile)
        self.assertIn("profile_photo_url", profile)

    def test_guest_search_filters_by_gender(self):
        male_user = User.objects.create_user(email="gs-male@example.com", password="pass")
        Registration.objects.create(
            user=male_user,
            full_name="Male Profile",
            gender="Male",
            date_of_birth=date(1994, 4, 4),
            status=Registration.Status.PUBLISHED,
        )
        response = self.client.get(
            "/api/registrations/guest-search/", {"gender": "Female"}
        )
        self.assertEqual(response.status_code, 200)
        results = response.data if isinstance(response.data, list) else response.data.get("results", [])
        for p in results:
            # Gender is not in guest response, but we can verify male profile not returned
            self.assertNotEqual(p["full_name"], "Male Profile")
