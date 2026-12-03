from django.contrib import admin
from .models import ProfileLifecycleEvent, Registration


class ProfileLifecycleEventInline(admin.TabularInline):
    model = ProfileLifecycleEvent
    fk_name = "registration"
    extra = 0
    can_delete = False
    fields = (
        "action",
        "performed_by",
        "performed_at",
        "previous_status",
        "new_status",
        "reason",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    inlines = (ProfileLifecycleEventInline,)

    list_display = (
        "matrimony_id",
        "full_name",
        "gender",
        "phone",
        "status",
        "created_at",
        "verified_by",
    )

    list_filter = (
        "status",
        "gender",
        "religion",
        "marital_status",
        "created_at",
    )

    search_fields = (
        "matrimony_id",
        "full_name",
        "phone",
        "city",
        "district",
        "email",
    )

    readonly_fields = (
        "matrimony_id",
        "created_at",
        "updated_at",
        "verified_at",
        "published_at",
    )

    fieldsets = (
        (
            "Registration Information",
            {
                "fields": (
                    "user",
                    "matrimony_id",
                    "status",
                )
            },
        ),

        (
            "Personal Details",
            {
                "fields": (
                    "full_name",
                    "gender",
                    "date_of_birth",
                    "religion",
                    "caste",
                    "marital_status",
                    "height",
                )
            },
        ),

        (
            "Location",
            {
                "fields": (
                    "address",
                    "city",
                    "district",
                    "state",
                )
            },
        ),

        (
            "Education & Career",
            {
                "fields": (
                    "education",
                    "occupation",
                    "company",
                    "income",
                )
            },
        ),

        (
            "Contact",
            {
                "fields": (
                    "phone",
                    "alternate_phone",
                )
            },
        ),

        (
            "About",
            {
                "fields": (
                    "about",
                )
            },
        ),

        (
            "Photos & Documents",
            {
                "fields": (
                    "profile_photo",
                    "identity_document",
                    "additional_document",
                )
            },
        ),

        (
            "Verification",
            {
                "fields": (
                    "verified_by",
                    "verified_at",
                    "correction_reason",
                    "rejection_reason",
                    "published_at",
                )
            },
        ),

        (
            "Dates",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProfileLifecycleEvent)
class ProfileLifecycleEventAdmin(admin.ModelAdmin):
    list_display = (
        "action",
        "registration",
        "user",
        "performed_by",
        "performed_at",
    )
    list_filter = ("action", "performed_at")
    search_fields = (
        "registration__matrimony_id",
        "registration__full_name",
        "user__email",
        "user__full_name",
        "performed_by__email",
    )
    readonly_fields = (
        "user",
        "registration",
        "performed_by",
        "action",
        "previous_status",
        "new_status",
        "reason",
        "performed_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False