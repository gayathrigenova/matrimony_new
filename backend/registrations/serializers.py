from rest_framework import serializers
from django.contrib.auth import get_user_model

from .models import (
    Registration,
    ProfileView,
    Interest,
    Shortlist,
    ClientPhoto,
    Conversation,
    Message,
)


User = get_user_model()


# =========================================================
# REGISTRATION SERIALIZER
# =========================================================

class RegistrationSerializer(serializers.ModelSerializer):

    email = serializers.EmailField(
        write_only=True
    )

    password = serializers.CharField(
        write_only=True,
        min_length=6
    )

    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "religion",
            "caste",
            "marital_status",
            "height",
            "disability",
            "address",
            "city",
            "district",
            "state",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "phone",
            "alternate_phone",
            "source",
            "about",
            "profile_photo",
            "identity_document",
            "additional_document",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "bus_stop",
            "post_office",
            "taluk",
            "village",
            "contact_name",
            "relationship",
            "country_code",
            "contact_phone",
            "extra_phone",
            "status",
            "correction_reason",
            "rejection_reason",
            "verified_by",
            "verified_at",
            "published_at",
            "created_at",
            "updated_at",
            "email",
            "password",
        ]

        read_only_fields = [
            "id",
            "matrimony_id",
            "status",
            "correction_reason",
            "rejection_reason",
            "verified_by",
            "verified_at",
            "published_at",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        email = validated_data.pop("email").strip().lower()
        password = validated_data.pop("password")

        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError({
                "email": "This email is already registered."
            })

        user = User.objects.create_user(
            email=email,
            password=password,
            full_name=validated_data.get("full_name", ""),
            role=User.Role.CLIENT,
        )

        registration = Registration.objects.create(
            user=user,
            **validated_data
        )

        return registration


# =========================================================
# PUBLIC PROFILE SERIALIZER
# =========================================================

class PublicProfileSerializer(serializers.ModelSerializer):

    age = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "age",
            "religion",
            "caste",
            "marital_status",
            "height",
            "disability",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "city",
            "district",
            "state",
            "about",
            "profile_photo_url",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "status",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - obj.date_of_birth.year
            - ((today.month, today.day) < (obj.date_of_birth.month, obj.date_of_birth.day))
        )

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.profile_photo:
            url = obj.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# CLIENT PROFILE SERIALIZER
# =========================================================

class ClientProfileSerializer(serializers.ModelSerializer):

    age = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()
    horoscope_file_url = serializers.SerializerMethodField()

    class Meta:
        model = Registration

        fields = [
            "id",
            "matrimony_id",
            "full_name",
            "gender",
            "date_of_birth",
            "age",
            "religion",
            "caste",
            "marital_status",
            "height",
            "disability",
            "address",
            "city",
            "district",
            "state",
            "education_level",
            "education",
            "highest_education",
            "occupation_level",
            "occupation",
            "company",
            "income",
            "work_location",
            "working_place",
            "phone",
            "alternate_phone",
            "source",
            "about",
            "profile_photo",
            "profile_photo_url",
            "horoscope_file_url",
            "father_name",
            "father_occupation",
            "mother_name",
            "mother_occupation",
            "brothers",
            "married_brothers",
            "sisters",
            "married_sisters",
            "financial_level",
            "about_family",
            "place",
            "house_name",
            "bus_stop",
            "post_office",
            "taluk",
            "village",
            "contact_name",
            "relationship",
            "country_code",
            "contact_phone",
            "extra_phone",
            "status",
            "correction_reason",
            "rejection_reason",
            "created_at",
            "updated_at",
            "published_at",
        ]

        read_only_fields = [
            "id",
            "matrimony_id",
            "age",
            "profile_photo_url",
            "horoscope_file_url",
            "status",
            "correction_reason",
            "rejection_reason",
            "created_at",
            "updated_at",
            "published_at",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - obj.date_of_birth.year
            - ((today.month, today.day) < (obj.date_of_birth.month, obj.date_of_birth.day))
        )

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.profile_photo:
            url = obj.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    def get_horoscope_file_url(self, obj):
        if not obj.horoscope_file:
            return None
        request = self.context.get("request")
        url = "/api/registrations/my-profile/horoscope/"
        return request.build_absolute_uri(url) if request else url


# =========================================================
# PROFILE VIEW SERIALIZER
# =========================================================

class ProfileViewSerializer(serializers.ModelSerializer):

    profile_name = serializers.CharField(
        source="viewed_profile.full_name",
        read_only=True
    )

    gender = serializers.CharField(
        source="viewed_profile.gender",
        read_only=True,
        allow_null=True
    )

    matrimony_id = serializers.CharField(
        source="viewed_profile.matrimony_id",
        read_only=True
    )

    city = serializers.CharField(
        source="viewed_profile.city",
        read_only=True
    )

    district = serializers.CharField(
        source="viewed_profile.district",
        read_only=True
    )

    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ProfileView

        fields = [
            "id",
            "profile_name",
            "gender",
            "matrimony_id",
            "city",
            "district",
            "profile_photo_url",
            "viewed_at",
        ]

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.viewed_profile and obj.viewed_profile.profile_photo:
            url = obj.viewed_profile.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# INTEREST SERIALIZER
# =========================================================

