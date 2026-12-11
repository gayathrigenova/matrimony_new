import logging
import re
from datetime import datetime, timezone as datetime_timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from memberships.models import Membership
from memberships.services import resolve_plan

from .models import Registration
from .verification import (
    _genova_auth_signature,
    _genova_response_indicates_failure,
)


logger = logging.getLogger(__name__)

NEW_INTEREST_MESSAGE = (
    "You have received a new interest from Member ID {member_id} "
    "on Keralakkara Matrimony. Log in to your account to view the details."
)
GOLD_PAYMENT_MESSAGE = (
    "Dear {member_id}, we have successfully received your payment of Rs. {amount}. "
    "Your 3-month membership plan has been activated on Keralakkara Matrimony. "
    "Thank you!"
)
DIAMOND_PAYMENT_MESSAGE = (
    "Dear Member, your payment has been received successfully. "
    "Your Keralakkara Matrimony Diamond Plan is now active."
)
# The verified Gold payment and Gold activation are one atomic mark_order_paid
# event. Gold's payment template already confirms activation, so this separate
# activation template must not be sent for that same event.
GOLD_ACTIVATION_MESSAGE = (
    "Your Keralakkara Matrimony membership has been successfully upgraded to the "
    "Gold Plan. Your plan is now active. Thank you for choosing Keralakkara Matrimony."
)
PLAN_EXPIRY_BEFORE_MESSAGE = (
    "Dear {member_name}, your Keralakkara Matrimony membership plan will expire on "
    "{expiry_date}. Renew your plan to continue enjoying premium benefits. "
    "- Keralakkara Matrimony"
)
PLAN_EXPIRED_MESSAGE = (
    "Dear {member_name}, your Keralakkara Matrimony membership plan has expired. "
    "Renew your plan today to continue accessing premium features. "
    "- Keralakkara Matrimony"
)


def _normalize_phone(phone, country_code=None):
    raw = str(phone or "").strip()
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        normalized = digits
    elif len(digits) == 10:
        prefix = re.sub(r"\D", "", country_code or settings.SMS_DEFAULT_COUNTRY_CODE)
        normalized = prefix + digits
    else:
        normalized = digits
    if not 8 <= len(normalized) <= 15 or normalized.startswith("0"):
        return None
    return f"+{normalized}"


