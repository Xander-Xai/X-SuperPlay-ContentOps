"""Adapter dispatch: one entry point per backend, chosen by the registry."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..contract import Destination, StorageError
from . import bdpan, lark, local, rclone

ADAPTERS = {
    "local": local,
    "rclone": rclone,
    "lark_cli": lark,
    "bdpan": bdpan,
}


def adapter_for(destination: Destination):
    module = ADAPTERS.get(destination.backend)
    if module is None:
        raise StorageError("UNSUPPORTED_OPERATION", f"no adapter for backend {destination.backend!r}")
    return module


def probe(destination: Destination) -> Dict[str, Any]:
    return adapter_for(destination).probe(destination)


def upload(source, manifest, destination, target, *, dry_run: bool, approve_overwrite: bool, runner: Optional[Any] = None):
    return adapter_for(destination).upload(
        source,
        manifest,
        destination,
        target,
        dry_run=dry_run,
        approve_overwrite=approve_overwrite,
        runner=runner,
    )


def verify(source, manifest, destination, target, *, runner: Optional[Any] = None):
    return adapter_for(destination).verify(source, manifest, destination, target, runner=runner)
