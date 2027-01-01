from datetime import date
from pathlib import Path
import mimetypes

from django.http import FileResponse
from django.db.models import Q
from django.utils import timezone

from rest_framework import generics, status
from rest_framework.permissions import (
    AllowAny,
    IsAdminUser,
    IsAuthenticated,
)
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    Registration,
    ProfileView,
    Interest,
    Shortlist,
    ClientPhoto,
    Conversation,
    Message,
)
from adminpanel.models import ProfileChange

from .serializers import (
    RegistrationSerializer,
    PublicProfileSerializer,
    ClientProfileSerializer,
    ProfileViewSerializer,
    InterestSerializer,
    ShortlistSerializer,
    ClientPhotoSerializer,
    ConversationSerializer,
    MessageSerializer,
)


# =========================================================
# USER REGISTRATION
# =========================================================

class RegistrationCreateView(generics.CreateAPIView):

    queryset = Registration.objects.all()
    serializer_class = RegistrationSerializer
    permission_classes = [AllowAny]


# =========================================================
# PUBLIC - PUBLISHED PROFILES
# LIST + SEARCH FILTERS
# =========================================================

class PublishedRegistrationListView(generics.ListAPIView):

    serializer_class = PublicProfileSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):

        queryset = Registration.objects.filter(
            status=Registration.Status.PUBLISHED
        ).order_by("-published_at")

        params = self.request.query_params

        # -------------------------------------------------
        # GENDER
        # -------------------------------------------------

        gender = params.get("gender")

        if gender and gender.lower() != "all":
            queryset = queryset.filter(
                gender__iexact=gender
            )

        # -------------------------------------------------
        # RELIGION
        # -------------------------------------------------

        religion = params.get("religion")

        if religion:
            queryset = queryset.filter(
                religion__icontains=religion
            )

        # -------------------------------------------------
        # CASTE
        # -------------------------------------------------

        caste = params.get("caste")

        if caste:
            queryset = queryset.filter(
                caste__icontains=caste
            )

        # -------------------------------------------------
        # MARITAL STATUS
        # -------------------------------------------------

        marital_status = params.get("marital_status")

        if marital_status:
            queryset = queryset.filter(
                marital_status__icontains=marital_status
            )

        # -------------------------------------------------
        # DISTRICT
        # -------------------------------------------------

        district = params.get("district")

        if district:
            queryset = queryset.filter(
                district__icontains=district
            )

        # -------------------------------------------------
        # EDUCATION
        # -------------------------------------------------

        education = params.get("education")

        if education:
            queryset = queryset.filter(
                Q(education__icontains=education)
                | Q(education_level__icontains=education)
            )

        # -------------------------------------------------
        # OCCUPATION
        # -------------------------------------------------

        occupation = params.get("occupation")

        if occupation:
            queryset = queryset.filter(
                Q(occupation__icontains=occupation)
                | Q(occupation_level__icontains=occupation)
            )

        # -------------------------------------------------
        # AGE RANGE
        # -------------------------------------------------

        age_from = params.get("age_from")
        age_to = params.get("age_to")

        today = date.today()

        if age_from and age_from.isdigit():

            max_dob = date(
                today.year - int(age_from),
                today.month,
                today.day
            )

            queryset = queryset.filter(
                date_of_birth__lte=max_dob
            )

        if age_to and age_to.isdigit():

            min_dob = date(
                today.year - int(age_to) - 1,
                today.month,
                today.day
            )

            queryset = queryset.filter(
                date_of_birth__gt=min_dob
            )

        return queryset


# =========================================================
# PUBLIC - SINGLE PROFILE
# =========================================================

class PublishedRegistrationDetailView(
    generics.RetrieveAPIView
):

    queryset = Registration.objects.filter(
        status=Registration.Status.PUBLISHED
    )

    serializer_class = PublicProfileSerializer
    permission_classes = [AllowAny]


# =========================================================
# ADMIN - PENDING REGISTRATIONS
# =========================================================

class PendingRegistrationListView(generics.ListAPIView):

    queryset = Registration.objects.filter(
        status=Registration.Status.PENDING
    )

    serializer_class = RegistrationSerializer
    permission_classes = [IsAdminUser]


