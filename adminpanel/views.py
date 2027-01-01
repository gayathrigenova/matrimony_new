from django.utils import timezone
from django.db import transaction
from django.db.models import Q
from pathlib import Path

from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated

from accounts.permissions import IsAdmin
from registrations.models import (
    AdminProfileEdit,
    ClientPhoto,
    ProfileLifecycleEvent,
    Registration,
)
from registrations.serializers import RegistrationSerializer

from .models import FAQ, ProfileVerification
from .serializers import (
    FAQSerializer,
    FAQReorderSerializer,
    ProfileVerificationSerializer,
    RegistrationCheckingSerializer,
)
from .models import ProfileChange
from notifications.emailing import (
    notify_client_approval,
    notify_client_decision,
    notify_account_deactivation_approved,
)
from registrations.services import (
    CredentialsEmailDeliveryError,
    archive_registration,
    publish_registration,
    recover_registration,
    regenerate_published_credentials,
)
import logging
from datetime import date
from PIL import Image, UnidentifiedImageError

from django.http import HttpResponse
from django.contrib.auth import get_user_model
from registrations.services import deactivate_client_account

from .reports import build_excel, payment_rows, registration_rows, summary_data

logger = logging.getLogger(__name__)


class PublicFAQListView(generics.ListAPIView):
    serializer_class = FAQSerializer
    queryset = FAQ.objects.filter(is_active=True).order_by("sort_order", "id")
    permission_classes = [AllowAny]


class AdminFAQListCreateView(generics.ListCreateAPIView):
    serializer_class = FAQSerializer
    queryset = FAQ.objects.all().order_by("sort_order", "id")
    permission_classes = [IsAuthenticated, IsAdmin]


class AdminFAQDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = FAQSerializer
    queryset = FAQ.objects.all()
    permission_classes = [IsAuthenticated, IsAdmin]


