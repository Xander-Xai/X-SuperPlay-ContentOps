# X-SuperPlay-ContentOps

> Evidence-first, platform-by-platform self-media automation runtime: from topic intake, evidence-grounded writing, and visual generation to deterministic rendering, draft readback, and Bot-operated workflows.

[简体中文](README.md) | English

> Last verified: 2026-12-20

---

## Why ContentOps

Multi-platform self-media automation usually fails at one of two extremes: manual copy-paste firefighting, or prompt-only generation that breaks layout, leaves local dead image links, drifts off-topic, and skips verification.

`X-SuperPlay-ContentOps` turns **real engineering and business work** into **traceable, acceptance-ready** multi-platform assets with progressive automation levels. The authoritative architecture, rollout roadmap, and frozen exit gates live in [docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md).

The first graphic delivery pass covers WeChat Official Accounts, X, Zhihu, CSDN, Juejin, Toutiao and Weibo. The [acceptance spec](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md#40-首轮图文验证) defines the account matrix and evidence for local previews, manual packages and verified platform drafts. See [CURRENT-STATE.md](docs/CURRENT-STATE.md) for recorded runtime evidence. Publication remains manual under the current repository policy.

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

### 1. Inventory and offline checks

```powershell
python scripts/platform_delivery.py list
python scripts/platform_delivery.py self-test
python scripts/dev_check.py
```

### 2. Produce an approved project and validate the platform handoff

Follow the [research approval](docs/PRECOPY-RESEARCH.md) and [runbook](docs/RUNBOOK.md) to prepare real evidence and reviewed content. Point each command at an existing project. The WeChat command renders a local preview, and the X command writes the reviewed manual package locally.

```powershell
python scripts/gzh_deliver.py --project "$project" --regen-cover
python scripts/x_deliver.py --project "$xProject" --id "$contentId" --execute
```

Follow the acceptance spec for authorized external draft writes and readback.

### 4. Gated Video Production (`M4`)

```powershell
python scripts/new_project.py --slug my-video --title "My Video"
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/qc_video.py projects/my-video
```

---

## Safety, Quality & Cost Guardrails

1. **Draft-First**: Delivery ends with a package or platform draft. Publication requires a human operator.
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
