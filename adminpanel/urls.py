from django.urls import path

from .views import (
    AdminFAQDetailView,
    AdminFAQListCreateView,
    AdminFAQReorderView,
    AdminRegistrationListView,
    AdminRegistrationDetailView,
    AdminEditRegistrationView,
    AdminRecoverRegistrationView,
    AdminApproveDeactivationView,
    AdminRejectDeactivationView,
    AdminApproveRegistrationView,
    AdminReviewProfileFieldView,
    AdminReplacePendingPhotoView,
    AdminCorrectionRegistrationView,
    AdminRejectRegistrationView,
    AdminPublishRegistrationView,
    AdminRegenerateCredentialsView,
    PublicFAQListView,
    AdminReportSummaryView,
    AdminReportRegistrationsView,
    AdminReportPaymentsView,
    AdminReportExportView,
)


urlpatterns = [
    path("faqs/", PublicFAQListView.as_view(), name="public-faq-list"),
    path("faqs/manage/", AdminFAQListCreateView.as_view(), name="admin-faq-list"),
    path("faqs/manage/reorder/", AdminFAQReorderView.as_view(), name="admin-faq-reorder"),
    path("faqs/manage/<int:pk>/", AdminFAQDetailView.as_view(), name="admin-faq-detail"),
    path(
        "registrations/",
        AdminRegistrationListView.as_view(),
        name="admin-registration-list",
    ),

    path(
        "registrations/<int:pk>/",
        AdminRegistrationDetailView.as_view(),
        name="admin-registration-detail",
    ),
    path(
        "registrations/<int:pk>/edit/",
        AdminEditRegistrationView.as_view(),
        name="admin-registration-edit",
    ),

    path(
        "registrations/<int:pk>/recover/",
        AdminRecoverRegistrationView.as_view(),
        name="admin-registration-recover",
    ),
    path(
        "registrations/<int:pk>/deactivation/approve/",
        AdminApproveDeactivationView.as_view(),
        name="admin-registration-deactivation-approve",
    ),
    path(
        "deactivation/<int:pk>/approve/",
        AdminApproveDeactivationView.as_view(),
        name="admin-deactivation-approve",
    ),
    path(
        "deactivation/<int:pk>/reject/",
        AdminRejectDeactivationView.as_view(),
        name="admin-deactivation-reject",
    ),

    path(
        "registrations/<int:pk>/approve/",
        AdminApproveRegistrationView.as_view(),
        name="admin-registration-approve",
    ),
    path(
        "registrations/<int:pk>/review-field/",
        AdminReviewProfileFieldView.as_view(),
        name="admin-registration-review-field",
    ),
    path(
        "registrations/<int:pk>/replace-pending-photo/",
        AdminReplacePendingPhotoView.as_view(),
        name="admin-registration-replace-pending-photo",
    ),

    path(
        "registrations/<int:pk>/correction/",
        AdminCorrectionRegistrationView.as_view(),
        name="admin-registration-correction",
    ),

    path(
        "registrations/<int:pk>/reject/",
        AdminRejectRegistrationView.as_view(),
        name="admin-registration-reject",
    ),

    path(
        "registrations/<int:pk>/publish/",
        AdminPublishRegistrationView.as_view(),
        name="admin-registration-publish",
    ),

    path(
        "registrations/<int:pk>/credentials/",
        AdminRegenerateCredentialsView.as_view(),
        name="admin-registration-credentials",
    ),

    path("reports/summary/", AdminReportSummaryView.as_view(), name="admin-report-summary"),
    path("reports/registrations/", AdminReportRegistrationsView.as_view(), name="admin-report-registrations"),
    path("reports/payments/", AdminReportPaymentsView.as_view(), name="admin-report-payments"),
    path("reports/export/", AdminReportExportView.as_view(), name="admin-report-export"),
]
