# AGENTS.md — Project rules for AI agents (Codex / Claude Code)

> This file constrains AI agents working in `X-SuperPlay-ContentOps`.
> For full architecture, PRD, or quality standards, follow the canonical docs.

## North Star

> Real Business Source → Traceable Content → High-quality final.mp4 → Founder willing to publish

Any work must answer: does this help produce a publishable video faster and more reliably?

If not → don't do it now.

## 1. Core Rules (by priority)

1. **Production output > pretty architecture.** A working `final.mp4` beats ten design docs.
2. **Real evidence > generated visuals.** Screenshots, recordings, real data. AI visuals are auxiliary.
3. **Evidence before Claim.** LLM drafts, evidence verifies. Never: LLM says it → therefore true.
4. **No secrets in Git.** API keys, cookies, tokens, `.env` — never committed. `.verify-tmp/` and `docs/ai-provider-selection.md` stay gitignored.
5. **DNA-Driven Multi-Engine Routing (`EngineRouter`) & Mandatory MiniMax Voice (`minimax_native`).** Video engine selection is governed strictly by [`config/engine_registry.json`](config/engine_registry.json) and each account DNA's `render.engine_policy` via `EngineRouter` (`src/contentops/media/engine_router.py`). Active engines (`hyperframes` for episode composition, UI callouts, PiP evidence, kinetic captions, and hook/insight cards; `manim` for formula derivations, algorithm diagrams, and math graphs) MUST be routed strictly by `account` DNA and `beat_type`—Coding Agents MUST NEVER swap engines ad hoc, invoke `deprecated` engines (`easel`, `huashu-art-motion`, `huashu-motion`, `remotion`, `motion-canvas`), or hand-write freeform CSS/motion outside locked templates. Video narration uses MiniMax cloned voice (`POST /v1/t2a_v2`, `subtitle_enable: true`, `subtitle_type: "word"`, `minimax_native`) and fails fast on errors—never fall back to Windows SAPI or `edge-tts` (`--mock-tts` is test-only and always writes `is_mock: true`).
6. **Skill-First Routing (Allowlist-Only).** Only allowlisted HyperFrames, `media-use`, X-SuperPlay first-party (`x-superplay-*`, `x-high-engagement-copywriter`, `x-organic-growth-operator`), and `ian-xiaohei-*` skills are permitted (`scripts/skill_route.py`). All unallowlisted host skills under `~/.claude/skills/` and `~/.agents/skills/` (generic frontend design, self-media copywriting, competing motion/video skills) are blocked.
7. **FAIL is FAIL.** Never silently degrade to pass QC. Fallback marks `production_ready: false`.
8. **Easel runtime pin.** Easel (`v0.3.0` / `bb3c8ff`, `runtime/easel-pins.json`) remains frozen and unedited for legacy compatibility checks; new video production uses HyperFrames templates directly without requiring Easel Host FastAPI. Paid/network actions, unclear asset rights, and external publication retain their own gates; never bypass them.
9. **No direct push to main.** All changes via PR. `main` is **PROTECTED** (enabled 2026-10-31): required checks `Tests (ubuntu-latest)`, `Tests (windows-latest)`, `Repo policy checks`; PR required; no force push; no deletion; linear history. Required approval count is 0 while the owner works solo; raise it to 1 when a second reviewer exists.
10. **Documentation freshness is gate-checked, not aspirational.** Every tracked
    doc in `config/docs/doc-freshness.json` carries the date it was verified
    against (`> Last verified: YYYY-MM-DD`). If a commit touches that doc's mapped
    code after that date, `scripts/check_doc_freshness.py` fails locally and in CI.
    Read the diff, correct the facts, then bump the date — in the primary and the
    mirror in the same change. Never bump the date to silence the check. Adding a
    Tier-1 doc means classifying it in the config in the same PR. Procedure:
    [docs/DOC-SYNC.md](docs/DOC-SYNC.md).
