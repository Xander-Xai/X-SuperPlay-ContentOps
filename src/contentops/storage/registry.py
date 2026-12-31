"""Destination registry: the only list of places a deliverable may go.

The registry is data (``config/storage/destinations.json``), not code, so
adding a drive is a reviewed configuration change. A destination declares
what it is (provider/backend), where it writes (root / remote / folder token
environment variable), whether it crosses a border, and the sensitivity levels
it accepts. Nothing here contacts a network or reads a credential: probing
happens in the adapters.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from .contract import (
    BACKENDS,
    DESTINATIONS_SCHEMA,
    SENSITIVITY_LEVELS,
    Destination,
    StorageError,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_REL = Path("config") / "storage" / "destinations.json"
CONFIG_ENV = "CONTENTOPS_STORAGE_CONFIG"

_SAFE_ID = set("abcdefghijklmnopqrstuvwxyz0123456789-_")


def config_path(override: Optional[Path] = None) -> Path:
    if override is not None:
        return Path(override)
    raw = os.environ.get(CONFIG_ENV, "").strip()
    if raw:
        return Path(raw)
    return REPO_ROOT / DEFAULT_CONFIG_REL


def _parse_destination(raw: Any) -> Destination:
    if not isinstance(raw, dict):
        raise StorageError("INVALID_REGISTRY", "each destination must be an object")
    ident = str(raw.get("id") or "").strip()
    if not ident or any(ch not in _SAFE_ID for ch in ident.lower()):
        raise StorageError("INVALID_REGISTRY", f"invalid destination id: {ident!r}")
    backend = str(raw.get("backend") or "").strip()
    if backend not in BACKENDS:
        raise StorageError(
            "INVALID_REGISTRY",
            f"destination {ident!r} names unsupported backend {backend!r}",
            details={"supported": list(BACKENDS)},
        )
    accepts = raw.get("accepts_sensitivity")
    if not isinstance(accepts, list) or not accepts:
        raise StorageError("INVALID_REGISTRY", f"destination {ident!r} needs accepts_sensitivity")
    cleaned = tuple(str(item) for item in accepts)
    for level in cleaned:
        if level not in SENSITIVITY_LEVELS:
            raise StorageError(
                "INVALID_REGISTRY",
                f"destination {ident!r} accepts unknown sensitivity {level!r}",
            )
    mode = str(raw.get("mode") or "native").strip()
    if mode not in ("native", "wsl"):
        raise StorageError("INVALID_REGISTRY", f"destination {ident!r} has unknown mode {mode!r}")
    return Destination(
        id=ident,
        name=str(raw.get("name") or ident),
        provider=str(raw.get("provider") or backend),
        backend=backend,
        enabled=bool(raw.get("enabled", True)),
        root=raw.get("root"),
        remote=raw.get("remote"),
        remote_path=str(raw.get("remote_path") or ""),
        folder_token_env=raw.get("folder_token_env"),
        binary=raw.get("binary"),
        mode=mode,
        distro=raw.get("distro"),
        cross_border=bool(raw.get("cross_border", False)),
        accepts_sensitivity=cleaned,
        setup=str(raw.get("setup") or ""),
        description=str(raw.get("description") or ""),
    )


def load_registry(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate the destination registry.

    Returns ``{"default_destination": str, "destinations": {id: Destination}}``.
    A malformed registry fails closed rather than guessing a destination.
    """
    resolved = config_path(path)
    try:
        payload = json.loads(Path(resolved).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise StorageError(
            "INVALID_REGISTRY", "storage destination registry does not exist"
        ) from exc
    except (OSError, ValueError) as exc:
        raise StorageError("INVALID_REGISTRY", f"storage destination registry is unreadable: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema") != DESTINATIONS_SCHEMA:
        raise StorageError(
            "INVALID_REGISTRY",
            f"registry schema must be {DESTINATIONS_SCHEMA}",
        )
    raw_list = payload.get("destinations")
    if not isinstance(raw_list, list) or not raw_list:
        raise StorageError("INVALID_REGISTRY", "registry has no destinations")
    destinations: Dict[str, Destination] = {}
    for raw in raw_list:
        dest = _parse_destination(raw)
        if dest.id in destinations:
            raise StorageError("INVALID_REGISTRY", f"duplicate destination id: {dest.id!r}")
        destinations[dest.id] = dest
    default = str(payload.get("default_destination") or "").strip()
    if default not in destinations:
        raise StorageError(
            "INVALID_REGISTRY", f"default_destination {default!r} is not a configured destination"
        )
    return {"default_destination": default, "destinations": destinations}


def get_destination(registry: Dict[str, Any], destination_id: Optional[str]) -> Destination:
    """Resolve a destination id (or the configured default) or refuse."""
    ident = (destination_id or "").strip() or registry.get("default_destination", "")
    destinations = registry.get("destinations") or {}
    if ident not in destinations:
        raise StorageError(
            "UNKNOWN_DESTINATION",
            f"unknown destination {ident!r}",
            details={"configured": sorted(destinations)},
        )
    return destinations[ident]
