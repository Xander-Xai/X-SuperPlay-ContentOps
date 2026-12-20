# X-SuperPlay-ContentOps

> Evidence-first, platform-by-platform self-media automation runtime: from topic intake, evidence-grounded writing, and visual generation to deterministic rendering, draft readback, and Bot-operated workflows.

[简体中文](README.md) | English

> Last verified: 2026-12-20

---

## Why ContentOps

Multi-platform self-media automation usually fails at one of two extremes: manual copy-paste firefighting, or prompt-only generation that breaks layout, leaves local dead image links, drifts off-topic, and skips verification.

`X-SuperPlay-ContentOps` turns **real engineering and business work** into **traceable, acceptance-ready** multi-platform assets with progressive automation levels. The authoritative architecture, rollout roadmap, and frozen exit gates live in [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md).

### Automation Maturity Model (L0–L3)

| Level | Name | Definition |
|---|---|---|
| **L0** | Manual | Ad-hoc scripts, manual layout and image handling |
| **L1** | Automated Draft | Single command from brief validation, theme rendering, cover and CDN upload to draft creation and server readback; human clicks Publish |
| **L2** | Bot-Operated Queue | Orca platform Bot runs L1 on trigger/schedule and submits finished drafts to a human review queue (`Needs you`) |
| **L3** | Authorized Autonomous Ops | Enabled per platform only after >= 14 days of stable L2 runs, official API/ToS compliance, and explicit owner grant, closing the loop with metrics readback |

---

## Platform Rollout Matrix (Graphic First, Then Video)

| Milestone | Platform | Account Mapping | Canonical Entrypoint | Channel | Current Status |
|---|---|---|---|---|---|
| **M1** | WeChat Official Account (`wechat_article`) | `x-superplay-future-intelligence` (Build) | `scripts/gzh_deliver.py` | `wechatpy:draft` (API, slot `WECHAT_1_*`) | **L1 Verified** (CDN upload, `draft/get` readback, Editorial×Swiss cover) |
| **M1** | WeChat Official Account (`wechat_article`) | `x-superplay-1024` (Explore) | `scripts/gzh_deliver.py` | `preview.html` 1-click copy / reserved `WECHAT_2_*` | **L1 Preview** (API awaiting WeChat real-name verification to enable `AppSecret`) |
| **M2** | X (`x`) | `x-superplay-1024` (zh) / `x-superplay-future-intelligence` (en) | `scripts/x_deliver.py` | `MANUAL_PACKAGE` | **L1 Candidate** (280 weighted chars + `1600×900` Codex visual) |
| **M3** | Zhihu / CSDN / Juejin / Toutiao / Weibo | Per-platform mapping | `scripts/wechatsync_browser.py` + `scripts/graphic_deliver.py` | `wechatsync` isolated browser bridge | **L0 Blocked** (needs one-time QR login persistence and removal of `PLATFORM_PLACEHOLDER` fixtures) |
| **M4** | Douyin / Bilibili / Xiaohongshu Video / Channels / YouTube | Dual-account fork | `scripts/make_content.py` + `scripts/video_deliver.py` | Easel v0.3.0 / `qc_video.py` | **L0 Planned** (video lane only; Xiaohongshu graphic workflow is excluded) |
| **M5** | Bot Ops & Metrics Loop | All platforms | Orca Bot + `orca automations` + `*_metrics.py` | Scheduled runs / metric readback | **L0 Planned** (attached after each platform reaches L1) |

> Live runtime facts and historical snapshots live in [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md). Open work lives in GitHub [Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) and [Pull Requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls).

---

## System Architecture (5-Layer Converged Pipeline)

```text
L1 Intake & DNA-Bound Brief  scripts/gzh_brief.py | scripts/content_route.py | config/accounts/*.json
        │                    locks topic / account_slug / pillar / audience / forbidden / cover_hook
        ▼
L2 Evidence & Copy           x-superplay-copy-orchestrator + shuorenhua + scripts/copy_quality.py
        │                    grounded article.md / post draft (no fabricated claims)
        ▼
L3 Visual & Cover            scripts/codex_imagegen.py (Codex image_generation: xiaohei / x-1600x900)
        │                    src/contentops/graphic/wechat_theme.py (Editorial×Swiss 1800×766 + 1:1 safe zone)
        ▼
L4 Deterministic Delivery    WeChat: scripts/gzh_deliver.py
        │                    X:      scripts/x_deliver.py
        │                    Browser-bridge graphic: scripts/graphic_deliver.py + scripts/wechatsync_browser.py
        │                    Video:  scripts/make_content.py + scripts/qc_video.py + scripts/video_deliver.py
        ▼
L5 Probe, Readback & Ops     wechat_draft.py probe / draft/get | *_metrics.py | Orca Bot & Automations
```

