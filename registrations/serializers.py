import hashlib
import re

from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from accounts.models import DUPLICATE_EMAIL_MESSAGE
from memberships.models import Membership
from .models import (
    Registration,
    ProfileView,
    Interest,
    Shortlist,
    ClientPhoto,
    Conversation,
    Message,
    VerificationChallenge,
)
from .phone_utils import (
    DUPLICATE_PHONE_MESSAGE,
    normalize_phone_number,
    registration_phone_exists,
)
from notifications.emailing import (
    notify_admin_new_registration,
)


User = get_user_model()

# These are the required registration fields; profile text and file uploads
# not marked required by the registration flow are intentionally excluded.
PROFILE_COMPLETION_REQUIRED_FIELDS = (
    "full_name",
    "gender",
    "date_of_birth",
    "religion",
    "caste",
    "marital_status",
    "source",
    "education",
    "highest_education",
    "occupation_level",
    "occupation",
    "work_location",
    "working_place",
    "height",
    "father_name",
    "father_occupation",
    "mother_name",
    "mother_occupation",
    "brothers",
    "married_brothers",
    "sisters",
    "married_sisters",
    "financial_level",
    "state",
    "district",
    "house_name",
    "bus_stop",
    "post_office",
    "city",
    "contact_name",
    "relationship",
    "contact_phone",
    "phone",
    "email",
)


def validate_upload(value, image, max_bytes):
    if value is None:
        return value
    if value.size > max_bytes:
        raise serializers.ValidationError("File exceeds the allowed size limit.")
    allowed = (".jpg", ".jpeg", ".png", ".webp") if image else (".pdf", ".jpg", ".jpeg", ".png")
    if not value.name.lower().endswith(allowed):
        raise serializers.ValidationError("Unsupported file type.")
    extension = value.name.lower().rsplit(".", 1)[-1]
    if extension == "pdf":
        if value.read(5) != b"%PDF-":
            raise serializers.ValidationError("The uploaded document is not a valid PDF.")
        value.seek(0)
    else:
        try:
            image_file = Image.open(value)
            image_file.verify()
            value.seek(0)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            raise serializers.ValidationError("The uploaded file is not a valid image.") from None
    return value


def absolute_file_url(request, file_field):
    if not file_field:
        return None
    url = file_field.url
    return request.build_absolute_uri(url) if request else url


# =========================================================
# REGISTRATION SERIALIZER
# =========================================================

