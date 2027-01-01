from django.urls import path

from .views import ProfileDeactivationRequestView, ProfileDeactivationStatusView


urlpatterns = [
    path("request/", ProfileDeactivationRequestView.as_view(), name="deactivation-request"),
    path("status/", ProfileDeactivationStatusView.as_view(), name="deactivation-status"),
]
