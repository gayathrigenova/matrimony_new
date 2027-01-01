import base64
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import FileResponse
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from registrations.models import Registration

from .models import ContactUnlock, Membership, RazorpayOrder
from .services import (
    DIAMOND_PLAN_AMOUNT,
    DIAMOND_PLAN_CONTACTS,
    GOLD_PLAN_AMOUNT,
    GOLD_PLAN_CONTACTS,
    PLAN_CONFIG,
    expire_overdue_memberships,
    get_active_membership,
    get_membership_status_payload,
    get_or_create_balance,
    mark_order_paid,
    resolve_plan,
    user_has_feature,
)


logger = logging.getLogger(__name__)
User = get_user_model()

RAZORPAY_API_URL = "https://api.razorpay.com/v1"


def _plan_for_amount(amount):
    return resolve_plan(amount=amount)


def _get_or_create_balance(user):
    return get_or_create_balance(user)


def _mark_order_paid(order, payment_id):
    balance, _ = mark_order_paid(order, payment_id)
    return balance


class PaymentServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Payments are temporarily unavailable. Please try again later."
    default_code = "payment_service_unavailable"


class RazorpayVerificationSerializer(serializers.Serializer):
    razorpay_order_id = serializers.CharField(max_length=100)
    razorpay_payment_id = serializers.RegexField(r"^[A-Za-z0-9_]+$", max_length=100)
    razorpay_signature = serializers.RegexField(r"^[A-Fa-f0-9]{64}$", max_length=64)


def _razorpay_credentials():
    key_id = (os.getenv("RAZORPAY_KEY_ID") or getattr(django_settings, "RAZORPAY_KEY_ID", "")).strip()
    key_secret = (os.getenv("RAZORPAY_KEY_SECRET") or getattr(django_settings, "RAZORPAY_KEY_SECRET", "")).strip()
    if not key_id or not key_secret:
        logger.error(
            "Razorpay credentials missing: key_id=%s, key_secret=%s.",
            "set" if key_id else "missing",
            "set" if key_secret else "missing",
        )
        raise PaymentServiceUnavailable()
    return key_id, key_secret


def _razorpay_error_summary(error):
    try:
        raw_body = error.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw_body)
        err = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(err, dict):
            code = err.get("code") or "unknown"
            desc = err.get("description") or "no description"
            return f"{code}: {desc}"
    except Exception:
        pass
    return "no details"


def _razorpay_request(method, path, payload=None):
    key_id, key_secret = _razorpay_credentials()
    credentials = base64.b64encode(f"{key_id}:{key_secret}".encode()).decode()
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"{RAZORPAY_API_URL}{path}",
        data=body,
        headers={
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "KeralakkaraMatrimony/1.0",
        },
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            data = json.loads(response.read())
    except HTTPError as error:
        logger.error(
            "Razorpay %s %s failed with HTTP %s (%s).",
            method,
            path,
            error.code,
            _razorpay_error_summary(error),
        )
        raise PaymentServiceUnavailable() from None
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        logger.error("Razorpay %s %s failed: %s.", method, path, type(error).__name__)
        raise PaymentServiceUnavailable() from None

    if not isinstance(data, dict):
        raise PaymentServiceUnavailable()
    return data


def _payment_matches_order(payment, order, expected_payment_id=None):
    payment_id = payment.get("id")
    valid_amounts = {p["amount"] for p in PLAN_CONFIG.values()}
    return (
        isinstance(payment_id, str)
        and payment_id.startswith("pay_")
        and (expected_payment_id is None or payment_id == expected_payment_id)
        and payment.get("order_id") == order.provider_order_id
        and payment.get("amount") == order.amount
        and order.amount in valid_amounts
        and payment.get("currency") == order.currency == "INR"
        and payment.get("status") == "captured"
    )


def _contact_data(profile):
    return {
        "email": profile.user.email,
        "phone": profile.phone,
        "alternate_phone": profile.alternate_phone,
        "contact_name": profile.contact_name,
        "relationship": profile.relationship,
        "contact_phone": profile.contact_phone,
        "country_code": profile.country_code,
        "extra_phone": profile.extra_phone,
    }


