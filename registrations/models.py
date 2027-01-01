import uuid

from django.conf import settings
from django.db import models, transaction


class VerificationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    phone_country_code = models.CharField(max_length=6, default="+91")
    email_otp_hash = models.CharField(max_length=128)
    phone_otp_hash = models.CharField(max_length=128)
    email_attempts = models.PositiveSmallIntegerField(default=0)
    phone_attempts = models.PositiveSmallIntegerField(default=0)
    email_verified = models.BooleanField(default=False)
    phone_verified = models.BooleanField(default=False)
    email_resend_after = models.DateTimeField()
    phone_resend_after = models.DateTimeField()
    email_expires_at = models.DateTimeField()
    phone_expires_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["email", "phone", "consumed_at"]),
        ]


class MatrimonyIdSequence(models.Model):
    last_number = models.PositiveBigIntegerField(default=0)


class Registration(models.Model):

    class Caste(models.TextChoices):
        THIYYA = "Thiyya", "Thiyya"
        EZHAVA = "Ezhava", "Ezhava"

    class BirthStar(models.TextChoices):
        ASHWATHI = "Ashwathi", "Ashwathi"
        BHARANI = "Bharani", "Bharani"
        KARTHIKA = "Karthika", "Karthika"
        ROHINI = "Rohini", "Rohini"
        MAKAYIRAM = "Makayiram", "Makayiram"
        THIRUVATHIRA = "Thiruvathira", "Thiruvathira"
        PUNARTHAM = "Punartham", "Punartham"
        POOYAM = "Pooyam", "Pooyam"
        AAYILYAM = "Aayilyam", "Aayilyam"
        MAKAM = "Makam", "Makam"
        POORAM = "Pooram", "Pooram"
        UTHRAM = "Uthram", "Uthram"
        ATHAM = "Atham", "Atham"
        CHITHIRA = "Chithira", "Chithira"
        CHOTHI = "Chothi", "Chothi"
        VISHAKHAM = "Vishakham", "Vishakham"
        ANIZHAM = "Anizham", "Anizham"
        THRIKKETTA = "Thrikketta", "Thrikketta"
        MOOLAM = "Moolam", "Moolam"
        POORADAM = "Pooradam", "Pooradam"
        UTHRADAM = "Uthradam", "Uthradam"
        THIRUVONAM = "Thiruvonam", "Thiruvonam"
        AVITTAM = "Avittam", "Avittam"
        CHATHAYAM = "Chathayam", "Chathayam"
        POORURUTTATHI = "Pooruruttathi", "Pooruruttathi"
        UTHRATTATHI = "Uthrattathi", "Uthrattathi"
        REVATHI = "Revathi", "Revathi"

    # =========================================================
    # STATUS
    # =========================================================

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
        CORRECTION_REQUIRED = "CORRECTION_REQUIRED", "Correction Required"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PUBLISHED = "PUBLISHED", "Published"
        ON_HOLD = "ON_HOLD", "On Hold"
        ARCHIVED = "ARCHIVED", "Archived"

    # =========================================================
    # USER
    # =========================================================

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="registrations"
    )

    # =========================================================
    # MATRIMONY ID
    # =========================================================

    matrimony_id = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        null=True
    )

    # =========================================================
    # PERSONAL INFORMATION
    # =========================================================

    full_name = models.CharField(
        max_length=150
    )

    gender = models.CharField(
        max_length=20
    )

    date_of_birth = models.DateField()

    religion = models.CharField(
        max_length=100,
        blank=True
    )

    caste = models.CharField(
        max_length=100,
        blank=True,
        choices=Caste.choices,
    )

    birth_star = models.CharField(
        max_length=20,
        blank=True,
        choices=BirthStar.choices,
    )

    marital_status = models.CharField(
        max_length=50,
        blank=True
    )

    height = models.CharField(
        max_length=20,
        blank=True
    )

    disability = models.CharField(
        max_length=10,
        default="No"
    )

    # =========================================================
    # LOCATION
    # =========================================================

    address = models.TextField(
        blank=True
    )

    city = models.CharField(
        max_length=100,
        blank=True
    )

    district = models.CharField(
        max_length=100,
        blank=True
    )

    state = models.CharField(
        max_length=100,
        default="Kerala"
    )

    # =========================================================
    # EDUCATION
    # =========================================================

    education_level = models.CharField(
        max_length=100,
        blank=True
    )

    education = models.CharField(
        max_length=200,
        blank=True
    )

    highest_education = models.TextField(
        blank=True
    )

    # =========================================================
    # OCCUPATION
    # =========================================================

    occupation_level = models.CharField(
        max_length=100,
        blank=True
    )

    occupation = models.CharField(
        max_length=200,
        blank=True
    )

    company = models.CharField(
        max_length=200,
        blank=True
    )

    income = models.CharField(
        max_length=100,
        blank=True
    )

    work_location = models.CharField(
        max_length=200,
        blank=True
    )

    working_place = models.CharField(
        max_length=200,
        blank=True
    )

    # =========================================================
    # CONTACT
    # =========================================================

    phone = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        unique=True,
    )

    phone_country_code = models.CharField(max_length=6, default="+91")

    phone_verified = models.BooleanField(default=False)

    email_verified = models.BooleanField(default=False)

    alternate_phone = models.CharField(
        max_length=20,
        blank=True
    )

    # =========================================================
    # SOURCE
    # =========================================================

    source = models.CharField(
        max_length=100,
        blank=True
    )

    # =========================================================
    # ABOUT
    # =========================================================

    about = models.TextField(
        blank=True
    )

    # =========================================================
    # PROFILE PHOTO
    # =========================================================

    profile_photo = models.ImageField(
        upload_to="profiles/",
        blank=True,
        null=True
    )

    horoscope_file = models.FileField(
        upload_to="documents/horoscope/",
        blank=True,
        null=True
    )

    # =========================================================
    # DOCUMENTS
    # =========================================================

    identity_document = models.FileField(
        upload_to="documents/identity/",
        blank=True,
        null=True
    )

    additional_document = models.FileField(
        upload_to="documents/additional/",
        blank=True,
        null=True
    )

    # =========================================================
    # VERIFICATION
    # =========================================================

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING
    )

    hold_reason = models.TextField(blank=True, null=True)
    held_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="held_registrations",
    )
    held_at = models.DateTimeField(null=True, blank=True)
    hold_previous_status = models.CharField(
        max_length=30,
        blank=True,
        default=""
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="archived_registrations",
    )
    archive_reason = models.TextField(blank=True)

    correction_reason = models.TextField(
        blank=True
    )

    rejection_reason = models.TextField(
        blank=True
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_registrations"
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True
    )

    published_at = models.DateTimeField(
        null=True,
        blank=True
    )

    # =========================================================
    # TIMESTAMPS
    # =========================================================

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    # =========================================================
    # FAMILY DETAILS
    # =========================================================

    father_name = models.CharField(
        max_length=150,
        blank=True
    )

    father_occupation = models.CharField(
        max_length=200,
        blank=True
    )

    mother_name = models.CharField(
        max_length=150,
        blank=True
    )

    mother_occupation = models.CharField(
        max_length=200,
        blank=True
    )

    brothers = models.PositiveIntegerField(
        default=0
    )

    married_brothers = models.PositiveIntegerField(
        default=0
    )

    sisters = models.PositiveIntegerField(
        default=0
    )

    married_sisters = models.PositiveIntegerField(
        default=0
    )

    financial_level = models.CharField(
        max_length=100,
        blank=True
    )

    about_family = models.TextField(
        blank=True
    )

    # =========================================================
    # PERMANENT / NATIVE ADDRESS
    # =========================================================

    place = models.CharField(
        max_length=100,
        blank=True
    )

    house_name = models.CharField(
        max_length=200,
        blank=True
    )

    bus_stop = models.CharField(
        max_length=150,
        blank=True
    )

    post_office = models.CharField(
        max_length=150,
        blank=True
    )

    taluk = models.CharField(
        max_length=100,
        blank=True
    )

    village = models.CharField(
        max_length=100,
        blank=True
    )

    # =========================================================
    # CONTACT DETAILS
    # =========================================================

    contact_name = models.CharField(
        max_length=150,
        blank=True
    )

    relationship = models.CharField(
        max_length=100,
        blank=True
    )

    country_code = models.CharField(
        max_length=10,
        default="+91"
    )

    contact_phone = models.CharField(
        max_length=20,
        blank=True
    )

    extra_phone = models.CharField(
        max_length=20,
        blank=True
    )

    # =========================================================
    # META
    # =========================================================

    class Meta:
        ordering = ["-created_at"]

    # =========================================================
    # SAVE - GENERATE MATRIMONY ID
    # =========================================================

    def save(self, *args, **kwargs):
        if not self.matrimony_id:
            with transaction.atomic():
                sequence = MatrimonyIdSequence.objects.select_for_update().get(pk=1)
                while True:
                    sequence.last_number += 1
                    candidate = f"KM1258{sequence.last_number:03d}"
                    if not Registration.objects.filter(
                        matrimony_id=candidate
                    ).exists():
                        self.matrimony_id = candidate
                        break
                sequence.save(update_fields=["last_number"])

            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"matrimony_id"}

        super().save(*args, **kwargs)

    def get_featured_profile_photo(self):
        main_photos = getattr(self, "featured_main_photos", None)
        if main_photos is None:
            approved_photos = (
                self.photos.filter(
                    status=ClientPhoto.Status.APPROVED,
                    photo__isnull=False,
                )
                .exclude(photo="")
                .order_by("-is_main", "slot_index")
            )
        else:
            approved_photos = main_photos

        main_photo = next(iter(approved_photos), None)
        if main_photo and main_photo.photo:
            return main_photo.photo
        return self.profile_photo

    # =========================================================
    # STRING
    # =========================================================

    def __str__(self):
        return f"{self.matrimony_id} - {self.full_name}"