def _send_genova_template_sms(event, phone, template_id, message, detailed_result=False):
    def result(status):
        return status if detailed_result else status == "sent"

    if settings.DEBUG:
        logger.info("Genova SMS skipped: event=%s reason=development_mode", event)
        return result("failed")

    access_token = settings.GENOVA_SMS_ACCESS_TOKEN
    access_token_key = settings.GENOVA_SMS_ACCESS_TOKEN_KEY
    if not access_token or not access_token_key:
        missing = []
        if not access_token:
            missing.append("SMS_ACCESS_TOKEN")
        if not access_token_key:
            missing.append("SMS_ACCESS_TOKEN_KEY")
        logger.warning(
            "Genova SMS skipped: event=%s reason=missing_configuration fields=%s",
            event,
            ",".join(missing),
        )
        return result("failed")

    expire = int(datetime.now(datetime_timezone.utc).timestamp()) + 60
    signature = _genova_auth_signature(access_token, access_token_key, expire)
    payload = {
        "RequestFor": "send-sms",
        "accessToken": access_token,
        "expire": expire,
        "authSignature": signature,
        "route": settings.GENOVA_SMS_ROUTE,
        "smsHeader": settings.GENOVA_SMS_HEADER,
        "messageContent": message,
        "recipients": phone,
        "contentType": settings.GENOVA_SMS_CONTENT_TYPE,
        "entityId": settings.GENOVA_SMS_ENTITY_ID,
        "templateId": template_id,
        "removeDuplicateNumbers": "1",
    }
    if settings.GENOVA_SMS_WEBHOOK_ID:
        payload["webHookId"] = settings.GENOVA_SMS_WEBHOOK_ID

    request = Request(
        settings.GENOVA_SMS_API_URL,
        data=urlencode(payload).encode("ascii"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=settings.SMS_TIMEOUT) as response:
            try:
                response_body = response.read(65536)
            except Exception:
                response_body = b""
            if (
                not 200 <= response.status < 300
                or _genova_response_indicates_failure(response_body)
            ):
                logger.warning(
                    "Genova SMS rejected: event=%s template=%s status=%s",
                    event,
                    template_id,
                    response.status,
                )
                return result("failed")
    except HTTPError as exc:
        logger.warning(
            "Genova SMS failed: event=%s template=%s exception=%s status=%s",
            event,
            template_id,
            type(exc).__name__,
            getattr(exc, "code", None),
        )
        return result("failed")
    except (URLError, OSError, ValueError) as exc:
        logger.warning(
            "Genova SMS outcome unknown: event=%s template=%s exception=%s",
            event,
            template_id,
            type(exc).__name__,
        )
        return result("unknown")

    logger.info("Genova SMS accepted: event=%s template=%s", event, template_id)
    return result("sent")


def send_membership_expiry_notification(notification_id):
    """Send one queued expiry event. Definite failures are safe to retry."""
    from django.db import transaction
    from django.utils import timezone

    from memberships.models import MembershipExpiryReminder

    try:
        with transaction.atomic():
            delivery = MembershipExpiryReminder.objects.select_for_update().select_related(
                "membership",
            ).get(pk=notification_id)
            if delivery.status in {
                MembershipExpiryReminder.Status.SENT,
                MembershipExpiryReminder.Status.SENDING,
                MembershipExpiryReminder.Status.UNKNOWN,
                MembershipExpiryReminder.Status.SKIPPED,
            }:
                return delivery.status == MembershipExpiryReminder.Status.SENT
            if delivery.scheduled_for > timezone.now():
                return False
            delivery.status = MembershipExpiryReminder.Status.SENDING
            delivery.attempt_count += 1
            delivery.last_attempt_at = timezone.now()
            delivery.last_error = ""
            delivery.save(update_fields=(
                "status", "attempt_count", "last_attempt_at", "last_error",
            ))

        membership = delivery.membership
        if (
            delivery.notification_type == MembershipExpiryReminder.NotificationType.BEFORE_EXPIRY
            and membership.expires_at <= timezone.now()
        ):
            MembershipExpiryReminder.objects.filter(pk=delivery.pk).update(
                status=MembershipExpiryReminder.Status.SKIPPED,
                last_error="membership_already_expired",
            )
            return False
        registration = (
            Registration.objects.filter(
                user_id=membership.user_id,
                phone_verified=True,
            )
            .exclude(phone__isnull=True)
            .exclude(phone="")
            .order_by("-created_at")
            .first()
        )
        if not registration:
            outcome = "failed"
            error = "missing_verified_phone"
        else:
            phone = _normalize_phone(registration.phone, registration.phone_country_code)
            if not phone:
                outcome = "failed"
                error = "invalid_recipient"
            elif delivery.notification_type == MembershipExpiryReminder.NotificationType.BEFORE_EXPIRY:
                template_id = settings.GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID
                if not template_id:
                    outcome = "failed"
                    error = "missing_template_configuration"
                else:
                    message = PLAN_EXPIRY_BEFORE_MESSAGE.format(
                        member_name=registration.full_name,
                        expiry_date=membership.expires_at.strftime("%d-%m-%Y"),
                    )
                    outcome = _send_genova_template_sms(
                        "membership_expiry_before",
                        phone,
                        template_id,
                        message,
                        detailed_result=True,
                    )
                    error = "" if outcome == "sent" else "provider_delivery_failed"
            else:
                template_id = settings.GENOVA_PLAN_EXPIRED_TEMPLATE_ID
                if not template_id:
                    outcome = "failed"
                    error = "missing_template_configuration"
                else:
                    message = PLAN_EXPIRED_MESSAGE.format(member_name=registration.full_name)
                    outcome = _send_genova_template_sms(
                        "membership_expired",
                        phone,
                        template_id,
                        message,
                        detailed_result=True,
                    )
                    error = "" if outcome == "sent" else "provider_delivery_failed"

        now = timezone.now()
        if outcome == "sent":
            status = MembershipExpiryReminder.Status.SENT
            error = ""
            logger.info(
                "Membership expiry SMS delivered: membership=%s event=%s",
                membership.pk,
                delivery.notification_type,
            )
        elif outcome == "unknown":
            # An ambiguous transport failure may have been accepted by Genova.
            # Do not retry automatically, since that could send a duplicate.
            status = MembershipExpiryReminder.Status.UNKNOWN
        else:
            status = MembershipExpiryReminder.Status.FAILED
            logger.warning(
                "Membership expiry SMS failed: membership=%s event=%s reason=%s",
                membership.pk,
                delivery.notification_type,
                error,
            )
        MembershipExpiryReminder.objects.filter(pk=delivery.pk).update(
            status=status,
            sent_at=now if status == MembershipExpiryReminder.Status.SENT else None,
            last_error=error,
        )
        return status == MembershipExpiryReminder.Status.SENT
    except Exception as exc:
        logger.error(
            "Membership expiry SMS processing failed: notification=%s exception=%s",
            notification_id,
            type(exc).__name__,
        )
        try:
            MembershipExpiryReminder.objects.filter(
                pk=notification_id,
                status=MembershipExpiryReminder.Status.SENDING,
            ).update(
                status=MembershipExpiryReminder.Status.UNKNOWN,
                last_error="processing_outcome_unknown",
            )
        except Exception:
            pass
        return False


def send_interest_received_sms(receiver_profile_id, sender_user_id):
    try:
        receiver_profile = Registration.objects.select_related("user").get(
            pk=receiver_profile_id,
            status=Registration.Status.PUBLISHED,
            user__is_active=True,
        )
        if not receiver_profile.phone_verified:
            logger.warning(
                "Genova SMS skipped: event=new_interest reason=recipient_phone_unverified"
            )
            return False
        sender_profile = (
            Registration.objects.filter(
                user_id=sender_user_id,
                status=Registration.Status.PUBLISHED,
            )
            .exclude(matrimony_id__isnull=True)
            .exclude(matrimony_id="")
            .order_by("-created_at")
            .first()
        )
        if not sender_profile:
            logger.warning("Genova SMS skipped: event=new_interest reason=missing_member_id")
            return False

        phone = _normalize_phone(
            receiver_profile.phone,
            receiver_profile.phone_country_code,
        )
        if not phone:
            logger.warning("Genova SMS skipped: event=new_interest reason=invalid_recipient")
            return False

        message = NEW_INTEREST_MESSAGE.format(member_id=sender_profile.matrimony_id)
        return _send_genova_template_sms(
            "new_interest",
            phone,
            settings.GENOVA_NEW_INTEREST_TEMPLATE_ID,
            message,
        )
    except Exception as exc:
        logger.error(
            "Genova SMS failed: event=new_interest exception=%s",
            type(exc).__name__,
        )
        return False


def send_membership_payment_sms(membership_id):
    try:
        membership = Membership.objects.select_related(
            "user",
            "order",
        ).get(pk=membership_id)
        registration = (
            Registration.objects.filter(
                user_id=membership.user_id,
                status=Registration.Status.PUBLISHED,
            )
            .exclude(phone__isnull=True)
            .exclude(phone="")
            .order_by("-created_at")
            .first()
        )
        if not registration:
            logger.warning(
                "Genova SMS skipped: event=membership_payment membership=%s reason=missing_phone",
                membership_id,
            )
            return False

        phone = _normalize_phone(registration.phone, registration.phone_country_code)
        if not phone:
            logger.warning(
                "Genova SMS skipped: event=membership_payment membership=%s reason=invalid_recipient",
                membership_id,
            )
            return False

        plan_key, _ = resolve_plan(membership.plan, membership.order.amount)
        if plan_key == "gold":
            if not registration.matrimony_id:
                logger.warning(
                    "Genova SMS skipped: event=gold_payment membership=%s reason=missing_member_id",
                    membership_id,
                )
                return False
            amount_rupees = membership.order.amount // 100
            message = GOLD_PAYMENT_MESSAGE.format(
                member_id=registration.matrimony_id,
                amount=amount_rupees,
            )
            template_id = settings.GENOVA_GOLD_PAYMENT_TEMPLATE_ID
            event = "gold_payment"
        else:
            message = DIAMOND_PAYMENT_MESSAGE
            template_id = settings.GENOVA_DIAMOND_PAYMENT_TEMPLATE_ID
            event = "diamond_payment"

        return _send_genova_template_sms(event, phone, template_id, message)
    except Exception as exc:
        logger.error(
            "Genova SMS failed: event=membership_payment membership=%s exception=%s",
            membership_id,
            type(exc).__name__,
        )
        return False