# =========================================================
# ADMIN - VIEW REGISTRATION
# =========================================================

class RegistrationDetailView(generics.RetrieveAPIView):

    queryset = Registration.objects.all()
    serializer_class = RegistrationSerializer
    permission_classes = [IsAdminUser]


# =========================================================
# ADMIN - APPROVE REGISTRATION
# =========================================================

class RegistrationApproveView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # VALID STATUS
        # -------------------------------------------------

        if registration.status not in [
            Registration.Status.PENDING,
            Registration.Status.UNDER_REVIEW,
        ]:

            return Response(
                {
                    "detail": (
                        "Only pending or under review "
                        "registrations can be approved."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # GENERATE MATRIMONY ID
        # -------------------------------------------------

        if not registration.matrimony_id:

            last_registration = (
                Registration.objects
                .exclude(matrimony_id="")
                .order_by("-id")
                .first()
            )

            if (
                last_registration
                and last_registration.matrimony_id
            ):

                try:

                    last_number = int(
                        last_registration
                        .matrimony_id
                        .replace("WN", "")
                    )

                    next_number = last_number + 1

                except ValueError:

                    next_number = 100001

            else:

                next_number = 100001

            registration.matrimony_id = (
                f"WN{next_number}"
            )

        # -------------------------------------------------
        # APPROVE
        # -------------------------------------------------

        registration.status = (
            Registration.Status.APPROVED
        )

        registration.verified_by = request.user

        registration.verified_at = timezone.now()

        registration.save()

        return Response(
            {
                "message": (
                    "Registration approved successfully."
                ),
                "matrimony_id": registration.matrimony_id,
                "status": registration.status,
                "email": registration.user.email,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - REJECT REGISTRATION
# =========================================================

class RegistrationRejectView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        reason = request.data.get(
            "reason",
            ""
        ).strip()

        if not reason:

            return Response(
                {
                    "detail": (
                        "Rejection reason is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        registration.status = (
            Registration.Status.REJECTED
        )

        registration.rejection_reason = reason

        registration.verified_by = request.user

        registration.verified_at = timezone.now()

        registration.save()

        return Response(
            {
                "message": "Registration rejected.",
                "status": registration.status,
                "reason": registration.rejection_reason,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - CORRECTION REQUIRED
# =========================================================

class RegistrationCorrectionView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        reason = request.data.get(
            "reason",
            ""
        ).strip()

        if not reason:

            return Response(
                {
                    "detail": (
                        "Correction reason is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        registration.status = (
            Registration.Status.CORRECTION_REQUIRED
        )

        registration.correction_reason = reason

        registration.save()

        return Response(
            {
                "message": "Correction requested.",
                "status": registration.status,
                "reason": registration.correction_reason,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# ADMIN - PUBLISH REGISTRATION
# =========================================================

class RegistrationPublishView(APIView):

    permission_classes = [IsAdminUser]

    def post(self, request, pk):

        try:

            registration = Registration.objects.get(
                pk=pk
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Registration not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if registration.status != Registration.Status.APPROVED:

            return Response(
                {
                    "detail": (
                        "Only approved registrations "
                        "can be published."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        registration.status = (
            Registration.Status.PUBLISHED
        )

        registration.published_at = timezone.now()

        registration.save()

        return Response(
            {
                "message": (
                    "Registration published successfully."
                ),
                "matrimony_id": registration.matrimony_id,
                "status": registration.status,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - MY PROFILE
# GET / PUT / PATCH
# =========================================================

class MyProfileView(
    generics.RetrieveUpdateAPIView
):

    serializer_class = ClientProfileSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def retrieve(self, request, *args, **kwargs):
        registration = self.get_object()
        data = dict(self.get_serializer(registration).data)
        change = ProfileChange.objects.filter(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if change:
            data.update({
                "profile_change_status": change.status,
                "pending_data": change.pending_data,
                "changed_fields": change.changed_fields,
                "has_pending_changes": True,
            })
            if change.pending_profile_photo:
                data["pending_profile_photo_url"] = request.build_absolute_uri(
                    "/api/registrations/my-profile/pending-photo/"
                )
        else:
            latest = ProfileChange.objects.filter(registration=registration).first()
            if latest:
                data.update({
                    "profile_change_status": latest.status,
                    "changed_fields": latest.changed_fields,
                    "profile_change_rejection_reason": latest.rejection_reason or "",
                    "profile_change_correction_message": latest.correction_message or "",
                    "has_pending_changes": False,
                })
        return Response(data)

    def update(self, request, *args, **kwargs):
        """Create a first profile on save, or update the latest existing one."""
        partial = kwargs.pop("partial", False)
        registration = Registration.objects.filter(
            user=request.user
        ).order_by("-created_at", "-id").first()

        if registration and registration.status in [
            Registration.Status.PUBLISHED, Registration.Status.APPROVED
        ]:
            serializer = self.get_serializer(registration, data=request.data, partial=partial)
            serializer.is_valid(raise_exception=True)
            existing = ProfileChange.objects.filter(
                registration=registration,
                status=ProfileChange.Status.PENDING_REVIEW,
            ).first()
            pending_data = dict(existing.pending_data) if existing else {}
            pending_photo = existing.pending_profile_photo if existing else None
            before = dict(pending_data)
            for field_name, value in serializer.validated_data.items():
                if field_name == "profile_photo":
                    if value:
                        pending_photo = value
                    continue
                field = serializer.fields[field_name]
                pending_data[field_name] = field.to_representation(value)

            changed_fields = []
            for field_name, new_value in pending_data.items():
                old_value = serializer.fields[field_name].to_representation(
                    getattr(registration, field_name)
                )
                if old_value != new_value:
                    changed_fields.append({
                        "field_name": field_name,
                        "verbose_name": str(serializer.fields[field_name].label or field_name),
                        "old_value": old_value,
                        "new_value": new_value,
                    })
            if pending_photo:
                changed_fields.append({
                    "field_name": "profile_photo",
                    "verbose_name": "Profile Photo",
                    "old_value": bool(registration.profile_photo),
                    "new_value": "Updated photo submitted",
                })

            if not changed_fields:
                return Response({**self.get_serializer(registration).data,
                                 "profile_change_status": "APPROVED",
                                 "has_pending_changes": False})

            if existing and existing.pending_profile_photo and pending_photo != existing.pending_profile_photo:
                existing.pending_profile_photo.delete(save=False)
            change = existing or ProfileChange(
                registration=registration,
                user=request.user,
                previous_status=registration.status,
            )
            change.pending_data = pending_data
            change.pending_profile_photo = pending_photo
            change.changed_fields = changed_fields
            change.status = ProfileChange.Status.PENDING_REVIEW
            change.rejection_reason = ""
            change.correction_message = ""
            change.reviewed_by = None
            change.reviewed_at = None
            change.save()
            data = dict(self.get_serializer(registration).data)
            data.update({
                "profile_change_status": change.status,
                "pending_data": change.pending_data,
                "changed_fields": change.changed_fields,
                "has_pending_changes": True,
            })
            return Response(data)

        if registration:
            kwargs["partial"] = partial
            return super().update(request, *args, **kwargs)

        serializer = self.get_serializer(data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        registration = serializer.save(
            user=request.user,
            status=Registration.Status.PENDING,
        )

        from adminpanel.models import ProfileVerification

        ProfileVerification.objects.get_or_create(
            client=request.user,
            defaults={"status": ProfileVerification.Status.PENDING},
        )
        return Response(self.get_serializer(registration).data)

    def get_object(self):
        registration = Registration.objects.filter(
            user=self.request.user
        ).order_by("-created_at", "-id").first()
        if registration is None:
            raise NotFound(detail="Profile registration not found for this account.")
        return registration

    def perform_update(self, serializer):

        registration = self.get_object()

        old_status = registration.status

        # -------------------------------------------------
        # PUBLISHED / APPROVED PROFILE EDIT
        # -------------------------------------------------

        if old_status in [
            Registration.Status.PUBLISHED,
            Registration.Status.APPROVED,
        ]:

            serializer.save(status=old_status)

        # -------------------------------------------------
        # CORRECTION REQUIRED
        # -------------------------------------------------

        elif old_status == (
            Registration.Status.CORRECTION_REQUIRED
        ):

            serializer.save(status=old_status, correction_reason="")

        else:

            serializer.save()

    @staticmethod
    def _set_review_status(registration):
        from adminpanel.models import ProfileVerification

        verification, _ = ProfileVerification.objects.get_or_create(
            client=registration.user
        )
        verification.status = ProfileVerification.Status.UNDER_REVIEW
        verification.correction_message = ""
        verification.save(update_fields=["status", "correction_message", "updated_at"])


class CancelPendingProfileChangesView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        registration = Registration.objects.filter(
            user=request.user
        ).order_by("-created_at", "-id").first()
        if not registration:
            return Response({"detail": "Profile registration not found."}, status=status.HTTP_404_NOT_FOUND)
        change = ProfileChange.objects.filter(
            registration=registration,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if not change:
            return Response({"detail": "There are no pending profile changes to cancel."}, status=status.HTTP_400_BAD_REQUEST)
        if change.pending_profile_photo:
            change.pending_profile_photo.delete(save=False)
        change.pending_profile_photo = None
        change.pending_data = {}
        change.status = ProfileChange.Status.REJECTED
        change.rejection_reason = "Cancelled by client."
        change.reviewed_at = timezone.now()
        change.reviewed_by = None
        change.save()
        return Response({"message": "Pending profile changes were cancelled."})


class MyPendingProfilePhotoView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        change = ProfileChange.objects.filter(
            user=request.user,
            status=ProfileChange.Status.PENDING_REVIEW,
        ).first()
        if not change or not change.pending_profile_photo:
            return Response({"detail": "Pending photo not found."}, status=status.HTTP_404_NOT_FOUND)
        from django.http import FileResponse
        return FileResponse(change.pending_profile_photo.open("rb"), content_type="image/*")


# =========================================================
# CLIENT - PROFILE VIEW RECORDING
# =========================================================

class ProfileViewCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot view your own profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        ProfileView.objects.create(
            viewer=request.user,
            viewed_profile=profile
        )

        return Response(
            {
                "message": "Profile view recorded."
            },
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - SEND INTEREST
# =========================================================

class SendInterestView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot send interest "
                        "to yourself."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        interest, created = Interest.objects.get_or_create(
            sender=request.user,
            receiver=profile.user,
            defaults={
                "status": Interest.Status.PENDING
            }
        )

        if not created:

            return Response(
                {
                    "detail": (
                        "Interest already sent "
                        "to this profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "message": (
                    "Interest sent successfully."
                ),
                "status": interest.status,
            },
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - ACCEPT / DECLINE INTEREST
# =========================================================

class UpdateInterestView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        action = request.data.get(
            "action"
        )

        if action not in [
            "accept",
            "decline"
        ]:

            return Response(
                {
                    "detail": (
                        "Action must be "
                        "'accept' or 'decline'."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            interest = Interest.objects.get(
                id=pk,
                receiver=request.user
            )

        except Interest.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Interest record not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if action == "accept":

            interest.status = (
                Interest.Status.ACCEPTED
            )

        else:

            interest.status = (
                Interest.Status.DECLINED
            )

        interest.save()

        return Response(
            {
                "message": (
                    f"Interest {action}ed successfully."
                ),
                "status": interest.status,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - RECEIVED INTERESTS
# =========================================================

class ReceivedInterestsListView(
    generics.ListAPIView
):

    serializer_class = InterestSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return Interest.objects.filter(
            receiver=self.request.user
        ).order_by("-created_at")


# =========================================================
# CLIENT - SENT INTERESTS
# =========================================================

class SentInterestsListView(
    generics.ListAPIView
):

    serializer_class = InterestSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return Interest.objects.filter(
            sender=self.request.user
        ).order_by("-created_at")


# =========================================================
# CLIENT - ADD SHORTLIST
# =========================================================

class ShortlistProfileView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        try:

            profile = Registration.objects.get(
                pk=pk,
                status=Registration.Status.PUBLISHED
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": "Published profile not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        if profile.user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot shortlist "
                        "your own profile."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        shortlist, created = (
            Shortlist.objects.get_or_create(
                user=request.user,
                profile=profile
            )
        )

        if not created:

            return Response(
                {
                    "detail": (
                        "Profile already shortlisted."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {
                "message": (
                    "Profile shortlisted successfully."
                )
            },
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - REMOVE SHORTLIST
# =========================================================

class RemoveShortlistView(APIView):

    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):

        deleted, _ = Shortlist.objects.filter(
            user=request.user,
            profile_id=pk
        ).delete()

        if not deleted:

            return Response(
                {
                    "detail": (
                        "Profile is not in "
                        "your shortlist."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(
            {
                "message": (
                    "Profile removed from shortlist."
                )
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - SHORTLIST LIST
# =========================================================

class ShortlistListView(
    generics.ListAPIView
):

    serializer_class = ShortlistSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        return (
            Shortlist.objects
            .filter(user=self.request.user)
            .select_related("profile")
            .order_by("-created_at")
        )


# =========================================================
# CLIENT - LIST PHOTOS
# =========================================================

class MyHoroscopeView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    max_file_size = 5 * 1024 * 1024
    allowed_extensions = {".pdf", ".jpg", ".jpeg", ".png"}
    signatures = {
        ".pdf": (b"%PDF-",),
        ".jpg": (b"\xff\xd8\xff",),
        ".jpeg": (b"\xff\xd8\xff",),
        ".png": (b"\x89PNG\r\n\x1a\n",),
    }

    def _registration(self, request):
        return Registration.objects.filter(user=request.user).order_by("-created_at", "-id").first()

    def get(self, request):
        registration = self._registration(request)
        if not registration or not registration.horoscope_file:
            return Response({"detail": "Horoscope file not found."}, status=status.HTTP_404_NOT_FOUND)
        file_field = registration.horoscope_file
        try:
            file_field.open("rb")
        except (FileNotFoundError, OSError):
            return Response({"detail": "Horoscope file not found."}, status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(file_field, content_type=mimetypes.guess_type(file_field.name)[0] or "application/octet-stream")
        response["Content-Disposition"] = f'inline; filename="{Path(file_field.name).name}"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    def post(self, request):
        registration = self._registration(request)
        if not registration:
            return Response({"detail": "Registration profile not found."}, status=status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("horoscope_file")
        if not upload:
            return Response({"detail": "horoscope_file is required."}, status=status.HTTP_400_BAD_REQUEST)
        extension = Path(upload.name).suffix.lower()
        if extension not in self.allowed_extensions:
            return Response({"detail": "Upload a PDF, JPG, JPEG, or PNG file."}, status=status.HTTP_400_BAD_REQUEST)
        if upload.size > self.max_file_size:
            return Response({"detail": "Horoscope files must be 5 MB or smaller."}, status=status.HTTP_400_BAD_REQUEST)
        signature = upload.read(8)
        upload.seek(0)
        if not any(signature.startswith(value) for value in self.signatures[extension]):
            return Response({"detail": "The file contents do not match the selected format."}, status=status.HTTP_400_BAD_REQUEST)

        old_file = registration.horoscope_file
        old_file_name = old_file.name if old_file else None
        old_storage = old_file.storage if old_file else None
        registration.horoscope_file.save(upload.name, upload, save=True)
        if old_file_name and old_file_name != registration.horoscope_file.name:
            old_storage.delete(old_file_name)
        return Response({
            "message": "Horoscope uploaded successfully.",
            "horoscope_file_url": request.build_absolute_uri(request.path),
            "horoscope_file_name": Path(registration.horoscope_file.name).name,
        }, status=status.HTTP_200_OK)

    def delete(self, request):
        registration = self._registration(request)
        if not registration or not registration.horoscope_file:
            return Response({"detail": "Horoscope file not found."}, status=status.HTTP_404_NOT_FOUND)
        registration.horoscope_file.delete(save=True)
        return Response({"message": "Horoscope deleted successfully."}, status=status.HTTP_200_OK)


class ClientPhotoListView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        try:

            registration = Registration.objects.filter(
                user=request.user
            ).order_by("-created_at", "-id").first()
            if registration is None:
                raise Registration.DoesNotExist

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # GET EXISTING PHOTOS
        # -------------------------------------------------

        photos_by_slot = {}

        photos = ClientPhoto.objects.filter(
            registration=registration
        )

        for photo_obj in photos:

            photos_by_slot[
                photo_obj.slot_index
            ] = photo_obj

        # -------------------------------------------------
        # ALWAYS RETURN 4 SLOTS
        # -------------------------------------------------

        result = []

        for i in range(1, 5):

            photo_obj = photos_by_slot.get(i)

            if photo_obj:

                serializer = ClientPhotoSerializer(
                    photo_obj,
                    context={
                        "request": request
                    }
                )

                result.append(
                    serializer.data
                )

            else:

                photo_url = None

                # Slot 1 can use Registration.profile_photo
                if (
                    i == 1
                    and registration.profile_photo
                ):

                    photo_url = (
                        request.build_absolute_uri(
                            registration
                            .profile_photo
                            .url
                        )
                    )

                result.append(
                    {
                        "id": None,
                        "slot_index": i,
                        "is_main": i == 1,
                        "status": (
                            "APPROVED"
                            if photo_url
                            else "EMPTY"
                        ),
                        "photo_url": photo_url,
                        "pending_photo_url": None,
                        "created_at": None,
                        "updated_at": None,
                    }
                )

        return Response(result)


# =========================================================
# CLIENT - UPLOAD PHOTO
# =========================================================

class ClientPhotoUploadView(APIView):

    permission_classes = [IsAuthenticated]

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    def post(self, request):

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        slot_index = request.data.get(
            "slot_index"
        )

        photo_file = request.FILES.get(
            "photo"
        )

        # -------------------------------------------------
        # VALIDATE
        # -------------------------------------------------

        if not slot_index or not photo_file:

            return Response(
                {
                    "detail": (
                        "slot_index and photo file "
                        "are required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            slot_index = int(slot_index)

            if slot_index < 1 or slot_index > 4:

                raise ValueError

        except ValueError:

            return Response(
                {
                    "detail": (
                        "slot_index must be an integer "
                        "between 1 and 4."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # GET / CREATE SLOT
        # -------------------------------------------------

        client_photo, created = (
            ClientPhoto.objects.get_or_create(
                registration=registration,
                slot_index=slot_index,
                defaults={
                    "is_main": slot_index == 1
                }
            )
        )

        # -------------------------------------------------
        # PUBLISHED PROFILE
        # -------------------------------------------------
        # New/replaced photo goes to pending_photo.
        # Existing approved photo remains visible.
        # -------------------------------------------------

        if (
            registration.status
            == Registration.Status.PUBLISHED
        ):

            # Delete old pending file first
            if client_photo.pending_photo:

                client_photo.pending_photo.delete(
                    save=False
                )

            client_photo.pending_photo = photo_file

            client_photo.status = (
                ClientPhoto.Status.PENDING
            )

            client_photo.save()

            message = (
                "New photo uploaded and sent for "
                "admin verification. Existing photo "
                "remains visible until approved."
            )

        # -------------------------------------------------
        # NOT PUBLISHED
        # -------------------------------------------------

        else:

            # Delete old actual file if replacing
            if client_photo.photo:

                client_photo.photo.delete(
                    save=False
                )

            client_photo.photo = photo_file

            client_photo.pending_photo = None

            client_photo.status = (
                ClientPhoto.Status.APPROVED
            )

            client_photo.save()

            # -------------------------------------------------
            # SLOT 1 = MAIN PHOTO
            # -------------------------------------------------

            if (
                slot_index == 1
                or client_photo.is_main
            ):

                ClientPhoto.objects.filter(
                    registration=registration
                ).update(
                    is_main=False
                )

                client_photo.is_main = True

                client_photo.save(
                    update_fields=[
                        "is_main",
                        "updated_at",
                    ]
                )

                registration.profile_photo = (
                    client_photo.photo
                )

                registration.save(
                    update_fields=[
                        "profile_photo",
                        "updated_at",
                    ]
                )

            message = (
                "Photo uploaded successfully."
            )

        serializer = ClientPhotoSerializer(
            client_photo,
            context={
                "request": request
            }
        )

        return Response(
            {
                "message": message,
                "photo": serializer.data,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - PHOTO ACTION
#
# POST:
# /photos/<slot_index>/set-main/
#
# DELETE:
# /photos/<slot_index>/delete/
# =========================================================

class ClientPhotoActionView(APIView):

    permission_classes = [IsAuthenticated]

    # =====================================================
    # POST ACTIONS
    # =====================================================

    def post(
        self,
        request,
        slot_index,
        action
    ):

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # SET MAIN PHOTO
        # -------------------------------------------------

        if action == "set-main":

            client_photo = (
                ClientPhoto.objects.filter(
                    registration=registration,
                    slot_index=slot_index
                ).first()
            )

            if not client_photo:

                return Response(
                    {
                        "detail": "Photo not found."
                    },
                    status=status.HTTP_404_NOT_FOUND
                )

            # Cannot make pending photo main
            if (
                not client_photo.photo
                or client_photo.status
                != ClientPhoto.Status.APPROVED
            ):

                return Response(
                    {
                        "detail": (
                            "This photo is not "
                            "approved yet."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            # -------------------------------------------------
            # REMOVE MAIN FROM ALL PHOTOS
            # -------------------------------------------------

            ClientPhoto.objects.filter(
                registration=registration
            ).update(
                is_main=False
            )

            # -------------------------------------------------
            # MAKE SELECTED PHOTO MAIN
            # -------------------------------------------------

            client_photo.is_main = True

            client_photo.save(
                update_fields=[
                    "is_main",
                    "updated_at",
                ]
            )

            # -------------------------------------------------
            # UPDATE REGISTRATION MAIN PHOTO
            # -------------------------------------------------

            registration.profile_photo = (
                client_photo.photo
            )

            registration.save(
                update_fields=[
                    "profile_photo",
                    "updated_at",
                ]
            )

            return Response(
                {
                    "message": (
                        "Main photo updated successfully."
                    )
                },
                status=status.HTTP_200_OK
            )

        return Response(
            {
                "detail": "Invalid photo action."
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    # =====================================================
    # DELETE PHOTO
    # =====================================================

    def delete(
        self,
        request,
        slot_index,
        action=None
    ):

        if action != "delete":

            return Response(
                {
                    "detail": (
                        "Invalid photo action."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            registration = Registration.objects.get(
                user=request.user
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Registration profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # FIND PHOTO
        # -------------------------------------------------

        client_photo = (
            ClientPhoto.objects.filter(
                registration=registration,
                slot_index=slot_index
            ).first()
        )

        if not client_photo:

            return Response(
                {
                    "detail": "Photo not found."
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # CHECK MAIN
        # -------------------------------------------------

        was_main = (
            client_photo.is_main
            or slot_index == 1
        )

        # -------------------------------------------------
        # DELETE ACTUAL IMAGE FILE
        # -------------------------------------------------

        if client_photo.photo:

            client_photo.photo.delete(
                save=False
            )

        # -------------------------------------------------
        # DELETE PENDING IMAGE FILE
        # -------------------------------------------------

        if client_photo.pending_photo:

            client_photo.pending_photo.delete(
                save=False
            )

        # -------------------------------------------------
        # DELETE DATABASE RECORD
        # -------------------------------------------------

        client_photo.delete()

        # -------------------------------------------------
        # IF MAIN PHOTO WAS DELETED
        # -------------------------------------------------

        if was_main:

            registration.profile_photo = None

            registration.save(
                update_fields=[
                    "profile_photo",
                    "updated_at",
                ]
            )

            # -------------------------------------------------
            # FIND ANOTHER APPROVED PHOTO
            # -------------------------------------------------

            next_photo = (
                ClientPhoto.objects.filter(
                    registration=registration,
                    status=ClientPhoto.Status.APPROVED
                )
                .exclude(photo="")
                .order_by("slot_index")
                .first()
            )

            if next_photo:

                # Remove main from all
                ClientPhoto.objects.filter(
                    registration=registration
                ).update(
                    is_main=False
                )

                # Make next photo main
                next_photo.is_main = True

                next_photo.save(
                    update_fields=[
                        "is_main",
                        "updated_at",
                    ]
                )

                # Update registration photo
                registration.profile_photo = (
                    next_photo.photo
                )

                registration.save(
                    update_fields=[
                        "profile_photo",
                        "updated_at",
                    ]
                )

        return Response(
            {
                "message": (
                    "Photo deleted successfully."
                ),
                "slot_index": slot_index,
            },
            status=status.HTTP_200_OK
        )


# =========================================================
# CLIENT - CONVERSATIONS LIST
# =========================================================

class ConversationListView(
    generics.ListAPIView
):

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):

        user = self.request.user

        return (
            Conversation.objects.filter(
                Q(participant1=user)
                | Q(participant2=user)
            )
            .order_by("-updated_at")
        )


# =========================================================
# CLIENT - CONVERSATION DETAIL
# =========================================================

class ConversationDetailView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):

        try:

            conversation = Conversation.objects.get(
                Q(participant1=request.user)
                | Q(participant2=request.user),
                pk=pk
            )

        except Conversation.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Conversation not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # MARK RECEIVED MESSAGES AS READ
        # -------------------------------------------------

        Message.objects.filter(
            conversation=conversation,
            is_read=False
        ).exclude(
            sender=request.user
        ).update(
            is_read=True
        )

        # -------------------------------------------------
        # MESSAGES
        # -------------------------------------------------

        messages = conversation.messages.all()

        message_serializer = MessageSerializer(
            messages,
            many=True,
            context={
                "request": request
            }
        )

        # -------------------------------------------------
        # CONVERSATION
        # -------------------------------------------------

        conversation_serializer = (
            ConversationSerializer(
                conversation,
                context={
                    "request": request
                }
            )
        )

        return Response(
            {
                "conversation": (
                    conversation_serializer.data
                ),
                "messages": (
                    message_serializer.data
                ),
            }
        )


# =========================================================
# CLIENT - SEND MESSAGE
# =========================================================

class SendMessageView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):

        content = request.data.get(
            "content",
            ""
        ).strip()

        if not content:

            return Response(
                {
                    "detail": (
                        "Message content is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:

            conversation = Conversation.objects.get(
                Q(participant1=request.user)
                | Q(participant2=request.user),
                pk=pk
            )

        except Conversation.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Conversation not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        # -------------------------------------------------
        # CREATE MESSAGE
        # -------------------------------------------------

        message = Message.objects.create(
            conversation=conversation,
            sender=request.user,
            content=content
        )

        # -------------------------------------------------
        # UPDATE CONVERSATION TIME
        # -------------------------------------------------

        conversation.updated_at = timezone.now()

        conversation.save(
            update_fields=[
                "updated_at"
            ]
        )

        serializer = MessageSerializer(
            message,
            context={
                "request": request
            }
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED
        )


# =========================================================
# CLIENT - START CONVERSATION
# =========================================================

class StartConversationView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        target_profile_id = request.data.get(
            "profile_id"
        )

        content = request.data.get(
            "content",
            ""
        ).strip()

        if not target_profile_id:

            return Response(
                {
                    "detail": (
                        "profile_id is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # FIND TARGET PROFILE
        # -------------------------------------------------

        try:

            target_registration = (
                Registration.objects.get(
                    pk=target_profile_id
                )
            )

        except Registration.DoesNotExist:

            return Response(
                {
                    "detail": (
                        "Target profile not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND
            )

        target_user = target_registration.user

        # -------------------------------------------------
        # PREVENT SELF MESSAGE
        # -------------------------------------------------

        if target_user == request.user:

            return Response(
                {
                    "detail": (
                        "You cannot message yourself."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # -------------------------------------------------
        # KEEP PARTICIPANTS ORDERED
        # -------------------------------------------------

        if request.user.id < target_user.id:

            participant1 = request.user
            participant2 = target_user

        else:

            participant1 = target_user
            participant2 = request.user

        # -------------------------------------------------
        # GET / CREATE CONVERSATION
        # -------------------------------------------------

        conversation, created = (
            Conversation.objects.get_or_create(
                participant1=participant1,
                participant2=participant2
            )
        )

        # -------------------------------------------------
        # OPTIONAL FIRST MESSAGE
        # -------------------------------------------------

        if content:

            Message.objects.create(
                conversation=conversation,
                sender=request.user,
                content=content
            )

            conversation.updated_at = (
                timezone.now()
            )

            conversation.save(
                update_fields=[
                    "updated_at"
                ]
            )

        serializer = ConversationSerializer(
            conversation,
            context={
                "request": request
            }
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )
