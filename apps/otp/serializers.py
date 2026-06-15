from rest_framework import serializers
from phonenumber_field.serializerfields import PhoneNumberField

from .models import OTPDevice, OTPLog


class SendOTPSerializer(serializers.Serializer):
    phone_number = PhoneNumberField(
        help_text="Target phone number in E.164 format, e.g. +989123456789"
    )
    purpose = serializers.ChoiceField(
        choices=OTPDevice.Purpose.choices,
        default=OTPDevice.Purpose.PHONE_VERIFICATION,
    )


class VerifyOTPSerializer(serializers.Serializer):
    phone_number = PhoneNumberField()
    token = serializers.CharField(min_length=4, max_length=16)
    purpose = serializers.ChoiceField(
        choices=OTPDevice.Purpose.choices,
        default=OTPDevice.Purpose.PHONE_VERIFICATION,
    )


class OTPLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = OTPLog
        fields = ["id", "number", "purpose", "event", "gateway", "ip_address", "meta", "created_at"]