from datetime import date, timedelta
from functools import lru_cache
import json
import logging
import mimetypes
from pathlib import Path
import re
import secrets
from io import BytesIO
from django.http import FileResponse
from PIL import Image, ImageFilter, UnidentifiedImageError

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Case, IntegerField, Max, Prefetch, Q, Value, When
from django.db.models.functions import Coalesce
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import DUPLICATE_EMAIL_MESSAGE
from accounts.permissions import IsAdmin
from rest_framework import generics, status
from rest_framework.permissions import (
    AllowAny,
    IsAdminUser,
    IsAuthenticated,
)
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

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
from .sms_notifications import send_interest_received_sms
from notifications.emailing import notify_client_interest_received

from .serializers import (
    RegistrationSerializer,
    FeaturedProfileSerializer,
    GuestProfileSerializer,
    PublicProfileSerializer,
    ClientProfileSerializer,
    ProfileViewSerializer,
    InterestSerializer,
    ShortlistSerializer,
    ClientPhotoSerializer,
    ConversationSerializer,
    MessageSerializer,
)
from adminpanel.models import ProfileChange, ProfileVerification
from notifications.emailing import notify_client_interest_accepted, notify_profile_update
from .verification import (
    VerificationDeliveryError,
    send_email_otp,
    send_mobile_otp,
)
from .services import publish_registration
from .phone_utils import (
    DUPLICATE_PHONE_MESSAGE,
    normalize_phone_number,
    registration_phone_exists,
)


logger = logging.getLogger(__name__)

LOCATION_NAME_ALIASES = {
    "state": {
        "odisha": ("Orissa",),
        "uttarakhand": ("Uttaranchal",),
        "puducherry": ("Pondicherry",),
        "andaman and nicobar islands": ("Andaman & Nicobar Islands",),
        "dadra and nagar haveli and daman and diu": (
            "Dadra and Nagar Haveli",
            "Daman and Diu",
        ),
        "jammu and kashmir": ("Jammu & Kashmir",),
    },
    "district": {
        "kozhikode": ("Calicut",),
        "alappuzha": ("Alleppey",),
        "thiruvananthapuram": ("Trivandrum",),
        "thrissur": ("Trichur",),
        "kannur": ("Cannanore",),
        "kasaragod": ("Kasargod",),
        "ananthapuramu": ("Anantapur",),
        "dr. b.r. ambedkar konaseema": ("Konaseema",),
        "sri potti sriramulu nellore": ("Spsr Nellore",),
        "y.s.r. kadapa": ("Y.S.R.", "Kadapa"),
        "visakhapatnam": ("Visakhapatanam",),
        "sribhumi": ("Karimganj",),
        "balodabazar-bhatapara": ("Baloda Bazar",),
        "balrampur-ramanujganj": ("Balrampur",),
        "dakshin bastar dantewada": ("Dantewada",),
        "gaurela-pendra-marwahi": ("Gaurella Pendra Marwahi",),
        "kabeerdham": ("Kabirdham",),
        "uttar bastar kanker": ("Kanker",),
        "charkhi dadri": ("Charki Dadri",),
        "ahmedabad": ("Ahmadabad",),
        "dahod": ("Dohad",),
        "dangs": ("Dang",),
        "bagalkote": ("Bagalkot",),
        "bengaluru south": ("Ramanagara",),
        "chamarajanagar": ("Chamarajanagara",),
        "davanagere": ("Davangere",),
        "vijayanagara": ("Vijaynagar",),
        "lahaul and spiti": ("Lahul and Spiti",),
        "siaha": ("Saiha",),
        "ahilyanagar": ("Ahmednagar",),
        "chhatrapati sambhajinagar": ("Aurangabad",),
        "dharashiv": ("Osmanabad",),
        "puducherry": ("Pondicherry",),
        "ferozepur": ("Firozepur",),
        "khandwa (east nimar)": ("East Nimar",),
        "khargone (west nimar)": ("Khargone",),
        "narmadapuram": ("Hoshangabad",),
        "narsimhapur": ("Narsinghpur",),
        "anugola": ("Anugul",),
        "baragada": ("Bargarh",),
        "debagada": ("Deogarh",),
        "kataka": ("Cuttack",),
        "kandhamala": ("Kandhamal",),
        "kendrapada": ("Kendrapara",),
        "nayagada": ("Nayagarh",),
        "subarnapur": ("Sonepur",),
        "sundaragada": ("Sundargarh",),
        "gangtok": ("East District",),
        "mangan": ("North District",),
        "namchi": ("South District",),
        "gyalshing": ("West District",),
        "kancheepuram": ("Kanchipuram",),
        "thoothukkudi": ("Tuticorin",),
        "viluppuram": ("Villupuram",),
        "dakshin dinajpur": ("Dinajpur Dakshin",),
        "north 24 parganas": ("24 Paraganas North",),
        "south 24 parganas": ("24 Paraganas South",),
        "malda": ("Maldah",),
        "paschim medinipur": ("Medinipur West",),
        "purba medinipur": ("Medinipur East",),
        "uttar dinajpur": ("Dinajpur Uttar",),
        "mahrajganj": ("Maharajganj",),
        "sant kabir nagar": ("Sant Kabeer Nagar",),
        "shrawasti": ("Shravasti",),
        "nicobars": ("Nicobar",),
        "south andamans": ("South Andaman",),
        "lakshadweep district": ("Lakshadweep",),
        "udham singh nagar": ("Udam Singh Nagar",),
    },
    "city": {
        "kozhikode": ("Calicut",),
        "koyilandy": ("Koyilandi", "Quilandy"),
        "vadakara": ("Vatakara",),
        "balussery": ("Balusseri",),
        "thamarassery": ("Thamarasseri", "Tamarasseri"),
        "perambra": ("Perampra",),
        "mukkam": ("Mokkam",),
        "koduvally": ("Kotuvalli",),
        "bengaluru": ("Bangalore",),
        "mumbai": ("Bombay",),
        "chennai": ("Madras",),
        "kochi": ("Cochin",),
    },
}


def _location_key(value):
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _location_variants(field, value):
    value = value.strip()
    value_key = _location_key(value)
    for canonical, aliases in LOCATION_NAME_ALIASES.get(field, {}).items():
        alias_keys = {_location_key(alias) for alias in aliases}
        if value_key == _location_key(canonical) or value_key in alias_keys:
            return (canonical, *aliases)
    return (value,)


def _query_filter_values(params, key):
    values = []
    for raw_value in params.getlist(key):
        values.extend(
            value.strip()
            for value in raw_value.split(",")
            if value.strip()
        )
    return tuple(dict.fromkeys(values))


def _filter_locations(queryset, field, values):
    condition = Q()
    for value in values:
        for variant in _location_variants(field, value):
            condition |= Q(**{f"{field}__iexact": variant})
    return queryset.filter(condition)


def _filter_location(queryset, field, value):
    return _filter_locations(queryset, field, (value,))


@lru_cache(maxsize=1)
def _load_indian_locations():
    dataset_path = Path(__file__).parent / "data" / "indian_locations.json"
    with dataset_path.open(encoding="utf-8") as dataset_file:
        return json.load(dataset_file)["locations"]


class IsClientUser(IsAuthenticated):
    def has_permission(self, request, view):
        return (
            super().has_permission(request, view)
            and getattr(request.user, "role", None) == "CLIENT"
        )


def _changed_profile_fields(registration, values):
    changed = []
    for field, value in values.items():
        old_value = getattr(registration, field, None)
        if hasattr(value, "name"):
            value = value.name
        if hasattr(old_value, "name"):
            old_value = old_value.name
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        if hasattr(old_value, "isoformat"):
            old_value = old_value.isoformat()
        if old_value != value:
            changed.append({"field_name": field, "old_value": old_value, "new_value": value})
    return changed


def _active_profile_change(registration, user):
    change = registration.profile_changes.filter(
        status__in=(
            ProfileChange.Status.PENDING_REVIEW,
            ProfileChange.Status.CORRECTION_REQUIRED,
        )
    ).order_by("-created_at").first()
    if change:
        return change
    return ProfileChange(
        registration=registration,
        user=user,
        previous_status=registration.status,
    )


def _profile_change_deltas(registration, change):
    changed = []
    for field, value in change.pending_data.items():
        old_value = (
            registration.user.email
            if field == "email"
            else getattr(registration, field, None)
        )
        if hasattr(old_value, "isoformat"):
            old_value = old_value.isoformat()
        changed.append({
            "field_name": field,
            "old_value": old_value,
            "new_value": value,
        })

    for field in (
        "profile_photo",
        "identity_document",
        "additional_document",
        "horoscope_file",
    ):
        pending_file = getattr(change, f"pending_{field}")
        if pending_file:
            old_file = getattr(registration, field)
            changed.append({
                "field_name": field,
                "old_value": old_file.name if old_file else None,
                "new_value": pending_file.name,
            })
    if change.pending_horoscope_delete:
        old_file = registration.horoscope_file
        changed.append({
            "field_name": "horoscope_file",
            "old_value": old_file.name if old_file else None,
            "new_value": None,
        })

    pending_photos = registration.photos.filter(
        Q(pending_photo__isnull=False)
        & ~Q(pending_photo="")
        | Q(pending_delete=True)
    ).exclude(status=ClientPhoto.Status.REJECTED)
    for photo in pending_photos:
        changed.append({
            "field_name": "gallery_photo",
            "slot_index": photo.slot_index,
            "old_value": photo.photo.name if photo.photo else None,
            "new_value": photo.pending_photo.name if photo.pending_photo else None,
            "pending_delete": photo.pending_delete,
        })
    return changed


