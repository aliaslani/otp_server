"""
apps/gateway/backends/fake.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Development / testing backend.
Logs every OTP to the console and optionally to the FakeSMSMessage table.
Never makes any real network call — safe for CI and local stacks.
"""
import logging
from typing import Optional

from django.db import models
from django.utils import timezone

from apps.gateway.base import BaseSMSBackend

logger = logging.getLogger(__name__)


# ── Persistence model (optional, driven by params["log_to_db"]) ───────────────

class FakeSMSMessage(models.Model):
    """Stores every fake OTP message for easy inspection in the Django admin."""
    recipient = models.CharField(max_length=20)
    token = models.CharField(max_length=16)
    template = models.CharField(max_length=100, blank=True)
    sent_at = models.DateTimeField(default=timezone.now)
    lookup_params = models.JSONField(default=dict)

    class Meta:
        app_label = "gateway"
        verbose_name = "Fake SMS Message"
        verbose_name_plural = "Fake SMS Messages"
        ordering = ["-sent_at"]

    def __str__(self) -> str:
        return f"[FAKE] {self.recipient} → {self.token} @ {self.sent_at:%H:%M:%S}"


# ── Backend ───────────────────────────────────────────────────────────────────

class FakeSMSBackend(BaseSMSBackend):
    """
    Drop-in replacement for KavenegarBackend during development.

    params:
        log_to_db      (bool, default True)  – persist to FakeSMSMessage table
        log_to_console (bool, default True)  – print to stdout / Django logger
    """

    def send_sms(
        self,
        device,
        token: Optional[str] = None,
        lookup_params: Optional[dict] = None,
        template: Optional[str] = None,
    ) -> None:
        recipient = device.number.as_e164

        if token:
            lookup_params = {"token": token}
            template = template or "FakeOTPTemplate"

        effective_params = lookup_params or {}

        if self.params.get("log_to_console", True):
            logger.debug(
                "\n"
                "┌─────────────────────────────────────────┐\n"
                "│           📱  FAKE SMS SENT              │\n"
                "├─────────────────────────────────────────┤\n"
                "│  To       : %-28s│\n"
                "│  Token    : %-28s│\n"
                "│  Template : %-28s│\n"
                "└─────────────────────────────────────────┘",
                recipient,
                effective_params.get("token", "—"),
                template or "—",
            )

        if self.params.get("log_to_db", True):
            FakeSMSMessage.objects.create(
                recipient=recipient,
                token=effective_params.get("token", ""),
                template=template or "",
                lookup_params=effective_params,
            )