"""
tests/test_otp.py
~~~~~~~~~~~~~~~~~
Covers:
  - OTPDevice token lifecycle (issue, expiry, lockout, cooldown)
  - OTPService.send_otp / verify_otp happy + sad paths
  - API endpoints: send, verify (integration via APIClient)
"""
import time
from unittest.mock import patch, MagicMock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.otp.models import OTPDevice, OTPLog
from apps.otp.services import OTPService

User = get_user_model()

PHONE = "+989123456789"
FAST_OTP_CONFIG = {
    "LENGTH": 6,
    "EXPIRY_SECONDS": 2,      # short for expiry tests
    "MAX_ATTEMPTS": 3,
    "COOLDOWN_SECONDS": 1,    # short for cooldown tests
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_user(phone=PHONE):
    return User.objects.create_user(phone_number=phone, password="testpass123")


def _make_device(phone=PHONE, purpose=OTPDevice.Purpose.PHONE_VERIFICATION):
    return OTPDevice.objects.create(number=phone, purpose=purpose)


# ── OTPDevice unit tests ──────────────────────────────────────────────────────

@override_settings(OTP_CONFIG=FAST_OTP_CONFIG)
class OTPDeviceTests(TestCase):

    def test_issue_token_generates_numeric_code(self):
        device = _make_device()
        token = device.issue_token()
        self.assertEqual(len(token), 6)
        self.assertTrue(token.isdigit())

    def test_token_not_expired_immediately(self):
        device = _make_device()
        device.issue_token()
        self.assertFalse(device.is_expired)

    def test_token_expires(self):
        device = _make_device()
        device.issue_token()
        time.sleep(3)
        self.assertTrue(device.is_expired)

    def test_verify_correct_token(self):
        device = _make_device()
        token = device.issue_token()
        self.assertTrue(device.verify(token))
        self.assertTrue(device.confirmed)

    def test_verify_wrong_token_increments_attempts(self):
        device = _make_device()
        device.issue_token()
        result = device.verify("000000")
        self.assertFalse(result)
        device.refresh_from_db()
        self.assertEqual(device.attempt_count, 1)

    def test_device_locks_after_max_attempts(self):
        device = _make_device()
        device.issue_token()
        for _ in range(3):
            device.verify("000000")
        device.refresh_from_db()
        self.assertTrue(device.is_locked)

    def test_verify_fails_when_locked(self):
        device = _make_device()
        token = device.issue_token()
        for _ in range(3):
            device.verify("000000")
        # Even correct token denied now
        self.assertFalse(device.verify(token))

    def test_cooldown_active_after_send(self):
        device = _make_device()
        device.issue_token()
        self.assertTrue(device.is_on_cooldown)

    def test_cooldown_expires(self):
        device = _make_device()
        device.issue_token()
        time.sleep(2)
        self.assertFalse(device.is_on_cooldown)


# ── OTPService tests ──────────────────────────────────────────────────────────

@override_settings(OTP_CONFIG=FAST_OTP_CONFIG, SELECTED_GATEWAY_NAME="fake")
class OTPServiceTests(TestCase):

    def setUp(self):
        self.service = OTPService(gateway_name="fake")
        self.user = _make_user()

    def test_send_otp_success(self):
        result = self.service.send_otp(PHONE, user=self.user)
        self.assertTrue(result.success)
        device = OTPDevice.objects.get(number=PHONE)
        self.assertTrue(device.token.isdigit())

    def test_send_otp_creates_log(self):
        self.service.send_otp(PHONE)
        self.assertTrue(OTPLog.objects.filter(event=OTPLog.EventType.SEND).exists())

    def test_send_otp_cooldown_blocks_resend(self):
        self.service.send_otp(PHONE)
        result = self.service.send_otp(PHONE)
        self.assertFalse(result.success)
        self.assertIsNotNone(result.cooldown_remaining)

    def test_verify_otp_success(self):
        self.service.send_otp(PHONE, user=self.user)
        device = OTPDevice.objects.get(number=PHONE)
        result = self.service.verify_otp(PHONE, device.token)
        self.assertTrue(result.success)

    def test_verify_otp_marks_user_verified(self):
        self.service.send_otp(PHONE, user=self.user)
        device = OTPDevice.objects.get(number=PHONE)
        self.service.verify_otp(PHONE, device.token)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_phone_verified)

    def test_verify_otp_wrong_token(self):
        self.service.send_otp(PHONE)
        result = self.service.verify_otp(PHONE, "000000")
        self.assertFalse(result.success)

    def test_verify_otp_no_device(self):
        result = self.service.verify_otp("+989000000000", "123456")
        self.assertFalse(result.success)

    def test_verify_expired_token(self):
        self.service.send_otp(PHONE)
        device = OTPDevice.objects.get(number=PHONE)
        token = device.token
        time.sleep(3)
        result = self.service.verify_otp(PHONE, token)
        self.assertFalse(result.success)
        self.assertIn("expired", result.message.lower())


