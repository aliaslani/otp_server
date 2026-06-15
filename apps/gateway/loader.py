"""
apps/gateway/loader.py
~~~~~~~~~~~~~~~~~~~~~~~
Resolves the active gateway backend from settings.GATEWAY at runtime.
Backends are instantiated once and cached per process (cheap singleton).
"""
import importlib
import logging
from functools import lru_cache

from django.conf import settings

from .base import BaseSMSBackend

logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def get_gateway_backend(gateway_name: str) -> BaseSMSBackend:
    """
    Import and instantiate the backend class registered under `gateway_name`.

    Example settings entry:
        GATEWAY = {
            "fake": {
                "backend": "apps.gateway.backends.fake.FakeSMSBackend",
                "params": {"log_to_db": True},
            },
        }
    """
    config = settings.GATEWAY.get(gateway_name)
    if not config:
        raise ValueError(f"Unknown gateway '{gateway_name}'. Check settings.GATEWAY.")

    dotted_path: str = config["backend"]
    module_path, class_name = dotted_path.rsplit(".", 1)

    try:
        module = importlib.import_module(module_path)
        klass = getattr(module, class_name)
    except (ImportError, AttributeError) as exc:
        raise ImportError(f"Cannot load gateway backend '{dotted_path}': {exc}") from exc

    if not issubclass(klass, BaseSMSBackend):
        raise TypeError(f"{klass} must subclass BaseSMSBackend.")

    params = config.get("params", {})
    logger.debug("Gateway backend loaded: %s", dotted_path)
    return klass(params=params)