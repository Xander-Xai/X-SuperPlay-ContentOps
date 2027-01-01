# ADR-024: Deliverable storage destinations via owning tools

Status: **Accepted** (2026-12-31, implementation of Issue #570 under the ecosystem storage baseline)
Issue: [#570](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/570)
Related: [STORAGE-DELIVERY](../STORAGE-DELIVERY.md), [ADR-002](ADR-002-contentops-boundaries.md), [ADR-005](ADR-005-human-approval.md)

## Context

Finished artifacts live only in the local deliverables root (`src/contentops/paths.py`) and per-project `06_delivery/` packs. The Personal-OS storage baseline (`X-SuperPlay-Personal-OS` ADR-007, Feishu baseline §11.2, R-16/R-26, D08) asks for destination choice (local, Baidu Netdisk, Google Drive, Feishu Drive), a minimal asset record, approval gates for overwrite/move/delete/share, sensitivity levels and fail-closed verification, while explicitly avoiding a new Storage repository or service.

GitHub research on 2026-12-31 found no single mature project covering local plus all three cloud drives. `rclone` has no Baidu Netdisk backend; Feishu has an official CLI (`larksuite/cli`, MIT); Baidu has an official skill/CLI (`baidu-netdisk/bdpan-storage`, scoped to `/apps/bdpan/`, WSL/Linux/macOS only); Google Drive is well served by `rclone`.

## Decision

Add a thin, repository-local destination adapter layer (`src/contentops/storage/`, `config/storage/destinations.json`, `scripts/storage_deliver.py`) that calls the owning tool for each platform:

- `local`: stdlib atomic copy into the deliverables root.
- `feishu`: official `lark-cli` (`drive +upload`, `+create-folder`/`+push`, `+download` read-back SHA-256); never `--delete-remote`.
- `google_drive`: `rclone copyto/copy` (never `sync`), SHA-256 or size+count verification, cross-border flag.
- `baidu`: official `bdpan` CLI (`ls/upload/download --json`), default non-overwrite, read-back SHA-256 because upload is metadata-only.

Delivery is dry-run by default and fails closed on unknown/disabled destinations, missing tools, unset folder tokens, L3 material, unapproved overwrite/conflict, path traversal and verification mismatch. Receipts carry logical URIs (no host paths), the minimal R-16 asset record, and `production_ready: false` / `publish_authorized: false`. `move`, `delete` and `share` are not implemented. Live cloud transfers stay `NOT_RUN` until separately authorized.

## Consequences

- Positive: destination choice becomes configuration plus one CLI/helper call; no provider SDKs or new services; official tools own authentication and API changes.
- Negative / limits: cloud destinations need local tool installation and credentials (none installed/configured on the authoring host yet); Feishu cloud-native documents are out of scope; `bdpan` folder overwrite is refused; live connectivity is unproven until a real transfer and read-back.
- Revisit if multi-drive aggregation becomes a real need (OpenList is the evaluated option, AGPL-3.0) or if an official Baidu native-Windows tool appears.