11. **Each change carries risk-appropriate verification.** Use the L0–L3 policy in `docs/TEST-PLAN.md`; do not run unrelated checks. `doctor.py` is for environment/runtime/install/deployment changes, and `qc_video.py` is for actual video artifacts or video-QC behavior. Run `python scripts/dev_check.py` once as the complete local gate when preparing a PR, not after every small edit. `--quick` only skips the repository policy check; it is not a targeted test mode.
12. **Research before factual VIDEO copy.** VIDEO production and shared `TOPIC` packages require the signed pre-copy research receipt (`contentops.precopy-research/v1`). A standalone `GRAPHIC_TEXT` draft does not: draft first, cite sources as they become available, and mark uncertain claims rather than blocking all writing. Keep image rights, provider spend and external delivery as separate real gates. See [docs/PRECOPY-RESEARCH.md](docs/PRECOPY-RESEARCH.md).

## 2. Extension Policy

Priority when extending Easel:

```
ADAPTER     → wrap external API without modifying upstream
EXTENSION   → add new module in X-SuperPlay-owned space
CUSTOM SKILL → add Easel skill in extensions/ or skills/
UPSTREAM PATCH → modify Easel source (requires patch file + tests + upgrade note)
FORK        → last resort only
```

Current state: no fork. `assemble_easel.py` is an ADAPTER (orchestration workaround).

## Xiaohongshu Workflow Boundary

In this repository, Xiaohongshu is a VIDEO target only (`xiaohongshu_video`). It is not a `GRAPHIC_TEXT` target and must not be recommended, packaged or handed off as Xiaohongshu graphic/image-text content. If asked for Xiaohongshu graphic content, state that this project does not support that route; do not silently convert it to video. A video title, caption or cover is supporting material for a video package, not an image-text workflow. Prefer the repository platform configuration over generic shared-skill platform suggestions. This is an agent instruction, not an automatic code-level enforcement claim. Video routing or configuration does not prove rights clearance, account binding, upload availability or publication authorization.

## Graphic Illustration Skill Boundary

When a user explicitly selects `ian-xiaohei-illustrations` for a `GRAPHIC_TEXT` article, invoke that installed skill through the host Skill mechanism to analyze the approved article and return its shot list and per-image prompts. The CLI `graphic_workflow.py --illustration-skill` only prepares a read-only, article-hash-bound handoff; it does not execute the skill or generate images. For generation, use only `codex_imagegen`, `ian_xiaohei_codex` (the host Skill plus the same Codex native `image_gen` backend), or `minimax_subscription` (the existing `image-01` provider behind its subscription BillingGuard). `scripts/graphic_generate.py` must receive both `--execute` and `--authorize-provider-usage` for one image; it never retries, falls back, uses browser automation, or routes to a generic API. Keep generation, rights clearance, graphic packaging and publication as separate steps. Remote-generated images require a project-local generation receipt plus a named, per-output rights review under `GENERATED-REMOTE-REVIEWED`; `OWNED-GENERATED-LOCAL` does not apply. Do not call a provider, spend quota or use browser login without separate authorization. Generated illustrations are support visuals, never claim evidence; package only real returned files through the existing provenance, ALT, rights, AIGC and human-review gates.

