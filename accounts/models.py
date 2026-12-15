from django.db import models
from django.db.models.functions import Lower, Trim
from django.contrib.auth.models import (
    AbstractBaseUser,
    PermissionsMixin,
    BaseUserManager,
)

DUPLICATE_EMAIL_MESSAGE = (
    "This email address is already registered. Please use a different email address."
)


class UserManager(BaseUserManager):

    def matching_email(self, email):
        normalized_email = email.strip().lower()
        return self.get_queryset().annotate(
            _normalized_email=Lower(Trim("email")),
        ).filter(_normalized_email=normalized_email)

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email address is required")

        email = self.normalize_email(email.strip()).lower()

        user = self.model(
            email=email,
            **extra_fields
        )

        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", User.Role.ADMIN)

        return self.create_user(
            email=email,
            password=password,
            **extra_fields
        )


class User(AbstractBaseUser, PermissionsMixin):

    class Role(models.TextChoices):
        CLIENT = "CLIENT", "Client"
        BROKER = "BROKER", "Broker"
        ADMIN = "ADMIN", "Admin"

    # Login username (registered email)
    username = models.CharField(
        max_length=254,
        unique=True,
        blank=True,
        null=True
    )

    email = models.EmailField(
        unique=True
    )

    full_name = models.CharField(
        max_length=150,
        blank=True
    )

    phone = models.CharField(
        max_length=20,
        blank=True
    )

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CLIENT
    )

    is_active = models.BooleanField(
        default=True
    )

    deactivation_requested = models.BooleanField(default=False)
    deactivation_requested_at = models.DateTimeField(null=True, blank=True)
    deactivation_reason = models.CharField(max_length=255, blank=True, default="")

    is_staff = models.BooleanField(
        default=False
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    objects = UserManager()

    USERNAME_FIELD = "email"

    REQUIRED_FIELDS = []

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower(Trim("email")),
                name="accounts_user_email_normalized_unique",
            ),
        ]

    def __str__(self):
        return f"{self.username} - {self.full_name} ({self.email})"


from .password_reset import PasswordResetToken  # noqa: F401