"""Delivery storage: choose where a finished artifact is copied.

See ``docs/STORAGE-DELIVERY.md`` and ``config/storage/destinations.json``.
"""

from .contract import (  # noqa: F401
    ASSET_SCHEMA,
    DESTINATIONS_SCHEMA,
    RECEIPT_SCHEMA,
    SENSITIVITY_LEVELS,
    VERIFICATION_SCHEMA,
    Destination,
    StorageError,
    asset_id_for,
)
from .deliver import (  # noqa: F401
    default_target,
    deliver,
    destination_statuses,
    verify_delivery,
)
from .manifest import build_manifest  # noqa: F401
from .registry import get_destination, load_registry  # noqa: F401

__all__ = [
    "ASSET_SCHEMA",
    "DESTINATIONS_SCHEMA",
    "RECEIPT_SCHEMA",
    "SENSITIVITY_LEVELS",
    "VERIFICATION_SCHEMA",
    "Destination",
    "StorageError",
    "asset_id_for",
    "build_manifest",
    "default_target",
    "deliver",
    "destination_statuses",
    "get_destination",
    "load_registry",
    "verify_delivery",
]
