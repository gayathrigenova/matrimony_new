import base64
import logging
import os
import re
import smtplib
from email.mime.image import MIMEImage
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives, send_mail
from django.template.loader import render_to_string
from django.utils import timezone


logger = logging.getLogger(__name__)


def safe_email_error(exc, sensitive_values=()):
    response = getattr(exc, "smtp_error", None)
    if isinstance(response, bytes):
        response = response.decode("utf-8", errors="replace")
    detail = str(response if response is not None else exc)
    for secret in (
        settings.EMAIL_HOST_PASSWORD,
        settings.EMAIL_HOST_USER,
        getattr(settings, "RESEND_API_KEY", ""),
        *sensitive_values,
    ):
        if secret:
            detail = detail.replace(str(secret), "[redacted]")
    detail = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        "[redacted email]",
        detail,
    )
    detail = re.sub(r"\b\d{6}\b", "[redacted code]", detail)
    return detail.replace("\r", " ").replace("\n", " ")[:500]


def send_profile_email(subject, body, recipient):
    if not recipient or not recipient.strip():
        logger.warning("Profile notification skipped: recipient email is missing.")
        return False
    try:
        sent_count = send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [recipient.strip()],
            fail_silently=False,
        )
    except (
        OSError,
        smtplib.SMTPException,
        ImproperlyConfigured,
        ValueError,
    ) as exc:
        logger.error(
            "Profile notification delivery failed: exception=%s smtp_code=%s "
            "detail=%s",
            type(exc).__name__,
            getattr(exc, "smtp_code", None),
            safe_email_error(exc, (recipient,)),
        )
        return False
    if sent_count != 1:
        logger.error("Profile notification was not accepted by the configured email backend.")
        return False
    return True


def _profile_label(registration):
    return registration.matrimony_id or f"Profile #{registration.pk}"


def _format_changed_fields(changed_fields):
    if not changed_fields:
        return "Profile details were updated."
    labels = []
    for item in changed_fields:
        if not isinstance(item, dict):
            continue
        field = item.get("field_name", "profile")
        label = field.replace("_", " ").strip().title()
        if item.get("slot_index"):
            label += f" (photo slot {item['slot_index']})"
        labels.append(label)
    return ", ".join(dict.fromkeys(labels)) or "Profile details were updated."


def notify_registration_completed(registration):
    matrimony_id = registration.matrimony_id or ""
    full_name = registration.full_name or "there"
    matrimony_id_text = (
        f"Your Matrimony ID: {matrimony_id}\n\n"
        if matrimony_id else ""
    )
    text_body = (
        f"Hello {full_name},\n\n"
        "Thank you for submitting your profile to Keralakkara Matrimony. "
        "Your profile has been successfully received and is currently under "
        "verification by our team.\n\n"
        f"{matrimony_id_text}"
        "Once your profile is verified and published, you will receive a "
        "separate email with your login credentials.\n\n"
        "Warm regards,\nKeralakkara Matrimony"
    )

    try:
        html_body = render_to_string(
            "notifications/registration_confirmation_email.html",
            {
                "full_name": full_name,
                "matrimony_id": matrimony_id,
            },
        )
        email = EmailMultiAlternatives(
            subject="Your Keralakkara Matrimony Profile is Under Verification",
            body=text_body,
            from_email="info@keralakkaramatrimony.com",
            to=[registration.user.email],
        )
        email.attach_alternative(html_body, "text/html")
        sent_count = email.send(fail_silently=False)
    except Exception as exc:
        logger.error(
            "Registration confirmation email delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(exc, (registration.user.email,)),
        )
        return False

    if sent_count != 1:
        logger.error(
            "Registration confirmation email was not accepted by the configured email backend."
        )
        return False
    return True


