from django.conf import settings
from django.db import models


class ContactCreditBalance(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="contact_credit_balance",
    )
    remaining_contacts = models.PositiveIntegerField(default=0)
    total_contacts_purchased = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class RazorpayOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="razorpay_membership_orders",
    )
    provider_order_id = models.CharField(max_length=100, unique=True)
    payment_id = models.CharField(max_length=100, unique=True, null=True, blank=True)
    plan = models.CharField(max_length=20, blank=True, default="")
    amount = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Membership(models.Model):
    class Plan(models.TextChoices):
        GOLD = "gold", "Gold Plan"
        DIAMOND = "diamond", "Diamond Plan"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        EXPIRED = "EXPIRED", "Expired"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    order = models.OneToOneField(
        RazorpayOrder,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="membership",
    )
    plan = models.CharField(max_length=20, choices=Plan.choices)
    payment_id = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    activated_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    contact_limit = models.PositiveIntegerField()
    contacts_used = models.PositiveIntegerField(default=0)
    unlimited_messaging = models.BooleanField(default=True)
    highlight_profile = models.BooleanField(default=True)
    priority_search = models.BooleanField(default=True)
    dedicated_manager = models.BooleanField(default=True)
    top_priority_placement = models.BooleanField(default=False)
    premium_badge = models.BooleanField(default=False)
    horoscope_access = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-activated_at", "-created_at"]
        indexes = [
            models.Index(fields=["user", "status", "expires_at"]),
        ]

    @property
    def remaining_contacts(self):
        from django.utils import timezone

        if self.status != self.Status.ACTIVE or self.expires_at <= timezone.now():
            return 0
        return max(0, self.contact_limit - self.contacts_used)


class MembershipExpiryReminder(models.Model):
    """Durable, deduplicated delivery state for membership expiry SMS events."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENDING = "SENDING", "Sending"
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"
        UNKNOWN = "UNKNOWN", "Delivery outcome unknown"
        SKIPPED = "SKIPPED", "Skipped"

    class NotificationType(models.TextChoices):
        BEFORE_EXPIRY = "BEFORE_EXPIRY", "Before expiry"
        EXPIRED = "EXPIRED", "Expired"

    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name="expiry_reminder",
    )
    notification_type = models.CharField(
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.BEFORE_EXPIRY,
    )
    scheduled_for = models.DateTimeField()
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempt_count = models.PositiveSmallIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["scheduled_for"]
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "notification_type"],
                name="unique_membership_expiry_sms_event",
            ),
        ]


class ContactUnlock(models.Model):
    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="unlocked_profile_contacts",
    )
    profile = models.ForeignKey(
        "registrations.Registration",
        on_delete=models.CASCADE,
        related_name="contact_unlocks",
    )
    membership = models.ForeignKey(
        Membership,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contact_unlocks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["viewer", "profile"],
                name="unique_viewer_profile_contact_unlock",
            ),
        ]