class RegistrationSerializer(serializers.ModelSerializer):

    email = serializers.EmailField(
        write_only=True
    )

    phone_country_code = serializers.RegexField(
        r"^\+\d{1,4}$",
        write_only=True,
        required=False,
        default="+91",
    )

    verification_token = serializers.UUIDField(write_only=True)


    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "religion",
            "caste",
            "birth_star",
            "marital_status",
            "height",
            "disability",
            "address",
            "city",
            "district",
            "state",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "phone",
            "alternate_phone",
            "source",
            "about",
            "profile_photo",
            "identity_document",
            "additional_document",
            "phone_country_code",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "bus_stop",
            "post_office",
            "taluk",
            "village",
            "contact_name",
            "relationship",
            "country_code",
            "contact_phone",
            "extra_phone",
            "status",
            "correction_reason",
            "rejection_reason",
            "verified_by",
            "verified_at",
            "published_at",
            "created_at",
            "updated_at",
            "email",
            "verification_token",
        ]

        read_only_fields = [
            "id",
            "matrimony_id",
            "status",
            "correction_reason",
            "rejection_reason",
            "verified_by",
            "verified_at",
            "published_at",
            "created_at",
            "updated_at",
        ]

    def validate_profile_photo(self, value):
        validate_upload(value, image=True, max_bytes=5 * 1024 * 1024)
        return value

    def validate_identity_document(self, value):
        validate_upload(value, image=False, max_bytes=10 * 1024 * 1024)
        return value

    def validate_additional_document(self, value):
        validate_upload(value, image=False, max_bytes=10 * 1024 * 1024)
        return value

    def validate_about_family(self, value):
        words = value.strip().split()
        if len(words) > 150:
            raise serializers.ValidationError(
                "About You & Family must be 150 words or fewer."
            )
        if re.search(r"\d", value):
            raise serializers.ValidationError(
                "Numbers are not allowed in this field. Please enter text only."
            )
        return value

    def validate_about(self, value):
        words = value.strip().split()
        if len(words) > 150:
            raise serializers.ValidationError(
                "About You must be 150 words or fewer."
            )
        if re.search(r"\d", value):
            raise serializers.ValidationError(
                "Numbers are not allowed in this field. Please enter text only."
            )
        return value

    def validate_contact_phone(self, value):
        digits = re.sub(r"\D", "", str(value or ""))
        if digits and len(digits) != 10:
            raise serializers.ValidationError(
                "Contact phone number must contain exactly 10 digits."
            )
        return digits

    def validate_extra_phone(self, value):
        digits = re.sub(r"\D", "", str(value or ""))
        if digits and len(digits) != 10:
            raise serializers.ValidationError(
                "Additional phone number must contain exactly 10 digits."
            )
        return digits

    def validate_email(self, value):
        value = value.strip().lower()
        matching_users = User.objects.matching_email(value)
        if self.instance and self.instance.user_id:
            matching_users = matching_users.exclude(pk=self.instance.user_id)
        if matching_users.exists():
            raise serializers.ValidationError(
                DUPLICATE_EMAIL_MESSAGE
            )
        return value

    def validate_phone(self, value):
        phone_country_code = str(
            self.initial_data.get("phone_country_code", "+91")
        ).strip()
        value = normalize_phone_number(value, phone_country_code)
        if value and registration_phone_exists(
            value,
            phone_country_code,
            exclude_registration_id=self.instance.pk if self.instance else None,
        ):
            raise serializers.ValidationError(DUPLICATE_PHONE_MESSAGE)
        return value or None

    def validate(self, attrs):
        phone = attrs.get("phone")
        if not phone and not (
            self.instance and self.context.get("admin_edit")
        ):
            raise serializers.ValidationError(
                {"phone": "A mobile number is required."}
            )
        return attrs

    def create(self, validated_data):
        email = validated_data.pop("email").strip().lower()
        verification_token = validated_data.pop("verification_token")
        phone_country_code = validated_data.pop("phone_country_code", "+91")
        try:
            with transaction.atomic():
                try:
                    challenge = VerificationChallenge.objects.select_for_update().get(
                        pk=verification_token
                    )
                except VerificationChallenge.DoesNotExist:
                    raise serializers.ValidationError(
                        {"verification_token": "The verification request was not found."}
                    ) from None

                now = timezone.now()
                if (
                    challenge.consumed_at
                    or challenge.expires_at <= now
                ):
                    raise serializers.ValidationError({
                        "verification_token": (
                            "Email verification expired before registration was "
                            "submitted. Verify your email again."
                        )
                    })
                if not challenge.email_verified:
                    raise serializers.ValidationError({
                        "verification_token": (
                            "Verify the submitted email address before completing "
                            "registration."
                        )
                    })
                if not challenge.phone_verified:
                    raise serializers.ValidationError({
                        "verification_token": (
                            "Verify the submitted mobile number before completing "
                            "registration."
                        )
                    })
                if challenge.email.lower() != email:
                    raise serializers.ValidationError({
                        "verification_token": (
                            "The submitted email does not match the verified email."
                        )
                    })
                if challenge.phone != validated_data.get("phone"):
                    raise serializers.ValidationError({
                        "verification_token": (
                            "The submitted mobile number does not match the "
                            "verification request."
                        )
                    })
                if challenge.phone_country_code != phone_country_code:
                    raise serializers.ValidationError({
                        "verification_token": (
                            "The submitted mobile country code does not match the "
                            "verification request."
                        )
                    })

                user = User.objects.create_user(
                    email=email,
                    password=None,
                    full_name=validated_data.get("full_name", ""),
                    role=User.Role.CLIENT,
                )
                registration = Registration.objects.create(
                    user=user,
                    phone_country_code=phone_country_code,
                    phone_verified=challenge.phone_verified,
                    email_verified=challenge.email_verified,
                    **validated_data,
                )
                challenge.consumed_at = now
                challenge.save(update_fields=["consumed_at"])
                transaction.on_commit(
                    lambda registration=registration: (
                        notify_admin_new_registration(registration),
                    )
                )
                return registration
        except IntegrityError:
            if User.objects.matching_email(email).exists():
                raise serializers.ValidationError({"email": DUPLICATE_EMAIL_MESSAGE}) from None
            phone = validated_data.get("phone")
            if phone and registration_phone_exists(phone, phone_country_code):
                raise serializers.ValidationError(
                    {"phone": DUPLICATE_PHONE_MESSAGE}
                ) from None
            raise


