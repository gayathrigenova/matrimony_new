"""
Tests for Keralakkara Matrimony email templates.

Covers:
- Registration confirmation email (under-verification content, correct subject,
  no Nest ID, no credentials, HTML renders correctly).
- Published profile credentials email (welcome content, credentials card,
  correct subject, HTML renders correctly, no Nest ID label).
"""

from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from notifications.emailing import profile_approval_email_context
from registrations.models import Registration, VerificationChallenge

User = get_user_model()

EMAIL_SETTINGS = dict(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="no-reply@example.com",
)


# ─────────────────────────────────────────────────────────────
# REGISTRATION CONFIRMATION EMAIL TEMPLATE
# ─────────────────────────────────────────────────────────────

class RegistrationConfirmationTemplateTests(TestCase):
    """HTML template: registration_confirmation_email.html"""

    def _render(self, context):
        return render_to_string(
            "notifications/registration_confirmation_email.html", context
        )

    def test_template_renders_without_error(self):
        html = self._render({"full_name": "Priya", "matrimony_id": "WN100001"})
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)

    def test_template_contains_brand_name(self):
        html = self._render({"full_name": "Priya", "matrimony_id": "WN100001"})
        self.assertIn("Keralakkara Matrimony", html)

    def test_template_contains_user_name(self):
        html = self._render({"full_name": "Priya Nair", "matrimony_id": ""})
        self.assertIn("Priya Nair", html)

    def test_template_contains_verification_message(self):
        html = self._render({"full_name": "Priya", "matrimony_id": ""})
        self.assertIn("verification", html.lower())

    def test_template_shows_matrimony_id_when_provided(self):
        html = self._render({"full_name": "Priya", "matrimony_id": "WN100001"})
        self.assertIn("WN100001", html)
        self.assertIn("Your Matrimony ID", html)

    def test_template_hides_id_block_when_not_provided(self):
        html = self._render({"full_name": "Priya", "matrimony_id": ""})
        self.assertNotIn("Your Matrimony ID", html)

    def test_no_matrimony_id_block_when_id_is_empty(self):
        """When matrimony_id is empty string, the ID card block must not render."""
        html = self._render({"full_name": "Ravi Kumar", "matrimony_id": ""})
        self.assertNotIn("Your Matrimony ID", html)

    def test_template_does_not_contain_nest_id(self):
        html = self._render({"full_name": "Priya", "matrimony_id": "WN100001"})
        self.assertNotIn("Nest ID", html)
        self.assertNotIn("Nest id", html)

    def test_template_does_not_contain_welcome_heading(self):
        """Registration email h1 should say 'Profile Submitted', not 'Welcome!'."""
        import re
        html = self._render({"full_name": "Priya", "matrimony_id": ""})
        h1_match = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.IGNORECASE | re.DOTALL)
        self.assertIsNotNone(h1_match, "Expected an <h1> heading in the template")
        self.assertNotIn("Welcome!", h1_match.group(1))

    def test_template_does_not_contain_credentials(self):
        html = self._render({"full_name": "Priya", "matrimony_id": "WN100001"})
        self.assertNotIn("Temporary Password", html)
        self.assertNotIn("Login Credentials", html)


