# File Placement Policy

[English](FILE-PLACEMENT-POLICY.md) | [简体中文](FILE-PLACEMENT-POLICY.zh-CN.md)

> Where each type of file belongs. Binding for humans and Claude Code.

## ROOT Directory

Allowed long-lived entry points only:

```
README.md           # required entry point
AGENTS.md          # AI agent rules
CLAUDE.md          # Claude Code instructions
CONTRIBUTING.md    # contribution guide
SECURITY.md        # security policy
CODE_OF_CONDUCT.md # (if applicable)
LICENSE             # only after Founder decision
.env.example        # template for local config
.gitignore          # Git ignore rules
.gitattributes      # line ending rules
.editorconfig       # editor rules
```

Forbidden in ROOT:
```
analysis.md notes.md report-final.md final-v2.md
claude-output.md tmp.md TODO.md CHANGELOG-old.md
*.tmp *.log *.bak credentials.txt secrets.md
```

## docs/

Canonical product documentation only:

```
docs/
├── INDEX.md              # navigation hub
├── CURRENT-STATE.md     # what runs today (verified facts)
├── ARCHITECTURE.md       # system boundaries
├── PRD.md               # product requirements
├── RUNBOOK.md          # executable commands
├── DEVELOPMENT-STANDARD.md # development rules
├── QUALITY-STANDARD.md  # quality gates
├── TEST-PLAN.md         # test strategy
├── UPSTREAM-EASEL.md   # Easel pin policy
├── SOURCE-ARTIFACT-CONTRACT.md
├── MEDIA-PROVIDER-CONTRACT.md
├── CROSS-REPO-INTEGRATION.md
├── adr/                # architecture decision records
│   └── ADR-*.md
└── AUDIT-REPORT.md     # repository audit (historical)
```

Every file in `docs/` must appear in `docs/INDEX.md`.

## research/

Non-canonical investigation, spikes, experiments. Each file must have:

```yaml
status: experiment
canonical: false
issue: "#N"
date: YYYY-MM-DD
```

## research/archive/

Superseded historical material only. Each file must have:

```yaml
status: superseded
superseded_by: <path>
historical_context: <brief note>
```

## skills/

Repository-owned skill instructions and their supporting references and templates
live under `skills/<name>/`. Third-party vendor material, credentials, generated
outputs, and runtime state do not belong here. Discovery does not grant rights or
execution authorization.

## scripts/

CLI tools, ops scripts, verification, build orchestration.

```
scripts/
├── run_v1.py           # production pipeline
├── m5_production.py    # evidence-first video chain
├── bundle_handoff.py   # Bundle → VIDEO / GRAPHIC_TEXT plan
├── graphic_package.py  # manual graphic package (stops at review)
├── easel_host.py       # guarded Easel host status / loopback serve
├── agent_drive.py      # coding-agent step plan and guarded executor
├── qc_video.py         # automated QC
├── doctor.py            # environment checker
├── resolve_easel.py    # runtime resolver
├── verify_easel_runtime.py
├── assemble_easel.py   # upstream orchestration
├── process_utils.py    # Windows no-popup subprocess helper
├── check_easel_upstream.py # Easel upstream watch
├── check_i18n.py       # bilingual consistency checker
├── check_docs.py       # doc consistency
├── check_repo_policy.py # file placement + security
├── check_skill_references.py # installed skills vs code on this branch
├── dev_check.py        # unified developer gate
├── new_project.py
├── bootstrap.ps1 / bootstrap.sh
└── test_basic.py       # script-level suite
```

## `src/`

Core business logic. This is where provider code, billing gates and
quality gates live, as opposed to `scripts/` which stays ops-only.

```
src/
└── contentops/
    └── media/
        ├── contract.py         # provider-generic MediaProvider contract
        ├── billing_guard.py    # fail-closed billing gate
        ├── lexicon.py          # PronunciationLexicon
        ├── audio.py            # loudness normalisation + technical QC
        ├── asr_backcheck.py    # ASR as a detector, never an approver
        ├── fingerprint.py      # idempotency fingerprint
        ├── minimax_speech.py   # MiniMax M Plan speech provider
        └── test_duration_policy.py  # test-only video duration rule
```

Other packages follow the same rule — provider code, contracts and gates live
here, never in `scripts/`. Four are load-bearing for platform work:
`src/contentops/platforms/` (the registry loader),
`src/contentops/content_kernel/` (Bundle validation and form-specific handoff),
`src/contentops/easel/` (the host guard and loopback lifecycle, plus the
coding-agent driver; no upstream copy), and `src/contentops/graphic/` (the manual
graphic package and its rights-bound image checks). None of them publishes,
renders or spends.

## config/

Machine-readable configuration that is not a pin and not a secret:

```
config/
├── accounts/<slug>.json      # account DNA; business strategy stays off this public repo
├── media/bgm-library.json    # contentops.bgm-library/v1 — BGM track catalog; audio/rights stay local
└── registry/
    ├── platforms.json        # contentops.platform-registry/v1 — local integration state
    └── accounts.json         # contentops.account-registry/v1 — public account identities only
```

`config/media/bgm-library.json` is metadata only. Downloaded BGM audio and
`<id>.rights.json` review records live under `assert/bgm/` or
`CONTENTOPS_BGM_LIBRARY`; they are never committed. Library review records must
bind the current audio bytes with `audio_sha256`
(`contentops.media.fingerprint.sha256_file`) and local audio/rights sidecars
stay ignored under `assert/bgm/` and `projects/*/assets/bgm/` for every
supported audio suffix.

`config/registry/` is the only platform registry. A second registry in another
directory or format is a defect, not an alternative. Only account
configurations already tracked here may be named; a private account's DNA is
absent, not replaced by a placeholder identity.

## runtime/

Machine-readable pins and provenance only:

```
runtime/
├── easel-pins.json       # canonical Easel pin registry
├── easel.lock.json       # projection of the active engine
├── easel-runtime-<engine_id>.json # per-engine provenance record
├── skill-registry.json   # declared capabilities (pointer table)
└── content-skill-status.json # installed skills vs the code on this branch
```

Forbidden in `runtime/`:
- secrets, credentials, tokens
- local config backups
- generated logs

## Output Root

A run's products -- renders, drafts, cards, audio, logs, scratch state -- are
product, not source. They are reproducible, large, and useless to anyone
reviewing a diff. This repository holds code, evidence and receipts; the
products live outside the checkout.

`CONTENTOPS_OUTPUT_ROOT` selects where they go:

| Root | Holds | Without the variable |
|---|---|---|
| `<root>/workspace` | experiments: a project directory with its renders | `projects/_local/` |
| `<root>/deliverables` | finished products -- QC-passed and human-reviewed | `outputs/` |
| `<root>/_tmp` | scratch and verification state | `.verify-tmp/` |

Set it once in the repository's gitignored `.env`, which the loader injects:

```
CONTENTOPS_OUTPUT_ROOT=D:\AI-Outputs\X-SuperPlay-ContentOps\2026-11-12
```

With the variable unset the three roots are exactly where they have always
been. That is what CI sees and what every committed receipt names, so nothing
moves on its own: a receipt pointing at `projects/<slug>/receipts/x.json` keeps
pointing there.

`src/contentops/paths.py` is the only module that resolves these roots. A
script asks for `workspace_root()`, `deliverables_root()` or `tmp_root()`
rather than hardcoding a path.

A project directory may live under two roots: the repository's `projects/`
(tracked baselines -- evidence and receipts another machine re-verifies) and
the workspace (experiments). A guard that accepted only the first would refuse
every experiment the moment the sandbox moves out.

### What leaves the repository

| Leaves | Where it goes |
|---|---|
| renders, drafts, cards, audio | the workspace, promoted to `deliverables` once reviewed |
| scratch and verification state | `<root>/_tmp` |
| one-off reports and diagnostics | the archive's `reports/` |

### What stays

| Stays | Why |
|---|---|
| `projects/<slug>/` tracked files | baseline, evidence, receipts -- another machine re-verifies them |
| `.runtime/` | the pinned Easel v0.3.0 tree (`.runtime/easel-v030`); `runtime/easel-pins.json` declares its root |
| `assert/`, `.private/` | the Founder's voice and provider identities: not products, and not shared |
| `vendor/` | unverified third-party material, local only |

## projects/

Content run projects and golden samples:

```
projects/
├── .gitkeep
└── <slug>/
    ├── project.yaml
    ├── sources/
    ├── script/
    ├── assets/
    ├── work/           # intermediate renders (gitignored)
    ├── final/          # output MP4s (gitignored)
    └── receipts/
```

Large generated files (MP4, WAV, PNG) follow `.gitignore` artifact policy.

## tests/

Formal test layout (established from M1):

```
tests/
├── unit/
├── regression/
├── integration/
├── contract/
├── e2e/
└── fixtures/
```

## .github/

GitHub governance only:

```
.github/
├── CODEOWNERS
├── PULL_REQUEST_TEMPLATE.md
├── workflows/
│   └── ci.yml
├── ISSUE_TEMPLATE/
│   ├── bug.yml
│   ├── task.yml
│   ├── experiment.yml
│   └── config.yml
└── dependabot.yml     # (if needed)
```

## .runtime/ and /Easel/

Vendored upstream runtime. Gitignored. Never modified.

## Local-only Files (gitignored)

These must never be committed:
- `.env` (secrets)
- `.verify-tmp/` (gateway logs exposing provider details)
- `docs/ai-provider-selection.md` (business strategy)
- `runtime-config-backups/`
- `diagnostics/`
- `outputs/` (generated)
- Any `*.mp4`, `*.wav`, `*.png` in non-source dirs