# =========================================================
# PUBLIC PROFILE SERIALIZER
# =========================================================

class PublicProfileSerializer(serializers.ModelSerializer):

    age = serializers.SerializerMethodField()
    is_own_profile = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()
    approved_photo_urls = serializers.SerializerMethodField()
    horoscope_available = serializers.SerializerMethodField()
    horoscope_url = serializers.SerializerMethodField()
    membership_tier = serializers.SerializerMethodField()
    is_highlighted = serializers.SerializerMethodField()
    has_premium_badge = serializers.SerializerMethodField()

    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "age",
            "religion",
            "caste",
            "birth_star",
            "marital_status",
            "height",
            "disability",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "city",
            "district",
            "state",
            "about",
            "profile_photo_url",
            "approved_photo_urls",
            "is_own_profile",
            "horoscope_available",
            "horoscope_url",
            "membership_tier",
            "is_highlighted",
            "has_premium_badge",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "status",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - obj.date_of_birth.year
            - ((today.month, today.day) < (obj.date_of_birth.month, obj.date_of_birth.day))
        )

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        photo = obj.get_featured_profile_photo()
        if photo:
            url = photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    def get_approved_photo_urls(self, obj):
        request = self.context.get("request")
        approved = list(
            obj.photos.filter(
                status=ClientPhoto.Status.APPROVED,
                photo__isnull=False,
            ).exclude(photo="").order_by("-is_main", "slot_index")[:4]
        )
        urls = [photo.photo.url for photo in approved]
        if not urls and obj.profile_photo:
            # Retain the legacy main photo for profiles without gallery slots.
            urls.append(obj.profile_photo.url)
        if request:
            return [request.build_absolute_uri(url) for url in urls]
        return urls

    def _viewer_has_horoscope_access(self):
        if hasattr(self, "_cached_viewer_horoscope_access"):
            return self._cached_viewer_horoscope_access
        request = self.context.get("request")
        allowed = False
        if request and getattr(request, "user", None) and request.user.is_authenticated:
            from memberships.services import user_has_feature

            allowed = user_has_feature(request.user, "horoscope_access")
        self._cached_viewer_horoscope_access = allowed
        return allowed

    def _owner_active_membership(self, obj):
        cache = getattr(self, "_owner_membership_cache", None)
        if cache is None:
            cache = {}
            self._owner_membership_cache = cache
        if obj.user_id not in cache:
            from memberships.services import get_active_membership

            cache[obj.user_id] = get_active_membership(obj.user)
        return cache[obj.user_id]

    def get_horoscope_available(self, obj):
        return bool(obj.horoscope_file)

    def get_is_own_profile(self, obj):
        request = self.context.get("request")
        return bool(
            request
            and getattr(request, "user", None)
            and request.user.is_authenticated
            and getattr(request.user, "role", None) == "CLIENT"
            and obj.user_id == request.user.pk
        )

    def get_horoscope_url(self, obj):
        if not obj.horoscope_file:
            return None
        request = self.context.get("request")
        if not request or not getattr(request, "user", None) or not request.user.is_authenticated:
            return None
        if getattr(request.user, "role", None) != "CLIENT":
            return None
        is_owner = obj.user_id == request.user.pk
        if not is_owner and not self._viewer_has_horoscope_access():
            return None
        path = f"/api/memberships/profiles/{obj.pk}/horoscope/"
        return request.build_absolute_uri(path)

    def get_membership_tier(self, obj):
        membership = self._owner_active_membership(obj)
        return membership.plan if membership else None

    def get_is_highlighted(self, obj):
        membership = self._owner_active_membership(obj)
        return bool(membership and membership.highlight_profile)

    def get_has_premium_badge(self, obj):
        membership = self._owner_active_membership(obj)
        return bool(
            membership
            and membership.plan == Membership.Plan.DIAMOND
            and membership.premium_badge
        )