class AdminFAQReorderView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request):
        serializer = FAQReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        faq_ids = serializer.validated_data["faq_ids"]
        existing_ids = set(FAQ.objects.values_list("id", flat=True))
        if set(faq_ids) != existing_ids:
            return Response(
                {"faq_ids": ["Provide every FAQ ID exactly once to reorder FAQs."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            faqs = list(FAQ.objects.filter(id__in=faq_ids))
            faqs_by_id = {faq.id: faq for faq in faqs}
            for position, faq_id in enumerate(faq_ids):
                faqs_by_id[faq_id].sort_order = position + 1
            FAQ.objects.bulk_update(faqs, ["sort_order"])

        return Response(FAQSerializer(
            [faqs_by_id[faq_id] for faq_id in faq_ids],
            many=True,
        ).data)


def pending_change(registration):
    return ProfileChange.objects.filter(
        registration=registration,
        status__in=(
            ProfileChange.Status.PENDING_REVIEW,
            ProfileChange.Status.CORRECTION_REQUIRED,
        ),
    ).first()


def field_decision(change, field_name, slot_index=None):
    for item in change.changed_fields:
        if item.get("field_name") == field_name and item.get("slot_index") == slot_index:
            return item.get("review_status")
    return None


def prepare_change_for_approval(change, registration, approve_all=False):
    if not change.changed_fields:
        change.changed_fields = [
            {"field_name": field_name}
            for field_name in change.pending_data
        ]
        if change.pending_profile_photo:
            change.changed_fields.append({"field_name": "profile_photo"})
        for field_name in (
            "pending_identity_document",
            "pending_additional_document",
            "pending_horoscope_file",
        ):
            if getattr(change, field_name):
                change.changed_fields.append({
                    "field_name": field_name.removeprefix("pending_"),
                })
        change.changed_fields.extend(
            {"field_name": "gallery_photo", "slot_index": photo.slot_index}
            for photo in pending_gallery_photos(registration)
        )

    approved_fields = []
    rejected_fields = []
    for item in change.changed_fields:
        status = "APPROVED" if approve_all else item.get("review_status")
        if status == "APPROVED":
            approved_fields.append(item)
        elif status == "REJECTED":
            rejected_fields.append(item)

    approved_names = {
        (item.get("field_name"), item.get("slot_index"))
        for item in approved_fields
    }
    pending_data = {
        field: value
        for field, value in change.pending_data.items()
        if (field, None) in approved_names
    }
    change.pending_data = pending_data
    change.changed_fields = approved_fields

    for item in rejected_fields:
        field_name = item.get("field_name")
        slot_index = item.get("slot_index")
        if field_name == "profile_photo":
            pending_file = change.pending_profile_photo
            if pending_file:
                transaction.on_commit(
                    lambda file=pending_file: file.delete(save=False)
                )
            change.pending_profile_photo = None
        elif field_name in (
            "identity_document",
            "additional_document",
            "horoscope_file",
        ):
            pending_file = getattr(change, f"pending_{field_name}")
            if pending_file:
                transaction.on_commit(
                    lambda file=pending_file: file.delete(save=False)
                )
            setattr(change, f"pending_{field_name}", None)
        elif field_name == "gallery_photo":
            photo = registration.photos.filter(slot_index=slot_index).first()
            if photo:
                pending_file = photo.pending_photo
                if pending_file:
                    transaction.on_commit(
                        lambda file=pending_file: file.delete(save=False)
                    )
                photo.pending_photo = None
                photo.pending_delete = False
                photo.status = ClientPhoto.Status.APPROVED if photo.photo else ClientPhoto.Status.PENDING
                photo.rejection_reason = ""
                photo.save(update_fields=[
                    "pending_photo",
                    "pending_delete",
                    "status",
                    "rejection_reason",
                    "updated_at",
                ])

    change.save(update_fields=[
        "pending_data",
        "changed_fields",
        "pending_profile_photo",
        "pending_identity_document",
        "pending_additional_document",
        "pending_horoscope_file",
        "updated_at",
    ])
    return approved_fields


def pending_gallery_photos(registration):
    return registration.photos.filter(
        Q(pending_delete=True)
        | (Q(pending_photo__isnull=False) & ~Q(pending_photo=""))
    ).exclude(status=ClientPhoto.Status.REJECTED)


def clear_pending_gallery(registration, rejection_reason=None):
    for photo in pending_gallery_photos(registration):
        if rejection_reason and photo.pending_photo and not photo.pending_delete:
            photo.status = ClientPhoto.Status.REJECTED
            photo.rejection_reason = rejection_reason
            photo.save(update_fields=[
                "status",
                "rejection_reason",
                "updated_at",
            ])
            continue

        pending_file = photo.pending_photo
        if pending_file:
            transaction.on_commit(
                lambda file=pending_file: file.delete(save=False)
            )
        if photo.photo:
            photo.pending_photo = None
            photo.pending_delete = False
            photo.status = ClientPhoto.Status.APPROVED
            photo.rejection_reason = ""
            photo.save(update_fields=[
                "pending_photo",
                "pending_delete",
                "status",
                "rejection_reason",
                "updated_at",
            ])
        else:
            photo.delete()


def registration_payload(registration, request, change=None):
    data = RegistrationCheckingSerializer(registration, context={"request": request}).data
    data["email"] = registration.user.email
    data["account_active"] = registration.user.is_active
    data["deactivation_requested"] = registration.user.deactivation_requested
    data["deactivation_requested_at"] = registration.user.deactivation_requested_at
    for field in ("identity_document", "additional_document"):
        if getattr(registration, field):
            kind = "client-" + field.replace("_", "-")
            data[field] = request.build_absolute_uri(f"/api/registrations/pending-files/{kind}/{registration.pk}/")
    if change:
        data.update(change.pending_data)
        if change.pending_profile_photo:
            data["profile_photo"] = request.build_absolute_uri(f"/api/registrations/pending-files/profile-photo/{change.pk}/")
        for field in ("identity_document", "additional_document"):
            pending_file = getattr(change, f"pending_{field}")
            if pending_file:
                kind = field.replace("_", "-")
                data[field] = request.build_absolute_uri(f"/api/registrations/pending-files/{kind}/{change.pk}/")
        if change.pending_horoscope_file:
            data["horoscope_file"] = request.build_absolute_uri(
                f"/api/registrations/pending-files/horoscope-file/{change.pk}/"
            )
        data["profile_change_status"] = change.status
        data["pending_change_id"] = change.pk
    return data


def profile_change_payload(change, registration, request):
    changed_fields = []
    for item in change.changed_fields:
        delta = dict(item)
        field_name = delta.get("field_name")
        old_url = None
        new_url = None

        if field_name == "profile_photo":
            if registration.profile_photo and registration.profile_photo.storage.exists(registration.profile_photo.name):
                old_url = request.build_absolute_uri(registration.profile_photo.url)
            if change.pending_profile_photo:
                new_url = request.build_absolute_uri(
                    f"/api/registrations/pending-files/profile-photo/{change.pk}/"
                )
        elif field_name in ("identity_document", "additional_document"):
            old_file = getattr(registration, field_name)
            if old_file:
                old_url = request.build_absolute_uri(
                    f"/api/registrations/pending-files/client-{field_name.replace('_', '-')}/{registration.pk}/"
                )
            if getattr(change, f"pending_{field_name}"):
                new_url = request.build_absolute_uri(
                    f"/api/registrations/pending-files/{field_name.replace('_', '-')}/{change.pk}/"
                )
        elif field_name == "horoscope_file":
            if registration.horoscope_file:
                old_url = request.build_absolute_uri(
                    "/api/registrations/my-profile/horoscope/"
                )
            if change.pending_horoscope_file:
                new_url = request.build_absolute_uri(
                    f"/api/registrations/pending-files/horoscope-file/{change.pk}/"
                )
        elif field_name == "gallery_photo":
            photo = registration.photos.filter(
                slot_index=delta.get("slot_index")
            ).first()
            if photo and photo.photo and photo.photo.storage.exists(photo.photo.name):
                old_url = request.build_absolute_uri(photo.photo.url)
            if photo and photo.pending_photo:
                new_url = request.build_absolute_uri(
                    f"/api/registrations/pending-files/gallery-photo/{photo.pk}/"
                )

        if old_url or new_url:
            delta["old_value_url"] = old_url
            delta["new_value_url"] = new_url
        changed_fields.append(delta)
    return changed_fields


class AdminRegistrationListView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        registrations = Registration.objects.select_related("user").all()

        data = []

        for registration in registrations:
            change = pending_change(registration)
            latest_change = registration.profile_changes.exclude(
                status__in=(
                    ProfileChange.Status.APPROVED,
                    ProfileChange.Status.CANCELLED,
                )
            ).first()
            verification, created = ProfileVerification.objects.get_or_create(
                client=registration.user,
                defaults={
                    "status": (
                        ProfileVerification.Status.APPROVED
                        if registration.status == Registration.Status.APPROVED
                        else ProfileVerification.Status.PENDING
                    )
                },
            )
            if change:
                desired_status = ProfileVerification.Status.UNDER_REVIEW
            elif registration.status in (
                Registration.Status.APPROVED,
                Registration.Status.PUBLISHED,
            ):
                desired_status = ProfileVerification.Status.APPROVED
            elif latest_change and latest_change.status in (
                ProfileChange.Status.CORRECTION_REQUIRED,
                ProfileChange.Status.REJECTED,
            ):
                desired_status = latest_change.status
            else:
                desired_status = registration.status
            if verification.status != desired_status:
                verification.status = desired_status
                verification.save(update_fields=["status", "updated_at"])

            data.append({
                "verification": ProfileVerificationSerializer(verification).data,
                "registration": {
                    **RegistrationCheckingSerializer(registration).data,
                    "email": registration.user.email,
                    "account_active": registration.user.is_active,
                    "deactivation_requested": registration.user.deactivation_requested,
                    "deactivation_requested_at": registration.user.deactivation_requested_at,
                },
                "has_pending_changes": bool(change),
                "pending_photo_count": (
                    (1 if change and change.pending_profile_photo else 0)
                    + len([
                        photo
                        for photo in pending_gallery_photos(registration)
                        if photo.pending_photo
                    ])
                ),
                "pending_change_submitted_at": (
                    change.updated_at if change else None
                ),
            })

        return Response(data)


class AdminRegistrationDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, pk):
        try:
            registration = Registration.objects.select_related(
                "user"
            ).get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )
        change = pending_change(registration)
        if change and verification.status != ProfileVerification.Status.UNDER_REVIEW:
            verification.status = ProfileVerification.Status.UNDER_REVIEW
            verification.save(update_fields=["status", "updated_at"])
        elif registration.status in (
            Registration.Status.APPROVED,
            Registration.Status.PUBLISHED,
        ):
            verification.status = ProfileVerification.Status.APPROVED
            verification.save(update_fields=["status", "updated_at"])

        pending_photos = []
        if change:
            for photo in pending_gallery_photos(registration):
                pending_photos.append({
                    "slot_index": photo.slot_index,
                    "url": request.build_absolute_uri(f"/api/registrations/pending-files/gallery-photo/{photo.pk}/"),
                })

        return Response({
            "verification": ProfileVerificationSerializer(
                verification
            ).data,
            "registration": registration_payload(registration, request, change),
            "pending_change": ({
                "id": change.pk,
                "changed_fields": profile_change_payload(change, registration, request),
                "pending_data": change.pending_data,
                "status": change.status,
                "rejection_reason": change.rejection_reason,
                "correction_message": change.correction_message,
                "created_at": change.created_at,
                "updated_at": change.updated_at,
                "submission_history": change.submission_history,
                "review_history": change.review_history,
            } if change else None),
            "profile_change_history": [
                {
                    "id": item.pk,
                    "status": item.status,
                    "changed_fields": profile_change_payload(
                        item, registration, request
                    ),
                    "submission_history": item.submission_history,
                    "review_history": item.review_history,
                    "rejection_reason": item.rejection_reason,
                    "correction_message": item.correction_message,
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                    "reviewed_at": item.reviewed_at,
                    "reviewed_by": (
                        item.reviewed_by.full_name or item.reviewed_by.email
                        if item.reviewed_by else None
                    ),
                }
                for item in registration.profile_changes.select_related(
                    "reviewed_by"
                ).all()
            ],
            "pending_photos": pending_photos,
            "lifecycle_events": [
                {
                    "action": event.action,
                    "performed_at": event.performed_at,
                    "performed_by": (
                        event.performed_by.full_name
                        or event.performed_by.email
                        if event.performed_by else "System"
                    ),
                    "previous_status": event.previous_status,
                    "new_status": event.new_status,
                    "reason": event.reason,
                }
                for event in ProfileLifecycleEvent.objects.filter(
                    Q(registration=registration)
                    | Q(user=registration.user, registration__isnull=True)
                ).select_related("performed_by").order_by(
                    "-performed_at", "-pk"
                )
            ],
            "admin_edit_history": [
                {
                    "id": edit.pk,
                    "admin": (
                        edit.admin.full_name or edit.admin.email
                        if edit.admin else "System"
                    ),
                    "admin_id": edit.admin_id,
                    "profile_name": edit.profile_name,
                    "matrimony_id": edit.matrimony_id,
                    "changed_fields": edit.changed_fields,
                    "performed_at": edit.performed_at,
                }
                for edit in registration.admin_edit_history.select_related("admin").all()
            ],
        })

    def delete(self, request, pk):
        try:
            registration, archived = archive_registration(
                pk,
                request.user,
                (request.data.get("reason") or "").strip(),
            )
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response({
            "message": (
                "Profile archived; all account data and uploaded files have been retained."
                if archived else "Profile is already archived."
            ),
            "status": registration.status,
        })


class AdminEditRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, pk):
        try:
            registration = Registration.objects.select_related("user").get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        data = RegistrationCheckingSerializer(
            registration,
            context={"request": request},
        ).data
        data["email"] = registration.user.email
        return Response({
            "registration": data,
            "admin_edit_history": [
                {
                    "id": edit.pk,
                    "admin": edit.admin.full_name or edit.admin.email if edit.admin else "System",
                    "changed_fields": edit.changed_fields,
                    "performed_at": edit.performed_at,
                }
                for edit in registration.admin_edit_history.select_related("admin").all()
            ],
        })

    def patch(self, request, pk):
        try:
            registration = Registration.objects.select_related("user").get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = RegistrationSerializer(
            registration,
            data=request.data,
            partial=True,
            context={"request": request, "admin_edit": True},
        )
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        old_values = {}
        for field_name in serializer.validated_data:
            if hasattr(registration, field_name):
                old_values[field_name] = getattr(registration, field_name)

        email = serializer.validated_data.pop("email", None)
        old_email = registration.user.email
        try:
            with transaction.atomic():
                registration = serializer.save()
                if email:
                    registration.user.email = str(email).strip().lower()
                    registration.user.save(update_fields=["email", "updated_at"])

                changed_fields = []
                for field_name in serializer.validated_data:
                    if not hasattr(registration, field_name):
                        continue
                    new_value = getattr(registration, field_name)
                    old_value = old_values.get(field_name)
                    if getattr(old_value, "name", old_value) != getattr(new_value, "name", new_value):
                        changed_fields.append(field_name)
                if email and str(old_email).strip().lower() != str(email).strip().lower():
                    changed_fields.append("email")

                if changed_fields:
                    AdminProfileEdit.objects.create(
                        registration=registration,
                        admin=request.user,
                        profile_name=registration.full_name,
                        matrimony_id=registration.matrimony_id or "",
                        changed_fields=changed_fields,
                    )
                    ProfileLifecycleEvent.objects.create(
                        user=registration.user,
                        registration=registration,
                        performed_by=request.user,
                        action=ProfileLifecycleEvent.Action.PROFILE_EDITED,
                        previous_status=registration.status,
                        new_status=registration.status,
                        reason="Admin edited profile fields: " + ", ".join(changed_fields),
                    )
        except Exception:
            logger.exception(
                "Admin profile edit failed (registration_id=%s, admin_id=%s)",
                pk,
                request.user.pk,
            )
            return Response(
                {"detail": "Profile could not be updated. Please try again.", "code": "profile_edit_failed"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response({
            "message": "Profile updated successfully.",
            "status": registration.status,
            "matrimony_id": registration.matrimony_id,
            "changed_fields": changed_fields,
        })


class AdminApproveDeactivationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.select_related("user").get(pk=pk)
        except Registration.DoesNotExist:
            return Response({"detail": "Registration not found."}, status=status.HTTP_404_NOT_FOUND)

        user = registration.user
        if not user.deactivation_requested:
            return Response({"detail": "No pending deactivation request exists."}, status=status.HTTP_400_BAD_REQUEST)

        deactivate_client_account(
            user.pk,
            performed_by=request.user,
            reason=user.deactivation_reason or "Account deactivation approved by an administrator.",
        )
        user.deactivation_requested = False
        user.deactivation_requested_at = None
        user.deactivation_reason = ""
        user.save(update_fields=[
            "deactivation_requested",
            "deactivation_requested_at",
            "deactivation_reason",
            "updated_at",
        ])
        transaction.on_commit(
            lambda: notify_account_deactivation_approved(user)
        )
        return Response({
            "message": "Account deactivation approved.",
            "account_active": False,
        })


class AdminRejectDeactivationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.select_related("user").get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = registration.user
        if not user.deactivation_requested:
            return Response(
                {"detail": "No pending deactivation request exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reason = str(request.data.get("reason") or "Request rejected by an administrator.").strip()
        user.deactivation_requested = False
        user.deactivation_requested_at = None
        user.deactivation_reason = ""
        user.save(update_fields=[
            "deactivation_requested",
            "deactivation_requested_at",
            "deactivation_reason",
            "updated_at",
        ])
        ProfileLifecycleEvent.objects.create(
            user=user,
            registration=registration,
            performed_by=request.user,
            action=ProfileLifecycleEvent.Action.ACCOUNT_DEACTIVATION_REJECTED,
            previous_status="PENDING",
            new_status="REJECTED",
            reason=reason,
        )
        return Response({
            "message": "Account deactivation request rejected.",
            "status": "REJECTED",
            "account_active": user.is_active,
        })


class AdminRecoverRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration, recovered = recover_registration(pk, request.user)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not recovered:
            return Response(
                {
                    "detail": (
                        "Only archived, rejected, or inactive profiles "
                        "can be recovered."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "message": (
                "Profile recovered for admin review. It has not been published."
            ),
            "status": registration.status,
            "matrimony_id": registration.matrimony_id,
        })


class AdminApproveRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            return self._approve_registration(request, pk)
        except Exception:
            logger.exception(
                "Registration approval failed (registration_id=%s, admin_id=%s)",
                pk,
                request.user.pk,
            )
            return Response(
                {
                    "detail": "Approval could not be completed. Please try again later.",
                    "code": "approval_failed",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _approve_registration(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if (
            registration.status == Registration.Status.ARCHIVED
            or not registration.user.is_active
        ):
            return Response(
                {
                    "detail": (
                        "Recover the profile first. Recovered profiles return to "
                        "under review and are not published automatically."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        change = pending_change(registration)
        if not change and registration.status in (Registration.Status.APPROVED, Registration.Status.PUBLISHED):
            return Response({
                "message": "Registration is already approved or published.",
                "status": registration.status,
                "matrimony_id": registration.matrimony_id,
            })
        if change and change.user_id != registration.user_id:
            logger.error(
                "Cannot approve registration %s: pending change %s belongs to a different user.",
                registration.pk,
                change.pk,
            )
            return Response(
                {
                    "detail": "The pending profile change does not match this registration owner.",
                    "code": "invalid_pending_change",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if change:
            approved_fields = prepare_change_for_approval(change, registration, approve_all=True)
            if not approved_fields:
                return Response(
                    {"detail": "No profile changes are approved."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        pending_email = change.pending_data.get("email") if change else None
        if pending_email and registration.user.__class__.objects.filter(
            email__iexact=pending_email
        ).exclude(pk=registration.user_id).exists():
            return Response(
                {
                    "detail": "The requested email address is now in use. Ask the client to choose another address.",
                    "code": "email_unavailable",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if change:
            missing_uploads = []
            for field in (
                "pending_profile_photo",
                "pending_identity_document",
                "pending_additional_document",
                "pending_horoscope_file",
            ):
                pending_file = getattr(change, field)
                if pending_file and not pending_file.storage.exists(pending_file.name):
                    missing_uploads.append(field.removeprefix("pending_").replace("_", " "))
            for photo in pending_gallery_photos(registration):
                if photo.pending_photo and not photo.pending_photo.storage.exists(photo.pending_photo.name):
                    missing_uploads.append(f"gallery photo {photo.slot_index}")
            if missing_uploads:
                logger.error(
                    "Cannot approve registration %s: pending media is missing: %s",
                    registration.pk,
                    ", ".join(missing_uploads),
                )
                return Response(
                    {
                        "detail": (
                            "Approval could not complete because pending upload files are missing "
                            f"from media storage: {', '.join(missing_uploads)}. "
                            "Keep a persistent Railway Volume mounted for Django media and ask the client to re-upload the missing files."
                        ),
                        "code": "pending_media_missing",
                    },
                    status=status.HTTP_409_CONFLICT,
                )
        was_published_update = bool(change and change.previous_status == Registration.Status.PUBLISHED)
        with transaction.atomic():
            if change:
                pending_to_delete = []
                has_pending_profile_photo = bool(change.pending_profile_photo)
                has_pending_main_gallery_photo = pending_gallery_photos(
                    registration
                ).filter(slot_index=1, pending_delete=False).exists()
                for field, value in change.pending_data.items():
                    if field == "email":
                        registration.user.email = value
                        registration.user.save(update_fields=["email", "updated_at"])
                        continue
                    if field == "phone":
                        registration.user.phone = value or ""
                        registration.user.save(update_fields=["phone", "updated_at"])
                    if hasattr(registration, field):
                        if field == "date_of_birth" and isinstance(value, str):
                            value = date.fromisoformat(value)
                        setattr(registration, field, value)
                if change.pending_horoscope_delete:
                    old_horoscope = registration.horoscope_file
                    if old_horoscope:
                        transaction.on_commit(
                            lambda storage=old_horoscope.storage, name=old_horoscope.name: (
                                storage.delete(name)
                            )
                        )
                    registration.horoscope_file = None
                    change.pending_horoscope_delete = False
                for field in (
                    "profile_photo",
                    "identity_document",
                    "additional_document",
                    "horoscope_file",
                ):
                    pending_file = getattr(change, f"pending_{field}")
                    if pending_file:
                        pending_file.open("rb")
                        try:
                            getattr(registration, field).save(
                                Path(pending_file.name).name,
                                pending_file.file,
                                save=False,
                            )
                        finally:
                            pending_file.close()
                        pending_to_delete.append(pending_file)
                        setattr(change, f"pending_{field}", None)
                registration.status = (
                    Registration.Status.PUBLISHED if was_published_update else Registration.Status.APPROVED
                )
                for photo in pending_gallery_photos(registration):
                    if photo.pending_delete:
                        was_main_photo = photo.is_main or photo.slot_index == 1
                        if photo.photo:
                            old_storage = photo.photo.storage
                            old_name = photo.photo.name
                            transaction.on_commit(
                                lambda storage=old_storage, name=old_name: storage.delete(name)
                            )
                        photo.delete()
                        if was_main_photo:
                            next_photo = (
                                registration.photos.filter(
                                    status=ClientPhoto.Status.APPROVED
                                )
                                .exclude(photo="")
                                .order_by("slot_index")
                                .first()
                            )
                            ClientPhoto.objects.filter(
                                registration=registration
                            ).update(is_main=False)
                            if next_photo:
                                next_photo.is_main = True
                                next_photo.save(update_fields=["is_main", "updated_at"])
                                registration.profile_photo = next_photo.photo
                            else:
                                registration.profile_photo = None
                        continue
                    pending_file = photo.pending_photo
                    pending_file.open("rb")
                    try:
                        photo.photo.save(
                            Path(pending_file.name).name,
                            pending_file.file,
                            save=False,
                        )
                    finally:
                        pending_file.close()
                    photo.pending_photo = None
                    photo.status = photo.Status.APPROVED
                    photo.rejection_reason = ""
                    photo.save()
                    pending_file.delete(save=False)
                    if photo.is_main:
                        registration.profile_photo = photo.photo
                registration.save()
                if has_pending_profile_photo and not has_pending_main_gallery_photo:
                    main_photo, _ = ClientPhoto.objects.get_or_create(registration=registration, slot_index=1, defaults={"is_main": True})
                    main_photo.photo.save(Path(registration.profile_photo.name).name, registration.profile_photo.file, save=False)
                    main_photo.is_main = True
                    main_photo.status = ClientPhoto.Status.APPROVED
                    main_photo.save()
                    registration.profile_photo = main_photo.photo
                    registration.save(update_fields=["profile_photo", "updated_at"])
                for pending_file in pending_to_delete:
                    pending_file.delete(save=False)
                change.status = ProfileChange.Status.APPROVED
                change.reviewed_by = request.user
                change.reviewed_at = timezone.now()
                change.record_review("APPROVED", request.user)
                change.save(update_fields=[
                    "status",
                    "reviewed_by",
                    "reviewed_at",
                    "updated_at",
                    "review_history",
                    "pending_profile_photo",
                    "pending_identity_document",
                    "pending_additional_document",
                    "pending_horoscope_file",
                    "pending_horoscope_delete",
                ])
            else:
                registration.status = Registration.Status.APPROVED
                registration.verified_by = request.user
                registration.verified_at = timezone.now()
                registration.save(update_fields=["status", "verified_by", "verified_at", "updated_at"])

            verification, _ = ProfileVerification.objects.get_or_create(client=registration.user)
            verification.status = ProfileVerification.Status.APPROVED
            verification.assigned_admin = request.user
            verification.correction_message = ""
            verification.rejection_reason = ""
            verification.reviewed_at = timezone.now()
            verification.save()
            if was_published_update:
                transaction.on_commit(lambda: notify_client_approval(registration, updated=True))

        if was_published_update:
            return Response({
                "message": "Updated profile approved and published.",
                "status": registration.status,
                "matrimony_id": registration.matrimony_id,
            })

        return Response({
            "message": "Registration approved successfully.",
            "status": registration.status,
            "matrimony_id": registration.matrimony_id,
        })


class AdminReviewProfileFieldView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        action = request.data.get("action")
        field_name = request.data.get("field_name")
        slot_index = request.data.get("slot_index")
        if action not in ("APPROVED", "REJECTED"):
            return Response(
                {"detail": "Choose APPROVED or REJECTED."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not field_name:
            return Response(
                {"detail": "A field name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        change = pending_change(registration)
        if not change:
            return Response(
                {"detail": "No pending profile changes were found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        matched = False
        for item in change.changed_fields:
            if (
                item.get("field_name") == field_name
                and item.get("slot_index") == slot_index
            ):
                item["review_status"] = action
                item["reviewed_at"] = timezone.now().isoformat()
                matched = True
                break
        if not matched:
            return Response(
                {"detail": "The requested profile field was not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        change.save(update_fields=["changed_fields", "updated_at"])
        decisions = [
            item.get("review_status")
            for item in change.changed_fields
            if item.get("review_status") in ("APPROVED", "REJECTED")
        ]
        if len(decisions) != len(change.changed_fields):
            return Response({
                "message": "Field decision saved.",
                "status": "PENDING_REVIEW",
                "changed_fields": change.changed_fields,
            })

        approved_fields = [
            item for item in change.changed_fields
            if item.get("review_status") == "APPROVED"
        ]
        if approved_fields:
            prepare_change_for_approval(change, registration)
            return AdminApproveRegistrationView()._approve_registration(request, pk)

        clear_pending_gallery(registration)
        for field_name in (
            "pending_profile_photo",
            "pending_identity_document",
            "pending_additional_document",
            "pending_horoscope_file",
        ):
            pending_file = getattr(change, field_name)
            if pending_file:
                transaction.on_commit(
                    lambda file=pending_file: file.delete(save=False)
                )
            setattr(change, field_name, None)
        change.status = ProfileChange.Status.REJECTED
        change.rejection_reason = "One or more profile fields were rejected."
        change.reviewed_by = request.user
        change.reviewed_at = timezone.now()
        change.record_review(
            "REJECTED",
            request.user,
            change.rejection_reason,
        )
        change.save(update_fields=[
            "status",
            "rejection_reason",
            "reviewed_by",
            "reviewed_at",
            "review_history",
            "pending_profile_photo",
            "pending_identity_document",
            "pending_additional_document",
            "pending_horoscope_file",
            "updated_at",
        ])
        if registration.status not in (
            Registration.Status.APPROVED,
            Registration.Status.PUBLISHED,
        ):
            registration.status = Registration.Status.REJECTED
            registration.save(update_fields=["status", "updated_at"])
        return Response({
            "message": "All profile fields were rejected.",
            "status": change.status,
            "changed_fields": change.changed_fields,
        })


class AdminReplacePendingPhotoView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        field_name = request.data.get("field_name")
        slot_index = request.data.get("slot_index")
        upload = request.FILES.get("photo")
        if field_name not in ("profile_photo", "gallery_photo") or not upload:
            return Response(
                {"detail": "A pending photo field and image file are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if upload.size > 2 * 1024 * 1024:
            return Response(
                {"detail": "The replacement photo must be 2 MB or smaller."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        change = pending_change(registration)
        if not change:
            return Response(
                {"detail": "No pending profile changes were found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        field_exists = any(
            item.get("field_name") == field_name
            and item.get("slot_index") == (
                int(slot_index) if slot_index not in (None, "") else None
            )
            for item in change.changed_fields
        )
        if not field_exists:
            return Response(
                {"detail": "The pending photo field was not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            image = Image.open(upload)
            image.verify()
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
            return Response(
                {"detail": "Choose a valid image file."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        upload.seek(0)

        if field_name == "profile_photo":
            previous_file = change.pending_profile_photo
            change.pending_profile_photo.save(upload.name, upload, save=False)
            change.save(update_fields=["pending_profile_photo", "updated_at"])
        else:
            photo = registration.photos.filter(slot_index=int(slot_index)).first()
            if not photo:
                return Response(
                    {"detail": "The gallery photo slot was not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            previous_file = photo.pending_photo
            photo.pending_photo.save(upload.name, upload, save=False)
            photo.pending_delete = False
            photo.status = ClientPhoto.Status.PENDING
            photo.rejection_reason = ""
            photo.save(update_fields=[
                "pending_photo",
                "pending_delete",
                "status",
                "rejection_reason",
                "updated_at",
            ])

        if previous_file:
            transaction.on_commit(
                lambda file=previous_file: file.delete(save=False)
            )
        return Response({
            "message": "Pending photo replaced successfully.",
            "status": "PENDING_REVIEW",
        })


class AdminCorrectionRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        message = request.data.get("correction_message")

        if not message:
            return Response(
                {"detail": "Correction message is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        change = pending_change(registration)
        approved_profile_change = bool(
            change
            and change.previous_status in (
                Registration.Status.APPROVED,
                Registration.Status.PUBLISHED,
            )
        )
        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        if verification.status == ProfileVerification.Status.CORRECTION_REQUIRED and not change:
            return Response({"message": "Correction has already been requested.", "status": verification.status})

        verification.status = (
            ProfileVerification.Status.APPROVED
            if approved_profile_change
            else ProfileVerification.Status.CORRECTION_REQUIRED
        )
        verification.assigned_admin = request.user
        verification.correction_message = "" if approved_profile_change else message
        if approved_profile_change:
            verification.rejection_reason = ""
        verification.reviewed_at = timezone.now()
        verification.save()
        if change:
            change.status = ProfileChange.Status.CORRECTION_REQUIRED
            change.correction_message = message
            change.reviewed_by = request.user
            change.reviewed_at = timezone.now()
            change.record_review(
                "CORRECTION_REQUIRED", request.user, message
            )
            change.save(update_fields=[
                "status",
                "correction_message",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
                "review_history",
            ])
            clear_pending_gallery(registration)

        if not approved_profile_change:
            registration.status = Registration.Status.CORRECTION_REQUIRED

        registration.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )
        transaction.on_commit(lambda: notify_client_decision(registration, "CORRECTION_REQUIRED", message))

        return Response({
            "message": "Correction requested successfully.",
            "status": verification.status,
        })


class AdminRejectRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        reason = request.data.get("rejection_reason")

        if not reason:
            return Response(
                {"detail": "Rejection reason is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        change = pending_change(registration)
        approved_profile_change = bool(
            change
            and change.previous_status in (
                Registration.Status.APPROVED,
                Registration.Status.PUBLISHED,
            )
        )
        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        if verification.status == ProfileVerification.Status.REJECTED and not change:
            return Response({"message": "Registration is already rejected.", "status": verification.status})

        verification.status = (
            ProfileVerification.Status.APPROVED
            if approved_profile_change
            else ProfileVerification.Status.REJECTED
        )
        verification.assigned_admin = request.user
        if approved_profile_change:
            verification.correction_message = ""
            verification.rejection_reason = ""
        else:
            verification.rejection_reason = reason
        verification.reviewed_at = timezone.now()
        verification.save()
        if change:
            change.status = ProfileChange.Status.REJECTED
            change.rejection_reason = reason
            change.reviewed_by = request.user
            change.reviewed_at = timezone.now()
            change.record_review("REJECTED", request.user, reason)
            change.save(update_fields=[
                "status",
                "rejection_reason",
                "reviewed_by",
                "reviewed_at",
                "updated_at",
                "review_history",
            ])
            clear_pending_gallery(registration, rejection_reason=reason)

        if not approved_profile_change:
            registration.status = Registration.Status.REJECTED

        registration_fields = ["status", "updated_at"]
        if not approved_profile_change:
            registration.rejection_reason = reason
            registration_fields.append("rejection_reason")
        registration.save(update_fields=registration_fields)
        transaction.on_commit(lambda: notify_client_decision(registration, "REJECTED", reason))

        return Response({
            "message": "Registration rejected successfully.",
            "status": verification.status,
        })


class AdminPublishRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration, published = publish_registration(pk, request.user)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not published:
            return Response(
                {
                    "detail": (
                        "Only approved registrations "
                        "can be published."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "message": "Registration published successfully.",
            "status": registration.status,
            "matrimony_id": registration.matrimony_id,
        })


class AdminRegenerateCredentialsView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration, regenerated = regenerate_published_credentials(pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except CredentialsEmailDeliveryError:
            return Response(
                {
                    "detail": (
                        "Credentials email could not be delivered. "
                        "The existing password remains unchanged; retry to "
                        "generate and email new credentials."
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if not regenerated:
            return Response(
                {
                    "detail": (
                        "Credentials can only be regenerated for a published profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "message": (
                "New login credentials were emailed to the registered address."
            ),
            "status": registration.status,
        })


# =============================================================
# REPORTS
# =============================================================

class AdminReportSummaryView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        return Response(summary_data(request.query_params))


class AdminReportRegistrationsView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        return Response(registration_rows(request.query_params))


class AdminReportPaymentsView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        return Response(payment_rows(request.query_params))


class AdminReportExportView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        buf = build_excel(request.query_params)
        response = HttpResponse(
            buf.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="matrimony_report.xlsx"'
        return response
