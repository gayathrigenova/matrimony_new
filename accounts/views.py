import hashlib
import logging
import smtplib
from urllib.parse import urljoin

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils import timezone
from anymail.exceptions import AnymailError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings

from .password_reset import PasswordResetToken
from .models import DUPLICATE_EMAIL_MESSAGE
from .serializers import (
    DeleteAccountSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RefreshTokenLogoutSerializer,
)
from notifications.emailing import notify_profile_update, safe_email_error
from adminpanel.models import ProfileChange
from accounts.permissions import IsClient
from registrations.models import Registration, ProfileLifecycleEvent
from registrations.services import deactivate_client_account


logger = logging.getLogger(__name__)
User = get_user_model()
PASSWORD_RESET_SUCCESS_MESSAGE = (
    "Password reset email sent successfully. Please check your inbox."
)
PASSWORD_RESET_UNREGISTERED_MESSAGE = (
    "This email is not registered. Please use your registered email address."
)
PASSWORD_RESET_DELIVERY_ERROR_MESSAGE = (
    "Unable to send the password reset email right now. Please try again later."
)
INVALID_RESET_LINK_MESSAGE = "This password reset link is invalid or has expired."


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)

        if serializer.is_valid():
            user = serializer.validated_data["user"]
            refresh = RefreshToken.for_user(user)

            return Response({
                "message": "Login successful",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role,
                }
            }, status=status.HTTP_200_OK)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = RefreshTokenLogoutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        try:
            refresh_token = RefreshToken(serializer.validated_data["refresh"])
        except TokenError:
            return Response(
                {"detail": "Refresh token is invalid or expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token_user_id = refresh_token.get(api_settings.USER_ID_CLAIM)
        request_user_id = getattr(request.user, api_settings.USER_ID_FIELD)
        if str(token_user_id) != str(request_user_id):
            return Response(
                {"detail": "Refresh token does not belong to the authenticated user."},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh_token.blacklist()
        return Response(
            {"detail": "Logout successful."},
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response(
                {"detail": "A valid email address is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = PasswordResetRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.matching_email(
            serializer.validated_data["email"],
        ).filter(is_active=True).first()
        if not user:
            return Response(
                {"detail": PASSWORD_RESET_UNREGISTERED_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_token = PasswordResetToken.generate_for_user(user)
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        uid = urlsafe_base64_encode(force_str(user.pk).encode())
        frontend_url = settings.FRONTEND_URL
        reset_url = urljoin(
            f"{frontend_url}/",
            f"reset-password/{uid}/{raw_token}",
        )

        try:
            context = {
                "full_name": user.full_name or "there",
                "reset_url": reset_url,
                "expiry_minutes": PasswordResetToken.EXPIRY_MINUTES,
            }
            message = EmailMultiAlternatives(
                subject="Reset your Matrimony password",
                body=render_to_string(
                    "accounts/password_reset_email.txt",
                    context,
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email],
            )
            message.attach_alternative(
                render_to_string(
                    "accounts/password_reset_email.html",
                    context,
                ),
                "text/html",
            )
            sent_count = message.send(fail_silently=False)
            if sent_count != 1:
                PasswordResetToken.objects.filter(
                    token_hash=token_hash,
                    used=False,
                ).update(used=True)
                logger.error(
                    "Password reset email was not accepted by the configured email backend."
                )
                return Response(
                    {"detail": PASSWORD_RESET_DELIVERY_ERROR_MESSAGE},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            logger.info(
                "Password reset email accepted by configured backend=%s.",
                settings.EMAIL_BACKEND,
            )
        except (
            OSError,
            smtplib.SMTPException,
            AnymailError,
            ImproperlyConfigured,
            ValueError,
        ) as exc:
            PasswordResetToken.objects.filter(
                token_hash=token_hash,
                used=False,
            ).update(used=True)
            logger.error(
                "Password reset email delivery failed: exception=%s "
                "smtp_code=%s detail=%s",
                type(exc).__name__,
                getattr(exc, "smtp_code", None),
                safe_email_error(
                    exc,
                    (user.email, raw_token, reset_url),
                ),
            )
            return Response(
                {"detail": PASSWORD_RESET_DELIVERY_ERROR_MESSAGE},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {"message": PASSWORD_RESET_SUCCESS_MESSAGE},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_confirm"

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response(
                {"detail": INVALID_RESET_LINK_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        uid = request.data.get("uid")
        raw_token = request.data.get("token")
        if (
            not isinstance(uid, str)
            or len(uid) > 64
            or not isinstance(raw_token, str)
            or len(raw_token) > 128
        ):
            return Response(
                {"detail": INVALID_RESET_LINK_MESSAGE},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            token = PasswordResetToken.verify(raw_token, lock=True)
            if not token:
                return Response(
                    {"detail": INVALID_RESET_LINK_MESSAGE},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                decoded_uid = force_str(urlsafe_base64_decode(uid))
            except (TypeError, ValueError, UnicodeDecodeError):
                return Response(
                    {"detail": INVALID_RESET_LINK_MESSAGE},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if decoded_uid != str(token.user_id) or not token.user.is_active:
                return Response(
                    {"detail": INVALID_RESET_LINK_MESSAGE},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            serializer = PasswordResetConfirmSerializer(
                data=request.data,
                context={"user": token.user},
            )
            if not serializer.is_valid():
                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST,
                )

            token.user.set_password(serializer.validated_data["new_password"])
            token.user.save(update_fields=["password", "updated_at"])
            token.mark_used()

        return Response(
            {"message": "Your password has been reset successfully."},
            status=status.HTTP_200_OK,
        )


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        old_password = request.data.get("old_password")
        new_password = request.data.get("new_password")

        if not old_password or not new_password:
            return Response(
                {"detail": "Old password and new password are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(new_password) < 6:
            return Response(
                {"detail": "New password must be at least 6 characters."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user = request.user
        if not user.check_password(old_password):
            return Response(
                {"detail": "Current password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST
            )

        user.set_password(new_password)
        user.save()

        return Response(
            {"message": "Password changed successfully."},
            status=status.HTTP_200_OK
        )


class UpdateAccountView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request):
        user = request.user
        email = request.data.get("email")
        phone = request.data.get("phone")
        changed_fields = []
        requested_email = None

        if email:
            email = email.strip().lower()
            if email != user.email:
                previous_email = user.email
                from accounts.models import User
                if User.objects.matching_email(email).exclude(pk=user.pk).exists():
                    return Response(
                        {"detail": DUPLICATE_EMAIL_MESSAGE},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                requested_email = email
                changed_fields.append({
                    "field_name": "email",
                    "old_value": previous_email,
                    "new_value": email,
                })

        if phone is not None:
            phone = phone.strip()
            if phone and not phone.isdigit():
                return Response(
                    {"detail": "Phone number must contain digits only."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if phone and Registration.objects.filter(
                phone__iexact=phone
            ).exclude(user=user).exists():
                return Response(
                    {"detail": "This phone number is already in use."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if phone != user.phone:
                changed_fields.append({
                    "field_name": "phone",
                    "old_value": user.phone,
                    "new_value": phone,
                })

        with transaction.atomic():
            registration = user.registrations.order_by("-created_at").first()
            if (
                registration
                and registration.phone_verified
                and phone is not None
                and phone != registration.phone
            ):
                phone = registration.phone
            is_approved_registration = bool(
                registration
                and registration.status in (
                    Registration.Status.APPROVED,
                    Registration.Status.PUBLISHED,
                )
            )
            if not is_approved_registration and phone is not None:
                user.phone = phone
            if requested_email and not is_approved_registration:
                user.email = requested_email
            user.save()
            if registration:
                if changed_fields:
                    if is_approved_registration:
                        pending_data = {}
                        if requested_email:
                            pending_data["email"] = requested_email
                        if phone is not None and any(
                            item["field_name"] == "phone" for item in changed_fields
                        ):
                            pending_data["phone"] = phone or None
                        change = registration.profile_changes.filter(
                            status__in=(
                                ProfileChange.Status.PENDING_REVIEW,
                                ProfileChange.Status.CORRECTION_REQUIRED,
                            )
                        ).order_by("-created_at").first()
                        if change is None:
                            change = ProfileChange(
                                registration=registration,
                                user=user,
                                previous_status=registration.status,
                            )
                        change.user = user
                        change.pending_data = {**change.pending_data, **pending_data}
                        changed_by_field = {
                            item["field_name"]: item
                            for item in change.changed_fields
                        }
                        for item in changed_fields:
                            changed_by_field[item["field_name"]] = item
                        change.changed_fields = list(changed_by_field.values())
                        change.record_submission(change.changed_fields)
                        change.save()
                    else:
                        if phone is not None:
                            registration.phone = phone or None
                            registration.save()
                    details = list(changed_fields)
                    transaction.on_commit(
                        lambda registration=registration, details=details: (
                            notify_profile_update(registration, details)
                        )
                    )

        return Response(
            {
                "message": "Account details updated successfully.",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "phone": user.phone,
                    "full_name": user.full_name,
                    "role": user.role,
                }
            },
            status=status.HTTP_200_OK
        )


class DeleteAccountView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.CLIENT:
            return Response(
                {"detail": "Only client accounts can be deactivated."},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = DeleteAccountSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            user = User.objects.select_for_update().filter(
                pk=request.user.pk,
            ).first()
            if user is None:
                return Response(
                    {"detail": "The account is no longer available."},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            if user.role != User.Role.CLIENT:
                return Response(
                    {"detail": "Only client accounts can be deactivated."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if not user.check_password(serializer.validated_data["password"]):
                return Response(
                    {"detail": "The password confirmation is incorrect."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.deactivation_requested = True
            user.deactivation_requested_at = timezone.now()
            user.deactivation_reason = "Account deactivation request submitted."
            user.save(update_fields=[
                "deactivation_requested",
                "deactivation_requested_at",
                "deactivation_reason",
                "updated_at",
            ])
            ProfileLifecycleEvent.objects.create(
                user=user,
                performed_by=user,
                action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REQUESTED,
                reason="Account deactivation request submitted.",
            )

        return Response(
            {
                "detail": (
                    "Your account deactivation request has been submitted. "
                    "Your profile remains active until an administrator approves "
                    "the request."
                )
            },
            status=status.HTTP_200_OK,
        )


class ProfileDeactivationRequestView(APIView):
    permission_classes = [IsAuthenticated, IsClient]

    def post(self, request):
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=request.user.pk)
            if user.deactivation_requested:
                return Response(
                    {"detail": "A deactivation request is already pending.", "status": "PENDING"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not user.is_active:
                return Response(
                    {"detail": "This account is already deactivated."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            registration = Registration.objects.filter(user=user).order_by(
                "-created_at", "-pk"
            ).first()
            if registration is None:
                return Response(
                    {"detail": "No client profile is associated with this account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.deactivation_requested = True
            user.deactivation_requested_at = timezone.now()
            user.deactivation_reason = "Account deactivation request submitted."
            user.save(update_fields=[
                "deactivation_requested",
                "deactivation_requested_at",
                "deactivation_reason",
                "updated_at",
            ])
            ProfileLifecycleEvent.objects.create(
                user=user,
                registration=registration,
                performed_by=user,
                action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REQUESTED,
                new_status="PENDING",
                reason=user.deactivation_reason,
            )

        return Response({
            "message": "Your deactivation request was submitted for admin review.",
            "client_id": user.pk,
            "matrimony_id": registration.matrimony_id,
            "requested_at": user.deactivation_requested_at,
            "status": "PENDING",
        }, status=status.HTTP_201_CREATED)


class ProfileDeactivationStatusView(APIView):
    permission_classes = [IsAuthenticated, IsClient]

    def get(self, request):
        user = request.user
        registration = Registration.objects.filter(user=user).order_by(
            "-created_at", "-pk"
        ).first()
        if user.deactivation_requested:
            return Response({
                "client_id": user.pk,
                "matrimony_id": registration.matrimony_id if registration else None,
                "requested_at": user.deactivation_requested_at,
                "status": "PENDING",
            })

        event = ProfileLifecycleEvent.objects.filter(
            user=user,
            action__in=(
                ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REQUESTED,
                ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REJECTED,
                ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED,
            ),
        ).order_by("-performed_at", "-pk").first()
        event_status = {
            ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REQUESTED: "PENDING",
            ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REJECTED: "REJECTED",
            ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED: "APPROVED",
        }
        return Response({
            "client_id": user.pk,
            "matrimony_id": (
                event.registration.matrimony_id
                if event and event.registration_id
                else registration.matrimony_id if registration else None
            ),
            "requested_at": event.performed_at if event else None,
            "status": event_status.get(event.action, "NONE") if event else "NONE",
        })
