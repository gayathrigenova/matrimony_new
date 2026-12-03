import string

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from adminpanel.models import ProfileVerification
from notifications.emailing import notify_client_credentials
from registrations.models import ProfileLifecycleEvent, Registration


class CredentialsEmailDeliveryError(Exception):
    pass


def _new_temporary_password():
    return get_random_string(
        20,
        allowed_chars=string.ascii_letters + string.digits + "!@#$%",
    )


def _lock_registration_and_user(registration_id):
    user_id = Registration.objects.values_list(
        "user_id", flat=True
    ).get(pk=registration_id)
    user = get_user_model().objects.select_for_update().get(pk=user_id)
    registration = Registration.objects.select_for_update().get(
        pk=registration_id,
        user_id=user.pk,
    )
    return registration, user


@transaction.atomic
def publish_registration(registration_id, admin_user):
    registration, user = _lock_registration_and_user(registration_id)
    if registration.status != Registration.Status.APPROVED:
        return registration, False

    if not registration.matrimony_id:
        registration.save(update_fields=["matrimony_id"])

    if not user.is_active:
        return registration, False

    temporary_password = _new_temporary_password()
    user.set_password(temporary_password)
    if not user.username and registration.matrimony_id:
        user.username = registration.matrimony_id
    user.save(update_fields=["password", "username", "updated_at"])

    registration.status = Registration.Status.PUBLISHED
    registration.published_at = timezone.now()
    registration.save(
        update_fields=["status", "published_at", "updated_at"]
    )

    verification, _ = ProfileVerification.objects.get_or_create(
        client=user
    )
    verification.status = ProfileVerification.Status.APPROVED
    verification.assigned_admin = admin_user
    verification.reviewed_at = timezone.now()
    verification.save(
        update_fields=[
            "status",
            "assigned_admin",
            "reviewed_at",
            "updated_at",
        ]
    )

    transaction.on_commit(
        lambda: notify_client_credentials(registration, temporary_password),
        robust=True,
    )
    return registration, True


@transaction.atomic
def regenerate_published_credentials(registration_id):
    registration, user = _lock_registration_and_user(registration_id)
    if registration.status != Registration.Status.PUBLISHED:
        return registration, False

    if not user.is_active:
        return registration, False

    temporary_password = _new_temporary_password()
    user.set_password(temporary_password)
    if not user.username and registration.matrimony_id:
        user.username = registration.matrimony_id
    user.save(update_fields=["password", "username", "updated_at"])

    if not notify_client_credentials(registration, temporary_password):
        raise CredentialsEmailDeliveryError(
            "The credentials email could not be delivered."
        )

    return registration, True


@transaction.atomic
def archive_registration(registration_id, admin_user, reason=""):
    registration, user = _lock_registration_and_user(registration_id)
    if registration.status == Registration.Status.ARCHIVED:
        return registration, False

    previous_status = registration.status
    registration.status = Registration.Status.ARCHIVED
    registration.archived_at = timezone.now()
    registration.archived_by = admin_user
    registration.archive_reason = reason or "Archived by an administrator."
    registration.save(
        update_fields=[
            "status",
            "archived_at",
            "archived_by",
            "archive_reason",
            "updated_at",
        ]
    )
    ProfileLifecycleEvent.objects.create(
        user=user,
        registration=registration,
        performed_by=admin_user,
        action=ProfileLifecycleEvent.Action.PROFILE_ARCHIVED,
        previous_status=previous_status,
        new_status=registration.status,
        reason=registration.archive_reason,
    )

    has_other_active_profiles = Registration.objects.filter(
        user=user
    ).exclude(pk=registration.pk).exclude(
        status=Registration.Status.ARCHIVED
    ).exists()
    if user.is_active and not has_other_active_profiles:
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        ProfileLifecycleEvent.objects.create(
            user=user,
            performed_by=admin_user,
            action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED,
            reason="All of the account's profiles were archived.",
        )

    return registration, True