class ClientMembershipView(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if request.user.role != "CLIENT":
            raise PermissionDenied("Only members can manage memberships and contact credits.")


class MembershipStatusView(ClientMembershipView):
    def get(self, request):
        return Response(get_membership_status_payload(request.user))


class MembershipPlansView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        plans = []
        for key, plan in PLAN_CONFIG.items():
            plans.append({
                "key": key,
                "name": plan["name"],
                "amount": plan["amount"],
                "price": plan["amount"] // 100,
                "currency": plan["currency"],
                "duration_months": plan["duration_months"],
                "duration_label": plan["period_label"],
                "contact_limit": plan["contacts"],
                "features": dict(plan["features"]),
                "benefits": list(plan["benefits"]),
            })
        return Response({"plans": plans})


class ContactCreditBalanceView(ClientMembershipView):
    def get(self, request):
        return Response(get_membership_status_payload(request.user))


class RazorpayOrderCreateView(ClientMembershipView):
    def post(self, request):
        plan_key = str(request.data.get("plan", "gold")).lower()
        if plan_key not in PLAN_CONFIG:
            raise serializers.ValidationError({"plan": "Choose a valid plan: gold or diamond."})
        plan = PLAN_CONFIG[plan_key]
        key_id, _ = _razorpay_credentials()
        receipt = f"cc-{uuid.uuid4().hex}"
        provider_order = _razorpay_request("POST", "/orders", {
            "amount": plan["amount"],
            "currency": "INR",
            "receipt": receipt,
            "notes": {
                "user_id": str(request.user.pk),
                "plan": plan["label"],
            },
        })
        provider_order_id = provider_order.get("id")
        if (
            not isinstance(provider_order_id, str)
            or not provider_order_id.startswith("order_")
            or provider_order.get("amount") != plan["amount"]
            or provider_order.get("currency") != "INR"
        ):
            logger.error("Razorpay returned an invalid membership order.")
            raise PaymentServiceUnavailable()

        RazorpayOrder.objects.create(
            user=request.user,
            provider_order_id=provider_order_id,
            plan=plan_key,
            amount=plan["amount"],
            currency="INR",
        )
        registration = (
            Registration.objects.filter(user=request.user)
            .order_by("-created_at")
            .first()
        )
        prefill = {"email": request.user.email or ""}
        if registration:
            prefill["name"] = registration.full_name or ""
            raw_phone = (registration.phone or "").strip()
            if raw_phone:
                country_code = (registration.country_code or "+91").strip()
                prefill["contact"] = raw_phone if raw_phone.startswith("+") else f"{country_code}{raw_phone}"

        return Response({
            "key_id": key_id,
            "order_id": provider_order_id,
            "amount": plan["amount"],
            "currency": "INR",
            "plan": plan_key,
            "contacts": plan["contacts"],
            "prefill": prefill,
        }, status=status.HTTP_201_CREATED)


class RazorpayPaymentVerifyView(ClientMembershipView):
    def post(self, request):
        serializer = RazorpayVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        order = RazorpayOrder.objects.filter(
            provider_order_id=values["razorpay_order_id"],
            user=request.user,
        ).first()
        if not order:
            raise NotFound("Membership order not found.")

        _, key_secret = _razorpay_credentials()
        signed_payload = (
            f"{order.provider_order_id}|{values['razorpay_payment_id']}"
        ).encode()
        expected_signature = hmac.new(
            key_secret.encode(),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(
            expected_signature,
            values["razorpay_signature"],
        ):
            raise serializers.ValidationError(
                {"detail": "The payment signature could not be verified."}
            )

        payment = _razorpay_request(
            "GET",
            f"/payments/{values['razorpay_payment_id']}",
        )
        if not _payment_matches_order(
            payment,
            order,
            values["razorpay_payment_id"],
        ):
            raise serializers.ValidationError(
                {"detail": "The payment has not been captured for this membership order."}
            )

        balance, _ = mark_order_paid(order, values["razorpay_payment_id"])
        _, plan = resolve_plan(order.plan, order.amount)
        membership_payload = get_membership_status_payload(request.user)
        return Response({
            "message": f"{plan['name']} activated. {plan['contacts']} contact credits were added.",
            "contacts_remaining": membership_payload["contacts_remaining"],
            "contacts_purchased": balance.total_contacts_purchased,
            "membership": membership_payload,
        })


class RazorpayWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        webhook_secret = (
            os.getenv("RAZORPAY_WEBHOOK_SECRET")
            or getattr(django_settings, "RAZORPAY_WEBHOOK_SECRET", "")
        ).strip()
        if not webhook_secret:
            raise PaymentServiceUnavailable()

        signature = request.headers.get("X-Razorpay-Signature", "")
        expected_signature = hmac.new(
            webhook_secret.encode(),
            request.body,
            hashlib.sha256,
        ).hexdigest()
        if not signature or not hmac.compare_digest(expected_signature, signature):
            return Response(
                {"detail": "Invalid webhook signature."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            event = json.loads(request.body)
        except json.JSONDecodeError:
            return Response(
                {"detail": "Invalid webhook payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(event, dict) or event.get("event") != "payment.captured":
            return Response({"message": "Event ignored."})

        payload = event.get("payload")
        payment_payload = payload.get("payment") if isinstance(payload, dict) else None
        payment = payment_payload.get("entity") if isinstance(payment_payload, dict) else None
        if not isinstance(payment, dict):
            return Response(
                {"detail": "Invalid captured payment payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        provider_order_id = payment.get("order_id")
        order = RazorpayOrder.objects.filter(
            provider_order_id=provider_order_id,
        ).first()
        if not order:
            return Response({"message": "Membership order not found."})
        if not _payment_matches_order(payment, order):
            logger.warning(
                "Razorpay capture did not match membership order %s.",
                order.provider_order_id,
            )
            return Response(
                {"detail": "Captured payment does not match the membership order."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        mark_order_paid(order, payment["id"])
        return Response({"message": "Payment recorded."})


class ContactUnlockView(ClientMembershipView):
    def post(self, request, profile_id):
        profile = Registration.objects.select_related("user").filter(
            pk=profile_id,
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        ).first()
        if not profile:
            candidate = Registration.objects.select_related("user").filter(
                pk=profile_id,
            ).first()
            reason = (
                "missing_profile"
                if candidate is None
                else "profile_not_published"
                if candidate.status != Registration.Status.PUBLISHED
                else "profile_owner_inactive"
            )
            logger.warning(
                "Contact unlock returned 404: reason=%s profile_id=%s requester_id=%s.",
                reason,
                profile_id,
                request.user.pk,
            )
            raise NotFound("Published profile not found.")
        if profile.user_id == request.user.pk:
            raise serializers.ValidationError(
                {"detail": "You cannot unlock your own contact details."}
            )

        with transaction.atomic():
            expire_overdue_memberships(user=request.user)
            active_membership = get_active_membership(request.user, lock=True)
            has_any_membership = Membership.objects.filter(user=request.user).exists()
            balance = get_or_create_balance(request.user)

            unlock = ContactUnlock.objects.filter(
                viewer=request.user,
                profile=profile,
            ).first()

            if not unlock:
                if active_membership is not None:
                    if active_membership.contacts_used >= active_membership.contact_limit:
                        return Response(
                            {
                                "detail": "You have reached your membership contact view limit.",
                                "contacts_remaining": 0,
                                "membership_url": "/membership",
                            },
                            status=status.HTTP_402_PAYMENT_REQUIRED,
                        )
                    active_membership.contacts_used += 1
                    active_membership.save(update_fields=["contacts_used", "updated_at"])
                    remaining = active_membership.remaining_contacts
                    balance.remaining_contacts = remaining
                    balance.save(update_fields=["remaining_contacts", "updated_at"])
                    ContactUnlock.objects.create(
                        viewer=request.user,
                        profile=profile,
                        membership=active_membership,
                    )
                elif has_any_membership:
                    return Response(
                        {
                            "detail": "Your membership has expired. Renew or upgrade to view contact details.",
                            "contacts_remaining": 0,
                            "membership_url": "/membership",
                        },
                        status=status.HTTP_402_PAYMENT_REQUIRED,
                    )
                else:
                    if balance.remaining_contacts < 1:
                        return Response(
                            {
                                "detail": "You have no contact credits remaining.",
                                "contacts_remaining": 0,
                                "membership_url": "/membership",
                            },
                            status=status.HTTP_402_PAYMENT_REQUIRED,
                        )
                    ContactUnlock.objects.create(
                        viewer=request.user,
                        profile=profile,
                    )
                    balance.remaining_contacts -= 1
                    balance.save(update_fields=["remaining_contacts", "updated_at"])

            if active_membership is not None:
                contacts_remaining = active_membership.remaining_contacts
            elif has_any_membership:
                contacts_remaining = 0
            else:
                contacts_remaining = balance.remaining_contacts

        return Response({
            "contact": _contact_data(profile),
            "contacts_remaining": contacts_remaining,
            "already_unlocked": unlock is not None,
        })


class ProfileHoroscopeView(ClientMembershipView):
    def get(self, request, profile_id):
        profile = Registration.objects.select_related("user").filter(
            pk=profile_id,
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        ).first()
        if not profile:
            raise NotFound("Published profile not found.")

        is_owner = profile.user_id == request.user.pk
        if not is_owner and not user_has_feature(request.user, "horoscope_access"):
            raise PermissionDenied(
                "An active Gold or Diamond membership is required to view horoscopes."
            )

        if not profile.horoscope_file:
            return Response(
                {"detail": "No horoscope file has been uploaded for this profile."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            horoscope_file = profile.horoscope_file.open("rb")
        except OSError:
            logger.exception(
                "Unable to open horoscope file for registration %s.",
                profile.pk,
            )
            return Response(
                {"detail": "The stored horoscope file could not be opened."},
                status=status.HTTP_404_NOT_FOUND,
            )

        content_type = (
            mimetypes.guess_type(profile.horoscope_file.name)[0]
            or "image/jpeg"
        )
        response = FileResponse(horoscope_file, content_type=content_type)
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response