class FeaturedProfileSerializer(PublicProfileSerializer):
    blurred_photo_url = serializers.SerializerMethodField()
    birth_star = serializers.CharField(read_only=True, allow_blank=True)

    class Meta(PublicProfileSerializer.Meta):
        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "age",
            "birth_star",
            "occupation",
            "occupation_level",
            "caste",
            "district",
            "place",
            "city",
            "state",
            "blurred_photo_url",
            "membership_tier",
            "is_highlighted",
            "has_premium_badge",
        ]

    def get_blurred_photo_url(self, obj):
        profile_photo = obj.get_featured_profile_photo()
        if not profile_photo:
            return None
        request = self.context.get("request")
        photo_updated_at = profile_photo.instance.updated_at.isoformat()
        photo_version = hashlib.sha256(
            f"{profile_photo.name}:{photo_updated_at}".encode()
        ).hexdigest()[:12]
        path = f"/api/registrations/guest-photo/{obj.pk}/?v={photo_version}"
        return request.build_absolute_uri(path) if request else path


# =========================================================
# GUEST PROFILE SERIALIZER  (limited, blurred photo)
# =========================================================

class GuestProfileSerializer(serializers.ModelSerializer):
    age = serializers.SerializerMethodField()
    blurred_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Registration
        fields = [
            "id",
            "full_name",
            "gender",
            "age",
            "education",
            "education_level",
            "birth_star",
            "blurred_photo_url",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - obj.date_of_birth.year
            - ((today.month, today.day) < (obj.date_of_birth.month, obj.date_of_birth.day))
        )

    def get_blurred_photo_url(self, obj):
        if not obj.profile_photo:
            return None
        request = self.context.get("request")
        path = f"/api/registrations/guest-photo/{obj.pk}/"
        return request.build_absolute_uri(path) if request else path


# =========================================================
# CLIENT PROFILE SERIALIZER
# =========================================================

