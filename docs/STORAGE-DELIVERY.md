# Deliverable Storage and Destination Routing

> Last verified: 2026-12-31 — module, registry, CLI and offline tests only; live cloud transfers are `NOT_RUN`.

[English](STORAGE-DELIVERY.md)

Where a finished artifact goes, and how to choose between the local deliverables
root, Feishu Drive, Google Drive and Baidu Netdisk without changing the
production pipeline. This document is the contract for
`src/contentops/storage/`, `config/storage/destinations.json` and
`scripts/storage_deliver.py`.

## 1. Where artifacts live today (before this module)

- The repository holds code, evidence and receipts. Products live outside the
  checkout through `CONTENTOPS_OUTPUT_ROOT` (`src/contentops/paths.py`):
  `<root>/workspace`, `<root>/deliverables`, `<root>/_tmp`; with the variable
  unset the fallbacks are `projects/_local/`, `outputs/` and `.verify-tmp/`.
- Per-project delivery packs written by `video_deliver.py pack` and the graphic
  entries stay in the project directory under `06_delivery/`; renders stay in
  `final/` (gitignored).
- One-off reports, diagnostics and experiments have been written by ad-hoc
  scripts into the external AI-Outputs archive root (defined by its own
  `README.md`), often directly under a date folder rather than under
  `deliverables/`.
- There was no cloud destination: no script copied a deliverable to Baidu
  Netdisk, Google Drive or Feishu Drive. The output root only chooses a local
  directory.

This module does not move existing files. It adds one controlled step that
takes any file or directory (for example a packed `06_delivery/` directory)
and copies it to the chosen destination, with a receipt.

## 2. Design inherited from Personal-OS

`X-SuperPlay-Personal-OS` is the governance source for storage. The relevant
records are `02-Decisions/ADR-007-data-authority-tiering-and-backup.md` and
`docs/ecosystem/FEISHU-CONTROL-BASELINE.md` §11.2 (plus R-16/R-26, ASSET-01–10
and V3.1 D08). Its ideas, narrowed to what ContentOps needs:

| Personal-OS idea | How it appears here |
|---|---|
| Five layers: runtime / working / asset / archive-delivery / disaster recovery | ContentOps products are the archive-delivery layer; runtime DBs and working scratch are out of scope. A delivery destination holds finished artifacts only. |
| Distributed storage authority, unified access | The file stays owned by its project. The module performs a controlled copy and returns an asset record; it is not a second asset database. |
| Minimal asset record: `asset_id`, `owner`, `uri`, `sha256`, `sensitivity`, `retention`, `backup_policy` | Every receipt carries an `asset` object with these fields plus `provider` and `updated_at`. The id is derived from the content digest (`XSP-ASSET-<digest16>`), so moving the file keeps the id stable. `asset_index_written` is `false`: no index is persisted yet. |
| Logical storage interface (`storage_list/search/stat/quota`, `read`, `download/upload/copy`, approved `move/delete/share`) | Implemented: `destinations` (read-only availability probe), `deliver` (controlled upload/copy) and `verify` (read-back check). `list`, `stat`, `read`, `download`, `move`, `delete` and `share` are not exposed by this module or CLI; `move/delete/share` and unapproved overwrite require a separately approved flow. |
| Priority: official API/MCP/Skill → `rclone copy` on demand → OpenList only for multi-drive need; no new Storage repo/service | Local uses stdlib; Feishu uses official `lark-cli`; Google Drive uses `rclone copyto/copy` (never `sync`); Baidu uses the official `bdpan` CLI scoped to `/apps/bdpan/`. Everything lives in the existing ContentOps repository. |
| Sensitivity (`L0`–`L3`) and cross-border rules | Deliveries declare `--sensitivity` (default `L1`). `L3` is refused everywhere: it belongs in the dedicated encrypted vault. The shipped cloud destinations accept `L0`/`L1` only, so `L2` is refused by `SENSITIVITY_NOT_ACCEPTED`. If an operator widens a `cross_border` destination (Google Drive) to accept `L2`, `--authorize-cross-border` is then required for `L2`+. |
| No overwrite/delete/share without approval; no live DB sync | Overwrite needs `--approve-overwrite`. `delete`, `move`, `share` are absent. Directories and files are copied as bytes; never a live SQLite/WAL or Git working tree. |
| Integrity by actual bytes/digest or the source service's own check | Local: SHA-256 of every copied file. Feishu: read-back download + SHA-256 for every uploaded file. Google Drive (rclone): remote SHA-256 when reported, otherwise remote count + bytes. Baidu: upload reports metadata only (`content_verified=false`), so the adapter downloads the result back and compares SHA-256. A mismatch marks the receipt `FAILED`, never `DELIVERED`. |
| Fail closed | Unknown destination, disabled destination, missing tool, unset folder token, path traversal, missing source and unapproved overwrite/target conflicts return `status: BLOCKED` with a machine code. Nothing is written by a blocked request. |
| Transfer is not publication; "平台列表不代表已购买或授权" | A destination entry names a capability, not an account or credential. Receipts always carry `production_ready: false` and `publish_authorized: false`. |