def notify_admin_new_registration(registration):
    recipient = os.getenv("ADMIN_NOTIFICATION_EMAIL", "").strip()
    dashboard_url = settings.FRONTEND_URL
    link = f"{dashboard_url}/admin0005/view/{registration.pk}" if dashboard_url else ""
    body = (
        f"New registration ready for admin review.\n"
        f"Name: {registration.full_name}\n"
        f"Profile ID: {_profile_label(registration)}\n"
        f"Registration date: {timezone.localtime(registration.created_at).strftime('%B %d, %Y')}\n"
        "Status: PENDING"
    )
    if link:
        body += f"\nReview: {link}"
    send_profile_email("New Matrimony registration requires review", body, recipient)


def notify_admin_profile_change(registration, changed_fields=None):
    recipient = os.getenv("ADMIN_NOTIFICATION_EMAIL", "").strip()
    dashboard_url = settings.FRONTEND_URL
    link = f"{dashboard_url}/admin0005/view/{registration.pk}" if dashboard_url else ""
    if changed_fields is None:
        change = registration.profile_changes.filter(
            status="PENDING_REVIEW"
        ).first()
        changed_fields = change.changed_fields if change else []
    review_context = (
        "previously approved profile submitted for re-approval"
        if registration.status in ("APPROVED", "PUBLISHED")
        else "profile update ready for admin review"
    )
    body = (
        f"{registration.full_name} ({_profile_label(registration)}) "
        f"submitted a {review_context}.\n"
        f"Update details: {_format_changed_fields(changed_fields)}"
    )
    if link:
        body += f"\nReview: {link}"
    send_profile_email("Matrimony profile update requires review", body, recipient)


def notify_client_profile_update(registration, changed_fields):
    dashboard_url = settings.FRONTEND_URL
    send_profile_email(
        "Your Matrimony profile has been updated",
        (
            f"Hello {registration.full_name},\n\n"
            "Your profile update was saved successfully.\n"
            f"Update details: {_format_changed_fields(changed_fields)}\n\n"
            "The update may require admin re-approval before it appears on "
            "your published profile. You can review your profile here: "
            f"{dashboard_url}/login"
        ),
        registration.user.email,
    )


def notify_profile_update(registration, changed_fields):
    notify_admin_profile_change(registration, changed_fields)


def profile_approval_email_context(full_name, updated=False):
    dashboard_url = settings.FRONTEND_URL
    detail = (
        "Your updated details and images have been reviewed and approved by our "
        "verification team. The latest approved information is now published on "
        "your profile."
        if updated else
        "Your profile has been approved and published."
    )
    return {
        "full_name": full_name or "Member",
        "detail": detail,
        "approval_heading": (
            "Your Updated Profile Has Been Approved"
            if updated else "Your Profile Has Been Approved"
        ),
        "profile_url": f"{dashboard_url}/login",
        "logo_cid": "keralakkara-matrimony-logo",
    }


def profile_approval_email_text(context):
    return (
        f"Hello {context['full_name']},\n\n"
        f"{context['detail']}\n\n"
        "Profile Status: Published\n"
        f"View Your Profile: {context['profile_url']}\n\n"
        "Need Assistance? +91 75590 80005\n"
        "support@keralakkaramatrimony.com\n\n"
        "Keralakkara Matrimony"
    )


def profile_approval_logo_path():
    return Path(settings.BASE_DIR) / "src" / "assets" / "logo_km1.png"


def notify_client_interest_accepted(recipient, sender_name, accepted_member_name):
    """Email the interest sender after the receiver accepts their request."""
    recipient = (recipient or "").strip()
    if not recipient:
        logger.warning("Interest acceptance email skipped: sender email is missing.")
        return False

    context = {
        "sender_name": sender_name or "Member",
        "accepted_member_name": accepted_member_name or "A member",
        "website_url": "https://keralakkaramatrimony.com",
        "logo_cid": "keralakkara-matrimony-logo",
    }
    subject = "Your Interest Has Been Accepted – Keralakkara Matrimony"
    text = (
        f"Dear {context['sender_name']},\n\n"
        "Good news!\n\n"
        f"{context['accepted_member_name']} has accepted your interest request "
        "on Keralakkara Matrimony.\n\n"
        "You can now visit their profile and explore the match further.\n\n"
        "Thank you for choosing Keralakkara Matrimony!\n\n"
        "Best Regards,\nKeralakkara Matrimony Team\n"
        f"{context['website_url']}"
    )

    try:
        html = render_to_string(
            "notifications/interest_accepted_email.html",
            context,
        )
        email = EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email="support@keralakkaramatrimony.com",
            to=[recipient],
        )
        email.attach_alternative(html, "text/html")
        logo = MIMEImage(profile_approval_logo_path().read_bytes(), _subtype="png")
        logo.add_header("Content-ID", f"<{context['logo_cid']}>")
        logo.add_header(
            "Content-Disposition",
            "inline",
            filename="keralakkara-matrimony-logo.png",
        )
        email.attach(logo)
        sent_count = email.send(fail_silently=False)
    except Exception as exc:
        logger.error(
            "Interest acceptance email delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(exc, (recipient,)),
        )
        return False

    if sent_count != 1:
        logger.error(
            "Interest acceptance email was not accepted by the configured email backend."
        )
        return False
    return True


