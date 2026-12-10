from django.contrib import admin

from .models import ContactCreditBalance, ContactUnlock, Membership, RazorpayOrder


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "plan",
        "status",
        "payment_id",
        "contacts_used",
        "contact_limit",
        "activated_at",
        "expires_at",
    )
    list_filter = ("plan", "status", "horoscope_access", "premium_badge")
    search_fields = ("user__email", "payment_id", "order__provider_order_id")
    readonly_fields = ("created_at", "updated_at")


@admin.register(ContactCreditBalance)
class ContactCreditBalanceAdmin(admin.ModelAdmin):
    list_display = ("user", "remaining_contacts", "total_contacts_purchased", "updated_at")
    search_fields = ("user__email", "user__username")
    readonly_fields = ("updated_at",)


@admin.register(RazorpayOrder)
class RazorpayOrderAdmin(admin.ModelAdmin):
    list_display = (
        "provider_order_id",
        "user",
        "plan",
        "amount",
        "currency",
        "status",
        "payment_id",
        "created_at",
        "paid_at",
    )
    list_filter = ("status", "plan", "currency")
    search_fields = ("provider_order_id", "payment_id", "user__email")
    readonly_fields = ("created_at",)


@admin.register(ContactUnlock)
class ContactUnlockAdmin(admin.ModelAdmin):
    list_display = ("viewer", "profile", "membership", "created_at")
    search_fields = ("viewer__email", "profile__matrimony_id", "profile__full_name")
    readonly_fields = ("created_at",)