class AdminProfileEdit(models.Model):
    registration = models.ForeignKey(
        Registration,
        on_delete=models.PROTECT,
        related_name="admin_edit_history",
    )
    admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="profile_edits",
    )
    profile_name = models.CharField(max_length=255, blank=True)
    matrimony_id = models.CharField(max_length=20, blank=True)
    changed_fields = models.JSONField(default=list, blank=True)
    performed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-performed_at", "-pk"]

    def __str__(self):
        return f"{self.profile_name} edited by {self.admin_id} at {self.performed_at}"


class ProfileLifecycleEvent(models.Model):
    class Action(models.TextChoices):
        PROFILE_ARCHIVED = "PROFILE_ARCHIVED", "Profile archived"
        PROFILE_RECOVERED = "PROFILE_RECOVERED", "Profile recovered"
        ACCOUNT_DEACTIVATED = "ACCOUNT_DEACTIVATED", "Account deactivated"
        ACCOUNT_DEACTIVATION_REQUESTED = "ACCOUNT_DEACTIVATION_REQUESTED", "Account deactivation requested"
        ACCOUNT_DEACTIVATION_REJECTED = "ACCOUNT_DEACTIVATION_REJECTED", "Account deactivation rejected"
        ACCOUNT_REACTIVATED = "ACCOUNT_REACTIVATED", "Account reactivated"
        PROFILE_EDITED = "PROFILE_EDITED", "Profile edited"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="profile_lifecycle_events",
    )
    registration = models.ForeignKey(
        Registration,
        on_delete=models.PROTECT,
        related_name="lifecycle_events",
        null=True,
        blank=True,
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="performed_profile_lifecycle_events",
        null=True,
        blank=True,
    )
    action = models.CharField(max_length=32, choices=Action.choices)
    previous_status = models.CharField(max_length=30, blank=True)
    new_status = models.CharField(max_length=30, blank=True)
    reason = models.TextField(blank=True)
    performed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-performed_at", "-pk"]


