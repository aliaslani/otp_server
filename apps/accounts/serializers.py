from rest_framework import serializers
from phonenumber_field.serializerfields import PhoneNumberField
from apps.accounts.models import User


class UserRegistrationSerializer(serializers.ModelSerializer):
    phone_number = PhoneNumberField()
    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["id", "phone_number", "full_name", "email", "password"]
        read_only_fields = ["id"]

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "phone_number", "full_name", "email", "is_phone_verified", "date_joined"]
        read_only_fields = ["id", "phone_number", "is_phone_verified", "date_joined"]