## 3. GitHub research (2026-12-31) and chosen tools

| Platform | Chosen tool | Alternatives considered | Why |
|---|---|---|---|
| Local | stdlib | — | No dependency needed. |
| Feishu Drive | [`larksuite/cli`](https://github.com/larksuite/cli) — official, MIT, v1.0.102 (2026-12-25), active; local install present | [`larksuite/lark-openapi-mcp`](https://github.com/larksuite/lark-openapi-mcp) (official MCP, Beta, last push 2025-08), [`larksuite/oapi-sdk-python`](https://github.com/larksuite/oapi-sdk-python) | Official CLI covers `drive +upload`, `+download`, `+push`, `+status`, `+create-folder`, `files list`; manages auth in the OS keychain. |
| Google Drive | [`rclone/rclone`](https://github.com/rclone/rclone) — MIT, v1.76.1 (2026-12-09), ~62k stars | [`googleapis/google-api-python-client`](https://github.com/googleapis/google-api-python-client) (official SDK, more OAuth code), [`prasmussen/gdrive`](https://github.com/prasmussen/gdrive) (archived) | Mature Drive backend: OAuth, shared drives, chunked upload, MD5/SHA1/SHA256. Create your own OAuth client: rclone's shared client is being retired. |
| Baidu Netdisk | [`baidu-netdisk/bdpan-storage`](https://github.com/baidu-netdisk/bdpan-storage) — official skill, Apache-2.0, v1.7.8 (2026-11-25); CLI binary from Baidu CDN, ≥3.9.0, scope `/apps/bdpan/` | [`baidu-netdisk/mcp`](https://github.com/baidu-netdisk/mcp) (official MCP, stdio upload), [`OpenListTeam/OpenList`](https://github.com/OpenListTeam/OpenList) / [`AlistGo/alist`](https://github.com/AlistGo/alist) (AGPL-3.0 aggregation gateway), [`qjfoidnh/BaiduPCS-Go`](https://github.com/qjfoidnh/BaiduPCS-Go) / [`houtianze/bypy`](https://github.com/houtianze/bypy) (unofficial) | Official tool is the only supported API path. Native Windows is unsupported → run in WSL/Linux/macOS. OpenList remains the option if multi-drive aggregation becomes a real need; unofficial clients are not used. |

Notes that shaped the adapters:

- **rclone has no Baidu Netdisk backend** (the `rclone/rclone` backend list has
  `drive`, `onedrive`, `webdav`, `s3`, … but no `baidu`). Baidu therefore uses
  `bdpan`, not rclone.
- `bdpan upload` defaults to *not* overwriting (a different same-name file is
  stored under a renamed copy) and reports `content_verified=false`; single-file
  overwrite is `--overwrite`, folder upload has no overwrite switch. The adapter
  pre-checks the parent with `bdpan ls --json`, refuses conflicts unless
  approved, and verifies by downloading the result back.
- `lark-cli drive +push` mirrors a local directory; `--delete-remote` requires
  `--yes` and is **never** passed by this module. Overwrite uses
  `--if-exists overwrite` only with approval.
- No single mature project covers local + Feishu + Google Drive + Baidu; the
  thin adapter layer in this repository composes the owning tools instead.

## 4. Destinations

`config/storage/destinations.json` is the only registry (`contentops.storage-destinations/v1`).

| id | Backend | Where it writes | Sensitivity | Cross-border | Setup |
|---|---|---|---|---|---|
| `local` (default) | `local` | The repository deliverables root (`<CONTENTOPS_OUTPUT_ROOT>/deliverables`, or `outputs/`) | `L0`–`L2` | no | None |
| `feishu` | `lark_cli` | Base folder named by `CONTENTOPS_FEISHU_DRIVE_FOLDER`; under it `<target>` (files via `+upload`, directories via `+create-folder`/`+push`) | `L0`–`L1` | no | Install and authenticate `lark-cli`; set the folder token env var |
| `google_drive` | `rclone` | rclone remote `gdrive`, path `X-SuperPlay-ContentOps/deliverables` | `L0`–`L1` | **yes** | Install `rclone`; `rclone config` remote named `gdrive` with your own OAuth client; optionally `CONTENTOPS_RCLONE` |
| `baidu` | `bdpan` | `/apps/bdpan/X-SuperPlay-ContentOps/deliverables/<target>` | `L0`–`L1` | no | Install official `bdpan` CLI ≥3.9.0 and log in via the skill's `login.sh`; on Windows set `"mode": "wsl"` (and optional `"distro"`) |

`CONTENTOPS_STORAGE_CONFIG` can point at a different registry file (tests use
this; operators normally edit the tracked file through a PR).

## 5. Command line

```bash
# Read-only: what destinations exist and are they usable right now?
python scripts/storage_deliver.py destinations

# Plan a delivery. No --apply means dry run: nothing is copied anywhere.
python scripts/storage_deliver.py deliver \
  --source projects/<slug>/06_delivery \
  --destination local \
  --target 2026-12-31/<slug>-delivery \
  --sensitivity L1 \
  --receipt .verify-tmp/storage-delivery.json

# Apply the same delivery.
python scripts/storage_deliver.py deliver \
  --source projects/<slug>/06_delivery \
  --destination local \
  --target 2026-12-31/<slug>-delivery \
  --receipt .verify-tmp/storage-delivery.json \
  --apply

# Re-check an already delivered target against the source manifest.
python scripts/storage_deliver.py verify \
  --source projects/<slug>/06_delivery \
  --destination local \
  --target 2026-12-31/<slug>-delivery
```

`video_deliver.py pack` accepts an optional post-pack step:
`--storage-destination <id> [--storage-target PATH] [--storage-sensitivity L1]
[--storage-apply]`; omitted flags leave existing behaviour unchanged.

Exit codes: `0` for a dry run, a delivered artifact, or a verified target;
`2` for a blocked request or verification mismatch; `1` for a failed transfer.

Flags that widen authority: `--apply` (actually write), `--approve-overwrite`
(replace an existing target), `--authorize-cross-border` (`L2`+ to a
cross-border destination). None of them is implied by the others.

## 6. Receipt

`contentops.storage-delivery/v1` (see `src/contentops/storage/deliver.py`):

- `status`: `DRY_RUN` | `DELIVERED` | `BLOCKED` | `FAILED`.
- `source`: kind, name, file count, bytes, digest (file SHA-256 or directory
  tree SHA-256 over sorted `sha256  relative-path` lines).
- `destination`: id, provider, backend, cross-border, accepted sensitivities.
- `target`: destination-relative path and a logical URI
  (`local://deliverables/...`, `rclone://gdrive/...`,
  `feishu://drive/<base-folder-token>/<target>`,
  `bdpan://apps/bdpan/<path>`). Receipts never contain host absolute paths.
- `transfer`: attempted, performed, overwrite, approvals.
- `verification`: verified, method (`sha256` | `size+count` |
  `readback_sha256`), source/target digest.
- `asset`: the minimal R-16 record; `asset_index_written: false`.
- `production_ready: false`, `publish_authorized: false`, `blockers[]`. The
  `verify` receipt (`contentops.storage-verification/v1`) carries the same two
  false flags.

A receipt records a file name and logical URI, so treat it at the same
sensitivity as the artifact it describes.

## 7. Adapter status and what is not verified

| Backend | Offline verification | Live transfer |
|---|---|---|
| `local` | Unit tests cover dry run, apply, overwrite refusal/approval, directory packages, tamper detection, traversal refusal, policy blocks | Exercised in temporary roots by the tests only |
| `rclone` | Unit tests with an injected runner simulating `lsf/copyto/copy/size/hashsum`; a reported SHA-256 mismatch fails even when size matches; no `sync` is ever issued | `NOT_RUN` — `rclone` is not installed on the authoring host; Google Drive remote unconfirmed |
| `lark_cli` | Unit tests with an injected runner simulating `files list/+create-folder/+upload/+push/+download` | `NOT_RUN` — `lark-cli` is installed but `CONTENTOPS_FEISHU_DRIVE_FOLDER` is unset; no upload was sent |
| `bdpan` | Unit tests with an injected runner simulating `ls/upload/download` | `NOT_RUN` — `bdpan` is not installed; native Windows unsupported, WSL mode untested live |

Deliberate limits: Feishu cloud-native documents are out of scope, so every
hashed object is an uploaded binary file with real bytes. rclone directory
verification is size + count because a portable remote tree digest is not
available. `bdpan` folder overwrite is refused (the CLI has no overwrite switch
for folders). WSL mode converts local paths with `wslpath` and is covered by
unit tests only indirectly.

## 8. What this does not do

- It does not change any production gate; it is a post-pack copy step.
- It does not publish, share, delete or move anything.
- It does not write an asset index database; the receipt's `asset` object is a
  proposal record the Founder can later feed into the AgentGovernance index.
- It does not replace the 3-2-1 encrypted backup (Restic/GPG stays separate).
- It does not claim cloud connectivity until a real `--apply` transfer and a
  read-back verification succeed.