@override_settings(FRONTEND_URL="https://example.com")
class ProfileApprovalTemplateTests(TestCase):
    def _render(self, updated=False):
        return render_to_string(
            "notifications/profile_approval_email.html",
            profile_approval_email_context("Jinesh Vijay", updated=updated),
        )

    def test_template_contains_branded_approval_heading(self):
        html = self._render()
        self.assertIn("Keralakkara Matrimony", html)
        self.assertIn("Profile Verification Completed", html)
        self.assertIn("Your Profile Has Been Approved", html)

    def test_template_contains_profile_status_and_login_link(self):
        html = self._render()
        self.assertIn("Profile Status", html)
        self.assertIn("Published", html)
        self.assertIn("https://example.com/login", html)
        self.assertIn("View Your Profile", html)

    def test_template_contains_support_details_and_footer(self):
        html = self._render()
        self.assertIn("+91 75590 80005", html)
        self.assertIn("support@keralakkaramatrimony.com", html)
        self.assertIn("2026 Keralakkara Matrimony", html)

    def test_updated_profile_heading_is_specific(self):
        html = self._render(updated=True)
        self.assertIn("Your Updated Profile Has Been Approved", html)
        self.assertIn("reviewed and approved by our verification team", html)
        self.assertIn("published on your profile.", html)

    def test_template_uses_inline_brand_logo_and_dynamic_profile_url(self):
        html = self._render(updated=True)
        self.assertIn('src="cid:keralakkara-matrimony-logo"', html)
        self.assertIn('href="https://example.com/login"', html)
        self.assertIn("Find Your Perfect Life Partner", html)

    def test_template_has_green_header(self):
        html = self._render()
        self.assertIn("#075b3a", html)

    def test_template_is_valid_html_with_doctype(self):
        html = self._render()
        self.assertTrue(html.strip().lower().startswith("<!doctype html"))

    def test_template_has_responsive_viewport_meta(self):
        html = self._render()
        self.assertIn("viewport", html)
        self.assertIn("width=device-width", html)

    def test_preview_command_writes_browser_preview_with_embedded_logo(self):
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "approval-preview.html"
            call_command(
                "preview_profile_approval_email",
                "--name",
                "Jinesh Vijay",
                "--output",
                str(output_path),
                stdout=StringIO(),
            )

            preview = output_path.read_text(encoding="utf-8")

        self.assertIn("Jinesh Vijay", preview)
        self.assertIn("data:image/png;base64,", preview)
        self.assertNotIn("cid:keralakkara-matrimony-logo", preview)
        self.assertIn('href="https://example.com/login"', preview)

    @override_settings(**EMAIL_SETTINGS)
    def test_preview_command_can_send_a_test_email(self):
        with TemporaryDirectory() as temp_dir:
            call_command(
                "preview_profile_approval_email",
                "--name",
                "Jinesh Vijay",
                "--output",
                str(Path(temp_dir) / "approval-preview.html"),
                "--send-to",
                "test@example.com",
                stdout=StringIO(),
            )

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["test@example.com"])
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        self.assertIn("Your Updated Profile Has Been Approved", mail.outbox[0].alternatives[0][0])
        self.assertEqual(
            mail.outbox[0].attachments[0].get("Content-ID"),
            "<keralakkara-matrimony-logo>",
        )


# ─────────────────────────────────────────────────────────────
# CREDENTIALS EMAIL TEMPLATE
# ─────────────────────────────────────────────────────────────

class CredentialsEmailTemplateTests(TestCase):
    """HTML template: credentials_email.html"""

    def _render(self, context=None):
        ctx = context or {
            "full_name": "Anjali Menon",
            "matrimony_id": "WN100099",
            "username": "WN100099",
            "temp_password": "Abc123!@#xyz",
        }
        return render_to_string("notifications/credentials_email.html", ctx)

    def test_template_renders_without_error(self):
        html = self._render()
        self.assertIsInstance(html, str)
        self.assertGreater(len(html), 100)

    def test_template_contains_brand_name(self):
        html = self._render()
        self.assertIn("Keralakkara Matrimony", html)

    def test_template_contains_welcome_heading(self):
        html = self._render()
        self.assertIn("Welcome", html)

    def test_template_contains_congratulations(self):
        html = self._render()
        self.assertIn("Congratulations", html)

    def test_template_contains_user_name(self):
        html = self._render()
        self.assertIn("Anjali Menon", html)

    def test_template_contains_matrimony_id(self):
        html = self._render()
        self.assertIn("WN100099", html)
        self.assertIn("Your Matrimony ID", html)

    def test_template_contains_username(self):
        html = self._render()
        self.assertIn("Username", html)
        self.assertIn("WN100099", html)

    def test_template_contains_temp_password(self):
        html = self._render()
        self.assertIn("Temporary Password", html)
        self.assertIn("Abc123!@#xyz", html)

    def test_template_contains_change_password_message(self):
        html = self._render()
        self.assertIn("change your password", html.lower())

    def test_template_does_not_contain_nest_id(self):
        html = self._render()
        self.assertNotIn("Nest ID", html)
        self.assertNotIn("Nest id", html)

    def test_template_has_green_header(self):
        html = self._render()
        self.assertIn("#00733c", html)

    def test_template_has_credentials_card_with_green_border(self):
        html = self._render()
        self.assertIn("#00ab5b", html)

    def test_template_is_valid_html_with_doctype(self):
        html = self._render()
        self.assertTrue(html.strip().lower().startswith("<!doctype html"))

    def test_template_has_responsive_viewport_meta(self):
        html = self._render()
        self.assertIn("viewport", html)
        self.assertIn("width=device-width", html)


