# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> Every time Claude Code enters this repository, it must follow this protocol before making changes.

## Startup Protocol

Before any task, always run:

```bash
git status
git branch --show-current
git fetch --all --prune
```

Then read, in order:
1. `AGENTS.md` — core rules (including consolidated `strategy/` entrypoints & sustainable-creation reminder)
2. `docs/INDEX.md` — what canonical docs exist (including `strategy/` positioning, accounts, and X SOP V2.0-R1)
3. `docs/CURRENT-STATE.md` — what actually runs today
4. `docs/DEVELOPMENT-STANDARD.md` — how to work here
5. `docs/FILE-PLACEMENT-POLICY.md` — where files belong
6. When a task touches positioning, accounts, platforms, or X operations: `strategy/01-Strategy/Sustainable-Creation-and-Platform-Compliance-20261113.md` and `strategy/README.md`.

Then read the relevant GitHub Issue and PR.

**Video workflow development:** Read the [approved six-column production plan](docs/VIDEO-EDITORIAL-PRODUCTION-PLAN.md) before scoping video workflow changes. Use [CURRENT-STATE](docs/CURRENT-STATE.md) for executable routes and acceptance status.

**Motion authoring, only when needed:** For editing a timed motion composition, selecting motion cues, or tuning subtitles against picture, read one matching local creative reference through `skill_route.py --authoring`: [HyperFrames timeline](docs/MOTION-AUTHORING-HYPERFRAMES.md) or [Remotion React clips](docs/MOTION-AUTHORING-REMOTION.md). For statics, unrelated coding, or just running an already authored render, do not pull authoring references. This is a file fallback and does not probe host discovery or change any renderer, approval, rights or provider gates.

## X interaction routing

When the user supplies an X post, screenshot, link context, search-result excerpt, candidate batch, or replies/notifications they received, and asks to judge, screen, rank or reply, load `skills/x-organic-growth-operator/SKILL.md` and `skills/x-organic-growth-operator/references/interaction-v1.md`, then follow their intent routing (single post, screenshot/batch screening, received-reply triage, reply drafting, topic/learning extraction, periodic review, relationship judgment). Natural-language review requests route the same way: extracting original topics from exchanges → Interaction V1 §C6/§C7 plus Editorial Ops/USER_TOPIC (candidate topics and questions, not a full rewards main post); reviewing the last seven days → the existing private records and the descriptive 7-day review (docs/X-LOCAL-LEARNING-LOOP.md §6 + §C7; §D only for the controlled experiment), with `unknown` / `INSUFFICIENT_DATA` when data is missing and `INCONCLUSIVE` for a controlled §D review; whether a conversation should continue → §C4; which users are worth long-term exchange → §C6 with no CRM or profile database; what is worth learning from the discussions → §C6/§C7. Keep ordinary comment requests concise and do not force learning or relationship analysis. Output `REPLY_DRAFT` / `OBSERVE` / `SKIP`; one natural same-language draft only for `REPLY_DRAFT`; keep ordinary single-post answers concise and show reasoning only for explicit screening or batches; mark unseen data `unknown`. Received replies, own-post comments, multi-turn threads and notifications follow Interaction V1 §C: identify the scenario first, give one advisory action per item, and suggest like/follow/block only as human actions. `skills/x-high-engagement-copywriter/SKILL.md` writes only the selected reply. A supplied URL is a reference, not permission to open X. Unrelated tasks must not use this route. Full contract: `AGENTS.md` §"X interaction entry".

**Private-record and host-memory boundary:** Do not print private operating-record paths, other host-local absolute paths (such as plan-file locations), or private directory contents in replies; use `<PRIVATE_ROOT>` or a logical description. Do not create or modify host/project memory unless the user explicitly requests a memory update. A repository audit, test session or remembered plan is not evidence of actual X activity. These are guidance, not host-enforced isolation.

