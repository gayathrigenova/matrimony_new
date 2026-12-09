from django.contrib import admin

from .models import ContactCreditBalance, ContactUnlock, RazorpayOrder


@admin.register(ContactCreditBalance)
class ContactCreditBalanceAdmin(admin.ModelAdmin):
    list_display = ("user", "remaining_contacts", "total_contacts_purchased", "updated_at")
    search_fields = ("user__email", "user__username")
    readonly_fields = ("updated_at",)


@admin.register(RazorpayOrder)
class RazorpayOrderAdmin(admin.ModelAdmin):
    list_display = ("provider_order_id", "user", "amount", "currency", "status", "payment_id", "created_at", "paid_at")
    list_filter = ("status", "currency")
    search_fields = ("provider_order_id", "payment_id", "user__email")
    readonly_fields = ("created_at",)


@admin.register(ContactUnlock)
class ContactUnlockAdmin(admin.ModelAdmin):
    list_display = ("viewer", "profile", "created_at")
    search_fields = ("viewer__email", "profile__matrimony_id", "profile__full_name")
    readonly_fields = ("created_at",)