For comic-style explanatory images, consult the pinned GitHub `comic-explainer-illustration` skill as a **host-side storyboard/prompt aid** before writing the prompt file: [reviewed SKILL.md at commit `aa5fec05a1d1991d7653ed31c0407d513d0fa6d3`](https://github.com/chujianyun/awesome-gpt-image2-ppt-skills/blob/aa5fec05a1d1991d7653ed31c0407d513d0fa6d3/comic-explainer-illustration/SKILL.md). Use its concise takeaway/action/comic-structure approach and 16:9 framing, but preserve the selected account DNA and any X•超玩/Ian character contract; do not force four panels or import the skill's default characters/style. The resulting prompt file is backend-neutral and must be used by either `codex_imagegen` or `minimax_subscription` when that route is selected; with `ian_xiaohei_codex`, apply it only as an optional prompt-shaping aid after the Ian Skill's shot/prompt output. This is not a fourth provider or CLI method. The reviewed repository revision has no `LICENSE`/`COPYING`; do not vendor its text/scripts or install unreviewed code into the repository.

**Keep the graphic workflow moving:** use the project, brief, Bundle and account already present; do not ask for information that can be read from them. Draft first with sensible defaults and mark unresolved facts or rights as pending. Do not require the VIDEO questionnaire, signed pre-copy research or copy-review receipt before preparing a standalone graphic draft/package. Ask only when the next reversible step truly lacks a required choice. Obtain explicit provider authorization before a paid/live generation call; require specific rights clearance before external delivery; never publish without authorization.

## Carousel & Graphic Template Lock (Phase 2)

- Agents producing graphic/carousel decks (`3:4` 1080x1440 or `16:9` 1200x675) **MUST NEVER write freeform HTML or CSS**. Emit ONLY a `cards.json` matching `templates/carousel/schema.json` (skins: `dark-studio`, `clean-product`, `chalkboard-lab`, `pixel-hud`, `editorial-warm`, `tech-card-clean`; page types: `cover`, `hook`, `points`, `compare`, `flow`, `checklist`, `screenshot`, `ending`) and render via `python scripts/render_cards.py --cards-json <cards.json>`.
- Video agents using `HyperFrames` / `Manim` via `EngineRouter` **MUST NEVER write freeform CSS or bypass `config/engine_registry.json`**; emit structured beat/timeline/cue JSON routed by account DNA `render.engine_policy` and locked templates (`templates/video/{tech-demo-pip,insight-cards,motion-pack}` + `scripts/manim_scenes.py`) plus multi-theme `config/design_tokens.json` themes.

## Visual Critic Gate (Mandatory Delivery Gate)

Whenever producing or re-rendering a video (`final.mp4` / `qa_contact_sheet.png`) or carousel deck (`card-01..05.png`), the agent **MUST** inspect the actual rendered image artifacts directly using multimodal `read_file` (`receipts/qa_contact_sheet.png`, `work/qc-frames/*`, and `assets/cards/card-*.png`) before reporting completion to the user, and explicitly audit all 6 redlines:

1. **Zero internal engineering leaks**: No internal enum names (`hook_card`, `tech_demo_pip`, `ui_callout`, `insight_cards`, `kinetic_caption`, `MOTION-PACK`), no skin-name watermarks (`editorial-warm`, `tech-card-clean`), no raw filenames (`.png`, `.mp4`), and no fake `01 / 01` chapter counters.
2. **Zero atomic number / unit splits**: Decimal numbers, negative numbers, percentages, color specs, and durations (`23.15`, `-13.9`, `BT.709`, `0–3ms`, `-14.0 ± 0.5`) never break across lines.
3. **Zero black-bar letterboxing / pillarboxed evidence**: Source UI screenshots and clips render inside adaptive 2.5D floating frames (never squeezed into coarse black pillarboxes).
4. **Zero text clipping or ghost overlaps**: Leftmost code columns stay inside the canvas during `focus_zoom`, and no frame-0 ghost double text appears.
5. **Zero empty bottom/sideplate voids**: Main stage + captions reclaim bottom safe-zone margin cleanly (`subtitle_bottom_px: 190`, stroke-outlined or RPG HUD captions) and carousel cards utilize >=85% canvas with rich visual anchors without 30% dead voids.
6. **Natural brisk narration pacing (>= 4.5 chars/s)**: Target 5.0–5.8 chars/s (`tts_speed >= 1.15`, pause compaction applied, silence ratio <= 8%, measured and cited from real output).

**If ANY of the 6 redlines fails, delivery to the user is BLOCKED — fix and re-render first.**

## 3. Content Truth Boundary

### Allowed

- "Official implements X" (cite README / source)
- "v0.2.1 release shows Y"
- "Doctor output shows A" (with receipt)

### Forbidden

- "I tested X" (unless actually tested this session)
- "Y is stable" (without data)
- Fabricated cases / data / metrics

## 4. Fallback Honesty

| Engine | Role | May report production_ready? |
|---|---|---|
| `easel` | Production candidate | Only with human approval + QC PASS |
| `fallback` | Diagnostic only | **Never** — always `production_ready: false` |
| future MiniMax | Production (when verified) | Only with receipt + quota tracking |

Any degradation must appear in the receipt:

```yaml
requested_provider: ...
actual_provider: ...
fallback_reason: ...
quality_impact: ...
requires_human_review: true
```

## 5. Receipt Culture

Every project run produces receipts:

```
projects/<slug>/receipts/
  build-<engine>.json
  qc-report.json
  qc-report.md
  runtime-receipt.md
  human-review.json (when completed)
```

No receipt = task not done.

## 6. File Discipline

- Don't modify Easel source (`.runtime/easel/`).
- Don't commit `.runtime/`, `Easel/`, `.env`, `.verify-tmp/`, `docs/ai-provider-selection.md`.
- Use helper scripts, not bare `cd .runtime/easel && python ...`.
- Don't copy Easel source code into the repo.

## 7. Canonical Docs Map

| Need | Read |
|---|---|
| What runs today | [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) |
| System boundaries | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| How to run | [docs/RUNBOOK.md](docs/RUNBOOK.md) |
| What we're building | [docs/PRD.md](docs/PRD.md) |
| Quality gates | [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) |
| Local verification policy (L0–L3) | [docs/TEST-PLAN.md](docs/TEST-PLAN.md) |
| Documentation freshness procedure | [docs/DOC-SYNC.md](docs/DOC-SYNC.md) |
| Per-platform status | [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) |
| Narration ASR gate | [docs/ASR-BACKCHECK.md](docs/ASR-BACKCHECK.md) |
| Current convergence plan | [docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md](docs/CONVERGENCE-REQUIREMENTS-2026-11-01.md) |
| Easel pin policy | [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md) |
| Decisions | [docs/adr/](docs/adr/) |
| Research | [research/README.md](research/README.md) |
| Audit | [docs/AUDIT-REPORT.md](docs/AUDIT-REPORT.md) |

## 8. MiniMax Boundary

- `billing_mode: subscription`
- `allow_payg: false`
- Capability spike (Issue #4) must complete before any implementation.
- No fake adapters. `MANUAL_ONLY` is a valid status.
- Provider endpoint URLs, pricing, and business strategy stay local-only.

## 9. Commit Discipline

- Message prefix: `feat:` / `fix:` / `docs:` / `chore:` / `test:` / `refactor:`
- Reference Issue numbers: `Refs #N`
- No mega-commits. One logical change per commit.
- Run the checks required by the change's risk level in `docs/TEST-PLAN.md`; do not turn this into a repeated full suite after each small edit.
- New `tests/test_*.py` suites must be wired into `.github/workflows/ci.yml`.

## 10. Session Hygiene

A session ends with zero invisible work. Anything that exists only on this
machine — uncommitted modifications, unpushed branches or tags, worktree-only
files — is invisible to GitHub, has no receipt, and dies with the disk. The
2026-11-10 drift (784 uncommitted lines, two unpushed island branches) and the
surviving pr2 worktree are the standing examples.

- Before ending a session, run `git status --porcelain` and `git stash list`.
  Every uncommitted change must be either committed to a registered branch,
  deliberately discarded, or recorded in an issue / receipt as deliberately
  parked. Untracked non-gitignored files count as uncommitted work.
- A local branch or tag holding unique work must be pushed in the same session
  (archive tags included). "Archived locally" is not a backup. An archive
  action is complete only when the push has succeeded.
- A worktree is temporary. Before removing one, diff it; unique content is
  salvaged into a branch/tag or explicitly retired in writing first.
- Registering a branch in `config/governance/branch-registry.json`? Run
  `python scripts/check_branch_registry.py --today <date>` locally BEFORE
  committing: non-persistent entries require a non-null `expires` (the
  #148 first-attempt CI failure came exactly from skipping this). `expires`
  is a **review date, not a deletion deadline**. `status=merged` past that
  date is reported as `RETIRE DUE` (report-only, never a CI failure) and
  `status=archived` is a deliberate permanent snapshot exempt from
  `max_age_days`; active statuses past their review date still fail as
  `EXPIRED`. Once a month, remove merged entries whose remote branch no
  longer exists in a governance PR — Git history keeps the audit trail.
  Also validate a future `--today` date, not just today's, so a calendar
  time-bomb cannot reach CI unnoticed.
- New test suites: besides the ci.yml wiring rule above, verify the suite
  actually runs (`python tests/<suite>.py` exits 0 locally) — CI green on a
  suite that was never executed locally is not evidence of anything.
