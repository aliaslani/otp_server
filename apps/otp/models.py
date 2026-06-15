import secrets
import string
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from phonenumber_field.modelfields import PhoneNumberField


def _otp_config() -> dict:
    return settings.OTP_CONFIG


def generate_otp(length: int) -> str:
    """Cryptographically-secure numeric OTP."""
    alphabet = string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class OTPDevice(models.Model):
    """
    Represents a phone number that can receive OTP codes.
    Decoupled from User so unauthenticated registration flows work too.
    """

    class Purpose(models.TextChoices):
        PHONE_VERIFICATION = "phone_verification", "Phone Verification"
        TWO_FACTOR = "two_factor", "Two-Factor Authentication"
        PASSWORD_RESET = "password_reset", "Password Reset"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="otp_devices",
        null=True,
        blank=True,
    )
    # E.164 number — mirrors django-otp device.number interface
    number = PhoneNumberField(db_index=True)
    purpose = models.CharField(
        max_length=30,
        choices=Purpose.choices,
        default=Purpose.PHONE_VERIFICATION,
    )

    # Current OTP state
    token = models.CharField(max_length=16, blank=True)
    token_created_at = models.DateTimeField(null=True, blank=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)

    # Confirmed state
    confirmed = models.BooleanField(default=False)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "OTP Device"
        verbose_name_plural = "OTP Devices"
        unique_together = [("number", "purpose")]
        indexes = [
            models.Index(fields=["number", "purpose"]),
        ]

    def __str__(self) -> str:
        return f"{self.number} [{self.purpose}]"

    # ── Token lifecycle ─────────────────────────────────────

    def issue_token(self) -> str:
        """Generate and persist a fresh OTP token."""
        cfg = _otp_config()
        self.token = generate_otp(cfg["LENGTH"])
        self.token_created_at = timezone.now()
        self.attempt_count = 0
        self.confirmed = False
        self.confirmed_at = None
        self.save(update_fields=["token", "token_created_at", "attempt_count", "confirmed", "confirmed_at", "updated_at"])
        return self.token

    @property
    def is_expired(self) -> bool:
        if not self.token_created_at:
            return True
        cfg = _otp_config()
        expiry = self.token_created_at + timedelta(seconds=cfg["EXPIRY_SECONDS"])
        return timezone.now() > expiry

    @property
    def is_locked(self) -> bool:
        cfg = _otp_config()
        return self.attempt_count >= cfg["MAX_ATTEMPTS"]

    @property
    def is_on_cooldown(self) -> bool:
        """Prevent re-sends within COOLDOWN_SECONDS."""
        if not self.token_created_at:
            return False
        cfg = _otp_config()
        cooldown_end = self.token_created_at + timedelta(seconds=cfg["COOLDOWN_SECONDS"])
        return timezone.now() < cooldown_end

    def verify(self, token: str) -> bool:
        """
        Validate the submitted token.
        Checks locked / expired BEFORE incrementing attempt_count.
        Returns True only on exact match within validity window.
        """
        # Pre-flight guards (don't burn an attempt on obviously invalid state)
        if self.is_locked or self.is_expired:
            return False

        self.last_attempt_at = timezone.now()
        self.attempt_count += 1
        self.save(update_fields=["attempt_count", "last_attempt_at", "updated_at"])

        # constant-time compare
        if secrets.compare_digest(self.token, token):
            self.confirmed = True
            self.confirmed_at = timezone.now()
            self.token = ""          # consume token
            self.save(update_fields=["confirmed", "confirmed_at", "token", "updated_at"])
            return True

        return False


class OTPLog(models.Model):
    """Immutable audit trail for every OTP send/verify event."""

    class EventType(models.TextChoices):
        SEND = "send", "OTP Sent"
        VERIFY_SUCCESS = "verify_success", "Verification Succeeded"
        VERIFY_FAIL = "verify_fail", "Verification Failed"
        EXPIRED = "expired", "Token Expired"
        LOCKED = "locked", "Device Locked (too many attempts)"
        COOLDOWN = "cooldown", "Resend Blocked (cooldown)"

    device = models.ForeignKey(OTPDevice, on_delete=models.SET_NULL, null=True, related_name="logs")
    number = PhoneNumberField()           # denormalised so logs survive device deletion
    purpose = models.CharField(max_length=30)
    event = models.CharField(max_length=20, choices=EventType.choices)
    gateway = models.CharField(max_length=40, blank=True)   # which backend sent it
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    meta = models.JSONField(default=dict, blank=True)        # flexible extra context
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "OTP Log"
        verbose_name_plural = "OTP Logs"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.event}] {self.number} @ {self.created_at:%Y-%m-%d %H:%M:%S}"