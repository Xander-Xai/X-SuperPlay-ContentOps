---
translation_of: README.md
language: en
translation_status: synced
---

# X-SuperPlay-ContentOps

[![CI](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](pyproject.toml)
[![Policy: local-first | manual publish only](https://img.shields.io/badge/Policy-Local--First%20%7C%20Manual--Publish--Only-red.svg)](SECURITY.md)

> An evidence-first dual-line content production and operations workflow: shared evidence and gates → 7 graphic platforms / 6 video platforms → human review, manual publication and review receipts.

[简体中文](README.md) | English

> Last verified: 2027-01-03 on branch `feat/597-custom-scene-16x9` (Spec #596, T1 #597): HyperFrames v2 master chain unlocks `1920x1080` (16:9) canvas support and fail-closed project-local `custom_scene` injection (offline tests and 16:9 `hyperframes check` pass; 30s+ live run and human review `NOT_RUN`).
> Last verified: 2027-01-02. The ADR-031 HyperFrames v2 timeline supports revealing two comparison results in one explanatory scene and keeping both visible (#556).
> Last verified: 2027-01-01 on branch `feat/unified-video-master-chain` (ADR-031, Spec #582; T4 #586 / T5 #587): the single full-episode chain is the unified HyperFrames 0.10.84 v2 producer (`make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`; `scripts/render_video_v2.py` calls the same `src/contentops/workflow/video_production.py`), writing `receipts/produce-video.json` (schema `contentops.produce-video/v2`), `qc-report-<slug>.json`, `visual-gate.json` and a pending named `human-review.json`, plus the reference sidecar `assets/captions/default.srt` (the final captions remain the native `hyperframes_captions_track/v1`); narration is per-line subscription TTS (`MiniMaxMPlanProvider`, DNA voice `founder_primary_v1` / `speech-2.8-hd`) or explicit `--narration external-audio --narration-audio <path>`, and ASR is word-level transcription authorized by a human-signed `asr_policy` recorded in `receipts/asr-usage.json`; H3 avatar bookends are retired (`AVATAR_BOOKENDS_RETIRED`); the M5/Easel episode chain, V1, evidence-package and M4.5/demo full-film routes were deleted from code, dedicated tests and the CI manifest per ADR-031; Easel remains only the loopback workbench reference; 197 CI suites enumerated (measured from `config/ci/test-suites.json`; the 203/204/207 figures in older entries below were documentation errors at the time). Post-merge review follow-up PR #589 (branch `fix/582-final-review-20270101`) deleted the residual M5 motion/preflight cluster (`m5_motion_stage.py`, `motion_backend.py`, `m5_preflight.py`, `m5_account_dna.py`, `m5_media_use_stage.py`), made the v2 producer refuse a dirty main checkout before any write (`DirtyCheckoutError` / `DIRTY_MAIN_CHECKOUT`) and fail closed `V2_PRONUNCIATION_UNSUPPORTED` in its prerelease gate on any non-empty `pronunciation` value, and pinned `tts_model` `speech-2.8-hd` with `ADR-031` in `decision_refs` of `config/media/video-master-chain.json` (canonical profile sha256 `8ab90d568054635613f7bfad08e2e578a9239d1d8f60fb799f5abb153e0ceb3c`); the manifest is still 197/197.
> Last verified: 2027-01-01 on branch `feat/video-chain-v2-consolidation` (ADR-030, Issue #579): v2 HyperFrames 0.10.84 master chain and capability pin land via #578/#572; only HyperFrames and Remotion engines are kept (Easel workbench reference only), Manim, Motion Canvas and Huashu engines uninstalled from host and removed from repo; 204 CI suites enumerated.
> Last verified: 2027-01-01 on branch `feat/574-master-chain-capability` (Spec #574, Refs #550 #251): pinned v2 master-chain capability contract `config/media/video-master-chain.json` (HyperFrames `0.10.84` runtime + npm pin checks, `master_chain_profile_sha256` in receipts, `OFF_MAIN_CHAIN_ENGINE` guard); added Native `formula_reveal`/`derivation` templates, camera moves and word-anchor timing, per-scene caption highlight and official safe area; candidate promotion enforces two-pass loudnorm verified by ebur128 (−14±1 LUFS, TP ≤ −1.5 dBTP), yuv420p/BT.709/+faststart/full decode and advisory visual-rhythm metrics, and fixes the W2 `visibility:hidden` caption bug. Local zero-paid 15.1s five-template real smoke passed (0 check errors in 7 domains, −19.9→−14.0 LUFS), recorded in `research/v2-master-chain-capability-smoke-2027-01-01.md`; 30 s+ dual-account formal acceptance remains `NOT_RUN`.
> Last verified: 2026-12-31 on branch `feat/video-chain-v2-consolidation` (base `main` @ `f229bd4b`): ADR-026/027/028 recorded — HyperFrames 0.10.84 is the single episode render line (`src/contentops/workflow/video_v2_compose.py` + `scripts/render_video_v2.py`; Remotion templates are component source only, no `remotion render`; Easel retired from rendering and kept as the native loopback workbench via `scripts/easel_workbench.py`); MiniMax subscription `asr-1.0` with a human-signed policy (`scripts/asr_authorize.py`, `asr_policy.py`) replaces the unconditional `ONLINE_ASR_BLOCKED` and `produce-video` routes through `make_content.py run --mode STRICT`; QUALITY-STANDARD corrected (evidence floor by DNA/content type) plus the `contentops.media.aigc_disclosure` manifest; legacy render entries removed (`render_film.py`, `animation_preview.py`, `build_motion_film.py`, code-animation sample driver/packager/split, `huashu_motion.py` CLI and `media/huashu_motion.py`); 207/207 suites enumerated in `config/ci/test-suites.json`. Offline verification only: the 30 s+ live account run, live renders, platform delivery and provider egress remain `NOT_RUN`. README test baseline updated to 207/207; the Easel boundary bullet notes ADR-026/028.
> Last verified: 2026-12-30 (against `main` @ `fe1e2b81`: PR #553 consolidated `X-SuperPlay-Strategy` into `strategy/`; PR #566 closed the OSS Phase 1/2 offline acceptance gaps and wired the OSS CLIs into `scripts/contentops.py`; this page adds the read-only OSS subcommands and the Phase 2 default-OFF note; offline checks pass with 203/203 test suites enumerated; remote GitHub Actions is `NOT_RUN` pending Billing & plans; real platform delivery, real rendering and publication remain `NOT_RUN`).
> Last verified: 2027-01-01 (against `main` @ `fe1e2b81`: PR #553 consolidated `X-SuperPlay-Strategy` into `strategy/`; PR #566 closed the OSS Phase 1/2 offline acceptance gaps and wired the OSS CLIs into `scripts/contentops.py`; added the deliverable storage destination module (local / Feishu / Google Drive / Baidu, dry-run by default, live cloud transfers `NOT_RUN`); offline checks pass with 204 test suites enumerated; remote GitHub Actions is `NOT_RUN` pending Billing & plans; real platform delivery, real rendering and publication remain `NOT_RUN`).

## Why

Independent publishing from topic to platform-ready output usually lives across browsers, scripts and manual spreadsheets: sources are untraceable, platform specs are remembered rather than checked, drafts blur into publications, and performance data never returns to the next cycle.

ContentOps is a **local-first, auditable** content pipeline:

- **Layer 0 shared evidence** (once per topic) — account DNA → `ContentIntent` → signed pre-copy research (`precopy-research`) → creator grill (`creator-grill`) → copy review (`copy_review`) → fingerprinted receipts.
- **Two production lines**: 7 graphic platforms are shaped, packed and draft-read-back to each platform's spec; video has one unified HyperFrames 0.10.84 v2 chain (`make_content.py check` → `make_content.py run --project <dir> --mode STRICT` → `video_deliver.py pack`; `scripts/render_video_v2.py` calls the same `video_production.py` producer), Remotion is template/component source and an isolated offline clip asset generator only, and Easel remains the loopback workbench reference (ADR-031); technical QC, native visual QC and named human review boundaries are unchanged.
- **Human closure**: everything stops at a draft or a local manual package. A person publishes on the platform, records the real URL, and metrics flow back only from recorded live posts.

## Architecture at a glance

```mermaid
flowchart TB
    EXT["Topic / strategy / factual sources<br/>Content Bundle (status=approved) · read-only evidence"]

    subgraph L0["Layer 0 · Shared evidence and gates (once per topic)"]
        E1["SourceArtifact · ClaimLedger quote checks"]
        E2["Account DNA → ContentIntent → Brief"]
        E3["precopy-research sign-off → creator-grill → copy_review"]
        E1 --> E2 --> E3
    end

    subgraph LG["Graphic line GRAPHIC_TEXT + X (7 platforms)"]
        G1["graphic_brief · platform_audit · delivery_gate · draft_attempts"]
        G2["wechat_article / zhihu / csdn / juejin / toutiao / weibo"]
        G3["x standalone track (MANUAL_ONLY manual package)"]
        G1 --> G2 & G3
    end

    subgraph LV["Video line VIDEO (6 platforms)"]
        V1["make_content.py run → unified v2 producer (video_production.py)"]
        V2["HyperFrames 0.10.84 single timeline · qc_video · visual QC · pending named human review"]
        V3["douyin / shipinhao / xiaohongshu_video / bilibili / kuaishou / youtube"]
        V1 --> V2 --> V3
    end

    subgraph L3["Human gate and operations loop (never auto-publishes)"]
        O1["Human review → manual publish → record the real URL"]
        O2["Metrics intake · offline review → next topic"]
        O1 --> O2
    end

    EXT --> L0
    E3 -->|"copy-to-graphic/v1"| G1
    E3 -->|"copy-to-video/v1"| V1
    G2 & G3 & V3 --> O1
    O2 -.-> E2
```

## 3-minute Quickstart

Requires Python ≥ 3.10 (see [pyproject.toml](pyproject.toml)). Apart from the install commands, every command below runs from the repository root, offline and read-only, and reads no credentials.

### Install

```bash
python -m pip install -r requirements.txt
# or editable install (.[video] .[graphic] .[metrics] .[dev] .[all] are optional extras; no space before the bracket)
python -m pip install -e ".[dev]"
```

`requirements.txt` contains `Pillow`, `PyYAML`, `pyJianYingDraft==0.3.1` and `pytest`; optional dependencies are declared in [pyproject.toml](pyproject.toml).

### Self-check and next step

```bash
python scripts/doctor.py                                            # environment check; exits non-zero when the Easel runtime is missing
python scripts/contentops.py status                                 # offline registry, 7 graphic routes and local health summary
python scripts/contentops.py next --project projects/m5-media-use   # read-only: current stage and the one next command (substitute your projects/<slug>)
python scripts/contentops.py matrix --json                          # read-only platform capability/limit/risk/evidence matrix
python scripts/contentops.py extensions --json                      # 7 Phase 2 default-OFF extension interfaces
python scripts/contentops.py diagnostics --json                     # redacted diagnostic bundle (no network, no writes)
python scripts/contentops.py breakdown --srt <file> --json          # offline 3-tier content breakdown (or --asr-segments <file>)
python scripts/contentops.py handoff-audit --json                   # Easel handoff / AGPL read-only audit
python scripts/contentops.py gzh-readiness --account x-superplay-1024 --content-version v1 --json  # GZH M1 read-only preflight
python scripts/platforms.py check                                   # account and platform registry consistency
python scripts/platform_delivery.py status                          # 7 graphic delivery routes and registry evidence
python scripts/dev_check.py                                         # full local gate before a commit
```

- On a checkout without the pinned Easel runtime, `doctor.py` marks `easel_checkout` as `FAIL` and exits non-zero; follow its remedy, `python scripts/resolve_easel.py --bootstrap`, to install v0.3.0. Every other self-check command on this page was verified on this repository.
- `contentops.py next` only reads project files and receipts: it creates nothing, modifies nothing, never auto-approves, and always reports `production_ready: false` and `publish_authorized: false`.
- The full 0 → 1 five-step loop (install → create a project, research and grill → produce → manual publish backfill → weekly review) is in the [creator getting-started guide](docs/GETTING-STARTED.md); when something fails, start with its [troubleshooting and recovery table](docs/GETTING-STARTED.md) (section 2).

## Platform and capability matrix

> **How to read the two layers**
> - **Registry status** ([platforms.json](config/registry/platforms.json)) reflects only **evidence from a bound public account and a real run**: currently 9 rows, `1 INTEGRATED / 8 PLANNED` (only `x` is `INTEGRATED / MANUAL_ONLY`), with 0 published URLs.
> - **Offline code readiness**: the repository ships platform specs ([graphic-platforms.yaml](config/platforms/graphic-platforms.yaml), [video-platforms.yaml](config/platforms/video-platforms.yaml)), delivery entries and offline tests. `PLANNED` does not mean missing code; it means no real-account draft-readback receipt exists yet.
> - **Live-account evidence**: draft readback, upload, publication and metric import are all `NOT_RUN`. An uploader exit 0 records `UPLOADER_EXIT_0` only; it is not publication.

### Graphic / text (7 platforms)

| Platform | `platform_id` | Registry evidence | Offline code / delivery channel | Key specs |
| --- | --- | --- | --- | --- |
| WeChat Official Account | `wechat_article` | `PLANNED` (`DRAFT_ONLY`) | `gzh_deliver.py` → `wechatpy:draft` (draft readback, no mass send) | Title 64 / 25, `2.35:1` cover, HTML |
| Zhihu | `zhihu` | `PLANNED` (`DRAFT_ONLY`) | `zhihu_deliver.py` → `wechatsync:zhihu` | Title 100 / 60, `16:9` cover, Markdown |
| CSDN | `csdn` | `PLANNED` (`DRAFT_ONLY`) | `csdn_deliver.py` → `wechatsync:csdn` | Title 100 / 60, `16:9` cover, Markdown |
| X | `x` | `INTEGRATED` (`MANUAL_ONLY`) | `x_deliver.py` manual short-post package; X Articles via `wechatsync:x` drafts only | 280 weighted chars (CJK counts as 2); optional `1600×900` + ALT |
| Juejin | `juejin` | Unregistered (`registry_row: false`, `DRAFT_ONLY`) | `juejin_deliver.py` → `playwright:juejin` | Title 100 / 50, `16:9` cover; category and tags required |
| Toutiao | `toutiao` | Unregistered (`registry_row: false`, `DRAFT_ONLY`) | `toutiao_deliver.py` → `wechatsync:toutiao` | Title 30 / 24, `16:9` cover, HTML |
| Weibo | `weibo` | Unregistered (`registry_row: false`, `DRAFT_ONLY`) | `weibo_deliver.py` → `wechatsync:weibo` | Title 32 / 24, `16:9` cover, HTML + companion short post |

> `xiaohongshu_image` is excluded from the graphic line; Xiaohongshu belongs to the video line. `juejin` / `toutiao` / `weibo` are delivery channels, not rows in the 9-row strategy registry, and can never raise a registry status.

### Video (6 platforms)

| Platform | `platform_id` | Registry evidence | Aspect / max duration / max size | Title (hard/soft) | Cover / uploader |
| --- | --- | --- | --- | --- | --- |
| Douyin | `douyin` | `PLANNED` | `9:16` / ≤900s / ≤4000 MB | 55 / 30 | `3:4` required · `sau (douyin)` · needs `douyin_policy_ack` |
| WeChat Channels | `shipinhao` | `PLANNED` | `9:16` / ≤1800s / ≤2000 MB | 22 / 16 | `3:4` required · `sau (tencent)` · only platform with `--draft` |
| Xiaohongshu (video) | `xiaohongshu_video` | `PLANNED` | `9:16` / ≤300s / ≤1000 MB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · rights unresolved (#51) |
| Bilibili | `bilibili` | `PLANNED` | `9:16` / ≤3600s / ≤8000 MB | 80 / 60 | `16:9` · `sau (bilibili)` · `--tid` required; native 16:9 cut unverified |
| Kuaishou | `kuaishou` | Unregistered (`registry_row: false`) | `9:16` / ≤600s / ≤2000 MB | 30 / 24 | `3:4` · `sau (kuaishou)` |
| YouTube | `youtube` | `PLANNED` | `9:16` (Shorts) / ≤180s / ≤12000 MB | 100 / 70 | `16:9` · `sau (youtube)` |

**Offline test baseline (measured 2027-01-01)**: `python scripts/run_ci_tests.py --verify-coverage` → `CI test coverage OK: 197/197 tests/test_*.py suites enumerated in config/ci/test-suites.json`. CI runs on `ubuntu-latest` and `windows-latest`.

## Safety, governance and non-negotiable boundaries

- **Evidence before Claim**: LLM drafts, evidence verifies. A draft receipt or an uploader exit 0 is not publication; only a human-verified, recorded real URL is a published fact.
- **Manual Publish Only**: no production line publishes automatically. Manual short-post packages stop at `AWAITING_MANUAL_PUBLISH`; draft and manual-package receipts carry `published: false` and `publish_authorized: false`, and no branch returns `PUBLISHED`.
- **Paid-Call Fail-Closed**: paid capabilities are subscription-only (`allow_payg: false`), every call passes a billing guard first, one attempt with no automatic retry; paid leases are persisted, and an `AMBIGUOUS` outcome is resolved only by a person, never by a second automatic request.
- **Pinned Easel v0.3.0 (`bb3c8ff`)**: the upstream source is frozen and never modified; per ADR-026/028/031 Easel is retired from the render line and kept only as the native loopback workbench ([easel_workbench.py](scripts/easel_workbench.py)); the former M5 `assemble_easel.py` adapter was deleted in #587 under ADR-031; pinned in [easel.lock.json](runtime/easel.lock.json).
- **Receipt Culture**: every run writes receipts under `projects/<slug>/receipts/`; a technical QC receipt is bound to the measured video SHA-256 and goes stale when the bytes change. No receipt = task not done.
- **Secrets & Host-Path Hygiene**: keys, cookies, tokens and host absolute paths never enter Git; `.env` and `.private/wechat.env` are locally gitignored. `python scripts/check_repo_secrets.py` scans all tracked text files; vulnerability reporting is in [SECURITY.md](SECURITY.md).
- **Fail Closed**: `FAIL` is `FAIL`; no silent downgrade. `SKIPPED` and `NOT_RUN` are never promoted to `PASS`.
- **OSS capability interfaces (default-OFF for high-risk)**: the six Phase 1 read-only capabilities (platform matrix, dual-draft view, redacted diagnostic bundle, offline 3-tier content breakdown, GZH M1 readiness preflight, Easel handoff/AGPL audit) are inspectable offline; the 7 Phase 2 extension interfaces (`readonly_mcp_write`, `auto_publish`, `multipost_bridge`, `online_scraper`, `auto_reply`, `proxy_fingerprint`, `outbound_alerts`) all have `default_enabled=false` and require a named, scoped, unexpired `ExtensionApproval`; approving a design never enables them, and live actions remain `NOT_RUN`. See [OSS capability interfaces](docs/OSS-CAPABILITY-INTERFACES.md).

## Documentation map, troubleshooting and contributing

| Topic | Document |
| --- | --- |
| Creator 0 → 1 five-step loop and recovery | [GETTING-STARTED.md](docs/GETTING-STARTED.md) |
| Executable commands and runbook | [RUNBOOK.md](docs/RUNBOOK.md) |
| System boundaries and component diagram | [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| What runs today and acceptance boundaries | [CURRENT-STATE.md](docs/CURRENT-STATE.md) |
| Platform delivery contract (M1–M6) | [SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) |
| Per-platform status and blockers | [PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) |
| Graphic + video dual-line matrix | [DUAL-LINE-PLATFORM-MATRIX.md](docs/DUAL-LINE-PLATFORM-MATRIX.md) |
| Glossary | [GLOSSARY.md](docs/GLOSSARY.md) |
| Documentation freshness rules | [DOC-SYNC.md](docs/DOC-SYNC.md) |
| Full documentation index | [INDEX.md](docs/INDEX.md) |
| Security policy | [SECURITY.md](SECURITY.md) |
| Contributing guide | [CONTRIBUTING.md](CONTRIBUTING.md) |
| License | [LICENSE](LICENSE) (Apache 2.0) |

**Troubleshooting entry point**: there is no standalone `TROUBLESHOOTING.md`. Recovery steps for stale research/copy/QC (`STALE`), `UNKNOWN` draft attempts, `AMBIGUOUS` paid leases, account mismatch and `SKIPPED` ASR backchecks live in [section 2 of the creator getting-started guide](docs/GETTING-STARTED.md); account-scoped notes are in [TOUTIAO-1024-DELIVERY.md](docs/TOUTIAO-1024-DELIVERY.md).

**Contributing**: `main` is protected and accepts only PRs from issue-scoped branches; run `python scripts/dev_check.py` before committing. Workflow, branch naming and commit format are in [CONTRIBUTING.md](CONTRIBUTING.md).