---

## Quick Start (Golden Paths)

### 1. Environment Check & Local Gate

```powershell
python scripts/doctor.py
python scripts/dev_check.py
```

### 2. WeChat Official Account (`M1`, Canonical Pipeline)

```powershell
# 1) Bind Account DNA and cover conflict hook into brief.json
python scripts/gzh_brief.py `
  --account x-superplay-future-intelligence `
  --topic "Muse multi-platform self-media ops" `
  --pillar "AI Engineering Breakdown" `
  --title "Operating Multi-Platform Media with Muse: 4-Layer Pipeline" `
  --cover-hook "Don't treat Prompt`nas a pipeline" `
  --cover-subtitle "Muse 4-layer delivery gates" `
  --out <project>\brief.json

# 2) Generate hand-drawn illustrations via Codex subscription image_generation (optional)
python scripts/codex_imagegen.py --style xiaohei --prompt "..." --out <project>\assets\fig1.png

# 3) Render inline HTML, 1800×766 cover, validate, probe, upload CDN images, draft and read back
python scripts/gzh_deliver.py --project <project> --regen-cover --env <wechat.env> --execute
```

Omit `--execute` to generate only local `article.html`, `assets/cover-235.png`, and one-click copy `preview.html` (used for `x-superplay-1024` preview while real-name verification is pending).

### 3. X Dual-Account (`M2`)

```powershell
python scripts/x_deliver.py --help
```

### 4. Gated Video Production (`M4`)

```powershell
python scripts/new_project.py --slug my-video --title "My Video"
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/qc_video.py projects/my-video
```

---

## Safety, Quality & Cost Guardrails

1. **Draft-First**: Delivery stops at packs or platform drafts by default; no unauthorized mass-send or auto-publish path exists outside explicit L3 operator grants.
2. **Fail-Closed Gates**: Missing evidence, missing inline images, invalid HTML, unwhitelisted egress IPs (`40164`), or unapproved bundles refuse before side effects.
3. **Readback Verification**: WeChat runs `draft/get` after `draft/add` (normalizing server-side `data-src` / CDN rewrites); exit code `0` alone is never treated as delivery proof.
4. **Credential & Billing Isolation**: `.env`, credentials, browser sessions, and private analytics never enter Git. Paid calls stay guarded by subscription-only `paid_lease` controls; Codex imagegen runs through `scripts/process_utils.py::hidden_run`.

---

## Repository Layout & Authoritative Docs

| Path | Responsibility |
|---|---|
| `src/contentops/` | Core runtime modules (`evidence/`, `content_kernel/`, `routing/`, `graphic/`, `platforms/`, `media/`, `easel/`, `workflow/`, `publish/`) |
| `scripts/` | Canonical CLI entry points and `check_*` governance scripts (subprocesses go through `process_utils.py`) |
| `config/` | Account DNA (`config/accounts/`), platform specs (`config/platforms/`), registry and governance ledgers (`config/governance/`) |
| `tests/` | Standalone `test_*.py` suites (every suite must be wired by name in `.github/workflows/ci.yml`) |
| `docs/` | Architecture, Specs, status, runbooks, and ADRs |

**Authoritative docs:**

- [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — **End-to-end automation Spec (L0–L3, 5-layer architecture, frozen exit gates)**
- [docs/INDEX.md](docs/INDEX.md) — Documentation hub
- [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) — Verified current state (single status source)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — System boundaries and component diagram
- [docs/RUNBOOK.md](docs/RUNBOOK.md) — Executable command manual
- [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) — Quality gate standards
- [docs/TEST-PLAN.md](docs/TEST-PLAN.md) — Test strategy and CI coverage
- [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) — Per-platform integration status
- [docs/DOC-SYNC.md](docs/DOC-SYNC.md) — Documentation freshness contract
- [AGENTS.md](AGENTS.md) / [CLAUDE.md](CLAUDE.md) — Multi-agent execution discipline

---

## Engineering Governance & Contributing

- **Mainline-First & Worktree Isolation**: Changes land via PR to protected `main` (required checks: `Tests (ubuntu-latest)`, `Tests (windows-latest)`, `Repo policy checks`). Parallel sessions/agents must use separate worktrees instead of sharing one checkout.
- **Full Local Gate**: Run `python scripts/dev_check.py` before opening a PR (repo policy, untracked projects, subprocess policy, skill references, docs, i18n, doc freshness, branch registry, governance ledger, basic tests, whitespace).
- **Pinned Engine (Easel)**: Single production video engine is `ZJU-REAL/Easel` **v0.3.0** (commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`, `.runtime/easel-v030/`, single source `runtime/easel-pins.json`). See [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md).
- **Contributing & Security**: See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
