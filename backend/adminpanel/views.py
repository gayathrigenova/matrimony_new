from django.utils import timezone
from django.http import FileResponse
from django.db import transaction
from django.db.models import OuterRef, Subquery

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from accounts.permissions import IsAdmin
from registrations.models import ClientPhoto, Registration

from .models import ProfileChange, ProfileVerification
from .serializers import (
    ProfileVerificationSerializer,
    RegistrationCheckingSerializer,
)

logger = logging.getLogger(__name__)


class AdminRegistrationListView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request):
        latest_registration = Registration.objects.filter(
            user_id=OuterRef("user_id")
        ).order_by("-created_at", "-id").values("id")[:1]
        registrations = Registration.objects.filter(
            id=Subquery(latest_registration)
        ).select_related("user")

        data = []

        for registration in registrations:
            verification_status = {
                Registration.Status.PENDING: ProfileVerification.Status.PENDING,
                Registration.Status.UNDER_REVIEW: ProfileVerification.Status.UNDER_REVIEW,
                Registration.Status.CORRECTION_REQUIRED: ProfileVerification.Status.CORRECTION_REQUIRED,
                Registration.Status.APPROVED: ProfileVerification.Status.APPROVED,
                Registration.Status.PUBLISHED: ProfileVerification.Status.APPROVED,
                Registration.Status.REJECTED: ProfileVerification.Status.REJECTED,
            }.get(registration.status, ProfileVerification.Status.PENDING)
            verification, created = ProfileVerification.objects.get_or_create(
                client=registration.user,
                defaults={
                    "status": verification_status,
                },
            )

            if verification.status != verification_status:
                verification.status = verification_status
                verification.save(update_fields=["status", "updated_at"])

            pending_change = ProfileChange.objects.filter(
                registration=registration,
                status=ProfileChange.Status.PENDING_REVIEW,
            ).first()
            data.append({
                "verification": ProfileVerificationSerializer(
                    verification
                ).data,
                "registration": RegistrationCheckingSerializer(
                    registration,
                    context={"request": request},
                ).data,
                "has_pending_changes": bool(pending_change),
                "pending_change_submitted_at": pending_change.created_at if pending_change else None,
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

        payload = {
            "verification": ProfileVerificationSerializer(
                verification
            ).data,
            "registration": RegistrationCheckingSerializer(
                registration,
                context={"request": request},
            ).data,
        }
        pending = ProfileChange.objects.filter(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if pending:
            photo_url = None
            if pending.pending_profile_photo:
                photo_url = request.build_absolute_uri(
                    "/api/adminpanel/registrations/%s/pending-photo/" % registration.pk
                )
            payload["registration"].update({
                "pending_change": {
                    "id": pending.id,
                    "status": pending.status,
                    "pending_data": pending.pending_data,
                    "changed_fields": pending.changed_fields,
                    "pending_profile_photo_url": photo_url,
                    "created_at": pending.created_at,
                    "updated_at": pending.updated_at,
                },
            })
        history = []
        for change in ProfileChange.objects.filter(registration=registration):
            history.append({
                "status": change.status,
                "changed_fields": change.changed_fields,
                "created_at": change.created_at,
                "updated_at": change.updated_at,
                "rejection_reason": change.rejection_reason,
            })
        payload["registration"]["profile_change_history"] = history
        payload["registration"]["account_active"] = registration.user.is_active
        return Response(payload)

    @staticmethod
    def _delete_profile_files(stored_files, registration_id):
        deleted = set()
        for storage, file_name in stored_files:
            key = (id(storage), file_name)
            if key in deleted:
                continue
            deleted.add(key)
            try:
                storage.delete(file_name)
            except Exception:
                logger.exception(
                    "Could not delete uploaded file for registration %s (file=%s)",
                    registration_id,
                    file_name,
                )

    def delete(self, request, pk):
        try:
            registration = Registration.objects.select_related("user").get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = registration.user
        stored_files = []
        for field_name in (
            "profile_photo",
            "identity_document",
            "additional_document",
            "horoscope_file",
        ):
            file_field = getattr(registration, field_name)
            if file_field:
                stored_files.append((file_field.storage, file_field.name))

        for photo in ClientPhoto.objects.filter(registration=registration):
            for field_name in ("photo", "pending_photo"):
                file_field = getattr(photo, field_name)
                if file_field:
                    stored_files.append((file_field.storage, file_field.name))

        with transaction.atomic():
            registration.delete()
            if not Registration.objects.filter(user=user).exists():
                user.delete()

            transaction.on_commit(
                lambda: self._delete_profile_files(stored_files, pk)
            )

        return Response({"message": "Profile deleted successfully."})


class AdminPendingProfilePhotoView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, pk):
        change = ProfileChange.objects.filter(
            registration_id=pk,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if not change or not change.pending_profile_photo:
            return Response({"detail": "Pending photo not found."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(change.pending_profile_photo.open("rb"), content_type="image/*")


class AdminApproveRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        change = ProfileChange.objects.filter(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if change:
            for field_name, value in change.pending_data.items():
                setattr(registration, field_name, value)
            if change.pending_profile_photo:
                from django.core.files.base import ContentFile
                pending_photo = change.pending_profile_photo
                pending_photo.open("rb")
                photo_content = ContentFile(pending_photo.read())
                if registration.profile_photo:
                    old_photo = registration.profile_photo
                    transaction.on_commit(lambda: old_photo.delete(save=False))
                registration.profile_photo.save(
                    pending_photo.name.rsplit("/", 1)[-1], photo_content, save=False
                )
                pending_photo.delete(save=False)
                change.pending_profile_photo = None
            registration.save()
            change.status = ProfileChange.Status.APPROVED
            change.reviewed_by = request.user
            change.reviewed_at = timezone.now()
            change.save(update_fields=["status", "reviewed_by", "reviewed_at", "pending_profile_photo", "updated_at"])
            return Response({"message": "Profile changes approved successfully.", "status": change.status})

        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        verification.status = ProfileVerification.Status.APPROVED
        verification.assigned_admin = request.user
        verification.correction_message = ""
        verification.rejection_reason = ""
        verification.reviewed_at = timezone.now()
        verification.save()

        registration.status = Registration.Status.APPROVED
        registration.verified_by = request.user
        registration.verified_at = timezone.now()

        registration.save(
            update_fields=[
                "status",
                "verified_by",
                "verified_at",
                "updated_at",
            ]
        )

        return Response({
            "message": "Registration approved successfully.",
            "status": verification.status,
            "matrimony_id": registration.matrimony_id,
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

        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        verification.status = (
            ProfileVerification.Status.CORRECTION_REQUIRED
        )
        verification.assigned_admin = request.user
        verification.correction_message = message
        verification.reviewed_at = timezone.now()
        verification.save()

        registration.status = Registration.Status.CORRECTION_REQUIRED

        registration.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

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

        change = ProfileChange.objects.filter(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if change:
            if change.pending_profile_photo:
                change.pending_profile_photo.delete(save=False)
            change.pending_profile_photo = None
            change.pending_data = {}
            change.status = ProfileChange.Status.REJECTED
            change.rejection_reason = reason
            change.reviewed_by = request.user
            change.reviewed_at = timezone.now()
            change.save()
            return Response({"message": "Profile changes rejected.", "status": change.status})

        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        verification.status = ProfileVerification.Status.REJECTED
        verification.assigned_admin = request.user
        verification.rejection_reason = reason
        verification.reviewed_at = timezone.now()
        verification.save()

        registration.status = Registration.Status.REJECTED
        registration.rejection_reason = reason

        registration.save(
            update_fields=[
                "status",
                "rejection_reason",
                "updated_at",
            ]
        )

        return Response({
            "message": "Registration rejected successfully.",
            "status": verification.status,
        })


class AdminPublishRegistrationView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]

    def post(self, request, pk):
        try:
            registration = Registration.objects.get(pk=pk)
        except Registration.DoesNotExist:
            return Response(
                {"detail": "Registration not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if registration.status != Registration.Status.APPROVED:
            return Response(
                {
                    "detail": (
                        "Only approved registrations "
                        "can be published."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        verification, created = ProfileVerification.objects.get_or_create(
            client=registration.user
        )

        verification.status = ProfileVerification.Status.APPROVED
        verification.assigned_admin = request.user
        verification.reviewed_at = timezone.now()
        verification.save()

        registration.status = Registration.Status.PUBLISHED
        registration.published_at = timezone.now()

        registration.save(
            update_fields=[
                "status",
                "published_at",
                "updated_at",
            ]
        )

        return Response({
            "message": "Registration published successfully.",
            "status": registration.status,
            "matrimony_id": registration.matrimony_id,
        })