# ─────────────────────────────────────────────────────────────
# notify_registration_completed() FUNCTION
# ─────────────────────────────────────────────────────────────

@override_settings(**EMAIL_SETTINGS)
class NotifyRegistrationCompletedTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="reg-notify@example.com",
            password=None,
            full_name="Ravi Kumar",
            role=User.Role.CLIENT,
        )
        self.reg = Registration.objects.create(
            user=self.user,
            full_name="Ravi Kumar",
            gender="Male",
            date_of_birth=date(1993, 8, 20),
            matrimony_id="WN100050",
            status=Registration.Status.PENDING,
        )

    def _send(self):
        from notifications.emailing import notify_registration_completed
        return notify_registration_completed(self.reg)

    def test_returns_true_on_success(self):
        result = self._send()
        self.assertTrue(result)

    def test_sends_exactly_one_email(self):
        self._send()
        self.assertEqual(len(mail.outbox), 1)

    def test_subject_is_under_verification(self):
        self._send()
        self.assertEqual(
            mail.outbox[0].subject,
            "Your Keralakkara Matrimony Profile is Under Verification",
        )

    def test_subject_does_not_say_welcome(self):
        self._send()
        self.assertNotIn("Welcome", mail.outbox[0].subject)

    def test_sent_to_correct_recipient(self):
        self._send()
        self.assertEqual(mail.outbox[0].to, ["reg-notify@example.com"])

    def test_from_email_is_info_address(self):
        self._send()
        self.assertEqual(mail.outbox[0].from_email, "info@keralakkaramatrimony.com")

    def test_html_alternative_is_attached(self):
        self._send()
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

    def test_html_contains_user_name(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Ravi Kumar", html)

    def test_html_contains_matrimony_id(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("WN100050", html)

    def test_html_does_not_contain_nest_id(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertNotIn("Nest ID", html)

    def test_html_does_not_contain_credentials(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertNotIn("Temporary Password", html)
        self.assertNotIn("Login Credentials", html)

    def test_text_body_does_not_contain_nest_id(self):
        self._send()
        self.assertNotIn("Nest ID", mail.outbox[0].body)
        self.assertNotIn("Nest id", mail.outbox[0].body)

    def test_text_body_contains_verification_message(self):
        self._send()
        self.assertIn("verification", mail.outbox[0].body.lower())

    def test_text_body_does_not_say_welcome(self):
        self._send()
        self.assertNotIn("Welcome to Keralakkara Matrimony!", mail.outbox[0].body)


# ─────────────────────────────────────────────────────────────
# notify_client_credentials() FUNCTION
# ─────────────────────────────────────────────────────────────

@override_settings(**EMAIL_SETTINGS)
class NotifyClientCredentialsTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="creds@example.com",
            password=None,
            full_name="Meera Pillai",
            role=User.Role.CLIENT,
        )
        self.user.username = "WN100077"
        self.user.save(update_fields=["username"])
        self.reg = Registration.objects.create(
            user=self.user,
            full_name="Meera Pillai",
            gender="Female",
            date_of_birth=date(1996, 2, 14),
            matrimony_id="WN100077",
            status=Registration.Status.PUBLISHED,
        )

    def _send(self, password="123456"):
        from notifications.emailing import notify_client_credentials
        return notify_client_credentials(self.reg, password)

    def test_returns_true_on_success(self):
        result = self._send()
        self.assertTrue(result)

    def test_sends_exactly_one_email(self):
        self._send()
        self.assertEqual(len(mail.outbox), 1)

    def test_subject_contains_welcome(self):
        self._send()
        self.assertIn("Welcome", mail.outbox[0].subject)

    def test_subject_does_not_contain_nest_id(self):
        self._send()
        self.assertNotIn("Nest ID", mail.outbox[0].subject)

    def test_sent_to_correct_recipient(self):
        self._send()
        self.assertEqual(mail.outbox[0].to, ["creds@example.com"])

    def test_from_email_is_info_address(self):
        self._send()
        self.assertEqual(mail.outbox[0].from_email, "info@keralakkaramatrimony.com")

    def test_html_alternative_is_attached(self):
        self._send()
        self.assertEqual(len(mail.outbox[0].alternatives), 1)
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")

    def test_html_contains_user_name(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Meera Pillai", html)

    def test_html_contains_matrimony_id(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("WN100077", html)
        self.assertIn("Your Matrimony ID", html)

    def test_html_contains_username(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Username", html)
        self.assertIn("creds@example.com", html)

    def test_html_contains_temp_password(self):
        self._send("123456")
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("123456", html)
        self.assertIn("Temporary Password", html)

    def test_html_contains_welcome_and_assigned_id_without_legacy_id_wording(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Welcome to Keralakkara Matrimony", html)
        self.assertIn("Your Matrimony ID", html)
        self.assertIn("WN100077", html)
        self.assertNotIn("Your Matrimony Profile ID", html)
        self.assertNotIn("Nest ID", html)

    def test_html_contains_change_password_instruction(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("change your password", html.lower())

    def test_html_does_not_contain_nest_id(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertNotIn("Nest ID", html)
        self.assertNotIn("Nest id", html)

    def test_html_contains_congratulations(self):
        self._send()
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("Congratulations", html)

    def test_text_body_contains_matrimony_id(self):
        self._send()
        self.assertIn("WN100077", mail.outbox[0].body)

    def test_text_body_contains_temp_password(self):
        self._send("123456")
        self.assertIn("123456", mail.outbox[0].body)

    def test_text_body_uses_registered_email_as_username(self):
        self._send()
        self.assertIn("Username           : creds@example.com", mail.outbox[0].body)

    def test_text_body_has_welcome_copy_and_only_matrimony_id_label(self):
        self._send()
        body = mail.outbox[0].body
        self.assertIn("Welcome to Keralakkara Matrimony", body)
        self.assertIn("Your Matrimony ID", body)
        self.assertIn("WN100077", body)
        self.assertNotIn("Your Matrimony Profile ID", body)
        self.assertNotIn("Nest ID", body)

    def test_text_body_does_not_contain_nest_id(self):
        self._send()
        self.assertNotIn("Nest ID", mail.outbox[0].body)
        self.assertNotIn("Nest id", mail.outbox[0].body)

    def test_password_not_logged(self):
        """Ensure temp_password does not appear in log output."""
        import logging
        with self.assertLogs("notifications.emailing", level=logging.DEBUG) as log_ctx:
            with patch(
                "notifications.emailing.EmailMultiAlternatives.send",
                side_effect=Exception("smtp error"),
            ):
                self._send("SuperSecret99!")
        log_output = "\n".join(log_ctx.output)
        self.assertNotIn("SuperSecret99!", log_output)


# ─────────────────────────────────────────────────────────────
# END-TO-END: registration flow sends correct email
# ─────────────────────────────────────────────────────────────

@override_settings(**EMAIL_SETTINGS, ADMIN_NOTIFICATION_EMAIL="admin@example.com")
class RegistrationEmailFlowTests(TestCase):
    """Verify the correct email is sent at registration time via the API."""

    def setUp(self):
        self.client = APIClient()
        now = timezone.now()
        future = now + timedelta(hours=1)
        self.challenge = VerificationChallenge.objects.create(
            email="flow@example.com",
            phone="9900112233",
            email_otp_hash="x",
            phone_otp_hash="x",
            email_verified=True,
            phone_verified=True,
            email_resend_after=future,
            phone_resend_after=future,
            email_expires_at=future,
            phone_expires_at=future,
            expires_at=future,
        )

    def _post_registration(self):
        return self.client.post(
            "/api/registrations/",
            {
                "full_name": "Flow Test",
                "gender": "Male",
                "date_of_birth": "1994-06-15",
                "email": "flow@example.com",
                "phone": "9900112233",
                "phone_country_code": "+91",
                "verification_token": str(self.challenge.pk),
            },
            format="json",
        )

    def test_registration_does_not_email_the_user_on_submission(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self._post_registration()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(
            any("flow@example.com" in recipient for recipient in
                [message.to for message in mail.outbox])
        )

    def test_registration_submission_does_not_send_confirmation_content_to_user(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self._post_registration()
        self.assertEqual(response.status_code, 201, response.data)
        subjects = [message.subject for message in mail.outbox]
        self.assertNotIn(
            "Your Keralakkara Matrimony Profile is Under Verification",
            subjects,
        )
