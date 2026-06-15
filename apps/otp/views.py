import logging

from drf_spectacular.utils import extend_schema, OpenApiResponse, OpenApiExample
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import generics

from .models import OTPLog
from .serializers import SendOTPSerializer, VerifyOTPSerializer, OTPLogSerializer
from .services import OTPService
from .throttles import OTPSendAnonThrottle, OTPSendUserThrottle, OTPVerifyAnonThrottle, OTPVerifyUserThrottle

logger = logging.getLogger(__name__)


def _get_client_ip(request) -> str | None:
    x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded:
        return x_forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


@extend_schema(tags=["OTP"])
class SendOTPView(APIView):
    """
    Request an OTP be sent to a phone number via SMS.

    - Unauthenticated users can request OTPs (registration / password-reset flows).
    - Cooldown and rate-limits are enforced server-side.
    - In development (`SELECTED_GATEWAY_NAME=fake`) the token is visible in the response
      and logged to the console.
    """
    permission_classes = [AllowAny]
    throttle_classes = [OTPSendAnonThrottle, OTPSendUserThrottle]

    @extend_schema(
        request=SendOTPSerializer,
        responses={
            200: OpenApiResponse(description="OTP dispatched."),
            400: OpenApiResponse(description="Validation error or cooldown active."),
            429: OpenApiResponse(description="Rate limit exceeded."),
        },
        examples=[
            OpenApiExample("Send OTP", value={"phone_number": "+989123456789", "purpose": "phone_verification"}),
        ],
    )
    def post(self, request):
        serializer = SendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        number = str(serializer.validated_data["phone_number"])
        purpose = serializer.validated_data["purpose"]
        user = request.user if request.user.is_authenticated else None

        service = OTPService()
        result = service.send_otp(
            number=number,
            purpose=purpose,
            user=user,
            ip_address=_get_client_ip(request),
        )

        if result.success:
            payload = {"detail": result.message}
            # Expose token only in fake/dev mode — never in production
            from django.conf import settings
            if settings.SELECTED_GATEWAY_NAME == "fake":
                from apps.otp.models import OTPDevice
                try:
                    dev = OTPDevice.objects.get(number=number, purpose=purpose)
                    payload["debug_token"] = dev.token
                except OTPDevice.DoesNotExist:
                    pass
            return Response(payload, status=status.HTTP_200_OK)

        http_status = status.HTTP_429_TOO_MANY_REQUESTS if result.cooldown_remaining else status.HTTP_400_BAD_REQUEST
        return Response(
            {"detail": result.message, "cooldown_remaining": result.cooldown_remaining},
            status=http_status,
        )


@extend_schema(tags=["OTP"])
class VerifyOTPView(APIView):
    """
    Verify an OTP token previously sent to a phone number.

    On success the associated user's `is_phone_verified` flag is set to `True`.
    """
    permission_classes = [AllowAny]
    throttle_classes = [OTPVerifyAnonThrottle, OTPVerifyUserThrottle]

    @extend_schema(
        request=VerifyOTPSerializer,
        responses={
            200: OpenApiResponse(description="OTP verified successfully."),
            400: OpenApiResponse(description="Invalid token, expired, or locked."),
        },
    )
    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = OTPService().verify_otp(
            number=str(serializer.validated_data["phone_number"]),
            token=serializer.validated_data["token"],
            purpose=serializer.validated_data["purpose"],
            ip_address=_get_client_ip(request),
        )

        if result.success:
            return Response({"detail": result.message}, status=status.HTTP_200_OK)

        http_status = status.HTTP_423_LOCKED if result.locked else status.HTTP_400_BAD_REQUEST
        return Response({"detail": result.message, "locked": result.locked}, status=http_status)


@extend_schema(tags=["OTP – Admin"])
class OTPLogListView(generics.ListAPIView):
    """Admin-only audit log of all OTP events."""
    serializer_class = OTPLogSerializer
    permission_classes = [IsAdminUser]
    filterset_fields = ["event", "purpose", "gateway"]

    def get_queryset(self):
        qs = OTPLog.objects.select_related("device")
        number = self.request.query_params.get("number")
        if number:
            qs = qs.filter(number=number)
        return qs