def _submit_profile_change(registration, user, change):
    previous_details = change.changed_fields
    was_pending_review = (
        bool(change.pk)
        and change.status == ProfileChange.Status.PENDING_REVIEW
    )
    changed_fields = _profile_change_deltas(registration, change)
    if not changed_fields:
        change.changed_fields = []
        return False
    should_notify = not was_pending_review or previous_details != changed_fields
    if should_notify:
        change.record_submission(changed_fields)
    change.changed_fields = changed_fields
    change.status = ProfileChange.Status.PENDING_REVIEW
    change.correction_message = ""
    change.rejection_reason = ""
    change.save()

    if registration.status in (
        Registration.Status.APPROVED,
        Registration.Status.PUBLISHED,
    ):
        registration.status = Registration.Status.UNDER_REVIEW
        registration.save(update_fields=["status", "updated_at"])

    verification, _ = ProfileVerification.objects.get_or_create(client=user)
    verification.status = ProfileVerification.Status.UNDER_REVIEW
    verification.correction_message = ""
    verification.rejection_reason = ""
    verification.save(update_fields=[
        "status",
        "correction_message",
        "rejection_reason",
        "updated_at",
    ])

    if should_notify:
        details = list(change.changed_fields)
        transaction.on_commit(
            lambda registration=registration, details=details: (
                notify_profile_update(registration, details)
            )
        )
    return True


def _cancel_empty_profile_change(change, user):
    if not change.pk:
        return
    change.status = ProfileChange.Status.CANCELLED
    change.save(update_fields=["status", "updated_at"])
    # Cancelling an empty edit also leaves account approval unchanged.


# =========================================================
# USER REGISTRATION
# =========================================================

class RegistrationCreateView(generics.CreateAPIView):

    queryset = Registration.objects.all()
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]


class RegistrationAvailabilityView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        errors = {}
        email = str(request.data.get("email", "")).strip().lower()
        phone = str(request.data.get("phone", "")).strip()
        phone_country_code = str(
            request.data.get("phone_country_code", "+91")
        ).strip()
        User = get_user_model()
        if email and User.objects.matching_email(email).exists():
            errors["email"] = DUPLICATE_EMAIL_MESSAGE
        phone = normalize_phone_number(phone, phone_country_code)
        if phone and registration_phone_exists(phone, phone_country_code):
            errors["phone"] = DUPLICATE_PHONE_MESSAGE
        return Response({"available": not errors, "errors": errors})


def _new_otp():
    return f"{secrets.randbelow(1_000_000):06d}"


def _otp_expiry():
    return timezone.now() + timedelta(seconds=settings.OTP_EXPIRY_SECONDS)