class InterestSerializer(serializers.ModelSerializer):

    profile_id = serializers.SerializerMethodField()
    profile_name = serializers.SerializerMethodField()
    matrimony_id = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    profile_photo_url = serializers.SerializerMethodField()
    gender = serializers.SerializerMethodField()

    class Meta:
        model = Interest

        fields = [
            "id",
            "profile_id",
            "profile_name",
            "matrimony_id",
            "age",
            "city",
            "profile_photo_url",
            "gender",
            "status",
            "created_at",
        ]

    def get_registration(self, user):
        return user.registrations.order_by("-created_at").first()

    def get_target_registration(self, obj):
        request = self.context.get("request")
        if request and obj.sender == request.user:
            return self.get_registration(obj.receiver)
        else:
            return self.get_registration(obj.sender)

    def get_profile_id(self, obj):
        reg = self.get_target_registration(obj)
        return reg.id if reg else None

    def get_profile_name(self, obj):
        reg = self.get_target_registration(obj)
        return reg.full_name if reg else None

    def get_matrimony_id(self, obj):
        reg = self.get_target_registration(obj)
        return reg.matrimony_id if reg else None

    def get_age(self, obj):
        from datetime import date
        reg = self.get_target_registration(obj)
        if reg and reg.date_of_birth:
            today = date.today()
            dob = reg.date_of_birth
            return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        return None

    def get_city(self, obj):
        reg = self.get_target_registration(obj)
        return reg.city if reg else None

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        reg = self.get_target_registration(obj)
        if reg and reg.profile_photo:
            url = reg.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    def get_gender(self, obj):
        registration = self.get_target_registration(obj)
        return registration.gender if registration else None


# =========================================================
# SHORTLIST SERIALIZER
# =========================================================

class ShortlistSerializer(serializers.ModelSerializer):

    profile_id = serializers.IntegerField(
        source="profile.id",
        read_only=True
    )

    profile_name = serializers.CharField(
        source="profile.full_name",
        read_only=True
    )

    gender = serializers.CharField(
        source="profile.gender",
        read_only=True,
        allow_null=True
    )

    matrimony_id = serializers.CharField(
        source="profile.matrimony_id",
        read_only=True
    )

    age = serializers.SerializerMethodField()

    city = serializers.CharField(
        source="profile.city",
        read_only=True
    )

    district = serializers.CharField(
        source="profile.district",
        read_only=True
    )

    education = serializers.CharField(
        source="profile.education",
        read_only=True
    )

    occupation = serializers.CharField(
        source="profile.occupation",
        read_only=True
    )

    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Shortlist

        fields = [
            "id",
            "profile_id",
            "profile_name",
            "gender",
            "matrimony_id",
            "age",
            "city",
            "district",
            "education",
            "occupation",
            "profile_photo_url",
            "created_at",
        ]

    def get_age(self, obj):
        from datetime import date
        if not obj.profile or not obj.profile.date_of_birth:
            return None
        today = date.today()
        dob = obj.profile.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    def get_profile_photo_url(self, obj):
        request = self.context.get("request")
        if obj.profile and obj.profile.profile_photo:
            url = obj.profile.profile_photo.url
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# =========================================================
# CLIENT PHOTO SERIALIZER
# =========================================================

class ClientPhotoSerializer(serializers.ModelSerializer):

    photo_url = serializers.SerializerMethodField()
    pending_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = ClientPhoto
        fields = [
            "id",
            "slot_index",
            "is_main",
            "status",
            "photo_url",
            "pending_photo_url",
            "created_at",
            "updated_at",
        ]

    def get_photo_url(self, obj):
        request = self.context.get("request")
        if obj.photo:
            url = obj.photo.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_pending_photo_url(self, obj):
        request = self.context.get("request")
        if obj.pending_photo:
            url = obj.pending_photo.url
            return request.build_absolute_uri(url) if request else url
        return None


# =========================================================
# CONVERSATION & MESSAGE SERIALIZERS
# =========================================================

class MessageSerializer(serializers.ModelSerializer):

    sender_name = serializers.CharField(
        source="sender.full_name",
        read_only=True
    )
    is_me = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "conversation",
            "sender",
            "sender_name",
            "content",
            "is_read",
            "is_me",
            "created_at",
        ]

    def get_is_me(self, obj):
        request = self.context.get("request")
        if request and request.user:
            return obj.sender == request.user
        return False


class ConversationSerializer(serializers.ModelSerializer):

    other_participant = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "other_participant",
            "last_message",
            "unread_count",
            "created_at",
            "updated_at",
        ]

    def get_other_participant(self, obj):
        request = self.context.get("request")
        user = request.user if request else None
        other_user = obj.participant2 if user == obj.participant1 else obj.participant1

        reg = getattr(other_user, "registrations", None)
        registration = reg.order_by("-created_at").first() if reg else None

        photo_url = None
        if registration and registration.profile_photo:
            url = registration.profile_photo.url
            photo_url = request.build_absolute_uri(url) if request else url

        return {
            "id": other_user.id,
            "full_name": registration.full_name if registration else other_user.full_name,
            "gender": registration.gender if registration else None,
            "matrimony_id": registration.matrimony_id if registration else None,
            "profile_id": registration.id if registration else None,
            "photo_url": photo_url,
        }

    def get_last_message(self, obj):
        last_msg = obj.messages.order_by("-created_at").first()
        if last_msg:
            return {
                "id": last_msg.id,
                "content": last_msg.content,
                "sender_id": last_msg.sender_id,
                "created_at": last_msg.created_at,
            }
        return None

    def get_unread_count(self, obj):
        request = self.context.get("request")
        if request and request.user:
            return obj.messages.filter(is_read=False).exclude(sender=request.user).count()
        return 0