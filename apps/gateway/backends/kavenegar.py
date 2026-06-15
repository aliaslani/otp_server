"""
apps/gateway/backends/kavenegar.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Production backend wrapping MyKaveAPI / Kavenegar SDK.
Async dispatch keeps the request thread free.
"""
import logging
import threading
from typing import Optional

from django.conf import settings

from apps.gateway.base import BaseSMSBackend

logger = logging.getLogger(__name__)


def _send_async(func, recipient: str, params: dict) -> None:
    """Fire-and-forget — mirrors original send_async_sms behaviour."""
    def _run():
        try:
            func(params)
        except Exception as exc:
            logger.exception("Kavenegar async send failed for %s: %s", recipient, exc)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()


class KavenegarBackend(BaseSMSBackend):
    """
    Wraps MyKaveAPI.send_sms using the Kavenegar Python SDK.

    params (from settings.GATEWAY["kavenegar"]["params"]):
        api_token  (str)  – Kavenegar API key
        template   (str)  – default lookup template name
    """

    def send_sms(
        self,
        device,
        token: Optional[str] = None,
        lookup_params: Optional[dict] = None,
        template: Optional[str] = None,
    ) -> None:
        try:
            # Late import so the package is only required when this backend is active
            from kavenegar import KavenegarAPI, APIException, HTTPException  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "kavenegar package is not installed. "
                "Run: pip install kavenegar"
            ) from exc

        api = KavenegarAPI(self.params["api_token"])

        if token:
            lookup_params = {"token": token}
            template = template or self.params.get("template", "AssistelligentToken")

        sms_params = {
            "receptor": device.number.as_e164,
            "template": template,
            **(lookup_params or {}),
        }

        try:
            _send_async(api.verify_lookup, device.number.as_e164, sms_params)
            logger.info("Kavenegar OTP queued for %s", device.number.as_e164)
        except Exception as exc:
            logger.exception("Kavenegar send error: %s", exc)