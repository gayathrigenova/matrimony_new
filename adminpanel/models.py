from django.db import models
from django.conf import settings
from django.utils import timezone


class ProfileVerification(models.Model):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
        CORRECTION_REQUIRED = "CORRECTION_REQUIRED", "Correction Required"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    # Client being verified
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verification_records",
        limit_choices_to={"role": "CLIENT"},
    )

    # Admin responsible for checking
    assigned_admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_verifications",
        limit_choices_to={"role": "ADMIN"},
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING,
    )

    correction_message = models.TextField(
        blank=True,
        null=True,
    )

    rejection_reason = models.TextField(
        blank=True,
        null=True,
    )

    admin_notes = models.TextField(
        blank=True,
        null=True,
    )

    submitted_at = models.DateTimeField(
        auto_now_add=True
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.client.username} - {self.status}"


class ProfileChange(models.Model):

    class Status(models.TextChoices):
        PENDING_REVIEW = "PENDING_REVIEW", "Pending Review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CORRECTION_REQUIRED = "CORRECTION_REQUIRED", "Correction Required"
        CANCELLED = "CANCELLED", "Cancelled"

    registration = models.ForeignKey(
        "registrations.Registration",
        on_delete=models.CASCADE,
        related_name="profile_changes"
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile_changes"
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING_REVIEW
    )

    # List of changed fields: [{"field_name": "full_name", "verbose_name": "Full Name", "old_value": "A", "new_value": "B"}]
    changed_fields = models.JSONField(
        default=list,
        blank=True
    )

    # Dict of all pending new field values: {"full_name": "B", ...}
    pending_data = models.JSONField(
        default=dict,
        blank=True
    )

    submission_history = models.JSONField(default=list, blank=True)
    review_history = models.JSONField(default=list, blank=True)

    pending_profile_photo = models.ImageField(
        upload_to="profiles/pending_changes/", blank=True, null=True
    )
    pending_identity_document = models.FileField(
        upload_to="documents/pending_changes/", blank=True, null=True
    )
    pending_additional_document = models.FileField(
        upload_to="documents/pending_changes/", blank=True, null=True
    )
    pending_horoscope_file = models.FileField(
        upload_to="documents/pending_changes/", blank=True, null=True
    )
    pending_horoscope_delete = models.BooleanField(default=False)

    previous_status = models.CharField(
        max_length=30,
        default="PENDING"
    )

    rejection_reason = models.TextField(
        blank=True,
        null=True
    )

    correction_message = models.TextField(
        blank=True,
        null=True
    )

    admin_notes = models.TextField(
        blank=True,
        null=True
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_profile_changes"
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-created_at"]

    def record_submission(self, changed_fields):
        self.submission_history = [
            *(self.submission_history or []),
            {
                "submitted_at": timezone.now().isoformat(),
                "changed_fields": changed_fields,
            },
        ]

    def record_review(self, action, actor, reason=""):
        self.review_history = [
            *(self.review_history or []),
            {
                "action": action,
                "reviewed_at": timezone.now().isoformat(),
                "reviewed_by_id": actor.pk,
                "reason": reason,
            },
        ]

    def __str__(self):
        return f"Change Request #{self.id} for {self.registration.matrimony_id} ({self.status})"


class FAQ(models.Model):
    class Category(models.TextChoices):
        GENERAL = "general", "General Questions"
        ACCOUNT = "account", "Registration & Account"
        PROFILE = "profile", "Profile Management"
        SEARCH = "search", "Profile Search & Enquiries"
        MEMBERSHIP = "membership", "Membership & Payment"
        SECURITY = "security", "Security & Privacy"
        SUPPORT = "support", "Support"

    category = models.CharField(max_length=20, choices=Category.choices)
    question = models.CharField(max_length=255)
    answer = models.TextField()
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"

    def __str__(self):
        return self.question
