from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models.functions import Trim

from .models import User
from adminpanel.models import ProfileChange, ProfileVerification
from registrations.models import Registration


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class PasswordResetConfirmSerializer(serializers.Serializer):
    new_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        max_length=128,
    )

    def validate_new_password(self, value):
        try:
            validate_password(value, user=self.context["user"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        username = attrs.get("username", "").strip()
        password = attrs.get("password")

        # ==========================================
        # FIND USER USING USERNAME, EMAIL, OR MATRIMONY ID
        # ==========================================
        user = User.objects.filter(username__iexact=username).first()

        if not user:
            user = User.objects.matching_email(username).first()

        if not user:
            registration = (
                Registration.objects.select_related("user")
                .annotate(normalized_matrimony_id=Trim("matrimony_id"))
                .filter(normalized_matrimony_id__iexact=username)
                .first()
            )
            if registration:
                user = registration.user

        if not user:
            raise serializers.ValidationError({
                "detail": "Invalid email, Matrimony ID, or password."
            })

        # ==========================================
        # PASSWORD CHECK
        # ==========================================
        if not user.check_password(password):
            raise serializers.ValidationError({
                "detail": "Invalid email, Matrimony ID, or password."
            })

        # ==========================================
        # ACCOUNT ACTIVE CHECK
        # ==========================================
        if not user.is_active:
            raise serializers.ValidationError({
                "detail": "This account is inactive."
            })

        # ==========================================
        # CLIENT VERIFICATION CHECK
        # ==========================================
        if user.role == User.Role.CLIENT:
            registration = Registration.objects.filter(
                user=user
            ).order_by("-created_at").first()
            pending_profile_change = (
                ProfileChange.objects.filter(
                    user=user,
                    status__in=(
                        ProfileChange.Status.PENDING_REVIEW,
                        ProfileChange.Status.CORRECTION_REQUIRED,
                    ),
                )
                .order_by("-created_at")
                .first()
            )
            registration_is_approved = bool(
                registration
                and registration.status in (
                    Registration.Status.APPROVED,
                    Registration.Status.PUBLISHED,
                )
            )
            edit_review_is_blocking_only = bool(
                pending_profile_change
                and pending_profile_change.previous_status in (
                    Registration.Status.APPROVED,
                    Registration.Status.PUBLISHED,
                )
            )

            if not registration_is_approved:
                verification = ProfileVerification.objects.filter(
                    client=user
                ).order_by("-submitted_at").first()

                # No verification record
                if not verification:
                    raise serializers.ValidationError({
                        "detail": "Your registration has not been submitted for verification yet."
                    })

                # Pending
                if verification.status == ProfileVerification.Status.PENDING:
                    raise serializers.ValidationError({
                        "detail": "Your registration is currently pending admin approval. Please wait until your profile is approved."
                    })

                # Under review
                if verification.status == ProfileVerification.Status.UNDER_REVIEW:
                    if not edit_review_is_blocking_only:
                        raise serializers.ValidationError({
                            "detail": "Your profile is currently under review by our admin team. Please wait for approval."
                        })

                # Correction required
                if verification.status == ProfileVerification.Status.CORRECTION_REQUIRED:
                    raise serializers.ValidationError({
                        "detail": "Correction is required in your profile. Please contact our support team."
                    })

                # Rejected
                if verification.status == ProfileVerification.Status.REJECTED:
                    raise serializers.ValidationError({
                        "detail": "Your registration has been rejected. Please contact our support team."
                    })

                # Only approved registrations are allowed to log in. A pending
                # profile change must not grant access to an unapproved account.
                if (
                    verification.status != ProfileVerification.Status.APPROVED
                    and not (
                        verification.status == ProfileVerification.Status.UNDER_REVIEW
                        and edit_review_is_blocking_only
                    )
                ):
                    raise serializers.ValidationError({
                        "detail": "Your profile has not been approved yet."
                    })

        # ==========================================
        # LOGIN ALLOWED
        # ==========================================
        attrs["user"] = user

        return attrs


class DeleteAccountSerializer(serializers.Serializer):
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        allow_blank=False,
    )


class RefreshTokenLogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        allow_blank=False,
    )