class ClientProfileSerializer(serializers.ModelSerializer):

    email = serializers.SerializerMethodField()
    phone_verified = serializers.BooleanField(read_only=True)
    email_verified = serializers.BooleanField(read_only=True)
    contacts_remaining = serializers.SerializerMethodField()
    membership = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    profile_completion = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()
    horoscope_file_url = serializers.SerializerMethodField()
    identity_document_url = serializers.SerializerMethodField()
    additional_document_url = serializers.SerializerMethodField()
    pending_data = serializers.SerializerMethodField()
    pending_profile_photo_url = serializers.SerializerMethodField()
    profile_photo_missing = serializers.SerializerMethodField()
    pending_identity_document_url = serializers.SerializerMethodField()
    pending_additional_document_url = serializers.SerializerMethodField()
    pending_horoscope_file_url = serializers.SerializerMethodField()
    changed_fields = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    profile_change_status = serializers.SerializerMethodField()
    profile_change_rejection_reason = serializers.SerializerMethodField()
    profile_change_correction_message = serializers.SerializerMethodField()

    def validate_profile_photo(self, value):
        return validate_upload(value, image=True, max_bytes=2 * 1024 * 1024)

    def validate_identity_document(self, value):
        return validate_upload(value, image=False, max_bytes=10 * 1024 * 1024)

    def validate_additional_document(self, value):
        return validate_upload(value, image=False, max_bytes=10 * 1024 * 1024)

    def validate_alternate_phone(self, value):
        if value and not str(value).isdigit():
            raise serializers.ValidationError("Alternate Phone must contain digits only.")
        if value and len(str(value)) != 10:
            raise serializers.ValidationError("Alternate Phone must contain exactly 10 digits.")
        return value

    def validate_contact_phone(self, value):
        if value and not str(value).isdigit():
            raise serializers.ValidationError("Contact Person Phone must contain digits only.")
        if value and len(str(value)) != 10:
            raise serializers.ValidationError("Contact Person Phone must contain exactly 10 digits.")
        return value

    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "age",
            "profile_completion",
            "religion",
            "caste",
            "birth_star",
            "marital_status",
            "height",
            "disability",
            "address",
            "city",
            "district",
            "state",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "phone",
            "phone_verified",
            "alternate_phone",
            "source",
            "about",
            "profile_photo",
            "profile_photo_url",
            "horoscope_file_url",
            "identity_document",
            "identity_document_url",
            "additional_document",
            "additional_document_url",
            "pending_data",
            "pending_profile_photo_url",
            "profile_photo_missing",
            "pending_identity_document_url",
            "pending_additional_document_url",
            "pending_horoscope_file_url",
            "changed_fields",
            "profile_change_status",
            "profile_change_rejection_reason",
            "profile_change_correction_message",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "bus_stop",
            "post_office",
            "taluk",
            "village",
            "contact_name",
            "relationship",
            "country_code",
            "contact_phone",
            "extra_phone",
            "email",
            "email_verified",
            "contacts_remaining",
            "membership",
            "status",
            "correction_reason",
            "rejection_reason",
            "created_at",
            "updated_at",
            "published_at",
        ]

        read_only_fields = [
            "id",
            "matrimony_id",
            "age",
            "profile_completion",
            "contacts_remaining",
            "membership",
            "profile_photo_url",
            "horoscope_file_url",
            "identity_document_url",
            "additional_document_url",
            "pending_data",
            "pending_profile_photo_url",
            "profile_photo_missing",
            "pending_identity_document_url",
            "pending_additional_document_url",
            "pending_horoscope_file_url",
            "changed_fields",
            "status",
            "correction_reason",
            "rejection_reason",
            "created_at",
            "updated_at",
            "published_at",
            "phone",
            "email",
            "phone_verified",
            "email_verified",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - obj.date_of_birth.year
            - ((today.month, today.day) < (obj.date_of_birth.month, obj.date_of_birth.day))
        )

    def get_profile_completion(self, obj):
        change = self._pending_change(obj)
        pending_data = change.pending_data if change else {}
        completed = 0

        for field in PROFILE_COMPLETION_REQUIRED_FIELDS:
            value = (
                pending_data.get(field, obj.user.email)
                if field == "email"
                else pending_data.get(field, getattr(obj, field, None))
            )
            if value is not None and (not isinstance(value, str) or value.strip()):
                completed += 1

        return round(completed / len(PROFILE_COMPLETION_REQUIRED_FIELDS) * 100)

    def get_contacts_remaining(self, obj):
        from memberships.services import get_remaining_contacts

        return get_remaining_contacts(obj.user)

    def get_membership(self, obj):
        from memberships.services import get_membership_status_payload

        return get_membership_status_payload(obj.user)

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.profile_photo:
            if obj.profile_photo.storage.exists(obj.profile_photo.name):
                url = obj.profile_photo.url
                if request:
                    return request.build_absolute_uri(url)
                return url

        # Show a replacement privately while the missing published image is
        # under review. Keep any existing published image visible until approval.
        change = self._pending_change(obj)
        if change and change.pending_profile_photo:
            pending_photo = change.pending_profile_photo
            if pending_photo.storage.exists(pending_photo.name):
                path = f"/api/registrations/pending-files/profile-photo/{change.pk}/"
                return request.build_absolute_uri(path) if request else path
        return None

    def get_horoscope_file_url(self, obj):
        if not obj.horoscope_file:
            return None
        request = self.context.get("request")
        path = "/api/registrations/my-profile/horoscope/"
        return request.build_absolute_uri(path) if request else path

    def get_identity_document_url(self, obj):
        return self._client_file_url(obj, "client-identity-document")

    def get_additional_document_url(self, obj):
        return self._client_file_url(obj, "client-additional-document")

    def get_email(self, obj):
        return obj.user.email or ""

    def validate_about(self, value):
        words = value.strip().split()
        if len(words) > 150:
            raise serializers.ValidationError("About You must be 150 words or fewer.")
        if re.search(r"\d", value):
            raise serializers.ValidationError(
                "Numbers are not allowed in this field. Please enter text only."
            )
        return value

    def validate_about_family(self, value):
        words = value.strip().split()
        if len(words) > 150:
            raise serializers.ValidationError(
                "About You & Family must be 150 words or fewer."
            )
        if re.search(r"\d", value):
            raise serializers.ValidationError(
                "Numbers are not allowed in this field. Please enter text only."
            )
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["email"] = instance.user.email
        return data

    def _client_file_url(self, obj, kind):
        request = self.context.get("request")
        if not getattr(obj, "identity_document" if "identity" in kind else "additional_document"):
            return None
        path = f"/api/registrations/pending-files/{kind}/{obj.pk}/"
        return request.build_absolute_uri(path) if request else path

    def _pending_change(self, obj):
        return obj.profile_changes.filter(
            status__in=("PENDING_REVIEW", "CORRECTION_REQUIRED", "REJECTED")
        ).first()

    def _latest_change(self, obj):
        return obj.profile_changes.exclude(
            status="CANCELLED"
        ).first()

    def get_pending_data(self, obj):
        change = self._pending_change(obj)
        return change.pending_data if change else {}

    def get_pending_profile_photo_url(self, obj):
        change = self._pending_change(obj)
        if not change or not change.pending_profile_photo:
            return None
        request = self.context.get("request")
        path = f"/api/registrations/pending-files/profile-photo/{change.pk}/"
        return request.build_absolute_uri(path) if request else path

    def get_profile_photo_missing(self, obj):
        change = self._pending_change(obj)
        photo = (
            change.pending_profile_photo
            if change and change.pending_profile_photo
            else obj.profile_photo
        )
        return bool(photo and not photo.storage.exists(photo.name))

    def _pending_file_url(self, obj, field):
        change = self._pending_change(obj)
        if not change or not getattr(change, f"pending_{field}"):
            return None
        request = self.context.get("request")
        path = f"/api/registrations/pending-files/{field.replace('_', '-')}/{change.pk}/"
        return request.build_absolute_uri(path) if request else path

    def get_pending_identity_document_url(self, obj):
        return self._pending_file_url(obj, "identity_document")

    def get_pending_additional_document_url(self, obj):
        return self._pending_file_url(obj, "additional_document")

    def get_pending_horoscope_file_url(self, obj):
        change = self._pending_change(obj)
        if not change or not change.pending_horoscope_file:
            return None
        request = self.context.get("request")
        path = f"/api/registrations/pending-files/horoscope-file/{change.pk}/"
        return request.build_absolute_uri(path) if request else path

    def get_changed_fields(self, obj):
        change = self._pending_change(obj)
        if not change:
            return []

        request = self.context.get("request")

        def absolute(url):
            return request.build_absolute_uri(url) if request and url else url

        def saved_file_url(file_field):
            if not file_field or not file_field.storage.exists(file_field.name):
                return None
            return absolute(file_field.url)

        result = []
        for item in change.changed_fields:
            delta = dict(item)
            field_name = delta.get("field_name")
            old_url = None
            new_url = None

            if field_name == "profile_photo":
                old_url = saved_file_url(obj.profile_photo)
                new_url = self.get_pending_profile_photo_url(obj)
            elif field_name in ("identity_document", "additional_document"):
                old_url = self._client_file_url(obj, f"client-{field_name.replace('_', '-')}")
                new_url = self._pending_file_url(obj, field_name)
            elif field_name == "horoscope_file":
                old_url = absolute("/api/registrations/my-profile/horoscope/") if obj.horoscope_file else None
                new_url = (
                    self.get_pending_horoscope_file_url(obj)
                    if change.pending_horoscope_file
                    else None
                )
            elif field_name == "gallery_photo":
                photo = obj.photos.filter(slot_index=delta.get("slot_index")).first()
                old_url = saved_file_url(photo.photo) if photo else None
                new_url = absolute(
                    f"/api/registrations/pending-files/gallery-photo/{photo.pk}/"
                ) if photo and photo.pending_photo else None

            if old_url or new_url:
                delta["old_value_url"] = old_url
                delta["new_value_url"] = new_url
            result.append(delta)
        return result

    def get_status(self, obj):
        return obj.status

    def get_profile_change_status(self, obj):
        change = self._latest_change(obj)
        return change.status if change else None

    def get_profile_change_rejection_reason(self, obj):
        change = self._latest_change(obj)
        return change.rejection_reason if change else None

    def get_profile_change_correction_message(self, obj):
        change = self._latest_change(obj)
        return change.correction_message if change else None