# ── API integration tests ─────────────────────────────────────────────────────

def _make_drf_settings(**overrides):
    """Return a complete DRF settings dict with throttling disabled by default."""
    base = {
        "DEFAULT_AUTHENTICATION_CLASSES": [
            "rest_framework_simplejwt.authentication.JWTAuthentication",
        ],
        "DEFAULT_PERMISSION_CLASSES": [
            "rest_framework.permissions.IsAuthenticated",
        ],
        "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
        # Keep rate keys present so custom throttle classes don't raise
        # ImproperlyConfigured, but set very high limits so tests never hit them.
        "DEFAULT_THROTTLE_CLASSES": [
            "rest_framework.throttling.AnonRateThrottle",
            "rest_framework.throttling.UserRateThrottle",
        ],
        "DEFAULT_THROTTLE_RATES": {
            "anon": "9999/hour",
            "user": "9999/hour",
            "otp_send": "9999/hour",
            "otp_verify": "9999/hour",
        },
    }
    base.update(overrides)
    return base


@override_settings(
    OTP_CONFIG=FAST_OTP_CONFIG,
    SELECTED_GATEWAY_NAME="fake",
    ALLOWED_HOSTS=["*"],
    REST_FRAMEWORK=_make_drf_settings(),
    # DummyCache prevents DRF throttle state from leaking across test methods
    CACHES={"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}},
)
class OTPAPITests(TestCase):
    """
    End-to-end API tests using Django test client.
    Custom throttle classes on the views read rates from settings, which are
    patched to 9999/hour so they never fire during tests.
    Each test method uses a unique phone number to avoid cross-test device state.
    """

    # Use a module-level counter that increments per-call across all test methods
    _counter = 0

    def setUp(self):
        self.client = APIClient()
        self.send_url = "/api/v1/otp/send/"
        self.verify_url = "/api/v1/otp/verify/"

    @classmethod
    def _next_phone(cls) -> str:
        OTPAPITests._counter += 1
        # Valid Iranian mobile: +98912XXXXXXX (7 digit suffix)
        return f"+98912{OTPAPITests._counter:07d}"

    def test_send_endpoint_returns_200_with_debug_token(self):
        resp = self.client.post(self.send_url, {"phone_number": self._next_phone()}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("debug_token", resp.data)

    def test_send_invalid_phone_returns_400(self):
        resp = self.client.post(self.send_url, {"phone_number": "not-a-phone"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_verify_correct_token_returns_200(self):
        phone = self._next_phone()
        send_resp = self.client.post(self.send_url, {"phone_number": phone}, format="json")
        self.assertEqual(send_resp.status_code, status.HTTP_200_OK)
        token = send_resp.data["debug_token"]
        resp = self.client.post(self.verify_url, {"phone_number": phone, "token": token}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

    def test_verify_wrong_token_returns_400(self):
        phone = self._next_phone()
        self.client.post(self.send_url, {"phone_number": phone}, format="json")
        resp = self.client.post(self.verify_url, {"phone_number": phone, "token": "000000"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_verify_locked_device_returns_423(self):
        phone = self._next_phone()
        self.client.post(self.send_url, {"phone_number": phone}, format="json")
        # Exhaust all attempts
        for _ in range(FAST_OTP_CONFIG["MAX_ATTEMPTS"]):
            self.client.post(self.verify_url, {"phone_number": phone, "token": "000000"}, format="json")
        # Next attempt must be rejected with 423 Locked
        resp = self.client.post(self.verify_url, {"phone_number": phone, "token": "000000"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_423_LOCKED)

    def test_send_cooldown_blocks_immediate_resend(self):
        phone = self._next_phone()
        self.client.post(self.send_url, {"phone_number": phone}, format="json")
        resp = self.client.post(self.send_url, {"phone_number": phone}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("cooldown_remaining", resp.data)

    def test_purpose_isolation(self):
        """Same phone, different purposes → independent OTP flows."""
        phone = self._next_phone()
        r1 = self.client.post(self.send_url, {"phone_number": phone, "purpose": "phone_verification"}, format="json")
        r2 = self.client.post(self.send_url, {"phone_number": phone, "purpose": "password_reset"}, format="json")
        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        # tokens must differ
        self.assertNotEqual(r1.data["debug_token"], r2.data["debug_token"])