def _cooldown_response(challenge, now):
    remaining = max(
        0,
        int(max(
            challenge.email_resend_after,
            challenge.phone_resend_after,
        ).timestamp() - now.timestamp()),
    )
    return Response(
        {
            "detail": "Please wait before requesting another verification code.",
            "resend_after": remaining,
        },
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


def _challenge_response_data(challenge, now):
    email_expires_in = max(
        0,
        int((challenge.email_expires_at - now).total_seconds()),
    )
    mobile_expires_in = max(
        0,
        int((challenge.phone_expires_at - now).total_seconds()),
    )
    return {
        "challenge_id": str(challenge.pk),
        "email": challenge.email,
        "phone": challenge.phone,
        "phone_country_code": challenge.phone_country_code,
        "expires_in": max(email_expires_in, mobile_expires_in),
        "channel_expires_in": {
            "email": email_expires_in,
            "mobile": mobile_expires_in,
        },
        "resend_after": {
            "email": max(
                0,
                int((challenge.email_resend_after - now).total_seconds()),
            ),
            "mobile": max(
                0,
                int((challenge.phone_resend_after - now).total_seconds()),
            ),
        },
        "email_verified": challenge.email_verified,
        "mobile_verified": challenge.phone_verified,
        "email_started": bool(challenge.email_otp_hash),
        "mobile_started": bool(challenge.phone_otp_hash),
    }


class VerificationStartView(APIView):
    permission_classes = [AllowAny]

    def _start_channel_verification(self, request, channel):
        if channel not in ("email", "mobile"):
            return Response(
                {"detail": "Choose email or mobile verification."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = str(request.data.get("email", "")).strip().lower()
        phone = str(request.data.get("phone", "")).strip()
        phone_country_code = str(
            request.data.get("phone_country_code", "+91")
        ).strip()
        phone = normalize_phone_number(phone, phone_country_code)
        field = "email" if channel == "email" else "phone"
        contact = email if channel == "email" else phone
        if not contact:
            return Response(
                {field: f"A {'email address' if channel == 'email' else 'mobile number'} is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if channel == "email":
            try:
                validate_email(contact)
            except DjangoValidationError:
                return Response(
                    {"email": "Enter a valid email address."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif (
            not phone_country_code.startswith("+")
            or not phone_country_code[1:].isdigit()
            or len(phone_country_code) > 5
        ):
            return Response(
                {"phone_country_code": "Enter a valid mobile country code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        elif not phone:
            return Response(
                {"phone": "Enter a valid mobile number."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        User = get_user_model()
        already_registered = (
            User.objects.matching_email(contact).exists()
            if channel == "email"
            else registration_phone_exists(contact, phone_country_code)
        )
        if already_registered:
            key = "email" if channel == "email" else "phone"
            message = (
                DUPLICATE_EMAIL_MESSAGE
                if channel == "email"
                else DUPLICATE_PHONE_MESSAGE
            )
            return Response(
                {
                    "detail": (
                        message
                        if channel == "mobile"
                        else "Please use available contact information."
                    ),
                    "errors": {key: message},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        requested_challenge_id = request.data.get("challenge_id")
        if requested_challenge_id:
            try:
                challenge = VerificationChallenge.objects.get(
                    pk=requested_challenge_id,
                )
            except (
                VerificationChallenge.DoesNotExist,
                DjangoValidationError,
                ValueError,
                TypeError,
            ):
                return Response(
                    {
                        "detail": (
                            "The saved verification request could not be restored. "
                            "Request new codes."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            if challenge.consumed_at or challenge.expires_at <= now:
                return Response(
                    {
                        "detail": (
                            "This verification request has expired. Request new codes."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            contact_changed = (
                challenge.email != contact
                if channel == "email"
                else (
                    challenge.phone != contact
                    or challenge.phone_country_code != phone_country_code
                )
            )
            restore_only = request.data.get("restore_only") is True
            if restore_only:
                if (
                    email != challenge.email
                    or phone != challenge.phone
                    or phone_country_code != challenge.phone_country_code
                ):
                    return Response(
                        {"detail": "The saved contacts do not match this verification request."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                data = _challenge_response_data(challenge, now)
                data.update({
                    "verification_in_progress": True,
                    "email_delivery": "restored",
                    "mobile_delivery": "restored",
                })
                if challenge.email_verified and challenge.phone_verified:
                    data["verification_token"] = str(challenge.pk)
                return Response(data, status=status.HTTP_200_OK)
            if not contact_changed and getattr(challenge, f"{field}_otp_hash"):
                data = _challenge_response_data(challenge, now)
                data.update({
                    "verification_in_progress": True,
                    "email_delivery": "restored" if channel == "email" else None,
                    "mobile_delivery": "restored" if channel == "mobile" else None,
                })
                if challenge.email_verified and challenge.phone_verified:
                    data["verification_token"] = str(challenge.pk)
                return Response(data, status=status.HTTP_200_OK)
        else:
            challenge = None

        otp = _new_otp()
        expires_at = _otp_expiry()
        cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        if requested_challenge_id:
            setattr(challenge, field, contact)
            if channel == "mobile":
                challenge.phone_country_code = phone_country_code
            setattr(challenge, f"{field}_otp_hash", make_password(otp))
            setattr(challenge, f"{field}_attempts", 0)
            setattr(challenge, f"{field}_verified", False)
            setattr(challenge, f"{field}_resend_after", now + cooldown)
            setattr(challenge, f"{field}_expires_at", expires_at)
            challenge.expires_at = max(challenge.expires_at, expires_at)
            update_fields = [
                field,
                f"{field}_otp_hash",
                f"{field}_attempts",
                f"{field}_verified",
                f"{field}_resend_after",
                f"{field}_expires_at",
                "expires_at",
            ]
            if channel == "mobile":
                update_fields.append("phone_country_code")
            challenge.save(update_fields=update_fields)
        else:
            email_expires_at = expires_at if channel == "email" else now
            phone_expires_at = expires_at if channel == "mobile" else now
            challenge = VerificationChallenge.objects.create(
                email=email,
                phone=phone,
                phone_country_code=phone_country_code,
                email_otp_hash=make_password(otp) if channel == "email" else "",
                phone_otp_hash=make_password(otp) if channel == "mobile" else "",
                email_resend_after=now + cooldown if channel == "email" else now,
                phone_resend_after=now + cooldown if channel == "mobile" else now,
                email_expires_at=email_expires_at,
                phone_expires_at=phone_expires_at,
                expires_at=expires_at,
            )

        sender = send_email_otp if channel == "email" else send_mobile_otp
        target = contact if channel == "email" else f"{phone_country_code}{phone}"
        try:
            delivery_mode = sender(target, otp)
        except VerificationDeliveryError as exc:
            logger.warning("Verification %s delivery failed: %s", channel, exc)
            if requested_challenge_id:
                setattr(challenge, f"{field}_otp_hash", "")
                setattr(challenge, f"{field}_expires_at", timezone.now())
                challenge.save(update_fields=[
                    f"{field}_otp_hash",
                    f"{field}_expires_at",
                ])
            else:
                challenge.consumed_at = timezone.now()
                challenge.save(update_fields=["consumed_at"])
            return Response(
                {
                    "detail": (
                        "Verification could not be completed. Check the delivery "
                        "details and try again."
                    ),
                    "delivery_errors": [{"channel": channel, "detail": str(exc)}],
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        data = _challenge_response_data(challenge, timezone.now())
        data.update({
            "verification_in_progress": True,
            "email_delivery": delivery_mode if channel == "email" else None,
            "mobile_delivery": delivery_mode if channel == "mobile" else None,
        })
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        channel = request.data.get("channel")
        if channel is not None:
            return self._start_channel_verification(request, channel)

        email = str(request.data.get("email", "")).strip().lower()
        phone = str(request.data.get("phone", "")).strip()
        phone_country_code = str(
            request.data.get("phone_country_code", "+91")
        ).strip()
        phone = normalize_phone_number(phone, phone_country_code)
        if not email or not phone:
            return Response(
                {"detail": "Email and mobile number are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if (
            not phone_country_code.startswith("+")
            or not phone_country_code[1:].isdigit()
            or len(phone_country_code) > 5
        ):
            return Response(
                {"phone_country_code": "Enter a valid mobile country code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_email(email)
        except DjangoValidationError:
            return Response(
                {"email": "Enter a valid email address."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        errors = {}
        User = get_user_model()
        if User.objects.matching_email(email).exists():
            errors["email"] = DUPLICATE_EMAIL_MESSAGE
        if registration_phone_exists(phone, phone_country_code):
            errors["phone"] = DUPLICATE_PHONE_MESSAGE
        if errors:
            detail = (
                DUPLICATE_PHONE_MESSAGE
                if "phone" in errors
                else "Please use available contact information."
            )
            return Response(
                {"detail": detail, "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        requested_challenge_id = request.data.get("challenge_id")
        if requested_challenge_id:
            try:
                challenge = VerificationChallenge.objects.get(
                    pk=requested_challenge_id,
                    email=email,
                    phone=phone,
                    phone_country_code=phone_country_code,
                )
            except (
                VerificationChallenge.DoesNotExist,
                DjangoValidationError,
                ValueError,
                TypeError,
            ):
                return Response(
                    {
                        "detail": (
                            "The saved verification request could not be restored. "
                            "Request new codes."
                        )
                    },
                    status=status.HTTP_404_NOT_FOUND,
                )
            if challenge.consumed_at or challenge.expires_at <= now:
                return Response(
                    {
                        "detail": (
                            "This verification request has expired. Request new codes."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            data = _challenge_response_data(challenge, now)
            data.update({
                "verification_in_progress": True,
                "email_delivery": "restored",
                "mobile_delivery": "restored",
            })
            if challenge.email_verified and challenge.phone_verified:
                data["verification_token"] = str(challenge.pk)
            return Response(data, status=status.HTTP_200_OK)

        active_challenge = VerificationChallenge.objects.filter(
            consumed_at__isnull=True,
            expires_at__gt=now,
        ).filter(Q(email=email) | Q(phone=phone)).order_by("-created_at").first()
        challenge = None
        if active_challenge:
            same_contacts = (
                active_challenge.email == email
                and active_challenge.phone == phone
                and active_challenge.phone_country_code == phone_country_code
            )
            if not same_contacts and max(
                active_challenge.email_resend_after,
                active_challenge.phone_resend_after,
            ) > now:
                return _cooldown_response(active_challenge, now)
            if same_contacts:
                data = _challenge_response_data(active_challenge, now)
                data.update({
                    "verification_in_progress": True,
                    "mobile_delivery": "restored",
                    "email_delivery": "restored",
                })
                if active_challenge.email_verified and active_challenge.phone_verified:
                    data["verification_token"] = str(active_challenge.pk)
                return Response(data, status=status.HTTP_200_OK)
            else:
                active_challenge.consumed_at = now
                active_challenge.save(update_fields=["consumed_at"])

        email_otp = _new_otp()
        phone_otp = _new_otp()
        while phone_otp == email_otp:
            phone_otp = _new_otp()
        cooldown = timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        expires_at = _otp_expiry()
        if challenge is None:
            challenge = VerificationChallenge.objects.create(
                email=email,
                phone=phone,
                phone_country_code=phone_country_code,
                email_otp_hash=make_password(email_otp),
                phone_otp_hash=make_password(phone_otp),
                email_resend_after=now + cooldown,
                phone_resend_after=now + cooldown,
                email_expires_at=expires_at,
                phone_expires_at=expires_at,
                expires_at=expires_at,
            )
        else:
            challenge.email_otp_hash = make_password(email_otp)
            challenge.phone_otp_hash = make_password(phone_otp)
            challenge.email_attempts = 0
            challenge.phone_attempts = 0
            challenge.email_verified = False
            challenge.phone_verified = False
            challenge.email_resend_after = now + cooldown
            challenge.phone_resend_after = now + cooldown
            challenge.email_expires_at = expires_at
            challenge.phone_expires_at = expires_at
            challenge.expires_at = expires_at
            challenge.save()

        failures = []
        email_delivery = None
        mobile_delivery = None
        for channel, sender, target, otp in (
            ("email", send_email_otp, email, email_otp),
            ("mobile", send_mobile_otp, f"{phone_country_code}{phone}", phone_otp),
        ):
            try:
                delivery_mode = sender(target, otp)
                if channel == "email":
                    email_delivery = delivery_mode
                else:
                    mobile_delivery = delivery_mode
            except VerificationDeliveryError as exc:
                logger.warning("Verification %s delivery failed: %s", channel, exc)
                failures.append({"channel": channel, "detail": str(exc)})

        if failures:
            challenge.consumed_at = timezone.now()
            challenge.save(update_fields=["consumed_at"])
            return Response(
                {
                    "detail": (
                        "Verification could not be completed. Check the delivery "
                        "details and try again."
                    ),
                    "delivery_errors": failures,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        response_now = timezone.now()
        data = _challenge_response_data(challenge, response_now)
        data.update({
            "email_sent": email_delivery == "sent",
            "email_delivery": email_delivery,
            "mobile_delivery": mobile_delivery,
        })
        return Response(
            data,
            status=status.HTTP_200_OK,
        )


class VerificationCodeView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        challenge_id = request.data.get("challenge_id")
        channel = request.data.get("channel")
        otp = str(request.data.get("otp", "")).strip()
        email = str(request.data.get("email", "")).strip().lower()
        phone = str(request.data.get("phone", "")).strip()
        phone_country_code = str(
            request.data.get("phone_country_code", "+91")
        ).strip()
        if channel not in ("email", "mobile") or not otp:
            return Response(
                {"detail": "A verification channel and code are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if channel == "mobile" and not phone:
            return Response(
                {"phone": "The mobile number is required to verify this code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(otp) != 6 or not otp.isdigit():
            return Response(
                {"detail": "Enter the six-digit verification code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                challenge = VerificationChallenge.objects.select_for_update().get(
                    pk=challenge_id
                )
                now = timezone.now()
                if channel == "email" and email and challenge.email != email:
                    return Response(
                        {"detail": "The email address does not match this verification request."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if channel == "mobile" and (
                    challenge.phone != phone
                    or challenge.phone_country_code != phone_country_code
                ):
                    return Response(
                        {"detail": "The mobile number does not match this verification request."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                field_channel = "phone" if channel == "mobile" else channel
                if (
                    challenge.consumed_at
                    or getattr(
                        challenge,
                        f"{field_channel}_expires_at",
                    ) <= now
                ):
                    return Response(
                        {"detail": "This verification request has expired. Request new codes."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                verified_field = f"{field_channel}_verified"
                attempts_field = f"{field_channel}_attempts"
                hash_field = f"{field_channel}_otp_hash"
                if getattr(challenge, verified_field):
                    return Response(
                        {"detail": "This verification code has already been used."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                attempts = getattr(challenge, attempts_field)
                if attempts >= settings.OTP_MAX_ATTEMPTS:
                    return Response(
                        {"detail": "Too many incorrect attempts. Request new codes."},
                        status=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                if not check_password(otp, getattr(challenge, hash_field)):
                    attempts += 1
                    setattr(challenge, attempts_field, attempts)
                    challenge.save(update_fields=[attempts_field])
                    remaining = max(0, settings.OTP_MAX_ATTEMPTS - attempts)
                    return Response(
                        {
                            "detail": "The verification code is incorrect.",
                            "attempts_remaining": remaining,
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                setattr(challenge, verified_field, True)
                update_fields = [verified_field]
                if field_channel == "email":
                    # OTPs expire quickly, but successful email verification
                    # grants a separate bounded window to finish the long form.
                    challenge.expires_at = max(
                        challenge.expires_at,
                        now + timedelta(
                            seconds=settings.REGISTRATION_COMPLETION_TOKEN_SECONDS
                        ),
                    )
                    update_fields.append("expires_at")
                challenge.save(update_fields=update_fields)
                data = {
                    "email_verified": challenge.email_verified,
                    "mobile_verified": challenge.phone_verified,
                }
                if challenge.email_verified and challenge.phone_verified:
                    data["verification_token"] = str(challenge.pk)
                return Response(data, status=status.HTTP_200_OK)
        except (
            VerificationChallenge.DoesNotExist,
            DjangoValidationError,
            ValueError,
            TypeError,
        ):
            return Response(
                {"detail": "Verification request not found. Request new codes."},
                status=status.HTTP_404_NOT_FOUND,
            )


class VerificationResendView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        challenge_id = request.data.get("challenge_id")
        channel = request.data.get("channel")
        if channel not in ("email", "mobile"):
            return Response(
                {"detail": "Choose email or mobile verification."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            with transaction.atomic():
                challenge = VerificationChallenge.objects.select_for_update().get(
                    pk=challenge_id
                )
                now = timezone.now()
                if challenge.consumed_at or challenge.expires_at <= now:
                    return Response(
                        {"detail": "This verification request has expired. Start verification again."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if (
                    channel == "email"
                    and get_user_model().objects.matching_email(
                        challenge.email,
                    ).exists()
                ):
                    return Response(
                        {
                            "detail": "Please use available contact information.",
                            "errors": {"email": DUPLICATE_EMAIL_MESSAGE},
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                field_channel = "phone" if channel == "mobile" else channel
                attempts_field = f"{field_channel}_attempts"
                if getattr(challenge, attempts_field) >= settings.OTP_MAX_ATTEMPTS:
                    return Response(
                        {"detail": "Too many incorrect attempts. Start verification again."},
                        status=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
                resend_field = f"{field_channel}_resend_after"
                resend_after = getattr(challenge, resend_field)
                if resend_after > now:
                    return Response(
                        {
                            "detail": "Please wait before requesting another verification code.",
                            "resend_after": max(0, int((resend_after - now).total_seconds())),
                        },
                        status=status.HTTP_429_TOO_MANY_REQUESTS,
                    )

                otp = _new_otp()
                sender = send_email_otp if channel == "email" else send_mobile_otp
                target = (
                    challenge.email
                    if channel == "email"
                    else f"{challenge.phone_country_code}{challenge.phone}"
                )
                setattr(
                    challenge,
                    resend_field,
                    now + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS),
                )
                challenge.save(update_fields=[resend_field])
                try:
                    delivery_mode = sender(target, otp)
                except VerificationDeliveryError as exc:
                    return Response(
                        {
                            "detail": str(exc),
                            "resend_after": settings.OTP_RESEND_COOLDOWN_SECONDS,
                        },
                        status=status.HTTP_503_SERVICE_UNAVAILABLE,
                    )

                setattr(challenge, f"{field_channel}_otp_hash", make_password(otp))
                setattr(challenge, attempts_field, 0)
                setattr(challenge, f"{field_channel}_verified", False)
                channel_expires_at = _otp_expiry()
                setattr(
                    challenge,
                    f"{field_channel}_expires_at",
                    channel_expires_at,
                )
                challenge.expires_at = max(challenge.expires_at, channel_expires_at)
                challenge.save(
                    update_fields=[
                        f"{field_channel}_otp_hash",
                        attempts_field,
                        f"{field_channel}_verified",
                        f"{field_channel}_expires_at",
                        resend_field,
                        "expires_at",
                    ]
                )
                return Response(
                    {
                        "message": (
                            (
                                "A new email verification code is available in the "
                                "Django development console."
                                if delivery_mode == "console"
                                else "A new email verification code was sent."
                            )
                            if channel == "email"
                            else (
                                "A new mobile verification code was generated. "
                                "Check the Django development console."
                                if delivery_mode == "development_console"
                                else "A new mobile verification code was sent."
                            )
                        ),
                        "delivery": delivery_mode,
                        "expires_in": settings.OTP_EXPIRY_SECONDS,
                        "channel_expires_in": settings.OTP_EXPIRY_SECONDS,
                        "resend_after": settings.OTP_RESEND_COOLDOWN_SECONDS,
                    },
                    status=status.HTTP_200_OK,
                )
        except (
            VerificationChallenge.DoesNotExist,
            DjangoValidationError,
            ValueError,
            TypeError,
        ):
            return Response(
                {"detail": "Verification request not found. Start verification again."},
                status=status.HTTP_404_NOT_FOUND,
            )


# =========================================================
# CLIENT - PUBLISHED PROFILES
# LIST + SEARCH FILTERS
# =========================================================

def _opposite_gender_for_user(user):
    """Return the only match gender allowed for a registered account."""
    if not user or not user.is_authenticated:
        return None
    own_profiles = Registration.objects.filter(user_id=user.pk)
    own_gender = (
        own_profiles.filter(status=Registration.Status.PUBLISHED)
        .order_by("-published_at", "-created_at")
        .values_list("gender", flat=True)
        .first()
    )
    if own_gender is None:
        own_gender = (
            own_profiles.order_by("-created_at")
            .values_list("gender", flat=True)
            .first()
        )
    normalized = str(own_gender or "").strip().casefold()
    return {"male": "Female", "female": "Male"}.get(normalized, "")


def _apply_account_match_gender(queryset, user):
    """Constrain authenticated lists; fail closed when account gender is unknown."""
    desired_gender = _opposite_gender_for_user(user)
    if desired_gender is None:
        return queryset
    if not desired_gender:
        return queryset.none()
    return queryset.filter(gender__iexact=desired_gender)

class FeaturedRegistrationListView(generics.ListAPIView):
    serializer_class = FeaturedProfileSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Registration.objects.filter(
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        )
        if self.request.user.is_authenticated:
            queryset = _apply_account_match_gender(queryset, self.request.user)
            queryset = queryset.exclude(user=self.request.user)
        return queryset.prefetch_related(
            Prefetch(
                "photos",
                queryset=ClientPhoto.objects.filter(
                    status=ClientPhoto.Status.APPROVED,
                    photo__isnull=False,
                ).exclude(photo="").order_by("-is_main", "slot_index"),
                to_attr="featured_main_photos",
            )
        ).order_by("-published_at")


# =========================================================
# GUEST - SEARCH PUBLISHED PROFILES (limited fields)
# =========================================================

class GuestSearchView(generics.ListAPIView):
    serializer_class = GuestProfileSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Registration.objects.filter(
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        ).order_by("-published_at")

        params = self.request.query_params

        gender = params.get("gender")
        if gender and gender.lower() != "all":
            queryset = queryset.filter(gender__iexact=gender)

        caste = params.get("caste")
        if caste:
            queryset = queryset.filter(caste__icontains=caste)

        states = _query_filter_values(params, "state")
        if states:
            queryset = _filter_locations(queryset, "state", states)

        districts = (
            _query_filter_values(params, "district_exact")
            or _query_filter_values(params, "district")
        )
        if districts:
            queryset = _filter_locations(queryset, "district", districts)

        city = params.get("city", "").strip()
        if city:
            queryset = _filter_location(queryset, "city", city)

        birth_stars = _query_filter_values(params, "birth_star")
        if birth_stars:
            birth_star_filter = Q()
            for birth_star in birth_stars:
                birth_star_filter |= Q(birth_star__iexact=birth_star)
            queryset = queryset.filter(birth_star_filter)

        age_from = params.get("age_from")
        age_to = params.get("age_to")
        today = date.today()
        if age_from and age_from.isdigit():
            max_dob = date(today.year - int(age_from), today.month, today.day)
            queryset = queryset.filter(date_of_birth__lte=max_dob)
        if age_to and age_to.isdigit():
            min_dob = date(today.year - int(age_to) - 1, today.month, today.day)
            queryset = queryset.filter(date_of_birth__gt=min_dob)

        height_from = params.get("height_from_cm")
        height_to = params.get("height_to_cm")
        if (height_from and height_from.isdigit()) or (height_to and height_to.isdigit()):
            min_h = int(height_from) if height_from and height_from.isdigit() else 0
            max_h = int(height_to) if height_to and height_to.isdigit() else 1000
            if min_h > max_h:
                return queryset.none()
            matching = [
                f"{t // 12}'{t % 12}\""
                for t in range(48, 85)
                if min_h <= round(t * 2.54) <= max_h
            ]
            queryset = queryset.filter(height__in=matching)

        return queryset


# =========================================================
# GUEST - BLURRED PROFILE PHOTO
# =========================================================

class GuestPhotoView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            registration = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )
        except Registration.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        profile_photo = registration.get_featured_profile_photo()
        if not profile_photo:
            return Response({"detail": "No photo."}, status=status.HTTP_404_NOT_FOUND)

        try:
            with profile_photo.open("rb") as f:
                img = Image.open(f)
                img.load()
        except (OSError, UnidentifiedImageError):
            return Response({"detail": "Photo unavailable."}, status=status.HTTP_404_NOT_FOUND)

        if (
            request.user.is_authenticated
            and request.query_params.get("unblurred") == "1"
        ):
            content_type = (
                mimetypes.guess_type(profile_photo.name)[0]
                or "application/octet-stream"
            )
            response = FileResponse(
                profile_photo.open("rb"),
                content_type=content_type,
            )
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            return response

        # Resize to a small thumbnail first (limits resolution exposure),
        # then apply a strong Gaussian blur server-side.
        img = img.convert("RGB")
        img.thumbnail((300, 300))
        img = img.filter(ImageFilter.GaussianBlur(radius=12))

        buf = BytesIO()
        img.save(buf, format="JPEG", quality=60)
        buf.seek(0)

        from django.http import HttpResponse
        response = HttpResponse(buf.read(), content_type="image/jpeg")
        response["Cache-Control"] = "public, max-age=3600"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class SearchLocationOptionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        locations = _load_indian_locations()
        state = request.query_params.get("state", "").strip()
        district = request.query_params.get("district", "").strip()
        state_variants = {
            _location_key(variant)
            for variant in _location_variants("state", state)
        }
        state_name = next(
            (name for name in locations if _location_key(name) in state_variants),
            None,
        )
        districts = locations.get(state_name, {}) if state_name else {}
        district_variants = {
            _location_key(variant)
            for variant in _location_variants("district", district)
        }
        district_name = next(
            (
                name
                for name in districts
                if _location_key(name) in district_variants
            ),
            None,
        )

        return Response({
            "districts": list(districts),
            "cities": (
                districts[district_name]
                if district_name
                else []
            ),
        })


class PublishedRegistrationListView(generics.ListAPIView):

    serializer_class = PublicProfileSerializer
    permission_classes = [IsClientUser]

    def get_queryset(self):
        now = timezone.now()
        queryset = Registration.objects.filter(
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        ).exclude(user=self.request.user)
        if self.request.query_params.get("matching_only") == "1":
            queryset = _apply_account_match_gender(queryset, self.request.user)
        queryset = queryset.annotate(
            membership_priority=Coalesce(
                Max(
                    Case(
                        When(
                            user__memberships__status="ACTIVE",
                            user__memberships__expires_at__gt=now,
                            user__memberships__top_priority_placement=True,
                            then=Value(2),
                        ),
                        When(
                            user__memberships__status="ACTIVE",
                            user__memberships__expires_at__gt=now,
                            user__memberships__priority_search=True,
                            then=Value(1),
                        ),
                        default=Value(0),
                        output_field=IntegerField(),
                    )
                ),
                Value(0),
            )
        ).order_by("-membership_priority", "-published_at")

        params = self.request.query_params

        # -------------------------------------------------
        # GENDER
        # -------------------------------------------------

        gender = params.get("gender")

        # Matching mode is governed by the account gender above. Ignore the
        # optional UI gender value here so it cannot filter out valid matches.
        if (
            params.get("matching_only") != "1"
            and gender
            and gender.lower() != "all"
        ):
            queryset = queryset.filter(
                gender__iexact=gender
            )

        birth_stars = _query_filter_values(params, "birth_star")

        if birth_stars:
            birth_star_filter = Q()
            for birth_star in birth_stars:
                birth_star_filter |= Q(birth_star__iexact=birth_star)
            queryset = queryset.filter(birth_star_filter)

        # -------------------------------------------------
        # CASTE
        # -------------------------------------------------

        caste = params.get("caste")

        if caste:
            queryset = queryset.filter(
                caste__icontains=caste
            )

        states = _query_filter_values(params, "state")
        if states:
            queryset = _filter_locations(queryset, "state", states)

        district_exact_values = _query_filter_values(params, "district_exact")
        if district_exact_values:
            queryset = _filter_locations(queryset, "district", district_exact_values)

        city = params.get("city", "").strip()
        if city:
            queryset = _filter_location(queryset, "city", city)

        # -------------------------------------------------
        # MARITAL STATUS
        # -------------------------------------------------

        marital_status = params.get("marital_status")

        if marital_status:
            queryset = queryset.filter(
                marital_status__icontains=marital_status
            )

        # -------------------------------------------------
        # DISTRICT
        # -------------------------------------------------

        districts = _query_filter_values(params, "district")
        if districts:
            district_filter = Q()
            for district in districts:
                district_filter |= Q(district__icontains=district)
            queryset = queryset.filter(district_filter)

        # -------------------------------------------------
        # EDUCATION
        # -------------------------------------------------

        education = params.get("education")

        if education:
            queryset = queryset.filter(
                Q(education__icontains=education)
                | Q(education_level__icontains=education)
            )

        # -------------------------------------------------
        # OCCUPATION
        # -------------------------------------------------

        occupation = params.get("occupation")

        if occupation:
            queryset = queryset.filter(
                Q(occupation__icontains=occupation)
                | Q(occupation_level__icontains=occupation)
            )

        # -------------------------------------------------
        # AGE RANGE
        # -------------------------------------------------

        age_from = params.get("age_from")
        age_to = params.get("age_to")

        today = date.today()

        if age_from and age_from.isdigit():

            max_dob = date(
                today.year - int(age_from),
                today.month,
                today.day
            )

            queryset = queryset.filter(
                date_of_birth__lte=max_dob
            )

        if age_to and age_to.isdigit():

            min_dob = date(
                today.year - int(age_to) - 1,
                today.month,
                today.day
            )

            queryset = queryset.filter(
                date_of_birth__gt=min_dob
            )

        height_from = params.get("height_from_cm")
        height_to = params.get("height_to_cm")
        if (
            (height_from and height_from.isdigit())
            or (height_to and height_to.isdigit())
        ):
            min_height = int(height_from) if height_from and height_from.isdigit() else 0
            max_height = int(height_to) if height_to and height_to.isdigit() else 1000
            if min_height > max_height:
                return queryset.none()

            matching_heights = [
                f"{total_inches // 12}'{total_inches % 12}\""
                for total_inches in range(48, 85)
                if min_height <= round(total_inches * 2.54) <= max_height
            ]
            queryset = queryset.filter(height__in=matching_heights)

        return queryset


class PublishedRegistrationByMatrimonyIdView(APIView):

    permission_classes = [IsClientUser]

    def get(self, request):
        matrimony_id = "".join(
            request.query_params.get("matrimony_id", "").split()
        ).upper()
        if not matrimony_id:
            return Response(
                {"detail": "Enter a Matrimony ID to search."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        profile = Registration.objects.filter(
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
            matrimony_id__iexact=matrimony_id,
        ).exclude(
            user=request.user,
        )
        profile = _apply_account_match_gender(profile, request.user).first()
        if not profile:
            return Response(
                {"detail": "No profile found for this Matrimony ID."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            PublicProfileSerializer(profile, context={"request": request}).data
        )


# =========================================================
# CLIENT - SINGLE PROFILE
# =========================================================

class PublishedRegistrationDetailView(
    generics.RetrieveAPIView
):

    serializer_class = PublicProfileSerializer
    permission_classes = [IsClientUser]

    def get_queryset(self):
        queryset = Registration.objects.filter(
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        ).exclude(user=self.request.user)
        return _apply_account_match_gender(queryset, self.request.user)


# =========================================================
# ADMIN - PENDING REGISTRATIONS
# =========================================================

class PendingRegistrationListView(generics.ListAPIView):

    queryset = Registration.objects.filter(
        status=Registration.Status.PENDING
    )

    serializer_class = RegistrationSerializer
    permission_classes = [IsAdminUser]


# =========================================================
# ADMIN - VIEW REGISTRATION
# =========================================================

class RegistrationDetailView(generics.RetrieveAPIView):

    queryset = Registration.objects.all()
    serializer_class = RegistrationSerializer
    permission_classes = [IsAdminUser]


# =========================================================
# ADMIN - APPROVE REGISTRATION
# =========================================================

class RegistrationApproveView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        change = _active_profile_change(registration, request.user)
        pending_main_name = (
            change.pending_profile_photo.name.rsplit("/", 1)[-1]
            if change and change.pending_profile_photo
            else ""
        )

        # -------------------------------------------------
        # VALID STATUS
        # -------------------------------------------------

        if registration.status not in [
            Registration.Status.PENDING,
            Registration.Status.UNDER_REVIEW,
        ]:

            return Response(
                {
                    "detail": (
                        "Only pending or under review "
                        "registrations can be approved."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # APPROVE
        # -------------------------------------------------

        registration.status = (
            Registration.Status.APPROVED
        )

        registration.verified_by = request.user

        registration.verified_at = timezone.now()

        registration.save()

        return Response(
            {
                "message": (
                    "Registration approved successfully."
                ),
                "matrimony_id": registration.matrimony_id,
                "status": registration.status,
                "email": registration.user.email,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - REJECT REGISTRATION
# =========================================================

class RegistrationRejectView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        reason = request.data.get(
            "reason",
            ""
        ).strip()

        if not reason:

            return Response(
                {
                    "detail": (
                        "Rejection reason is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        registration.status = (
            Registration.Status.REJECTED
        )

        registration.rejection_reason = reason

        registration.verified_by = request.user

        registration.verified_at = timezone.now()

        registration.save()

        return Response(
            {
                "message": "Registration rejected.",
                "status": registration.status,
                "reason": registration.rejection_reason,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - CORRECTION REQUIRED
# =========================================================

class RegistrationCorrectionView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        reason = request.data.get(
            "reason",
            ""
        ).strip()

        if not reason:

            return Response(
                {
                    "detail": (
                        "Correction reason is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        registration.status = (
            Registration.Status.CORRECTION_REQUIRED
        )

        registration.correction_reason = reason

        registration.save()

        return Response(
            {
                "message": "Correction requested.",
                "status": registration.status,
                "reason": registration.correction_reason,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - PUBLISH REGISTRATION
# =========================================================

class RegistrationPublishView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:
            registration, published = publish_registration(pk, request.user)
        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if not published:
            return Response(
                {
                    "detail": (
                        "Only approved registrations "
                        "can be published."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "message": (
                    "Registration published successfully."
                ),
                "matrimony_id": registration.matrimony_id,
                "status": registration.status,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - MY PROFILE
# GET / PUT / PATCH
# =========================================================

class MyProfileView(
    generics.RetrieveUpdateAPIView
):

    serializer_class = ClientProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):

        try:

            return Registration.objects.get(
                user=self.request.user
            )

        except Registration.DoesNotExist:

            raise NotFound(
                detail=(
                    "Profile registration "
                    "not found for this account."
                )
            )

    def perform_update(self, serializer):
        registration = serializer.instance
        values = dict(serializer.validated_data)
        values.pop("phone", None)
        values.pop("email", None)
        files = {
            key: values.pop(key)
            for key in (
                "profile_photo",
                "identity_document",
                "additional_document",
            )
            if key in values
        }
        values = {
            key: value
            for key, value in values.items()
            if key in {field.name for field in Registration._meta.concrete_fields}
            and key not in {"user", "id"}
        }

        uploaded_files = []
        replaced_pending_files = []
        try:
            with transaction.atomic():
                registration = Registration.objects.select_for_update().get(
                    pk=registration.pk
                )
                change = (
                    ProfileChange.objects.select_for_update()
                    .filter(
                        registration=registration,
                        status__in=(
                            ProfileChange.Status.PENDING_REVIEW,
                            ProfileChange.Status.CORRECTION_REQUIRED,
                        ),
                    )
                    .order_by("-created_at")
                    .first()
                )
                previous_status = (
                    change.previous_status if change else registration.status
                )
                pending_data = dict(change.pending_data) if change else {}

                for field, value in values.items():
                    base_value = (
                        registration.user.email
                        if field == "email"
                        else getattr(registration, field)
                    )
                    serialized_value = (
                        value.isoformat() if hasattr(value, "isoformat") else value
                    )
                    serialized_base = (
                        base_value.isoformat()
                        if hasattr(base_value, "isoformat")
                        else base_value
                    )
                    if serialized_value == serialized_base:
                        pending_data.pop(field, None)
                    else:
                        pending_data[field] = serialized_value

                if change is None and (pending_data or files):
                    change = ProfileChange(
                        registration=registration,
                        user=self.request.user,
                        previous_status=registration.status,
                    )
                elif change:
                    change.user = self.request.user

                if change:
                    for field, value in files.items():
                        pending_field = f"pending_{field}"
                        previous_file = getattr(change, pending_field)
                        if previous_file:
                            replaced_pending_files.append(
                                (previous_file.storage, previous_file.name)
                            )
                        file_field = getattr(change, pending_field)
                        file_field.save(value.name, value, save=False)
                        uploaded_files.append((file_field.storage, file_field.name))
                        if not file_field.storage.exists(file_field.name):
                            raise OSError(
                                f"Uploaded {field.replace('_', ' ')} was not found in media storage after saving."
                            )

                    change.pending_data = pending_data
                    change_fields = _profile_change_deltas(registration, change)
                    if change_fields:
                        _submit_profile_change(
                            registration,
                            self.request.user,
                            change,
                        )
                    else:
                        _cancel_empty_profile_change(
                            change,
                            self.request.user,
                        )

                    for storage, file_name in replaced_pending_files:
                        transaction.on_commit(
                            lambda storage=storage, name=file_name: storage.delete(name)
                        )
        except Exception:
            for storage, name in uploaded_files:
                try:
                    storage.delete(name)
                except Exception:
                    logger.exception(
                        "Failed to remove unreferenced profile upload %s after update failure.",
                        name,
                    )
            raise

class MyHoroscopeFileView(APIView):

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    max_file_size = 5 * 1024 * 1024

    def get_registration(self, request):
        try:
            return Registration.objects.get(user=request.user)
        except Registration.DoesNotExist:
            return None

    def get(self, request):
        registration = self.get_registration(request)
        if registration is None:
            return Response(
                {"detail": "Registration profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not registration.horoscope_file:
            return Response(
                {"detail": "No horoscope file has been uploaded."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            horoscope_file = registration.horoscope_file.open("rb")
        except OSError:
            logger.exception(
                "Unable to open horoscope file for registration %s.",
                registration.pk,
            )
            return Response(
                {"detail": "The stored horoscope file could not be opened."},
                status=status.HTTP_404_NOT_FOUND,
            )

        response = FileResponse(horoscope_file, content_type="image/jpeg")
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    def post(self, request):
        registration = self.get_registration(request)
        if registration is None:
            return Response(
                {"detail": "Registration profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        horoscope_file = request.FILES.get("horoscope_file")
        if not horoscope_file:
            return Response(
                {"detail": "A JPG horoscope file is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if horoscope_file.size > self.max_file_size:
            return Response(
                {"detail": "The JPG horoscope file must be smaller than 5 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not horoscope_file.name.lower().endswith((".jpg", ".jpeg")):
            return Response(
                {"detail": "Choose a JPG or JPEG file."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            image = Image.open(horoscope_file)
            image.verify()
            is_jpeg = image.format == "JPEG"
            horoscope_file.seek(0)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            is_jpeg = False

        if not is_jpeg:
            return Response(
                {"detail": "The uploaded file is not a valid JPG image."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        change = _active_profile_change(registration, request.user)
        previous_pending_file = change.pending_horoscope_file
        previous_pending_path = (
            (previous_pending_file.storage, previous_pending_file.name)
            if previous_pending_file
            else None
        )
        pending_file = change.pending_horoscope_file
        pending_file.save(horoscope_file.name, horoscope_file, save=False)
        change.pending_horoscope_file = pending_file
        change.pending_horoscope_delete = False
        _submit_profile_change(registration, request.user, change)
        if previous_pending_path:
            storage, file_name = previous_pending_path
            transaction.on_commit(
                lambda storage=storage, name=file_name: storage.delete(name)
            )
        details = list(change.changed_fields)

        return Response(
            {
                "message": "Horoscope file uploaded and sent for admin review.",
                "horoscope_file_url": request.build_absolute_uri(
                    f"/api/registrations/pending-files/horoscope-file/{change.pk}/"
                ),
                "status": "UNDER_REVIEW",
                "changed_fields": change.changed_fields,
            },
            status=status.HTTP_200_OK,
        )

    def delete(self, request):
        registration = self.get_registration(request)
        if registration is None:
            return Response(
                {"detail": "Registration profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        change = _active_profile_change(registration, request.user)
        if not registration.horoscope_file and not change.pending_horoscope_file:
            return Response(
                {"detail": "No horoscope file has been uploaded."},
                status=status.HTTP_404_NOT_FOUND,
            )

        previous_pending_file = change.pending_horoscope_file
        previous_pending_path = (
            (previous_pending_file.storage, previous_pending_file.name)
            if previous_pending_file
            else None
        )
        change.pending_horoscope_file = None
        change.pending_horoscope_delete = bool(registration.horoscope_file)
        if not _submit_profile_change(registration, request.user, change):
            _cancel_empty_profile_change(change, request.user)
        if previous_pending_path:
            storage, file_name = previous_pending_path
            transaction.on_commit(
                lambda storage=storage, name=file_name: storage.delete(name)
            )

        details = list(change.changed_fields)
        return Response({
            "message": "Horoscope file removal sent for admin review.",
            "status": "UNDER_REVIEW" if change.changed_fields else registration.status,
            "changed_fields": change.changed_fields,
        })


# =========================================================
# CLIENT - PROFILE VIEW RECORDING
# =========================================================

class ProfileViewCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot view your own profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        ProfileView.objects.create(
            viewer=request.user,
            viewed_profile=profile
        )

        return Response(
            {
                "message": "Profile view recorded."
            },
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - SEND INTEREST
# =========================================================

class SendInterestView(APIView):

    permission_classes = [IsClientUser]

    def get(self, request, pk):
        try:
            profile = Registration.objects.select_related("user").get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Published profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        interest = None
        if profile.user_id != request.user.id:
            interest = (
                Interest.objects.filter(
                    sender=request.user,
                    receiver=profile.user,
                )
                .exclude(status=Interest.Status.WITHDRAWN)
                .order_by("-created_at")
                .first()
            )

        return Response({
            "is_self": profile.user_id == request.user.id,
            "interest_id": interest.pk if interest else None,
            "status": interest.status if interest else None,
        })

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot send interest "
                        "to yourself."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                existing = (
                    Interest.objects.filter(
                        sender=request.user,
                        receiver=profile.user,
                    )
                    .exclude(status=Interest.Status.WITHDRAWN)
                    .order_by("-created_at")
                    .first()
                )
                if existing:
                    return Response(
                        {
                            "detail": "An interest already exists for this profile.",
                            "interest_id": existing.pk,
                            "status": existing.status,
                        },
                        status=status.HTTP_409_CONFLICT,
                    )
                interest = Interest.objects.create(
                    sender=request.user,
                    receiver=profile.user,
                    status=Interest.Status.PENDING,
                )
        except IntegrityError:
            existing = (
                Interest.objects.filter(
                    sender=request.user,
                    receiver=profile.user,
                )
                .exclude(status=Interest.Status.WITHDRAWN)
                .order_by("-created_at")
                .first()
            )
            if not existing:
                raise
            return Response(
                {
                    "detail": "An interest already exists for this profile.",
                    "interest_id": existing.pk,
                    "status": existing.status,
                },
                status=status.HTTP_409_CONFLICT,
            )

        transaction.on_commit(
            lambda receiver_profile_id=profile.pk, sender_user_id=request.user.pk: (
                send_interest_received_sms(receiver_profile_id, sender_user_id)
            ),
            robust=True,
        )
        if profile.email_verified:
            sender_profile = (
                Registration.objects.filter(
                    user_id=request.user.pk,
                    status=Registration.Status.PUBLISHED,
                )
                .order_by("-created_at")
                .first()
            )
            transaction.on_commit(
                lambda recipient=profile.user.email,
                receiver_name=profile.full_name,
                sender_name=sender_profile.full_name if sender_profile else "A member": (
                    notify_client_interest_received(
                        recipient,
                        receiver_name,
                        sender_name,
                    )
                ),
                robust=True,
            )

        return Response(
            {
                "message": (
                    "Interest sent successfully."
                ),
                "interest_id": interest.pk,
                "status": interest.status,
            },
            status=status.HTTP_201_CREATED
        )


class CancelInterestView(APIView):
    permission_classes = [IsClientUser]

    def post(self, request, pk):
        try:
            with transaction.atomic():
                interest = Interest.objects.select_for_update().get(
                    pk=pk,
                    sender=request.user,
                )
                if interest.status != Interest.Status.PENDING:
                    return Response(
                        {
                            "detail": "Only a pending interest can be cancelled.",
                            "interest_id": interest.pk,
                            "status": interest.status,
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                interest.status = Interest.Status.WITHDRAWN
                interest.save(update_fields=["status", "updated_at"])
        except Interest.DoesNotExist:
            return Response(
                {"detail": "Interest record not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "message": "Interest cancelled successfully.",
                "interest_id": interest.pk,
                "status": interest.status,
            },
            status=status.HTTP_200_OK,
        )


# =========================================================
# CLIENT - ACCEPT / DECLINE INTEREST
# =========================================================

class UpdateInterestView(APIView):

    permission_classes = [IsClientUser]

    def post(self, request, pk):

        action = request.data.get(
            "action"
        )

        if action not in [
            "accept",
            "decline"
        ]:

            return Response(
                {
                    "detail": (
                        "Action must be "
                        "'accept' or 'decline'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                interest = Interest.objects.select_for_update().get(
                    id=pk,
                    receiver=request.user,
                )
                if interest.status != Interest.Status.PENDING:
                    return Response(
                        {
                            "detail": "Only a pending interest can be updated.",
                            "status": interest.status,
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

                interest.status = (
                    Interest.Status.ACCEPTED
                    if action == "accept"
                    else Interest.Status.DECLINED
                )
                interest.is_read = True
                interest.save(update_fields=["status", "is_read", "updated_at"])
                if action == "accept":
                    sender_name = (
                        Registration.objects.filter(user=interest.sender)
                        .values_list("full_name", flat=True)
                        .first()
                    ) or interest.sender.full_name or "Member"
                    accepted_member_name = (
                        Registration.objects.filter(user=interest.receiver)
                        .values_list("full_name", flat=True)
                        .first()
                    ) or interest.receiver.full_name or "A member"
                    transaction.on_commit(
                        lambda: notify_client_interest_accepted(
                            interest.sender.email,
                            sender_name,
                            accepted_member_name,
                        ),
                        robust=True,
                    )
        except Interest.DoesNotExist:
            return Response(
                {
                    "detail": "Interest record not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(
            {
                "message": (
                    f"Interest {action}ed successfully."
                ),
                "status": interest.status,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - RECEIVED INTERESTS
# =========================================================

class ReceivedInterestsListView(
    generics.ListAPIView
):

    serializer_class = InterestSerializer
    permission_classes = [IsClientUser]

    def get_queryset(self):

        return Interest.objects.filter(
            receiver=self.request.user
        ).order_by("-created_at")


# =========================================================
# CLIENT - SENT INTERESTS
# =========================================================

class SentInterestsListView(
    generics.ListAPIView
):

    serializer_class = InterestSerializer
    permission_classes = [IsClientUser]

    def get_queryset(self):

        return Interest.objects.filter(
            sender=self.request.user
        ).order_by("-created_at")


class MarkReceivedInterestsReadView(APIView):
    permission_classes = [IsClientUser]

    def post(self, request):
        updated = Interest.objects.filter(
            receiver=request.user,
            is_read=False,
        ).update(is_read=True)
        return Response({"updated_count": updated}, status=status.HTTP_200_OK)


class InterestUnreadCountView(APIView):
    permission_classes = [IsClientUser]

    def get(self, request):
        count = Interest.objects.filter(
            receiver=request.user,
            status=Interest.Status.PENDING,
            is_read=False,
        ).count()
        return Response({"unread_count": count}, status=status.HTTP_200_OK)


# =========================================================
# CLIENT - ADD SHORTLIST
# =========================================================

class ShortlistProfileView(APIView):

    permission_classes = [IsClientUser]

    def get(self, request, pk):
        try:
            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Published profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        is_self = profile.user_id == request.user.id
        return Response({
            "is_self": is_self,
            "is_shortlisted": (
                False
                if is_self
                else Shortlist.objects.filter(
                    user=request.user,
                    profile=profile,
                ).exists()
            ),
        })

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED,
                user__is_active=True,
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot shortlist "
                        "your own profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        shortlist, created = (
            Shortlist.objects.get_or_create(
                user=request.user,
                profile=profile
            )
        )

        if not created:
            return Response(
                {
                    "detail": (
                        "Profile already shortlisted."
                    ),
                    "is_shortlisted": True,
                },
                status=status.HTTP_409_CONFLICT
            )

        return Response(
            {
                "message": (
                    "Profile shortlisted successfully."
                )
            },
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - REMOVE SHORTLIST
# =========================================================

class RemoveShortlistView(APIView):

    permission_classes = [IsClientUser]

    def delete(self, request, pk):

        deleted, _ = Shortlist.objects.filter(
            user=request.user,
            profile_id=pk
        ).delete()

        if not deleted:

            return Response(
                {
                    "detail": (
                        "Profile is not in "
                        "your shortlist."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(
            {
                "message": (
                    "Profile removed from shortlist."
                )
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - SHORTLIST LIST
# =========================================================

class ShortlistListView(
    generics.ListAPIView
):

    serializer_class = ShortlistSerializer
    permission_classes = [IsClientUser]

    def get_queryset(self):

        return (
            Shortlist.objects
            .filter(user=self.request.user)
            .select_related("profile")
            .order_by("-created_at")
        )


# =========================================================
# CLIENT - LIST PHOTOS
# =========================================================

class ClientPhotoListView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        change = _active_profile_change(registration, request.user)
        pending_main_name = (
            change.pending_profile_photo.name.rsplit("/", 1)[-1]
            if change and change.pending_profile_photo
            else ""
        )

        # -------------------------------------------------
        # GET EXISTING PHOTOS
        # -------------------------------------------------

        photos_by_slot = {}

        photos = ClientPhoto.objects.filter(
            registration=registration
        )

        for photo_obj in photos:

            photos_by_slot[
                photo_obj.slot_index
            ] = photo_obj

        # -------------------------------------------------
        # ALWAYS RETURN 4 SLOTS
        # -------------------------------------------------

        result = []

        for i in range(1, 5):

            photo_obj = photos_by_slot.get(i)

            if photo_obj:

                serializer = ClientPhotoSerializer(
                    photo_obj,
                    context={
                        "request": request
                    }
                )

                photo_data = dict(serializer.data)
                photo_data["is_pending_main"] = bool(
                    pending_main_name
                    and photo_obj.photo
                    and photo_obj.photo.name.rsplit("/", 1)[-1] == pending_main_name
                )
                result.append(photo_data)

            else:

                photo_url = None

                # Slot 1 can use Registration.profile_photo
                if (
                    i == 1
                    and registration.profile_photo
                ):

                    photo_url = (
                        request.build_absolute_uri(
                            registration
                            .profile_photo
                            .url
                        )
                    )

                pending_main = bool(
                    pending_main_name
                    and photo_url
                    and registration.profile_photo
                    and registration.profile_photo.name.rsplit("/", 1)[-1] == pending_main_name
                )
                result.append(
                    {
                        "id": None,
                        "slot_index": i,
                        "is_main": i == 1,
                        "is_pending_main": pending_main,
                        "status": (
                            "APPROVED"
                            if photo_url
                            else "EMPTY"
                        ),
                        "rejection_reason": "",
                        "photo_url": photo_url,
                        "pending_photo_url": None,
                        "created_at": None,
                        "updated_at": None,
                    }
                )

        return Response(result)


# =========================================================
# CLIENT - UPLOAD PHOTO
# =========================================================

class ClientPhotoUploadView(APIView):

    permission_classes = [IsAuthenticated]

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    def post(self, request):

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        slot_index = request.data.get(
            "slot_index"
        )

        photo_file = request.FILES.get(
            "photo"
        )

        # -------------------------------------------------
        # VALIDATE
        # -------------------------------------------------

        if not slot_index or not photo_file:

            return Response(
                {
                    "detail": (
                        "slot_index and photo file "
                        "are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if photo_file.size > 2 * 1024 * 1024 or not photo_file.name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            return Response({"detail": "Choose a JPG, PNG, or WebP image that is 2 MB or smaller."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            image = Image.open(photo_file)
            image.verify()
            photo_file.seek(0)
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            return Response({"detail": "The uploaded file is not a valid image."}, status=status.HTTP_400_BAD_REQUEST)

        try:

            slot_index = int(slot_index)

            if slot_index < 1 or slot_index > 4:

                raise ValueError

        except ValueError:

            return Response(
                {
                    "detail": (
                        "slot_index must be an integer "
                        "between 1 and 4."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # GET / CREATE SLOT
        # -------------------------------------------------

        client_photo, created = (
            ClientPhoto.objects.get_or_create(
                registration=registration,
                slot_index=slot_index,
                defaults={
                    "is_main": slot_index == 1
                }
            )
        )

        if (
            slot_index == 1
            and registration.profile_photo
            and not client_photo.photo
        ):
            client_photo.photo = registration.profile_photo
            client_photo.is_main = True

        old_pending_photo = client_photo.pending_photo
        client_photo.pending_photo = photo_file
        client_photo.pending_delete = False
        client_photo.status = ClientPhoto.Status.PENDING
        client_photo.rejection_reason = ""
        client_photo.save()
        if old_pending_photo:
            transaction.on_commit(
                lambda file=old_pending_photo: file.delete(save=False)
            )

        change = _active_profile_change(registration, request.user)
        changed_fields = _profile_change_deltas(registration, change)
        was_pending_review = (
            bool(change.pk)
            and change.status == ProfileChange.Status.PENDING_REVIEW
        )
        if not was_pending_review or change.changed_fields != changed_fields:
            change.record_submission(changed_fields)
        change.changed_fields = changed_fields
        change.status = ProfileChange.Status.PENDING_REVIEW
        change.correction_message = ""
        change.rejection_reason = ""
        change.save()

        if registration.status in (
            Registration.Status.APPROVED,
            Registration.Status.PUBLISHED,
        ):
            registration.status = Registration.Status.UNDER_REVIEW
            registration.save(update_fields=["status", "updated_at"])
            verification, _ = ProfileVerification.objects.get_or_create(
                client=request.user
            )
            verification.status = ProfileVerification.Status.UNDER_REVIEW
            verification.correction_message = ""
            verification.rejection_reason = ""
            verification.save(update_fields=[
                "status",
                "correction_message",
                "rejection_reason",
                "updated_at",
            ])
        message = (
            "Photo uploaded and sent for admin review. "
            "Existing photos remain visible until approval."
        )

        serializer = ClientPhotoSerializer(
            client_photo,
            context={
                "request": request
            }
        )

        return Response(
            {
                "message": message,
                "photo": serializer.data,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - PHOTO ACTION
#
# POST:
# /photos/<slot_index>/set-main/
#
# DELETE:
# /photos/<slot_index>/delete/
# =========================================================

class ClientPhotoActionView(APIView):

    permission_classes = [IsAuthenticated]

    # =====================================================
    # POST ACTIONS
    # =====================================================

    def post(
        self,
        request,
        slot_index,
        action
    ):

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # SET MAIN PHOTO
        # -------------------------------------------------

        if action == "set-main":

            client_photo = (
                ClientPhoto.objects.filter(
                    registration=registration,
                    slot_index=slot_index
                ).first()
            )

            if not client_photo:

                return Response(
                    {
                        "detail": "Photo not found."
                    },
                    status=status.HTTP_404_NOT_FOUND
                )

            # Cannot make pending photo main
            if (
                not client_photo.photo
                or client_photo.status
                != ClientPhoto.Status.APPROVED
            ):

                return Response(
                    {
                        "detail": (
                            "This photo is not "
                            "approved yet."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            if (
                registration.profile_photo
                and registration.profile_photo.name == client_photo.photo.name
            ):
                return Response(
                    {"message": "This is already your main photo."},
                    status=status.HTTP_200_OK,
                )

            change = _active_profile_change(registration, request.user)
            previous_pending = change.pending_profile_photo
            previous_pending_path = (
                (previous_pending.storage, previous_pending.name)
                if previous_pending
                else None
            )
            client_photo.photo.open("rb")
            try:
                change.pending_profile_photo.save(
                    client_photo.photo.name.rsplit("/", 1)[-1],
                    client_photo.photo.file,
                    save=False,
                )
            finally:
                client_photo.photo.close()
            _submit_profile_change(registration, request.user, change)
            if previous_pending_path:
                storage, file_name = previous_pending_path
                transaction.on_commit(
                    lambda storage=storage, name=file_name: storage.delete(name)
                )

            return Response(
                {
                    "message": "Main photo change sent for admin review.",
                    "status": "UNDER_REVIEW",
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "detail": "Invalid photo action."
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    def delete(self, request, slot_index, action):
        if action != "delete":
            return Response(
                {"detail": "Invalid photo action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            registration = Registration.objects.get(user=request.user)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        client_photo = ClientPhoto.objects.filter(
            registration=registration,
            slot_index=slot_index,
        ).first()
        if (
            client_photo is None
            and slot_index == 1
            and registration.profile_photo
        ):
            client_photo = ClientPhoto.objects.create(
                registration=registration,
                slot_index=1,
                is_main=True,
                photo=registration.profile_photo,
                status=ClientPhoto.Status.APPROVED,
            )
        if not client_photo:
            return Response(
                {"detail": "Photo not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        change = _active_profile_change(registration, request.user)
        if client_photo.photo:
            discarded_pending = client_photo.pending_photo
            discarded_pending_path = (
                (discarded_pending.storage, discarded_pending.name)
                if discarded_pending
                else None
            )
            client_photo.pending_photo = None
            client_photo.pending_delete = True
            client_photo.status = ClientPhoto.Status.PENDING
            client_photo.save(update_fields=[
                "pending_photo",
                "pending_delete",
                "status",
                "updated_at",
            ])
            if discarded_pending_path:
                storage, file_name = discarded_pending_path
                transaction.on_commit(
                    lambda storage=storage, name=file_name: storage.delete(name)
                )
            message = "Photo removal sent for admin review."
        else:
            pending_file = client_photo.pending_photo
            pending_file_path = (
                (pending_file.storage, pending_file.name)
                if pending_file
                else None
            )
            client_photo.delete()
            if pending_file_path:
                storage, file_name = pending_file_path
                transaction.on_commit(
                    lambda storage=storage, name=file_name: storage.delete(name)
                )
            message = "Unapproved photo upload withdrawn."

        if not _submit_profile_change(registration, request.user, change):
            _cancel_empty_profile_change(change, request.user)

        return Response(
            {
                "message": message,
                "slot_index": slot_index,
                "status": "UNDER_REVIEW" if change.changed_fields else registration.status,
            },
            status=status.HTTP_200_OK,
        )


class PendingFileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, kind, pk):
        try:
            return self._get_pending_file(request, kind, pk)
        except FileNotFoundError:
            logger.exception(
                "Pending file is missing from storage (kind=%s, object_id=%s)",
                kind,
                pk,
            )
            return Response(
                {"detail": "Pending file not found.", "code": "pending_file_not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception:
            logger.exception(
                "Pending file retrieval failed (kind=%s, object_id=%s, user_id=%s)",
                kind,
                pk,
                request.user.pk,
            )
            return Response(
                {"detail": "Pending file could not be retrieved.", "code": "pending_file_error"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _get_pending_file(self, request, kind, pk):
        if kind == "gallery-photo":
            photo = ClientPhoto.objects.select_related("registration__user").filter(pk=pk).first()
            owner = photo.registration.user if photo else None
            file_field = photo.pending_photo if photo else None
            filename = file_field.name if file_field else ""
        elif kind in ("client-identity-document", "client-additional-document"):
            registration = Registration.objects.select_related("user").filter(pk=pk).first()
            owner = registration.user if registration else None
            field_name = "identity_document" if "identity" in kind else "additional_document"
            file_field = getattr(registration, field_name) if registration else None
            filename = file_field.name if file_field else ""
        else:
            change = ProfileChange.objects.select_related("registration__user").filter(pk=pk).first()
            owner = change.registration.user if change else None
            field_name = {
                "profile-photo": "pending_profile_photo",
                "identity-document": "pending_identity_document",
                "additional-document": "pending_additional_document",
                "horoscope-file": "pending_horoscope_file",
            }.get(kind)
            file_field = getattr(change, field_name) if change and field_name else None
            filename = file_field.name if file_field else ""

        if owner and request.user != owner and getattr(request.user, "role", None) != "ADMIN":
            return Response({"detail": "You do not have access to this file."}, status=status.HTTP_403_FORBIDDEN)
        if not file_field or not filename:
            return Response(
                {"detail": "Pending file not found.", "code": "pending_file_not_found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return FileResponse(file_field.open("rb"), content_type=content_type)

# =========================================================
# CLIENT - CONVERSATIONS LIST
# =========================================================

class ConversationListView(
    generics.ListAPIView
):

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        user = self.request.user

        return (
            Conversation.objects.filter(
                Q(participant1=user)
                | Q(participant2=user)
            )
            .order_by("-updated_at")
        )


# =========================================================
# CLIENT - CONVERSATION DETAIL
# =========================================================

class ConversationDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):

        try:

            conversation = Conversation.objects.get(
                Q(participant1=request.user)
                | Q(participant2=request.user),
                pk=pk
            )

        except Conversation.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Conversation not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # MARK RECEIVED MESSAGES AS READ
        # -------------------------------------------------

        Message.objects.filter(
            conversation=conversation,
            is_read=False
        ).exclude(
            sender=request.user
        ).update(
            is_read=True
        )

        # -------------------------------------------------
        # MESSAGES
        # -------------------------------------------------

        messages = conversation.messages.all()

        message_serializer = MessageSerializer(
            messages,
            many=True,
            context={
                "request": request
            }
        )

        # -------------------------------------------------
        # CONVERSATION
        # -------------------------------------------------

        conversation_serializer = (
            ConversationSerializer(
                conversation,
                context={
                    "request": request
                }
            )
        )

        return Response(
            {
                "conversation": (
                    conversation_serializer.data
                ),
                "messages": (
                    message_serializer.data
                ),
            }
        )


# =========================================================
# CLIENT - SEND MESSAGE
# =========================================================

class SendMessageView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        from memberships.services import user_can_send_messages

        if not user_can_send_messages(request.user):
            return Response(
                {
                    "detail": "You have received a message! Upgrade to Gold or Diamond membership to reply and continue your conversation.",
                    "membership_url": "/membership",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        content = request.data.get(
            "content",
            ""
        ).strip()

        if not content:

            return Response(
                {
                    "detail": (
                        "Message content is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            conversation = Conversation.objects.get(
                Q(participant1=request.user)
                | Q(participant2=request.user),
                pk=pk
            )

        except Conversation.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Conversation not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # CREATE MESSAGE
        # -------------------------------------------------

        message = Message.objects.create(
            conversation=conversation,
            sender=request.user,
            content=content
        )

        # -------------------------------------------------
        # UPDATE CONVERSATION TIME
        # -------------------------------------------------

        conversation.updated_at = timezone.now()

        conversation.save(
            update_fields=[
                "updated_at"
            ]
        )

        serializer = MessageSerializer(
            message,
            context={
                "request": request
            }
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - START CONVERSATION
# =========================================================

class StartConversationView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):
        from memberships.services import user_can_send_messages

        target_profile_id = request.data.get(
            "profile_id"
        )

        content = request.data.get(
            "content",
            ""
        ).strip()

        if content and not user_can_send_messages(request.user):
            return Response(
                {
                    "detail": "You have received a message! Upgrade to Gold or Diamond membership to reply and continue your conversation.",
                    "membership_url": "/membership",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if not target_profile_id:

            return Response(
                {
                    "detail": (
                        "profile_id is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # FIND TARGET PROFILE
        # -------------------------------------------------

        try:

            target_registration = (
                Registration.objects.get(
                    pk=target_profile_id
                )
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Target profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        target_user = target_registration.user

        # -------------------------------------------------
        # PREVENT SELF MESSAGE
        # -------------------------------------------------

        if target_user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot message yourself."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # KEEP PARTICIPANTS ORDERED
        # -------------------------------------------------

        if request.user.id < target_user.id:

            participant1 = request.user
            participant2 = target_user

        else:

            participant1 = target_user
            participant2 = request.user

        # -------------------------------------------------
        # GET / CREATE CONVERSATION
        # -------------------------------------------------

        conversation, created = (
            Conversation.objects.get_or_create(
                participant1=participant1,
                participant2=participant2
            )
        )

        # -------------------------------------------------
        # OPTIONAL FIRST MESSAGE
        # -------------------------------------------------

        if content:

            Message.objects.create(
                conversation=conversation,
                sender=request.user,
                content=content
            )

            conversation.updated_at = (
                timezone.now()
            )

            conversation.save(
                update_fields=[
                    "updated_at"
                ]
            )

        serializer = ConversationSerializer(
            conversation,
            context={
                "request": request
            }
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )

# =========================================================
# ADMIN - HOLD REGISTRATION
# =========================================================

class RegistrationHoldView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response({"detail": "Registration not found."}, status=status.HTTP_404_NOT_FOUND)

        reason = (request.data.get("hold_reason") or "").strip()
        if not reason:
            return Response({"detail": "Hold reason is required."}, status=status.HTTP_400_BAD_REQUEST)

        registration.hold_previous_status = (
            "" if registration.status == Registration.Status.ON_HOLD
            else registration.status
        )
        registration.status = Registration.Status.ON_HOLD
        registration.hold_reason = reason
        registration.held_by = request.user
        registration.held_at = timezone.now()
        registration.save(update_fields=[
            "status",
            "hold_reason",
            "held_by",
            "held_at",
            "hold_previous_status",
        ])
        return Response({"message": "Profile put on hold.", "status": registration.status}, status=status.HTTP_200_OK)


class RegistrationUpdateHoldReasonView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def patch(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response({"detail": "Registration not found."}, status=status.HTTP_404_NOT_FOUND)

        reason = (request.data.get("hold_reason") or "").strip()
        if not reason:
            return Response({"detail": "Hold reason is required."}, status=status.HTTP_400_BAD_REQUEST)

        registration.hold_reason = reason
        registration.held_by = request.user
        registration.held_at = timezone.now()
        registration.save(update_fields=["hold_reason", "held_by", "held_at"])
        return Response({"message": "Hold reason updated.", "status": registration.status}, status=status.HTTP_200_OK)


class RegistrationReleaseHoldView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response({"detail": "Registration not found."}, status=status.HTTP_404_NOT_FOUND)

        if registration.status != Registration.Status.ON_HOLD:
            return Response({"detail": "Only on-hold profiles can be released."}, status=status.HTTP_400_BAD_REQUEST)

        restored_status = registration.hold_previous_status or Registration.Status.UNDER_REVIEW
        if restored_status not in dict(Registration.Status.choices):
            restored_status = Registration.Status.UNDER_REVIEW
        registration.status = restored_status
        registration.hold_previous_status = ""
        registration.save(update_fields=[
            "status",
            "hold_previous_status",
        ])
        return Response({"message": "Hold released.", "status": registration.status}, status=status.HTTP_200_OK)