# =========================================================
# PROFILE VIEW SERIALIZER
# =========================================================

class ProfileViewSerializer(serializers.ModelSerializer):

    profile_name = serializers.CharField(
        source="viewed_profile.full_name",
        read_only=True
    )

    matrimony_id = serializers.CharField(
        source="viewed_profile.matrimony_id",
        read_only=True
    )

    city = serializers.CharField(
        source="viewed_profile.city",
        read_only=True
    )

    district = serializers.CharField(
        source="viewed_profile.district",
        read_only=True
    )

    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ProfileView

        fields = [
            "id",
            "profile_name",
            "matrimony_id",
            "city",
            "district",
            "profile_photo_url",
            "viewed_at",
        ]

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.viewed_profile and obj.viewed_profile.profile_photo:
            url = obj.viewed_profile.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# INTEREST SERIALIZER
# =========================================================

class InterestSerializer(serializers.ModelSerializer):

    profile_id = serializers.SerializerMethodField()
    profile_name = serializers.SerializerMethodField()
    matrimony_id = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Interest

        fields = [
            "id",
            "profile_id",
            "profile_name",
            "matrimony_id",
            "age",
            "city",
            "profile_photo_url",
            "status",
            "is_read",
            "created_at",
        ]
        read_only_fields = ["is_read"]

    def get_registration(self, user):
        return user.registrations.order_by("-created_at").first()

    def get_target_registration(self, obj):
        request = self.context.get("request")
        if request and obj.sender == request.user:
            return self.get_registration(obj.receiver)
        else:
            return self.get_registration(obj.sender)

    def get_profile_id(self, obj):
        reg = self.get_target_registration(obj)
        return reg.id if reg else None

    def get_profile_name(self, obj):
        reg = self.get_target_registration(obj)
        return reg.full_name if reg else None

    def get_matrimony_id(self, obj):
        reg = self.get_target_registration(obj)
        return reg.matrimony_id if reg else None

    def get_age(self, obj):
        from datetime import date
        reg = self.get_target_registration(obj)
        if reg and reg.date_of_birth:
            today = date.today()
            dob = reg.date_of_birth
            return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return None

    def get_city(self, obj):
        reg = self.get_target_registration(obj)
        return reg.city if reg else None

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        reg = self.get_target_registration(obj)
        if reg and reg.profile_photo:
            url = reg.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# SHORTLIST SERIALIZER
