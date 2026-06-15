"""
apps/otp/services.py
~~~~~~~~~~~~~~~~~~~~
Pure business logic — no HTTP, no serialisers.
Keeps views thin and logic testable in isolation.
"""
import logging
from dataclasses import dataclass
from typing import Optional

from django.conf import settings
from django.utils import timezone

from apps.gateway.loader import get_gateway_backend
from .models import OTPDevice, OTPLog

logger = logging.getLogger(__name__)


# ── Result objects (no exceptions across service boundary) ────────────────────

@dataclass(frozen=True)
class SendResult:
    success: bool
    message: str
    cooldown_remaining: Optional[int] = None   # seconds, when blocked by cooldown


@dataclass(frozen=True)
class VerifyResult:
    success: bool
    message: str
    locked: bool = False


# ── OTP Service ───────────────────────────────────────────────────────────────

class OTPService:
    """
    Orchestrates the full OTP lifecycle:
      1. get_or_create device for (number, purpose)
      2. enforce cooldown
      3. issue token
      4. dispatch via gateway backend
      5. write OTPLog
    """

    def __init__(self, gateway_name: Optional[str] = None):
        self._gateway_name = gateway_name or settings.SELECTED_GATEWAY_NAME
        self._backend = get_gateway_backend(self._gateway_name)

    # ── public API ────────────────────────────────────────────────────────────

    def send_otp(
        self,
        number: str,
        purpose: str = OTPDevice.Purpose.PHONE_VERIFICATION,
        user=None,
        ip_address: Optional[str] = None,
    ) -> SendResult:
        device, _ = OTPDevice.objects.get_or_create(
            number=number,
            purpose=purpose,
            defaults={"user": user},
        )
        # Attach user if device was created earlier without one
        if user and device.user is None:
            device.user = user
            device.save(update_fields=["user", "updated_at"])

        # Cooldown guard
        if device.is_on_cooldown and not device.is_expired:
            remaining = self._cooldown_remaining(device)
            self._log(device, OTPLog.EventType.COOLDOWN, ip_address)
            return SendResult(
                success=False,
                message=f"Please wait {remaining}s before requesting a new code.",
                cooldown_remaining=remaining,
            )

        # Issue token & send
        token = device.issue_token()
        self._backend.send_sms(device=device, token=token)

        self._log(device, OTPLog.EventType.SEND, ip_address, gateway=self._gateway_name)
        logger.info("OTP sent to %s via %s [purpose=%s]", number, self._gateway_name, purpose)
        return SendResult(success=True, message="OTP sent successfully.")

    def verify_otp(
        self,
        number: str,
        token: str,
        purpose: str = OTPDevice.Purpose.PHONE_VERIFICATION,
        ip_address: Optional[str] = None,
    ) -> VerifyResult:
        try:
            device = OTPDevice.objects.get(number=number, purpose=purpose)
        except OTPDevice.DoesNotExist:
            return VerifyResult(success=False, message="No OTP request found for this number.")

        if device.is_locked:
            self._log(device, OTPLog.EventType.LOCKED, ip_address)
            return VerifyResult(success=False, message="Too many failed attempts. Request a new code.", locked=True)

        if device.is_expired:
            self._log(device, OTPLog.EventType.EXPIRED, ip_address)
            return VerifyResult(success=False, message="OTP has expired. Please request a new one.")

        ok = device.verify(token)

        if ok:
            self._log(device, OTPLog.EventType.VERIFY_SUCCESS, ip_address)
            # Mark user's phone as verified if linked
            if device.user:
                device.user.is_phone_verified = True
                device.user.save(update_fields=["is_phone_verified"])
            logger.info("OTP verified for %s [purpose=%s]", number, purpose)
            return VerifyResult(success=True, message="OTP verified successfully.")

        self._log(device, OTPLog.EventType.VERIFY_FAIL, ip_address)
        attempts_left = max(0, settings.OTP_CONFIG["MAX_ATTEMPTS"] - device.attempt_count)
        return VerifyResult(
            success=False,
            message=f"Invalid OTP. {attempts_left} attempt(s) remaining.",
        )

    # ── private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _cooldown_remaining(device: OTPDevice) -> int:
        from datetime import timedelta
        from django.conf import settings as _s
        cfg = _s.OTP_CONFIG
        end = device.token_created_at + timedelta(seconds=cfg["COOLDOWN_SECONDS"])
        delta = end - timezone.now()
        return max(0, int(delta.total_seconds()))

    @staticmethod
    def _log(
        device: OTPDevice,
        event: str,
        ip_address: Optional[str],
        gateway: str = "",
        meta: Optional[dict] = None,
    ) -> None:
        OTPLog.objects.create(
            device=device,
            number=device.number,
            purpose=device.purpose,
            event=event,
            gateway=gateway,
            ip_address=ip_address,
            meta=meta or {},
        )