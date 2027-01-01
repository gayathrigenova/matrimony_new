from datetime import date
import os
import re
import smtplib
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone
from anymail.exceptions import AnymailError

from .models import User
from .password_reset import PasswordResetToken
from django.core import mail
from adminpanel.models import ProfileChange, ProfileVerification
from memberships.models import ContactCreditBalance, RazorpayOrder
from registrations.models import (
    ClientPhoto,
    ProfileLifecycleEvent,
    Registration,
    VerificationChallenge,
)


class UserEmailUniquenessTests(TestCase):
    def test_database_rejects_emails_matching_after_case_and_space_normalization(self):
        User.objects.create_user(
            email="existing@example.com",
            password="pass123",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create(
                    email="  EXISTING@EXAMPLE.COM  ",
                    password="pass123",
                )


class ProfileDeactivationRequestApiTests(TestCase):
    def setUp(self):
        self.client_user = User.objects.create_user(
            email="deactivation-client@example.com",
            password="client-password",
            full_name="Deactivation Client",
        )
        self.admin_user = User.objects.create_user(
            email="deactivation-admin@example.com",
            password="admin-password",
            role=User.Role.ADMIN,
        )
        self.registration = Registration.objects.create(
            user=self.client_user,
            full_name="Deactivation Client",
            gender="Female",
            date_of_birth=date(1998, 5, 10),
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

    def test_client_request_is_pending_duplicate_is_blocked_and_login_stays_enabled(self):
        response = self.client_api.post("/api/profile/deactivation/request/")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "PENDING")
        self.assertEqual(response.data["client_id"], self.client_user.pk)
        self.assertEqual(response.data["matrimony_id"], self.registration.matrimony_id)
        self.assertIn("requested_at", response.data)

        self.client_user.refresh_from_db()
        self.assertTrue(self.client_user.is_active)
        self.assertTrue(self.client_user.deactivation_requested)
        duplicate = self.client_api.post("/api/profile/deactivation/request/")
        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(duplicate.data["status"], "PENDING")

        status_response = self.client_api.get("/api/profile/deactivation/status/")
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.data["status"], "PENDING")
        login = APIClient().post(
            "/api/accounts/login/",
            {"username": self.client_user.email, "password": "client-password"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)

    def test_admin_reject_keeps_account_active_and_records_status(self):
        self.client_api.post("/api/profile/deactivation/request/")
        response = self.admin_api.post(
            f"/api/adminpanel/deactivation/{self.registration.pk}/reject/",
            {"reason": "Please contact support first."},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.client_user.refresh_from_db()
        self.assertTrue(self.client_user.is_active)
        self.assertFalse(self.client_user.deactivation_requested)
        status_response = self.client_api.get("/api/profile/deactivation/status/")
        self.assertEqual(status_response.data["status"], "REJECTED")
        self.assertTrue(
            ProfileLifecycleEvent.objects.filter(
                user=self.client_user,
                action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REJECTED,
            ).exists()
        )

    def test_admin_approval_deactivates_without_deleting_profile(self):
        self.client_api.post("/api/profile/deactivation/request/")
        response = self.admin_api.post(
            f"/api/adminpanel/deactivation/{self.registration.pk}/approve/"
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.client_user.refresh_from_db()
        self.registration.refresh_from_db()
        self.assertFalse(self.client_user.is_active)
        self.assertEqual(self.registration.status, Registration.Status.ARCHIVED)
        self.assertTrue(Registration.objects.filter(pk=self.registration.pk).exists())

    def test_only_clients_can_request_deactivation(self):
        response = self.admin_api.post("/api/profile/deactivation/request/")
        self.assertEqual(response.status_code, 403)


class TokenRefreshTests(TestCase):
    def test_login_returns_access_and_refresh_tokens_for_account(self):
        user = User.objects.create_user(
            email="login@example.com",
            password="pass123",
            role=User.Role.ADMIN,
        )

        response = APIClient().post(
            "/api/accounts/login/",
            {"username": user.email, "password": "pass123"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["access"])
        self.assertTrue(response.data["refresh"])

    def test_refresh_endpoint_returns_a_new_access_token(self):
        user = User.objects.create_user(email="refresh@example.com", password="pass123")
        refresh = str(RefreshToken.for_user(user))

        response = APIClient().post(
            "/api/accounts/token/refresh/",
            {"refresh": refresh},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["access"])

    def test_refresh_endpoint_rejects_invalid_refresh_token(self):
        response = APIClient().post(
            "/api/accounts/token/refresh/",
            {"refresh": "invalid"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_logout_blacklists_refresh_token_so_it_cannot_be_refreshed_again(self):
        user = User.objects.create_user(email="logout@example.com", password="pass123")
        refresh_token = RefreshToken.for_user(user)
        refresh = str(refresh_token)
        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh_token.access_token}",
        )

        response = client.post(
            "/api/accounts/logout/",
            {"refresh": refresh},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["detail"], "Logout successful.")
        refresh_response = APIClient().post(
            "/api/accounts/token/refresh/",
            {"refresh": refresh},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_logout_requires_authentication_and_a_valid_refresh_token(self):
        user = User.objects.create_user(email="logout-required@example.com", password="pass123")
        refresh_token = RefreshToken.for_user(user)
        refresh = str(refresh_token)

        unauthenticated = APIClient().post(
            "/api/accounts/logout/",
            {"refresh": refresh},
            format="json",
        )
        self.assertEqual(unauthenticated.status_code, 401)

        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh_token.access_token}",
        )
        missing = client.post("/api/accounts/logout/", {}, format="json")
        invalid = client.post(
            "/api/accounts/logout/",
            {"refresh": "not-a-refresh-token"},
            format="json",
        )
        expired_token = RefreshToken.for_user(user)
        expired_token.set_exp(lifetime=timedelta(seconds=-1))
        expired = client.post(
            "/api/accounts/logout/",
            {"refresh": str(expired_token)},
            format="json",
        )

        self.assertEqual(missing.status_code, 400)
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(expired.status_code, 400)

    def test_logout_rejects_refresh_token_belonging_to_another_user(self):
        user = User.objects.create_user(email="logout-owner@example.com", password="pass123")
        other_user = User.objects.create_user(email="logout-other@example.com", password="pass123")
        other_refresh = str(RefreshToken.for_user(other_user))
        client = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        response = client.post(
            "/api/accounts/logout/",
            {"refresh": other_refresh},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        refresh_response = APIClient().post(
            "/api/accounts/token/refresh/",
            {"refresh": other_refresh},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, 200)


class LoginIdentifierTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="matrimony-login@example.com",
            password="OriginalPassword#2026",
            role=User.Role.CLIENT,
        )
        self.registration = Registration.objects.create(
            user=self.user,
            full_name="Login Client",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            phone="9000000011",
        )
        ProfileVerification.objects.create(
            client=self.user,
            status=ProfileVerification.Status.APPROVED,
        )
        self.endpoint = "/api/accounts/login/"

    def login(self, identifier, password="OriginalPassword#2026"):
        return APIClient().post(
            self.endpoint,
            {"username": identifier, "password": password},
            format="json",
        )

    def test_email_and_matrimony_id_login_return_tokens_for_same_account(self):
        email_response = self.login("MATRIMONY-LOGIN@EXAMPLE.COM")
        id_response = self.login(self.registration.matrimony_id.lower())

        for response in (email_response, id_response):
            self.assertEqual(response.status_code, 200, response.data)
            self.assertTrue(response.data["access"])
            self.assertTrue(response.data["refresh"])
            self.assertEqual(response.data["user"]["id"], self.user.id)

    def test_matrimony_id_login_matches_case_and_ignores_stored_outer_spaces(self):
        stored_id = self.registration.matrimony_id
        Registration.objects.filter(pk=self.registration.pk).update(
            matrimony_id=f"  {stored_id.lower()}  ",
        )

        response = self.login(stored_id.upper())

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["user"]["id"], self.user.id)

    def test_pending_profile_edit_does_not_block_login_for_approved_account(self):
        self.registration.status = Registration.Status.PUBLISHED
        self.registration.save(update_fields=["status"])
        ProfileVerification.objects.filter(client=self.user).update(
            status=ProfileVerification.Status.UNDER_REVIEW,
        )
        ProfileChange.objects.create(
            registration=self.registration,
            user=self.user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Pending Name"},
            changed_fields=[{
                "field_name": "full_name",
                "old_value": "Login Client",
                "new_value": "Pending Name",
            }],
        )

        response = self.login(self.registration.matrimony_id)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["access"])
        self.assertTrue(response.data["refresh"])

    def test_pending_edit_recovers_approved_account_from_legacy_under_review_status(self):
        self.registration.status = Registration.Status.UNDER_REVIEW
        self.registration.save(update_fields=["status"])
        ProfileVerification.objects.filter(client=self.user).update(
            status=ProfileVerification.Status.UNDER_REVIEW,
        )
        ProfileChange.objects.create(
            registration=self.registration,
            user=self.user,
            previous_status=Registration.Status.PUBLISHED,
            pending_data={"full_name": "Pending Name"},
            changed_fields=[{
                "field_name": "full_name",
                "old_value": "Login Client",
                "new_value": "Pending Name",
            }],
        )

        response = self.login(self.registration.matrimony_id)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["access"])

    def test_account_under_review_without_pending_edit_stays_blocked(self):
        self.registration.status = Registration.Status.UNDER_REVIEW
        self.registration.save(update_fields=["status"])
        ProfileVerification.objects.filter(client=self.user).update(
            status=ProfileVerification.Status.UNDER_REVIEW,
        )

        response = self.login(self.registration.matrimony_id)

        self.assertEqual(response.status_code, 400)
        self.assertIn("currently under review", str(response.data["detail"]))

    def test_invalid_identifier_and_incorrect_password_are_rejected(self):
        for identifier in ("missing@example.com", "KM125899999"):
            response = self.login(identifier)
            self.assertEqual(response.status_code, 400)
            self.assertIn("detail", response.data)

        response = self.login(self.registration.matrimony_id, "wrong-password")
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_inactive_account_is_rejected_for_matrimony_id_login(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.login(self.registration.matrimony_id)

        self.assertEqual(response.status_code, 400)
        self.assertIn("This account is inactive.", response.data["detail"])

    def test_unapproved_client_is_rejected_for_matrimony_id_login(self):
        ProfileVerification.objects.filter(client=self.user).update(
            status=ProfileVerification.Status.PENDING,
        )

        response = self.login(self.registration.matrimony_id)

        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "pending admin approval",
            response.data["detail"][0],
        )