# =========================================================

class ShortlistSerializer(serializers.ModelSerializer):

    profile_id = serializers.IntegerField(
        source="profile.id",
        read_only=True
    )

    profile_name = serializers.CharField(
        source="profile.full_name",
        read_only=True
    )

    matrimony_id = serializers.CharField(
        source="profile.matrimony_id",
        read_only=True
    )

    age = serializers.SerializerMethodField()

    city = serializers.CharField(
        source="profile.city",
        read_only=True
    )

    district = serializers.CharField(
        source="profile.district",
        read_only=True
    )

    education = serializers.CharField(
        source="profile.education",
        read_only=True
    )

    occupation = serializers.CharField(
        source="profile.occupation",
        read_only=True
    )

    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Shortlist

        fields = [
            "id",
            "profile_id",
            "profile_name",
            "matrimony_id",
            "age",
            "city",
            "district",
            "education",
            "occupation",
            "profile_photo_url",
            "created_at",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.profile or not obj.profile.date_of_birth:
            return None
        today = date.today()
        dob = obj.profile.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.profile and obj.profile.profile_photo:
            url = obj.profile.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# CLIENT PHOTO SERIALIZER
# =========================================================

class ClientPhotoSerializer(serializers.ModelSerializer):

    photo_url = serializers.SerializerMethodField()
    pending_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ClientPhoto
        fields = [
            "id",
            "slot_index",
            "is_main",
            "status",
            "rejection_reason",
            "pending_delete",
            "photo_url",
            "pending_photo_url",
            "created_at",
            "updated_at",
        ]

    def get_photo_url(self, obj):
        request = self.context.get("request")
        if obj.photo:
            url = obj.photo.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_pending_photo_url(self, obj):
        request = self.context.get("request")
        if obj.pending_photo:
            path = f"/api/registrations/pending-files/gallery-photo/{obj.pk}/"
            return request.build_absolute_uri(path) if request else path
        return None


# =========================================================
# CONVERSATION & MESSAGE SERIALIZERS
# =========================================================

class MessageSerializer(serializers.ModelSerializer):

    sender_name = serializers.CharField(
        source="sender.full_name",
        read_only=True
    )
    is_me = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "conversation",
            "sender",
            "sender_name",
            "content",
            "is_read",
            "is_me",
            "created_at",
        ]

    def get_is_me(self, obj):
        request = self.context.get("request")
        if request and request.user:
            return obj.sender == request.user
        return False


class ConversationSerializer(serializers.ModelSerializer):

    other_participant = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "other_participant",
            "last_message",
            "unread_count",
            "created_at",
            "updated_at",
        ]

    def get_other_participant(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        other_user = obj.participant2 if user == obj.participant1 else obj.participant1

        reg = getattr(other_user, "registrations", None)
        registration = reg.order_by("-created_at").first() if reg else None

        photo_url = None
        if registration and registration.profile_photo:
            url = registration.profile_photo.url
            photo_url = request.build_absolute_uri(url) if request else url

        return {
            "id": other_user.id,
            "full_name": registration.full_name if registration else other_user.full_name,
            "matrimony_id": registration.matrimony_id if registration else None,
            "profile_id": registration.id if registration else None,
            "photo_url": photo_url,
        }

    def get_last_message(self, obj):
        last_msg = obj.messages.order_by("-created_at").first()
        if last_msg:
            return {
                "id": last_msg.id,
                "content": last_msg.content,
                "sender_id": last_msg.sender_id,
                "created_at": last_msg.created_at,
            }
        return None

    def get_unread_count(self, obj):
        request = self.context.get("request")
        if request and request.user:
            return obj.messages.filter(is_read=False).exclude(sender=request.user).count()
        return 0