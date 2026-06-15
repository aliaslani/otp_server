"""
apps/gateway/base.py
~~~~~~~~~~~~~~~~~~~~
Abstract base class every SMS backend must implement.
Mirrors the MyKaveAPI.send_sms signature so swapping is seamless.
"""
from abc import ABC, abstractmethod
from typing import Optional


class BaseSMSBackend(ABC):
    """
    Contract for all SMS gateway backends.

    The `device` argument must expose:
        device.number  ->  PhoneNumber (supports .as_e164)
    """

    def __init__(self, params: dict):
        self.params = params

    @abstractmethod
    def send_sms(
        self,
        device,
        token: Optional[str] = None,
        lookup_params: Optional[dict] = None,
        template: Optional[str] = None,
    ) -> None:
        """
        Dispatch an OTP SMS.

        When `token` is supplied the backend should build lookup_params and
        template automatically (matching MyKaveAPI behaviour).
        """