class AccountDeletionTests(TestCase):
    def create_registration(self, user, phone, **extra_fields):
        return Registration.objects.create(
            user=user,
            full_name="Account Holder",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            phone=phone,
            **extra_fields,
        )

    def test_account_deletion_requires_authentication_and_password(self):
        user = User.objects.create_user(
            email="delete-check@example.com",
            password="current-password",
        )
        endpoint = "/api/accounts/delete-account/"

        unauthenticated = APIClient().post(
            endpoint,
            {"password": "current-password"},
            format="json",
        )
        self.assertEqual(unauthenticated.status_code, 401)

        client = APIClient()
        client.force_authenticate(user)
        incorrect_password = client.post(
            endpoint,
            {"password": "wrong-password"},
            format="json",
        )

        self.assertEqual(incorrect_password.status_code, 400)
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

        admin = User.objects.create_user(
            email="delete-admin@example.com",
            password="admin-password",
            role=User.Role.ADMIN,
        )
        client.force_authenticate(admin)
        forbidden = client.post(
            endpoint,
            {"password": "admin-password"},
            format="json",
        )

        self.assertEqual(forbidden.status_code, 403)
        self.assertTrue(User.objects.filter(pk=admin.pk).exists())
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_client_deactivation_retains_owned_data_and_uploaded_files(self):
        user = User.objects.create_user(
            email="delete-owner@example.com",
            password="current-password",
            full_name="Account Holder",
        )
        registration = self.create_registration(
            user,
            "9000000001",
            profile_photo="profiles/shared.jpg",
            identity_document="documents/identity/unique.pdf",
        )
        original_matrimony_id = registration.matrimony_id
        photo = ClientPhoto.objects.create(
            registration=registration,
            photo="profiles/shared.jpg",
            pending_photo="profiles/pending.jpg",
        )
        ProfileChange.objects.create(
            registration=registration,
            user=user,
            pending_identity_document="documents/pending_changes/pending.pdf",
        )
        ProfileVerification.objects.create(client=user)
        ContactCreditBalance.objects.create(
            user=user,
            remaining_contacts=4,
            total_contacts_purchased=4,
        )
        RazorpayOrder.objects.create(
            user=user,
            provider_order_id="order_delete_owner",
            amount=1000,
        )
        now = timezone.now()
        VerificationChallenge.objects.create(
            email=user.email,
            phone=registration.phone,
            email_otp_hash="unused-hash",
            phone_otp_hash="unused-hash",
            email_resend_after=now,
            phone_resend_after=now,
            email_expires_at=now + timedelta(minutes=5),
            phone_expires_at=now + timedelta(minutes=5),
            expires_at=now + timedelta(minutes=5),
        )
        PasswordResetToken.generate_for_user(user)

        other_user = User.objects.create_user(
            email="unrelated@example.com",
            password="other-password",
        )
        other_registration = self.create_registration(
            other_user,
            "9000000002",
            profile_photo="profiles/shared.jpg",
        )
        other_balance = ContactCreditBalance.objects.create(
            user=other_user,
            remaining_contacts=2,
            total_contacts_purchased=2,
        )
        other_order = RazorpayOrder.objects.create(
            user=other_user,
            provider_order_id="order_unrelated",
            amount=1000,
        )

        access_token = str(RefreshToken.for_user(user).access_token)
        client = APIClient()
        client.force_authenticate(user)
        storage = Registration._meta.get_field("profile_photo").storage
        with patch.object(storage, "delete") as delete_file:
            response = client.post(
                "/api/accounts/delete-account/",
                {
                    "password": "current-password",
                    "user_id": other_user.pk,
                },
                format="json",
            )

        self.assertEqual(response.status_code, 200, response.data)
        user.refresh_from_db()
        registration.refresh_from_db()
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
        self.assertTrue(user.is_active)
        self.assertTrue(user.deactivation_requested)
        self.assertEqual(registration.status, Registration.Status.PENDING)
        self.assertEqual(registration.matrimony_id, original_matrimony_id)
        self.assertTrue(Registration.objects.filter(pk=registration.pk).exists())
        self.assertTrue(ClientPhoto.objects.filter(pk=photo.pk).exists())
        self.assertTrue(ProfileChange.objects.filter(user=user).exists())
        self.assertTrue(ProfileVerification.objects.filter(client=user).exists())
        self.assertTrue(ContactCreditBalance.objects.filter(user=user).exists())
        self.assertTrue(RazorpayOrder.objects.filter(user=user).exists())
        self.assertTrue(PasswordResetToken.objects.filter(user_id=user.pk).exists())
        self.assertTrue(
            VerificationChallenge.objects.filter(email__iexact=user.email).exists()
        )
        self.assertTrue(
            ProfileLifecycleEvent.objects.filter(
                user=user,
                registration__isnull=True,
                action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REQUESTED,
                performed_by=user,
            ).exists()
        )
        delete_file.assert_not_called()
        self.assertTrue(User.objects.filter(pk=other_user.pk).exists())
        self.assertTrue(Registration.objects.filter(pk=other_registration.pk).exists())
        self.assertTrue(ContactCreditBalance.objects.filter(pk=other_balance.pk).exists())
        self.assertTrue(RazorpayOrder.objects.filter(pk=other_order.pk).exists())
        self.assertEqual(len(mail.outbox), 0)

        old_login_response = APIClient().post(
            "/api/accounts/login/",
            {
                "username": "delete-owner@example.com",
                "password": "current-password",
            },
            format="json",
        )
        self.assertEqual(old_login_response.status_code, 400)
        self.assertEqual(
            User.objects.filter(email__iexact="delete-owner@example.com").count(),
            1,
        )

        client.force_authenticate(None)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        old_token_response = client.post(
            "/api/accounts/delete-account/",
            {"password": "current-password"},
            format="json",
        )
        self.assertEqual(old_token_response.status_code, 200)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="no-reply@example.com",
    FRONTEND_URL="https://keralakkaramatrimony.com",
)
class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="reset@example.com",
            password="OriginalPassword#2026",
            full_name="Reset User",
        )
        self.client = APIClient()

    def request_reset(self, email=None):
        return self.client.post(
            "/api/accounts/password-reset/",
            {"email": self.user.email if email is None else email},
            format="json",
        )

    def get_reset_link(self):
        response = self.request_reset()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            response.data["message"],
            "Password reset email sent successfully. Please check your inbox.",
        )
        html_body = mail.outbox[-1].alternatives[0][0]
        match = re.search(
            r'href="([^"]+/reset-password/([^/]+)/([^/"?]+))"',
            html_body,
        )
        self.assertIsNotNone(match)
        self.assertTrue(
            match.group(1).startswith(
                "https://keralakkaramatrimony.com/reset-password/"
            )
        )
        return match.group(2), match.group(3)

    def test_registered_email_sends_reset_email_and_unregistered_email_returns_validation(self):
        known_response = self.request_reset()
        unknown_response = self.client.post(
            "/api/accounts/password-reset/",
            {"email": "unknown@example.com"},
            format="json",
        )

        self.assertEqual(known_response.status_code, 200)
        self.assertEqual(
            known_response.data["message"],
            "Password reset email sent successfully. Please check your inbox.",
        )
        self.assertEqual(unknown_response.status_code, 400)
        self.assertEqual(
            unknown_response.data["detail"],
            "This email is not registered. Please use your registered email address.",
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].from_email, "no-reply@example.com")
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(PasswordResetToken.objects.count(), 1)

    def test_registered_email_lookup_ignores_case_and_outer_whitespace(self):
        response = self.request_reset("  RESET@EXAMPLE.COM  ")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertEqual(PasswordResetToken.objects.count(), 1)

    @override_settings(
        EMAIL_HOST_USER="private.sender@example.com",
        EMAIL_HOST_PASSWORD="private-app-password",
        DEFAULT_FROM_EMAIL="private.sender@example.com",
    )
    @patch(
        "accounts.views.EmailMultiAlternatives.send",
        side_effect=OSError(
            "Could not connect as private.sender@example.com "
            "with private-app-password"
        ),
    )
    def test_oserror_logs_safe_smtp_diagnostic_and_invalidates_token(self, _send):
        with self.assertLogs("accounts.views", level="ERROR") as captured:
            response = self.request_reset()

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.data["detail"],
            "Unable to send the password reset email right now. Please try again later.",
        )
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertTrue(token.used)
        log_output = "\n".join(captured.output)
        self.assertIn("exception=OSError", log_output)
        self.assertIn("Could not connect as", log_output)
        self.assertNotIn("private.sender@example.com", log_output)
        self.assertNotIn("private-app-password", log_output)

    def test_reset_changes_password_and_token_cannot_be_reused(self):
        uid, raw_token = self.get_reset_link()
        stored_token = PasswordResetToken.objects.get(user=self.user)
        self.assertNotEqual(stored_token.token_hash, raw_token)
        self.assertIn("Reset Password", mail.outbox[0].alternatives[0][0])
        self.assertIn(raw_token, mail.outbox[0].body)

        response = self.client.post(
            "/api/accounts/password-reset-confirm/",
            {
                "uid": uid,
                "token": raw_token,
                "new_password": "SecureReset#2026",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("SecureReset#2026"))
        self.assertTrue(stored_token.__class__.objects.get(pk=stored_token.pk).used)

        replay_response = self.client.post(
            "/api/accounts/password-reset-confirm/",
            {
                "uid": uid,
                "token": raw_token,
                "new_password": "AnotherSecure#2026",
            },
            format="json",
        )
        self.assertEqual(replay_response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("SecureReset#2026"))

    def test_expired_reset_link_is_rejected(self):
        uid, raw_token = self.get_reset_link()
        token = PasswordResetToken.objects.get(user=self.user)
        PasswordResetToken.objects.filter(pk=token.pk).update(
            created_at=timezone.now() - timedelta(minutes=31),
        )

        response = self.client.post(
            "/api/accounts/password-reset-confirm/",
            {
                "uid": uid,
                "token": raw_token,
                "new_password": "SecureReset#2026",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "This password reset link is invalid or has expired.")
        token.refresh_from_db()
        self.assertTrue(token.used)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OriginalPassword#2026"))

    def test_invalid_password_does_not_consume_reset_link(self):
        uid, raw_token = self.get_reset_link()

        response = self.client.post(
            "/api/accounts/password-reset-confirm/",
            {
                "uid": uid,
                "token": raw_token,
                "new_password": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("new_password", response.data)
        self.assertIsNotNone(PasswordResetToken.verify(raw_token))

    @patch(
        "accounts.views.EmailMultiAlternatives.send",
        side_effect=smtplib.SMTPException("SMTP delivery failed"),
    )
    def test_email_delivery_failure_invalidates_issued_token(self, _send):
        response = self.request_reset()

        self.assertEqual(response.status_code, 503)
        self.assertIn("Please try again later.", response.data["detail"])
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertTrue(token.used)
        self.assertEqual(mail.outbox, [])

    @patch(
        "accounts.views.EmailMultiAlternatives.send",
        side_effect=AnymailError("Provider rejected the email"),
    )
    def test_provider_api_error_invalidates_issued_token(self, _send):
        with self.assertLogs("accounts.views", level="ERROR") as captured:
            response = self.request_reset()

        self.assertEqual(response.status_code, 503)
        self.assertIn("Please try again later.", response.data["detail"])
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertTrue(token.used)
        self.assertIn("exception=AnymailError", "\n".join(captured.output))

    @patch("accounts.views.EmailMultiAlternatives.send", return_value=0)
    def test_unaccepted_email_invalidates_token_and_returns_retryable_error(self, _send):
        response = self.request_reset()

        self.assertEqual(response.status_code, 503)
        self.assertIn("Please try again later.", response.data["detail"])
        token = PasswordResetToken.objects.get(user=self.user)
        self.assertTrue(token.used)
        self.assertEqual(mail.outbox, [])


class AccountContactNotificationTests(TestCase):
    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="no-reply@example.com",
    )
    def test_account_contact_update_notifies_registered_user_and_admin(self):
        user = User.objects.create_user(
            email="account@example.com",
            password="pass123",
            full_name="Account User",
            phone="9000000000",
        )
        registration = Registration.objects.create(
            user=user,
            full_name="Account User",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            phone="9000000000",
        )
        client = APIClient()
        client.force_authenticate(user)

        with patch.dict(
            os.environ,
            {
                "ADMIN_NOTIFICATION_EMAIL": "admin@example.com",
                "ADMIN_DASHBOARD_URL": "https://matrimony.example.com",
            },
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = client.patch(
                    "/api/accounts/update-account/",
                    {"email": "new-account@example.com", "phone": "9111111111"},
                    format="json",
                )

        self.assertEqual(response.status_code, 200, response.data)
        registration.refresh_from_db()
        self.assertEqual(registration.phone, "9111111111")
        self.assertEqual(user.email, "new-account@example.com")
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].to, ["new-account@example.com"])
        self.assertIn("Email, Phone", mail.outbox[0].body)
        self.assertEqual(mail.outbox[1].to, ["admin@example.com"])

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="no-reply@example.com",
    )
    def test_published_account_contact_change_is_staged_for_admin_review(self):
        user = User.objects.create_user(
            email="published@example.com",
            password="pass123",
            full_name="Published User",
            phone="9000000000",
        )
        registration = Registration.objects.create(
            user=user,
            full_name="Published User",
            gender="Female",
            date_of_birth=date(1995, 1, 1),
            phone="9000000000",
            status=Registration.Status.PUBLISHED,
        )
        client = APIClient()
        client.force_authenticate(user)

        with patch.dict(
            os.environ,
            {
                "ADMIN_NOTIFICATION_EMAIL": "admin@example.com",
                "ADMIN_DASHBOARD_URL": "https://matrimony.example.com",
            },
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = client.patch(
                    "/api/accounts/update-account/",
                    {"email": "new-published@example.com", "phone": "9222222222"},
                    format="json",
                )

        self.assertEqual(response.status_code, 200, response.data)
        registration.refresh_from_db()
        self.assertEqual(registration.phone, "9000000000")
        change = ProfileChange.objects.get(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        )
        self.assertEqual(change.pending_data["phone"], "9222222222")
        self.assertFalse(ProfileVerification.objects.filter(client=user).exists())
        self.assertEqual(len(mail.outbox), 2)
