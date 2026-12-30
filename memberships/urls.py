from django.urls import path

from .views import (
    ContactCreditBalanceView,
    ContactUnlockView,
    MembershipPlansView,
    MembershipStatusView,
    ProfileHoroscopeView,
    RazorpayOrderCreateView,
    RazorpayPaymentVerifyView,
    RazorpayWebhookView,
)


urlpatterns = [
    path("plans/", MembershipPlansView.as_view(), name="membership-plans"),
    path("status/", MembershipStatusView.as_view(), name="membership-status"),
    path("contact-credits/", ContactCreditBalanceView.as_view(), name="contact-credit-balance"),
    path("contacts/<int:profile_id>/unlock/", ContactUnlockView.as_view(), name="contact-unlock"),
    path("profiles/<int:profile_id>/horoscope/", ProfileHoroscopeView.as_view(), name="profile-horoscope"),
    path("razorpay/orders/", RazorpayOrderCreateView.as_view(), name="razorpay-order-create"),
    path("razorpay/verify/", RazorpayPaymentVerifyView.as_view(), name="razorpay-payment-verify"),
    path("razorpay/webhook/", RazorpayWebhookView.as_view(), name="razorpay-webhook"),
]