def notify_client_interest_received(recipient, receiver_name, sender_name):
    """Email a member after a new interest request is committed."""
    recipient = (recipient or "").strip()
    if not recipient:
        logger.warning("Interest received email skipped: recipient email is missing.")
        return False

    context = {
        "receiver_name": receiver_name or "Member",
        "sender_name": sender_name or "A member",
        "website_url": "https://keralakkaramatrimony.com",
        "logo_cid": "keralakkara-matrimony-logo",
    }
    try:
        html = render_to_string("notifications/interest_received_email.html", context)
        email = EmailMultiAlternatives(
            subject="New Interest Received – Keralakkara Matrimony",
            body=(
                f"Dear {context['receiver_name']},\n\n"
                "You have received a new interest request on Keralakkara Matrimony!\n\n"
                f"{context['sender_name']} has expressed interest in your profile.\n\n"
                "Please log in to your account to view the interest and respond.\n\n"
                "Thank you for choosing Keralakkara Matrimony!\n\n"
                "Best Regards,\nKeralakkara Matrimony Team\n"
                f"{context['website_url']}"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        email.attach_alternative(html, "text/html")
        logo = MIMEImage(profile_approval_logo_path().read_bytes(), _subtype="png")
        logo.add_header("Content-ID", f"<{context['logo_cid']}>")
        logo.add_header("Content-Disposition", "inline", filename="keralakkara-matrimony-logo.png")
        email.attach(logo)
        sent_count = email.send(fail_silently=False)
    except Exception as exc:
        logger.error(
            "Interest received email delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(exc, (recipient,)),
        )
        return False

    if sent_count != 1:
        logger.error("Interest received email was not accepted by the configured email backend.")
        return False
    return True


def profile_approval_logo_data_uri():
    encoded_logo = base64.b64encode(profile_approval_logo_path().read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded_logo}"


def build_profile_approval_email(full_name, recipient, updated=False):
    context = profile_approval_email_context(full_name, updated)
    subject = (
        "Your Updated Matrimony Profile Has Been Approved"
        if updated else "Your Matrimony Profile Has Been Approved"
    )
    html = render_to_string(
        "notifications/profile_approval_email.html",
        context,
    )
    email = EmailMultiAlternatives(
        subject=subject,
        body=profile_approval_email_text(context),
        from_email="support@keralakkaramatrimony.com",
        to=[recipient.strip()],
    )
    email.attach_alternative(html, "text/html")
    logo = MIMEImage(profile_approval_logo_path().read_bytes(), _subtype="png")
    logo.add_header("Content-ID", f"<{context['logo_cid']}>")
    logo.add_header(
        "Content-Disposition",
        "inline",
        filename="keralakkara-matrimony-logo.png",
    )
    email.attach(logo)
    return email


def notify_client_approval(registration, updated=False):
    context = profile_approval_email_context(registration.full_name, updated)
    subject = (
        "Your Updated Matrimony Profile Has Been Approved"
        if updated else "Your Matrimony Profile Has Been Approved"
    )
    text = profile_approval_email_text(context)
    if not registration.user.email or not registration.user.email.strip():
        return send_profile_email(subject, text, registration.user.email)
    try:
        email = build_profile_approval_email(
            registration.full_name,
            registration.user.email,
            updated=updated,
        )
        sent_count = email.send(fail_silently=False)
        if sent_count != 1:
            logger.error(
                "Approval notification was not accepted by the configured email backend."
            )
            return False
        return True
    except Exception as exc:
        logger.error(
            "Approval notification delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(exc, (registration.user.email,)),
        )
        return send_profile_email(subject, text, registration.user.email)


def notify_account_deactivation_approved(user):
    subject = "Your Keralakkara Matrimony Account Has Been Deactivated"
    text = (
        f"Hello {user.full_name or 'Member'},\n\n"
        "Your account deactivation request has been approved by our administration team. "
        "Your profile and account data have been retained securely.\n\n"
        "Support: support@keralakkaramatrimony.com"
    )
    if not user.email or not user.email.strip():
        return send_profile_email(subject, text, user.email)
    try:
        html = render_to_string(
            "notifications/account_deactivation_email.html",
            {
                "full_name": user.full_name or "Member",
                "dashboard_url": settings.FRONTEND_URL,
            },
        )
        email = EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email="support@keralakkaramatrimony.com",
            to=[user.email],
        )
        email.attach_alternative(html, "text/html")
        email.send(fail_silently=False)
    except Exception as exc:
        logger.error(
            "Deactivation approval delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(exc, (user.email,)),
        )
        return send_profile_email(subject, text, user.email)
    return True


def notify_client_decision(registration, status_label, message=""):
    text = f"Your Matrimony profile status is now {status_label}."
    if message:
        text += f"\n\nAdmin message: {message}"
    text += (
        "\n\nPlease log in to review your profile: "
        + settings.FRONTEND_URL
        + "/login\nSupport: support@keralakkaramatrimony.com"
    )
    subject = (
        "Update about your Matrimony profile"
    )
    try:
        html = render_to_string(
            "notifications/profile_correction_email.html",
            {
                "full_name": registration.full_name,
                "status_label": status_label,
                "message": message,
                "dashboard_url": settings.FRONTEND_URL,
            },
        )
        email = EmailMultiAlternatives(
            subject=subject,
            body=text,
            from_email="support@keralakkaramatrimony.com",
            to=[registration.user.email],
        )
        email.attach_alternative(html, "text/html")
        email.send(fail_silently=False)
    except Exception:
        send_profile_email(subject, text, registration.user.email)


def notify_client_credentials(registration, temp_password):
    """Send welcome email with login credentials when a profile is published."""
    matrimony_id = registration.matrimony_id or ""
    username = registration.user.email
    full_name = registration.full_name or "there"
    text_body = (
        f"Hello {full_name},\n\n"
        "Congratulations! Welcome to Keralakkara Matrimony. Your profile has "
        "been successfully verified and published.\n\n"
        "Your login credentials are:\n"
        f"  Your Matrimony ID  : {matrimony_id}\n"
        f"  Username           : {username}\n"
        f"  Temporary Password : {temp_password}\n\n"
        "Please log in and change your password immediately.\n\n"
        "Warm regards,\nKeralakkara Matrimony"
    )
    try:
        html_body = render_to_string(
            "notifications/credentials_email.html",
            {
                "full_name": full_name,
                "matrimony_id": matrimony_id,
                "username": username,
                "temp_password": temp_password,
            },
        )
        email = EmailMultiAlternatives(
            subject="Welcome to Keralakkara Matrimony — Your Login Credentials",
            body=text_body,
            from_email="info@keralakkaramatrimony.com",
            to=[registration.user.email],
        )
        email.attach_alternative(html_body, "text/html")
        sent_count = email.send(fail_silently=False)
    except Exception as exc:
        logger.error(
            "Credentials email delivery failed: exception=%s detail=%s",
            type(exc).__name__,
            safe_email_error(
                exc,
                (registration.user.email, temp_password),
            ),
        )
        return False
    if sent_count != 1:
        logger.error(
            "Credentials email was not accepted by the configured email backend."
        )
        return False
    return True