**X experience and metrics:** For explicit requests to save/recall an X writing mechanism or review post data/choose the next experiment variable, use the learning route in [AGENTS.md](AGENTS.md#x-interaction-entry-2026-12-10) and [the local X manual](docs/X-LOCAL-LEARNING-LOOP.md). Do not silently turn a one-post analysis or ordinary reply into ledger work.

## Commands

Windows-first repo; all commands run from the repository root with the system Python (no virtualenv required). Core dependencies (Pillow, PyYAML, `pyJianYingDraft==0.3.1`, pytest) are declared in `pyproject.toml` and `requirements.txt`; optional track extras (`video`, `graphic`, `metrics`, `dev`, `all`) are declared in `pyproject.toml`.

```bash
# Environment
python -m pip install -r requirements.txt        # only if the declared deps are missing
python scripts/doctor.py [--json]
# Easel v0.3.0 loopback workbench reference pin (ADR-028; not the episode renderer)
python scripts/verify_easel_runtime.py --resolve-tag
python scripts/resolve_easel.py --bootstrap   # or --offline

# Unified developer gate (full gate for PR preparation; see risk-based policy below)
python scripts/dev_check.py
python scripts/dev_check.py --quick           # skip repo policy check

# Production pipeline
python scripts/new_project.py --slug my-video --title "My Video"
python scripts/make_content.py check --project projects/my-video
python scripts/make_content.py run --project projects/my-video --mode STRICT
python scripts/render_video_v2.py --project projects/my-video --preview   # diagnostic only; work/ + preview receipts only; never final/
python scripts/qc_video.py projects/my-video

# Discovery / media-use (read-only unless a subcommand says otherwise)
python scripts/skill_route.py --doctor
python scripts/skill_route.py --resolve media-use
python scripts/media_use_adapter.py status
python scripts/media_use_runtime.py verify --lock <path>
python scripts/check_skill_references.py   # installed skills vs code on this branch

# Tests
python scripts/test_basic.py
python tests/test_video_transaction_and_qc.py  # one suite
```

`python scripts/dev_check.py` runs 13 checks: repo policy → repo-wide secret/path check (`check_repo_secrets.py`) → untracked projects → subprocess policy → skill references → docs check → i18n check → `strategy_sync` → doc freshness → branch registry → governance ledger → `test_basic.py` → `git diff --check`. Each check is labelled `repo` or `host_specific`; host/environment-blocked parts print as SKIP and are never counted as passes. CI additionally runs `check_receipt_secrets.py` (diff-relative against the base) and every `tests/test_*.py` suite enumerated in `config/ci/test-suites.json`.

# Verification policy

Use the minimum sufficient, risk-based verification in `docs/TEST-PLAN.md` (L0–L3). Analyze the affected behavior first; do not run an unsupported full test matrix or repeat an unchanged passing command. Report unrun checks honestly. `doctor.py` is for environment/runtime/install/deployment changes; `qc_video.py` is for actual video artifact or QC behavior; `test_basic.py` is for relevant script entry/basic behavior. Run the complete `python scripts/dev_check.py` once when preparing a PR, not after every small change. Its `--quick` mode skips only repository policy (12 checks still run): repo secrets, untracked projects, subprocess policy, skill references, docs, i18n, `strategy_sync`, doc freshness, branch registry, governance ledger, `test_basic.py`, and `git diff --check`; it is not a targeted-test mode. Preserve required checks by risk level and all CI/security gates.

### Testing

Most suites under `tests/test_*.py` are standalone scripts run directly as `python tests/test_<name>.py` (typically a `TESTS` list with `main()`, or `unittest.main()`); run the directly relevant suite that way. There is no per-function selector — run the suite as a whole when applicable. A small minority — those with `mode: "pytest"` in `config/ci/test-suites.json` — are pytest-collected via `python -m pytest`; check the manifest for the exact mode of each suite rather than relying on a fixed count that drifts as suites are added.

Every suite is enumerated explicitly in `config/ci/test-suites.json`, which `.github/workflows/ci.yml` executes through `scripts/run_ci_tests.py --verify-coverage`. **Adding `tests/test_x.py` without adding a manifest entry means it never runs**, and a green CI run is then not evidence. `check_repo_policy.py` fails when a suite is not registered in the manifest.

CI installs the dependencies declared in `requirements.txt` (Pillow, PyYAML, `pyJianYingDraft==0.3.1`, pytest) plus ffmpeg; everything else is stdlib. Some suites SKIP when ffmpeg, Pillow, PyYAML, `pyJianYingDraft`, the media-use runtime, or gitignored artifacts are absent — a green run can hide skipped coverage, so check the reported availability line rather than assuming it passed.

## Architecture

### Two-layer code split

- `scripts/` — CLI entry points and ops only (pipelines, QC, gates, verifiers).
- `src/contentops/` — business logic, imported as a package by adding `<repo>/src` to `sys.path`. Put provider code, billing/quality gates, contracts, and evidence logic here, never in `scripts/`.

Key package boundaries:

| Package | Owns |
|---|---|
| `src/contentops/evidence/` | `SourceArtifact`, `ClaimLedger` — permission-aware evidence and quote-verified claims |
| `src/contentops/media/` | provider contracts, billing guards, capability registry, media envelope/validation/transform, asset planner, quality gate, QC canonicalization, rights gate, `media_use_adapter` |
| `src/contentops/skills/` | skill authorization, execution grants and the execution gate |
| `src/contentops/golden/` | Golden identity, evidence locks, review and A/B variants |
| `src/contentops/platforms/`, `routing/`, `workflow/`, `quality/`, `script/`, `hotspots/`, `optimization/` | platform adapters and pipeline policy |

### Production chain

Single unified master episode chain — **live** (ADR-031: the HyperFrames 0.10.84 v2 chain is the only full-episode route; legacy M5/Easel/V1/evidence-package modules were deleted in #587):

```
approved copy + script/script.json + script/master.md + account DNA (project.yaml account_slug)
  -> pre-render gates (production-intent with avatar_intro/outro="no", precopy_research, creator_grill, copy_review APPROVED)
  -> per-line subscription TTS via MiniMaxMPlanProvider + BillingGuard (DNA voice/model) or explicit narration audio
  -> exact measured line durations set scene slots (audio-first)
  -> policy-authorized asr-1.0 word timestamps (asr_policy + transcribe_authorized + usage ledger)
  -> DNA palette/caption_style + visual_route evidence_need fail-closed + storyboard provenance
  -> HyperFrames 0.10.84 check -> single-timeline render -> two-pass loudnorm + ebur128 + delivery gates
  -> m5_transaction.production project lock -> atomic final/<slug>.mp4 promotion
  -> canonical qc_video + visual QC + pending human-review package -> named human review -> video_deliver pack
```

`scripts/make_content.py run --mode STRICT` (official governed entry) and `scripts/render_video_v2.py` (direct v2 CLI) both call the same unified v2 producer (`src/contentops/workflow/video_production.py` over `video_v2_compose.py`) and write the same receipts (`receipts/produce-video.json` schema `contentops.produce-video/v2`, `qc-report-<slug>.json`, `visual-gate.json`, pending `human-review.json`). `--preview` writes only under `work/` (e.g. `work/v2-preview/<slug>.mp4`) plus its preview receipts under `receipts/` (`compose-v2-preview.json`, `compose-v2-check.json`, and the CLI's `render-v2-cli.json`) and never `final/`. Remotion is template/component source (and an isolated clip asset generator only); `remotion render` is never the episode compositor. Retired engines (Huashu Art Motion, Huashu Motion, Manim, Motion Canvas) are uninstalled and removed (ADR-030); never reinstall or invoke them.

Easel v0.3.0 is retained ONLY as the loopback native workbench reference (`scripts/easel_workbench.py`, ADR-028) and its pin verification (`scripts/resolve_easel.py`, `scripts/verify_easel_runtime.py`). It is NOT a master-chain composer and is never part of episode production.

### Pinned upstream

- HyperFrames `0.10.84` is the sole episode renderer (ADR-026/029/031): `config/media/video-master-chain.json`, `runtime/hyperframes.lock.json` and `extensions/hyperframes-composer/package-lock.json` pin it; `src/contentops/media/hyperframes_runtime.py` is the only source of the version and local CLI path, and `src/contentops/media/hyperframes_render.py` is the controlled adapter.
- `.runtime/easel-v030/` (Easel v0.3.0, commit `bb3c8ff`) is a frozen, gitignored, **read-only workbench reference runtime** (ADR-028), not the master-chain renderer; `.runtime/easel/` is the v0.2.1 rollback tree.
- `runtime/easel-pins.json` is the single source of truth (active engine, commit and tree digest); `runtime/easel.lock.json` is its projection. `scripts/resolve_easel.py` resolves it and `scripts/verify_easel_runtime.py` verifies blob hashes.
- Legacy M5/Easel/V1/evidence-package episode modules were deleted in #587 (ADR-031); do not recreate or re-add callers to them.

### media-use and skill routing

- `src/contentops/media/media_use_adapter.py` is the only module that knows the HyperFrames `media-use` skill exists. Never copy the skill into this repo.
- Execution requires a trusted host lock that names the approved baseline (`runtime/media-use-runtime-baseline.json`) by digest and matches every byte. A clean checkout is `BLOCKED / MISSING_RUNTIME` by design.
- `scripts/skill_route.py` + `runtime/skill-registry.json` are discovery/routing only. Every resolution carries `execution_authorized: false`. The deleted legacy M5 pipeline no longer exists and the unified v2 producer does not import the router.
- The content router is merged on `main` (#114/#118). The five `x-superplay-*` content skills are installed in the shared store but are **not declared** in `runtime/skill-registry.json`, so resolution returns `UNKNOWN_SKILL`. `runtime/content-skill-status.json` records the paths those skills name that this checkout does not carry; `scripts/check_skill_references.py` fails when that record stops matching reality (including when the host shared skill store has newer references than the record).

## Invariants

These require reading multiple files to learn and are enforced in code or tests:

1. **One verdict per artifact.** `production_ready` stays `false` and `human_review` stays pending until a human writes the review receipt. A preview/diagnostic render can never report production-ready.
2. **Receipts are the unit of done.** Every run writes `projects/<slug>/receipts/`. Committed QC receipts go through `contentops.qc_canonical` (logical `project://`/`repo://` paths, explicit `currency` and `graded_target`). Never commit absolute host paths in manifests or receipts.
3. **One manifest, one timeline.** `assets` is the inventory; `timeline` selects exactly one `active_asset_id` per placement. Composition reads the timeline — iterating the inventory is the historical duplicate-shot defect.
4. **Generated media is never evidence.** Provider output is `generated=true`, `evidence_capable=false`; any claim-bearing role raises `GeneratedAssetEvidenceError`.
5. **Fail closed on providers.** Subscription billing only, `allow_payg: false`, `billing_guard` before every call, one attempt with no retry, fingerprint-based cache reuse. Quota is reported as an observed delta, never converted into a price.
6. **media-use defaults closed.** No network, no paid provider, no cross-project reuse, no automatic publication, and no licence approval. The runtime lock proves *what executed*, not where an asset came from.
7. **Gitignore exceptions are exact paths.** The media/evidence exceptions (six screenshots, two voice fixtures, two M5 sample files) are asserted by tests. Do not broaden an exception, negate a directory, or unignore a new binary.
8. **Committed media stays out of Git** unless an exact-path exception and a tracked receipt already exist.

## Never

- Do not work directly on `main`
- Do not create random root files
- Do not invent provider capabilities without a capability spike
- Do not modify `.runtime/easel/` (or the local `Easel/` clone)
- Do not commit local/private provider research (`docs/ai-provider-selection.md`, `.verify-tmp/`, `.private/`, `assert/`, `vendor/`, etc.)
- Do not add a dependency without answering: why is stdlib insufficient?
- Do not skip tests required by the change's risk level in `docs/TEST-PLAN.md`; report unrun checks honestly, and do not add a suite without registering it in `config/ci/test-suites.json`.
- Do not mark human review as approved automatically
- Do not create files outside of their canonical directory (see `docs/FILE-PLACEMENT-POLICY.md`)

## Before Creating a File

Answer these first:
1. What owns this information?
2. What directory does policy assign it to?
3. Is it canonical / research / generated / runtime / test?
4. Does an existing file already own this fact?

If you do not know: **do not create the file**. Read `docs/FILE-PLACEMENT-POLICY.md` first.

Also record: `docs/CURRENT-STATE.md` claims only verified facts; `research/` and `research/archive/` require their YAML front matter.

## Branch Strategy

- `main` — canonical default branch, never pushed to directly
- Protected: required checks `Tests (ubuntu-latest)`, `Tests (windows-latest)`, `Repo policy checks`; PR required; no force push; linear history
- Short-lived issue-scoped branches: `feat/<issue>-...`, `fix/<issue>-...`, `test/<issue>-...`, `docs/<issue>-...`, `chore/<issue>-...`, `refactor/<issue>-...`
- All changes go through PR → squash merge → branch deleted
- Feature branches run CI on push (`feat/**`, `fix/**`, `chore/**`, `security/**`, `docs/**`, `ci/**`) or via `gh workflow run ci.yml --ref <branch>`

## Extension Priority (Easel workbench reference only)

Applies to the retained Easel v0.3.0 loopback workbench (ADR-028), not to episode production: episode composition is the HyperFrames 0.10.84 master chain (ADR-031).

```
ADAPTER > EXTENSION > CUSTOM SKILL > UPSTREAM PATCH > FORK
```

Fork is last resort. No upstream modification without patch + tests + ADR.

## MiniMax Boundary

- `billing_mode: subscription`
- `allow_payg: false`
- Capability spike required before any implementation
- `MANUAL_ONLY`, `DOCUMENTED_BUT_NOT_TESTED` are valid, honest statuses
- Provider endpoint URLs, pricing, and business strategy stay local-only

## Bilingual Documentation Policy

Tier-1 docs require both English and Chinese versions:

- Modifying a Tier-1 English doc requires updating the zh-CN mirror in the same PR.
- Modifying a zh-CN mirror to change facts (not pure translation) requires updating the English canonical too.
- zh-CN mirrors must include YAML front matter: `translation_of`, `language: zh-CN`, `translation_status: synced`.
- Run `python scripts/check_i18n.py` when bilingual documentation changes and as part of the full PR gate; structural consistency is not a per-commit requirement for unrelated changes.
- Machine checks structural synchronization, not translation quality.

## Windows Subprocess Policy

- Background subprocesses (ffmpeg, ffprobe, helper Python) MUST use `scripts/process_utils.py` with hidden window.
- Interactive subprocesses (gh auth login, OAuth, manual debug) MUST stay visible.
- Never use `shell=True` for background subprocesses.
- Debug override: set `CONTENTOPS_SHOW_SUBPROCESS_WINDOWS=1` to force visible windows.
- Hidden windows do NOT hide errors: stdout/stderr/returncode must always be captured.
- `python scripts/check_subprocess_policy.py` enforces this and runs in both the local gate and CI.

## Receipt Culture

Every VIDEO run produces receipts under `projects/<slug>/receipts/` (`produce-video.json` schema `contentops.produce-video/v2`, `compose-v2.json`, `qc-report-<slug>.json`, `visual-gate.json`, `human-review.json` when completed) through the unified HyperFrames v2 producer. No receipt = task not done.

## Commit Format

```
feat:
fix:
test:
docs:
refactor:
chore:
research:
```

Always include `Refs #N` or `Closes #N`.

## Agent skills

### Issue tracker

Issues and specs live as GitHub issues in `Xander-Xai/X-SuperPlay-ContentOps` via `gh`; this is the single task authority (#251 epic + child issues). See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`) sit alongside the existing `priority:*`, `track:*`, `area:*` labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `docs/GLOSSARY.md` + `docs/adr/`, with `docs/CURRENT-STATE.md`, `docs/DEVELOPMENT-STANDARD.md` and `AGENTS.md` as canonical. See `docs/agents/domain.md`.
