from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import F
from django.utils import timezone

from memberships.models import Membership, MembershipExpiryReminder, RazorpayOrder
from registrations.sms_notifications import send_membership_expiry_notification


class Command(BaseCommand):
    help = (
        "Queue and send due expiry SMS notifications for verified Gold or Diamond "
        "memberships using the configured Genova templates."
    )

    def handle(self, *args, **options):
        now = timezone.now()
        verified_paid = Membership.objects.select_related("user", "order").filter(
            user__is_active=True,
            plan__in=(Membership.Plan.GOLD, Membership.Plan.DIAMOND),
            activated_at__lte=now,
            order__status=RazorpayOrder.Status.PAID,
            order__user_id=F("user_id"),
            order__plan=F("plan"),
            order__payment_id=F("payment_id"),
        ).exclude(payment_id="").exclude(order__payment_id__isnull=True)

        before_expiry_candidates = verified_paid.filter(
            status=Membership.Status.ACTIVE,
            expires_at__gt=now,
            expires_at__lte=now + timedelta(days=7),
        )

        created_before_count = 0
        for membership in before_expiry_candidates.iterator():
            _, created = MembershipExpiryReminder.objects.get_or_create(
                membership=membership,
                notification_type=MembershipExpiryReminder.NotificationType.BEFORE_EXPIRY,
                defaults={
                    "scheduled_for": membership.expires_at - timedelta(days=7),
                    "status": MembershipExpiryReminder.Status.PENDING,
                },
            )
            created_before_count += int(created)

        # Only notify at the actual expiry date. An early renewal marks the old
        # membership EXPIRED, but its future expires_at prevents a false notice.
        expired_candidates = verified_paid.filter(
            status__in=(Membership.Status.ACTIVE, Membership.Status.EXPIRED),
            expires_at__lte=now,
            expires_at__gt=now - timedelta(days=1),
        ).exclude(user__memberships__activated_at__gt=F("activated_at"))
        created_expired_count = 0
        for membership in expired_candidates.iterator():
            _, created = MembershipExpiryReminder.objects.get_or_create(
                membership=membership,
                notification_type=MembershipExpiryReminder.NotificationType.EXPIRED,
                defaults={
                    "scheduled_for": membership.expires_at,
                    "status": MembershipExpiryReminder.Status.PENDING,
                },
            )
            created_expired_count += int(created)

        due_notifications = MembershipExpiryReminder.objects.filter(
            scheduled_for__lte=now,
            status__in=(
                MembershipExpiryReminder.Status.PENDING,
                MembershipExpiryReminder.Status.FAILED,
            ),
        ).order_by("scheduled_for", "pk")
        attempted = sent = failed = unknown = 0
        for notification in due_notifications.iterator():
            attempted += 1
            if send_membership_expiry_notification(notification.pk):
                sent += 1
            else:
                notification.refresh_from_db(fields=["status"])
                if notification.status == MembershipExpiryReminder.Status.UNKNOWN:
                    unknown += 1
                else:
                    failed += 1

        self.stdout.write(
            self.style.SUCCESS(
                "Membership expiry SMS run complete: "
                f"queued_before={created_before_count} queued_expired={created_expired_count} "
                f"attempted={attempted} accepted={sent} retryable_failed={failed} "
                f"unknown_manual_review={unknown}."
            )
        )