# =============================================================
# PROFILE VIEWS
# =============================================================

class ProfileView(models.Model):

    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile_views_made"
    )
    viewed_profile = models.ForeignKey(
    Registration,
    on_delete=models.CASCADE,
    related_name="profile_views_received",
    null=True,
    blank=True
    )

    viewed_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-viewed_at"]

    def __str__(self):
        return f"{self.viewer} viewed {self.viewed_profile}"


# =============================================================
# INTEREST
# =============================================================

class Interest(models.Model):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interests_sent"
    )

    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interests_received"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["sender", "receiver"],
                condition=~models.Q(status="WITHDRAWN"),
                name="unique_active_interest",
            )
        ]

    def __str__(self):
        return f"{self.sender} -> {self.receiver} ({self.status})"


# =============================================================
# SHORTLIST
# =============================================================

class Shortlist(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shortlisted_profiles"
    )

    profile = models.ForeignKey(
        Registration,
        on_delete=models.CASCADE,
        related_name="shortlisted_by"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["user", "profile"],
                name="unique_shortlist"
            )
        ]

    def __str__(self):
        return f"{self.user} shortlisted {self.profile}"


# =============================================================
# CLIENT PHOTOS (Max 4 photos with admin verification)
# =============================================================

class ClientPhoto(models.Model):

    class Status(models.TextChoices):
        APPROVED = "APPROVED", "Approved"
        PENDING = "PENDING", "Pending Approval"
        REJECTED = "REJECTED", "Rejected"

    registration = models.ForeignKey(
        Registration,
        on_delete=models.CASCADE,
        related_name="photos"
    )

    photo = models.ImageField(
        upload_to="profiles/gallery/",
        blank=True,
        null=True
    )

    pending_photo = models.ImageField(
        upload_to="profiles/pending_gallery/",
        blank=True,
        null=True
    )

    pending_delete = models.BooleanField(default=False)

    slot_index = models.PositiveIntegerField(
        default=1
    )

    is_main = models.BooleanField(
        default=False
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.APPROVED
    )

    rejection_reason = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["slot_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["registration", "slot_index"],
                name="unique_registration_slot"
            )
        ]

    def __str__(self):
        return f"{self.registration.matrimony_id} - Photo Slot {self.slot_index} ({self.status})"


# =============================================================
# CONVERSATION & MESSAGING
# =============================================================

class Conversation(models.Model):

    participant1 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_p1"
    )

    participant2 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations_p2"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant1", "participant2"],
                name="unique_conversation_participants"
            )
        ]

    def __str__(self):
        return f"Conversation between {self.participant1} and {self.participant2}"


class Message(models.Model):

    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages"
    )

    content = models.TextField()

    is_read = models.BooleanField(
        default=False
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Message from {self.sender} at {self.created_at}"