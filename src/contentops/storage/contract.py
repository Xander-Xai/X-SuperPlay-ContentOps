"""Provider-agnostic contracts for deliverable storage.

The module answers one question for every product this repository produces:
*where does the finished artifact go?* Products stay local (see
:mod:`contentops.paths`); a destination copies a finished file or directory to
a place the Founder chooses -- the local deliverables root, Feishu Drive,
Google Drive or Baidu Netdisk -- and records a receipt of what was copied and
how it was verified.

Rules inherited from the ecosystem storage baseline
(``X-SuperPlay-Personal-OS`` ADR-007 and Feishu baseline §11.2, narrowed to
what ContentOps needs):

* **Distributed authority, unified access.** The file keeps its owner; this
  module performs a controlled copy and returns a minimal asset record. It is
  not a second asset database.
* **Reuse the owning tool.** Local copy is stdlib; Feishu uses the official
  ``lark-cli``; Google Drive uses ``rclone``; Baidu Netdisk uses the official
  ``bdpan`` CLI (scope ``/apps/bdpan/``). No provider SDK is reimplemented and
  no new Storage repository or service is created.
* **Fail closed.** Unknown destination, disabled destination, missing tool,
  unset folder token, protected sensitivity level or unapproved overwrite is a
  recorded refusal, never a silent fallback.
* **Explicit approval for destructive verbs.** Overwrite requires
  ``approve_overwrite``. ``move``, ``delete`` and ``share`` are not implemented;
  they belong to a separately approved flow.
* **No host paths in receipts.** A receipt names a logical URI
  (``local://deliverables/...``, ``rclone://gdrive/...``,
  ``feishu://drive/...``, ``bdpan://apps/bdpan/...``), never an absolute path.
* **Transfer is not publication.** Receipts always carry
  ``production_ready: false`` and ``publish_authorized: false``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

DESTINATIONS_SCHEMA = "contentops.storage-destinations/v1"
RECEIPT_SCHEMA = "contentops.storage-delivery/v1"
VERIFICATION_SCHEMA = "contentops.storage-verification/v1"
ASSET_SCHEMA = "contentops.asset-record/v1"

#: Personal-OS sensitivity levels. L3 never travels through this module: raw
#: credentials/identity/customer material belongs in a dedicated encrypted
#: vault, not a delivery destination.
SENSITIVITY_LEVELS: Tuple[str, ...] = ("L0", "L1", "L2", "L3")

#: Backends this repository actually implements. A destination naming
#: anything else is a configuration error, not a future promise.
BACKENDS: Tuple[str, ...] = ("local", "rclone", "lark_cli", "bdpan")

#: Operations the storage contract names explicitly. Only the read-only and
#: controlled-copy subset is implemented here; the rest return
#: ``UNSUPPORTED_OPERATION`` and require a separate approved flow.
IMPLEMENTED_OPERATIONS: Tuple[str, ...] = (
    "list",
    "stat",
    "read",
    "upload",
    "download",
    "copy",
    "verify",
)
APPROVAL_REQUIRED_OPERATIONS: Tuple[str, ...] = (
    "move",
    "delete",
    "share",
    "overwrite",
)

STATUS_DRY_RUN = "DRY_RUN"
STATUS_DELIVERED = "DELIVERED"
STATUS_BLOCKED = "BLOCKED"
STATUS_FAILED = "FAILED"

#: Codes that mean "nothing was written; the request was refused".
BLOCKING_CODES = frozenset(
    {
        "UNKNOWN_DESTINATION",
        "DESTINATION_DISABLED",
        "INVALID_REGISTRY",
        "INVALID_SENSITIVITY",
        "SENSITIVITY_L3_LOCAL_ONLY",
        "SENSITIVITY_NOT_ACCEPTED",
        "CROSS_BORDER_NOT_AUTHORIZED",
        "TOOL_NOT_INSTALLED",
        "NOT_CONFIGURED",
        "NOT_WRITABLE",
        "UNSUPPORTED_OPERATION",
        "TARGET_EXISTS",
        "TARGET_NOT_FOUND",
        "INVALID_TARGET",
        "INVALID_SOURCE",
        "SOURCE_NOT_FOUND",
        "EMPTY_SOURCE",
        "SOURCE_CONTAINS_LINK",
    }
)


class StorageError(Exception):
    """A refused or failed storage operation with a stable machine code."""

    def __init__(self, code: str, message: str, *, details: Optional[Dict[str, Any]] = None):
        self.code = code
        self.message = message
        self.details = dict(details or {})
        super().__init__(f"{code}: {message}")

    def as_blocker(self) -> Dict[str, Any]:
        blocker: Dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            blocker["details"] = self.details
        return blocker

    def is_blocking(self) -> bool:
        return self.code in BLOCKING_CODES


@dataclass(frozen=True)
class Destination:
    """One configured place a deliverable may be copied to."""

    id: str
    name: str
    provider: str
    backend: str
    enabled: bool = True
    root: Optional[str] = None
    remote: Optional[str] = None
    remote_path: str = ""
    folder_token_env: Optional[str] = None
    binary: Optional[str] = None
    mode: str = "native"
    distro: Optional[str] = None
    cross_border: bool = False
    accepts_sensitivity: Tuple[str, ...] = ("L0", "L1")
    setup: str = ""
    description: str = ""

    def accepts(self, sensitivity: str) -> bool:
        return sensitivity in self.accepts_sensitivity

    def public_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "backend": self.backend,
            "enabled": self.enabled,
            "cross_border": self.cross_border,
            "accepts_sensitivity": list(self.accepts_sensitivity),
            "description": self.description,
            "setup": self.setup,
        }


def asset_id_for(digest: str) -> str:
    """A location-independent asset id derived from the content digest.

    Moving the file between destinations keeps the id stable because it is
    derived from the bytes (or the directory manifest digest), never from a
    path. This is the minimal ``asset_id`` Personal-OS R-16 asks for, not a
    registry write.
    """
    return "XSP-ASSET-" + digest[:16].upper()


def normalize_relative_target(value: str) -> str:
    """Validate and normalise a destination-relative target path.

    Accepts POSIX-style relative paths only. Rejects absolute paths, Windows
    drive prefixes, backslashes, NUL and any ``.``/``..`` segment so a target
    can never escape the destination root.
    """
    if value is None:
        raise StorageError("INVALID_TARGET", "target path is required")
    raw = str(value).strip()
    if not raw:
        raise StorageError("INVALID_TARGET", "target path is empty")
    if "\\" in raw or "\x00" in raw:
        raise StorageError("INVALID_TARGET", "target must use '/' separators and no NUL byte")
    if raw.startswith("/") or (len(raw) > 1 and raw[1] == ":"):
        raise StorageError("INVALID_TARGET", "target must be relative to the destination root")
    parts = [part for part in raw.split("/") if part != ""]
    if not parts:
        raise StorageError("INVALID_TARGET", "target path is empty")
    for part in parts:
        if part in (".", ".."):
            raise StorageError("INVALID_TARGET", "target may not contain '.' or '..' segments")
        if ":" in part:
            raise StorageError("INVALID_TARGET", "target segment may not contain ':'")
    return "/".join(parts)


def normalize_remote_path(value: str) -> str:
    """Validate an optional remote prefix (may be empty)."""
    raw = (value or "").strip()
    if not raw:
        return ""
    return normalize_relative_target(raw)
