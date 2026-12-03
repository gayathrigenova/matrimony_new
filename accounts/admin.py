from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from registrations.models import ProfileLifecycleEvent
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    ordering = ["email"]

    list_display = (
        "email",
        "full_name",
        "phone",
        "role",
        "is_active",
        "is_staff",
    )

    search_fields = (
        "email",
        "full_name",
        "phone",
    )

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "email",
                    "password",
                )
            },
        ),
        (
            "Personal Information",
            {
                "fields": (
                    "full_name",
                    "phone",
                    "role",
                )
            },
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Important Dates",
            {
                "fields": (
                    "last_login",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "phone",
                    "role",
                    "password1",
                    "password2",
                ),
            },
        ),
    )

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj and not obj.is_active:
            return tuple(fields) + ("is_active",)
        return fields

    def save_model(self, request, obj, form, change):
        previous_active = None
        if change:
            previous_active = User.objects.filter(pk=obj.pk).values_list(
                "is_active", flat=True
            ).first()

        super().save_model(request, obj, form, change)

        if previous_active is not None and previous_active != obj.is_active:
            ProfileLifecycleEvent.objects.create(
                user=obj,
                performed_by=request.user,
                action=(
                    ProfileLifecycleEvent.Action.ACCOUNT_REACTIVATED
                    if obj.is_active
                    else ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATED
                ),
                reason="Account status changed by an administrator.",
            )