@transaction.atomic
def deactivate_client_account(user_id, performed_by, reason):
    user = get_user_model().objects.select_for_update().get(pk=user_id)
    if not user.is_active:
        return user, False

    now = timezone.now()
    registrations = list(
        Registration.objects.select_for_update().filter(user=user)
    )
    for registration in registrations:
        previous_status = registration.status
        if registration.status != Registration.Status.ARCHIVED:
            registration.status = Registration.Status.ARCHIVED
            registration.archived_at = now
            registration.archived_by = performed_by
            registration.archive_reason = reason
            registration.save(
                update_fields=[
                    "status",
                    "archived_at",
                    "archived_by",
                    "archive_reason",
                    "updated_at",
                ]
            )
            ProfileLifecycleEvent.objects.create(
                user=user,
                registration=registration,
                performed_by=performed_by,
                action=ProfileLifecycleEvent.Action.PROFILE_ARCHIVED,
                previous_status=previous_status,
                new_status=registration.status,
                reason=reason,
            )

    user.is_active = False
    user.save(update_fields=["is_active", "updated_at"])
    ProfileLifecycleEvent.objects.create(
        user=user,
        performed_by=performed_by,
        action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED,
        reason=reason,
    )
    return user, True


@transaction.atomic
def recover_registration(registration_id, admin_user):
    registration, user = _lock_registration_and_user(registration_id)
    was_inactive = not user.is_active
    recoverable_statuses = {
        Registration.Status.ARCHIVED,
        Registration.Status.REJECTED,
    }
    if not was_inactive and registration.status not in recoverable_statuses:
        return registration, False

    now = timezone.now()
    previous_status = registration.status
    if was_inactive:
        user.is_active = True
        user.save(update_fields=["is_active", "updated_at"])

    if registration.status != Registration.Status.UNDER_REVIEW:
        registration.status = Registration.Status.UNDER_REVIEW
    registration.archived_at = None
    registration.archived_by = None
    registration.archive_reason = ""
    registration.save(
        update_fields=[
            "status",
            "archived_at",
            "archived_by",
            "archive_reason",
            "updated_at",
        ]
    )
    verification, _ = ProfileVerification.objects.get_or_create(
        client=user
    )
    verification.status = ProfileVerification.Status.UNDER_REVIEW
    verification.assigned_admin = admin_user
    verification.reviewed_at = now
    verification.save(
        update_fields=[
            "status",
            "assigned_admin",
            "reviewed_at",
            "updated_at",
        ]
    )
    ProfileLifecycleEvent.objects.create(
        user=user,
        registration=registration,
        performed_by=admin_user,
        action=ProfileLifecycleEvent.Action.PROFILE_RECOVERED,
        previous_status=previous_status,
        new_status=registration.status,
        reason="Recovered for administrator review; not published.",
    )

    if was_inactive:
        ProfileLifecycleEvent.objects.create(
            user=user,
            performed_by=admin_user,
            action=ProfileLifecycleEvent.Action.ACCOUNT_REACTIVATED,
            reason="Account reactivated for profile review.",
        )
        for sibling in Registration.objects.select_for_update().filter(
            user=user,
            status=Registration.Status.PUBLISHED,
        ).exclude(pk=registration.pk):
            sibling_previous_status = sibling.status
            sibling.status = Registration.Status.UNDER_REVIEW
            sibling.save(update_fields=["status", "updated_at"])
            sibling_verification, _ = ProfileVerification.objects.get_or_create(
                client=user
            )
            sibling_verification.status = ProfileVerification.Status.UNDER_REVIEW
            sibling_verification.assigned_admin = admin_user
            sibling_verification.reviewed_at = now
            sibling_verification.save(
                update_fields=[
                    "status",
                    "assigned_admin",
                    "reviewed_at",
                    "updated_at",
                ]
            )
            ProfileLifecycleEvent.objects.create(
                user=user,
                registration=sibling,
                performed_by=admin_user,
                action=ProfileLifecycleEvent.Action.PROFILE_RECOVERED,
                previous_status=sibling_previous_status,
                new_status=sibling.status,
                reason=(
                    "Account reactivated; profile requires administrator review."
                ),
            )

    return registration, True
