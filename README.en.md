# X-SuperPlay-ContentOps

The Zhihu candidate is a graphic/text platform route, not another track. It supports substance-based screening, hotspot import, signed research, heuristic answer/article draft review, claim-evidence binding and source recheck, X asset provenance, context-aware advisory comment drafts, 7/14/30-day review and manual-editor handoff; real account, comments, metrics and publication remain unaccepted. [Runbook](docs/ZHIHU-NATIVE-OPS.md).

> Evidence-first, multi-platform content operations runtime for Xander-Xai.

[简体中文](README.md) | English

> Last verified: 2026-12-20 — Reviewed read-only TrendRadar → Zhihu hotspots (filter by `zhihu` platform before limit), `hotspot_candidates` → Editorial Ops observation bridge and three-host read-only start/resume probes; the existing pinned entry produced fresh `2026-12-20.db` (254 rows, 20 Zhihu question rows) and 2 `OBSERVE` candidates; Editorial Ops imported 2 observations only, not a graphic project; no real account, payment or publication path; real acceptance 0/15.
> Last verified: 2026-12-19 — Zhihu native-creation follow-up: substance screening with keyword hints only, answer/article draft review, relaxed direct-answer opening, context-aware comment advice, source pin/recheck and eligibility distinction; the public list source returned HTTP 500, no real account, payment or publication path.
> Last verified: 2026-12-18 (X long-form candidate). The two production lines are VIDEO and GRAPHIC_TEXT. X long-form is opt-in through the graphic adapter, not a third producer. See the acceptance matrix; the candidate has no live platform or provider approval. [Acceptance](docs/X-LONGFORM-UNIFIED-MEDIA-ACCEPTANCE.md)
> Last verified: 2026-12-17 (X local candidate). Adds the private writing-experience loop and explicit identity and same-age feedback checks; the X handoff still needs human publication. See the [X local learning manual](docs/X-LOCAL-LEARNING-LOOP.md).
> Last verified: 2026-12-13 (paid-request recovery). Billable MiniMax requests expose `scripts/paid_lease.py` (`list`/`orphans`/`status`/`orphan`/`claim`/`reconcile`); an orphaned RUNNING is reconciled only with a named operator, reason, evidence and source; native T2A records SUCCEEDED only after the audio is durably written; H3 transitions the lease before clearing its private record. No real paid call, render or publication.
> Last verified: 2026-12-12 (M1 X daily-ops slice + P0 security closeout on `integration/m1-p0-20261212`). Adds a read-only X daily console (`scripts/x_daily.py` over `src/contentops/workflow/x_daily.py`, `MANUAL_ONLY`, never publishes or calls the X API): `status` summarises queue, candidates and missing inputs; `draft_post` binds a `ContentIntent` and refuses to reuse an approval for a changed topic; `draft_reply` is advisory; long-form is `NOT_SUPPORTED`. Remaining P0 guards: router transition table with named-human/input-hash approval binding, delivery blockers classified by permission, approved-only Bundle consumption, rejected-derived-asset ordering, file-verified media type, per-beat evidence receipts, fail-closed bookend, honoured `motion:none`, and a STRICT production default. No real paid call, publication or media render.
> Last verified: 2026-12-11 (P0 security branch). Billable requests are now guarded by a cross-process durable lease (H3/Speech/Image/T2A); AMBIGUOUS is never retried; a Bundle must be `approved` before consumption; graphic/video delivery authorizes before any side effect. No real paid call, publication or media render.
> Last verified: 2026-12-09, `main` @ `3fc3117c91d8ee417ba3d05daaa86d4f472916d4` (backlog closeout: #239–#244 merged; #208/#211/#215/#226 closed; #232 descoped pending Owner approval; no media rendered, nothing published).
> 最后验证：2026-12-09，`main` @ `3fc3117c91d8ee417ba3d05daaa86d4f472916d4`（存量收口：#239–#244 已合并；#208/#211/#215/#226 已关闭；#232 descoped 待 Owner 批准；未渲染媒体、未发布）。
> Last verified: 2026-12-08 on `main` @ `7afd0c9d6ee5acf5a32a9a045ee696a4378e30ff` (2026-12-08 11:45 +08:00, PR #236). This pass re-checked the test-suite count, CI step count, pinned engine, gate counts, skill declarations and platform registry. No media was re-rendered and nothing was published.
> 最后验证：2026-12-08，`main` @ `7afd0c9d`。

## 1. Positioning and value

ContentOps turns real business work (GitHub repos, experiments, research, audience feedback) into **traceable** video, graphic packs, WeChat articles and X posts. Only VIDEO and GRAPHIC_TEXT are production lines. X is a graphic platform, with its own native format gates. Each line has its own production gates, quality gates and human review. The runtime renders, validates and packages; it **does not publish** — delivery stops at a person who actually saw the result and records the URL.

## 2. What it is, and what it is not

**It is:**

- A two-line production runtime: evidence → decision → production → gates → delivery → human.
- An honest gate system: missing evidence, unreviewed copy, unclear asset rights or an unavailable runtime fail closed instead of silently degrading.
- A receipt system: every run leaves verifiable evidence under `projects/<slug>/receipts/` (build, QC, runtime, human review).

**It is not:**

- Not a social-platform account, a paid-customer CRM, a revenue source of truth, or an automatic publisher.
- Not a fork or patch repository of Easel; upstream stays unmodified.
- It grants no publishing right, account action or metric-collection authority on any platform.
- It never treats code existence, a green CI run or a historical test film as film acceptance or real publication.

Public responsibility boundary: this repository defines technical responsibilities only; it claims no private portfolio, commercial operation, real publication volume or revenue. Core principles: adopt before build, ship before automate; measure before optimize, delete before expand; evidence before claim, contract before integration; quota before generation, quality before scale; runtime reality before documentation.

## 3. Real capabilities and limits

The table describes the `main` baseline. Code existence, historical renders and passing CI do not constitute film acceptance or publication.

| Item | Layer | Status (verified 2026-12-08) |
|---|---|---|
| Easel runtime | `main` | **v0.3.0 is the production engine** (commit `bb3c8ff`, switched 2026-11-15; 1071 upstream baseline blobs plus the declared overlay, 1073 tree blobs total, see `runtime/easel-pins.json`). v0.2.1 is the rollback tree |
| Stable production entry (`make_content.py`, `production_gates.py`) | `main` | Implemented: eight fail-closed VIDEO gates (including the signed pre-copy research gate) and six GRAPHIC_TEXT gates. Running `m5_production.py` / `produce_video.py` directly stays a *diagnostic* path and is not gate-checked |
| Video pipeline (`run_v1.py`) | `main` | Implemented (`easel` + diagnostic `fallback`); `production_ready: false` |
| M5 evidence-first chain (`m5_production.py`) | `main` | Implemented and integration-verified on `projects/m5-media-use`; optional ASR backcheck; `production_ready: false`, `PENDING_FOUNDER_REVIEW` |
| Card and article rendering (`render_cards.py`, `render_article.py`) | `main` | Implemented: cards → PNG with a density audit; article HTML validated and preview-wrapped by the pinned Easel skills; a PASS is not an approval |
| media-use adapter (HyperFrames) | `main` | Implemented; local-only, zero network/paid calls. Needs a host runtime lock — a clean checkout is `BLOCKED / MISSING_RUNTIME` by design |
| MiniMax media | `main` | Speech, image and H3 video implemented; verified subsets are listed in CURRENT-STATE; `PENDING_FOUNDER_REVIEW` |
| Skill routing / execution authorization | `main` | Implemented; `runtime/skill-registry.json` declares four capabilities: `media-use`, `x-superplay-huashu-motion`, `contentops-production-gates`, `contentops-remotion-clips`. The router never authorizes execution; every resolution carries `execution_authorized: false` |
| Content router, account DNA, workflow gates | `main` | Implemented through PRs #114 and #118; 15 hotspot sources registered (one native search + fourteen list-only), both account DNAs open to all of them (#157). Hotspot and user-topic routes produce briefs; approval and copy review remain gated |
| Video delivery (`video_deliver.py`) | `main` | Implemented: `plan` / `pack` / `status` build per-platform packs and thumbnails; `dispatch` needs an operator grant. An uploader exit 0 is recorded as `UPLOADER_EXIT_0`, never as publication |
| Graphic delivery (`platform_delivery.py`, `graphic_deliver.py`) | `main` | Implemented: offline packs, then drafts only, through an external CLI across a process boundary. No `PUBLISHED` branch and no URL is ever written by code |
| WeChat article | `main` render + draft path | HTML renders and validates; `wechat_draft.py` can stop at a real platform draft and `wechat_metrics.py` reads the data cube, both operator-gated and `DRAFT_ONLY`. The registry row stays `PLANNED`; Issue #56 rights remain unresolved |
| Xiaohongshu | `main` video spec | VIDEO target only (`xiaohongshu_video`); the graphic workflow is explicitly excluded (2026-11-09 operator instruction). Account binding, rights and upload acceptance remain open (Issue #51) |
| X | `main` manual-only graphic platform | Editorial gate, manual package, URL recording and offline metric analysis exist; no publication API and no automatic metric collection. The V2.0-R1 parameters are on `main` (#234/#235, corrected by #236) |
| Auto-publishing | — | **Not in scope** |
| Publication record | — | No delivery receipt in this repository records a real platform URL (see `docs/CURRENT-STATE.md`; 2026-12-08: 0) |
| Tests | `main` | 2026-12-09: 135 suites under `tests/test_*.py`, each wired into CI as a named step; the authoritative count is `git ls-files 'tests/test_*.py' \| wc -l`. Complete local gate: `python scripts/dev_check.py` |
| Production ready | — | **No** — no track is `PRODUCTION_ACCEPTED` |

**In progress, not yet on `main`:** the multi-engine router (`EngineRouter` + `config/engine_registry.json` + account-DNA `render.engine_policy`) and its template/token work live on the unmerged `refactor/p0-dna-multi-engine` branch and are **not** part of the `main` capability described here. The `integration/m1-p0-20261212` branch additionally carries the M1 X daily-ops console (`scripts/x_daily.py`, `MANUAL_ONLY`: read-only status, review, package, URL recording and offline metrics; never publishes) and the P0 security closeout, likewise not yet on `main`. Open PRs and issues live on GitHub; this README does not freeze live counts.

## 4. High-level architecture

One sentence: **source → evidence → decision → per-platform production → gates → delivery pack → human**. Each layer does one thing, and every shortcut across layers has a price.

```text
real sources                        Strategy
GitHub repos / experiments /       direction · vocabulary · Bundle templates
research / audience feedback
                    │
                    ▼
┌─ EVIDENCE ───────────────────────────────────────────────┐
│ SourceArtifact (permission) · ClaimLedger (quotes)       │
│ Content Bundle (a plan, never a publication)             │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ DECISION ───────────────────────────────────────────────┐
│ Router: hotspot (15 sources) / user topic                │
│ → Account DNA → Brief → script / storyboard / design     │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ PRODUCTION (two lines, platform adapters) ──────────────┐
│ VIDEO   narration · subtitles · shots → Easel → QC       │
│ GRAPHIC outline · draft → cards / HTML → validate        │
│         X adapts graphics to native manual formats      │
│         (human review, no automatic publishing)          │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ GATES ──────────────────────────────────────────────────┐
│ make_content.py: 8 VIDEO / 6 GRAPHIC_TEXT gates          │
│ copy review (fingerprint) · QC · ASR (detect only)       │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─ DELIVERY (packs only, never publishes) ─────────────────┐
│ video_deliver: per-platform pack + thumbnails            │
│ platform_delivery / graphic_deliver: drafts only         │
└──────────────────────────────────────────────────────────┘
                    │
                    ▼
        human review → a person records the URL actually seen
```

## 5. Quick start

```powershell
python scripts\doctor.py                 # environment check
python scripts\dev_check.py              # complete local gate
python scripts\new_project.py --slug my-video --title "My Video"
python scripts\make_content.py check --project projects\my-video
python scripts\make_content.py run   --project projects\my-video --mode STRICT
python scripts\qc_video.py projects\my-video
```

`make_content.py` is the gated production entry: it refuses to invoke a producer until every gate passes. Running `m5_production.py` / `produce_video.py` directly is a diagnostic path. Delivery commands are listed in [docs/RUNBOOK.md](docs/RUNBOOK.md); none of them publishes without an operator grant.

For graphic intake and resume, follow [graphic routing](AGENTS.md#图文入口与恢复) and the [V2.0 acceptance record](docs/GRAPHIC-V2-ACCEPTANCE.md). The six-site bridge never handles X; the seventh platform uses its own manual native path.

## 6. X operations entry

- Project: `projects/x-growth-en/`, bound to the `x-superplay-english` account, `MANUAL_ONLY`.
- Rules: X V2.0-R1 is on `main` (#234/#235, corrected by #236) — experimental cadence (2/day target, initial 0–3 range, Owner-adjustable), text-first default, general-interest-only short review, reward-mainline originality gate.
- Real operating data lives only in a private directory outside this repository; the repository carries templates and structure without real metrics.
- Execution boundary: no X publishing API, no automatic metric collection; publishing is a human action that records the real URL. This repository claims no publication volume, rewards or revenue.
- Interaction triage: hand the agent a post, screenshot, search result or received replies; [Interaction V1](skills/x-organic-growth-operator/references/interaction-v1.md) plus the [Growth Operator](skills/x-organic-growth-operator/SKILL.md) and [Copywriter](skills/x-high-engagement-copywriter/SKILL.md) return `REPLY_DRAFT` / `OBSERVE` / `SKIP`; one same-language draft by default, and publishing stays manual.

## 7. Video and graphic production entry points

| Goal | Command | Publishes? |
|---|---|---|
| Complete local gate | `python scripts/dev_check.py` | — |
| Gated video/graphic production | `python scripts/make_content.py run --project <p> --mode STRICT` | No |
| Diagnostic M5 run | `python scripts/m5_production.py <p>` | No |
| Card / article render | `render_cards.py` / `render_article.py` | No |
| Video delivery pack | `video_deliver.py plan` / `pack` / `status` | No |
| Graphic delivery | `platform_delivery.py pack`, `graphic_deliver.py --all` | Drafts only |
| WeChat draft | `wechat_draft.py` (operator grant) | Draft only |
| Record a real URL | `video_deliver.py record --url <url>` | Records, never publishes |

## 8. Agent collaboration entry

- [AGENTS.md](AGENTS.md): core discipline, track boundaries and the closeout checklist.
- [CLAUDE.md](CLAUDE.md): Claude Code startup protocol, commands and architecture constraints.
- Skill routing: [scripts/skill_route.py](scripts/skill_route.py) + `runtime/skill-registry.json`. Only allowlisted capabilities resolve; a resolution never grants execution.
- media-use: `src/contentops/media/media_use_adapter.py` is the only module that knows the skill exists; execution needs a trusted host lock and is blocked by default on a clean checkout.
- Receipts: every run writes `projects/<slug>/receipts/`; no receipt means not done.

## 9. Human approval, billing, rights and safety boundaries

1. **Production does not publish.** Delivery produces packs and platform drafts; `PUBLISHED` does not exist in the delivery code path and a URL can only be recorded by a person. An uploader exit 0 is stored as `UPLOADER_EXIT_0`, not as publication.
2. **Evidence before claim.** An LLM drafts, evidence verifies; QC PASS is not approval; `production_ready` stays `false` until a human-review receipt exists. Generated media is support material, never evidence (`generated=true`, `evidence_capable=false`).
3. **Billing fails closed.** Subscription only, `allow_payg: false`; `billing_guard` before every call; one attempt, no automatic retry; quota is reported as an observed delta, never converted into a price.
4. **Rights are a separate gate.** Xiaohongshu rights (#51) and WeChat rights (#56) remain unresolved; passing tests cannot erase copyright risk. Generated images still need per-image rights review and human confirmation.
5. **No secrets in Git.** `.env`, credentials, browser sessions, `.verify-tmp/` and local provider research are never committed.
6. **No automatic account action.** No automatic publishing, replies, metric collection or paid upgrade.

## 10. Core directories and module responsibilities

| Location | Responsibility |
|---|---|
| `src/contentops/evidence/` | `SourceArtifact`, `ClaimLedger`: where every claim comes from |
| `src/contentops/content_kernel/` | Bundle validation + VIDEO / GRAPHIC_TEXT handoffs |
| `src/contentops/routing/` | Routes (hotspot / user topic), account DNA, Brief, script and design stages |
| `src/contentops/hotspots/` | Capability registry for 15 sources, fetch, dedup, quality, ranking |
| `src/contentops/script/` | Copy drafting and its refusal paths |
| `src/contentops/media/` | Media contracts, billing gate, providers, manifest, QC canonicalization, ASR backcheck, media-use adapter |
| `src/contentops/workflow/` | Ordered stage contract and the human gate |
| `src/contentops/easel/` | Host guard and step driver for the pinned Easel (upstream untouched) |
| `src/contentops/platforms/` | The single platform registry + delivery-channel specs (video / graphic) |
| `src/contentops/publish/` | X manual-only gate (no `PUBLISHED` branch) |
| `src/contentops/graphic/` | Manual graphic package, cards, WeChat article (rendering is not approval) |
| `src/contentops/gzh/` | WeChat runtime adapter (`VERIFY_ONLY`) |
| `src/contentops/skills/` | Skill resolution, execution gate and authorization source |
| `src/contentops/golden/` | Golden identity, evidence locks, review, A/B variants |
| `scripts/` | Every CLI entry point + gate scripts (`check_*`, `dev_check`) |

## 11. Engineering verification, CI and evidence

- Complete local gate: `python scripts/dev_check.py` (repo policy, subprocess policy, skill references, docs, i18n, doc freshness, basic tests, `git diff --check`).
- Tests: there is no pytest; each `tests/test_*.py` is a standalone script and must be wired into `.github/workflows/ci.yml` as a named step or it never runs. On 2026-12-09: 135 suites and 135 named Python CI steps. CI installs Pillow and ffmpeg; suites needing optional runtimes SKIP, so a green run can hide skipped coverage.
- Documentation freshness: every tracked doc carries a verification date; a commit touching its mapped code after that date fails `scripts/check_doc_freshness.py` locally and in CI (rules in [docs/DOC-SYNC.md](docs/DOC-SYNC.md)).
- Branch governance: `config/governance/branch-registry.json` is validated offline by `scripts/check_branch_registry.py --today <date>`; `expires` is a review date, not a deletion deadline.
- Receipts: QC receipts cross `contentops.qc_canonical` (logical `project://`/`repo://` paths, explicit `currency` and `graded_target`); absolute host paths are never committed.
- Branch protection: required checks `Tests (ubuntu-latest)`, `Tests (windows-latest)`, `Repo policy checks`; PR required; linear history; no force push; admin-enforced.

## 12. Ecosystem and authoritative documentation

**Cross-repo responsibilities:**

- [X-SuperPlay-Strategy](https://github.com/Xander-Xai/X-SuperPlay-Strategy): the single source for growth strategy, platform vocabulary and the X SOP.
- [X-SuperPlay-Daily-OS](https://github.com/Xander-Xai/X-SuperPlay-Daily-OS): daily/weekly plans and inbox.
- [X-SuperPlay-Personal-OS](https://github.com/Xander-Xai/X-SuperPlay-Personal-OS): ecosystem index and role map.
- [X-SuperPlay-Dev-Workbench](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench): engineering methods and agent execution contract.
- [X-SuperPlay-AgentGovernance](https://github.com/Xander-Xai/X-SuperPlay-AgentGovernance): local filesystem, cleanup and lifecycle governance.

**Authoritative docs in this repository:**

| Doc | Purpose |
|---|---|
| [docs/INDEX.md](docs/INDEX.md) | Navigation hub |
| [docs/CURRENT-STATE.md](docs/CURRENT-STATE.md) | What runs today (single current-state source) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System boundaries and component relationships |
| [docs/PRD.md](docs/PRD.md) | Product requirements |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | Real executable commands |
| [docs/TEST-PLAN.md](docs/TEST-PLAN.md) | Test inventory, CI wiring and the L0–L3 verification policy |
| [docs/QUALITY-STANDARD.md](docs/QUALITY-STANDARD.md) | Quality gates |
| [docs/PLATFORM-INTEGRATION-STATUS.md](docs/PLATFORM-INTEGRATION-STATUS.md) | Per-platform status (from the registry) |
| [docs/DEFERRED-WORK.md](docs/DEFERRED-WORK.md) | Descoped/deferred work and reopening conditions |
| [docs/DOC-SYNC.md](docs/DOC-SYNC.md) | Documentation freshness mechanism |
| [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md) | Easel pin policy |
| [docs/adr/](docs/adr/) | Architecture and governance decision records |
| [AGENTS.md](AGENTS.md) | AI agent execution discipline |

## 13. Roadmap, limits and contributing

- **Open work** is tracked in GitHub [Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) and [Pull Requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls); this README does not maintain live counts.
- **Current non-goals:** autonomous platform publishing; comment scraping / ROI agent; autonomous digital-human product / AI short drama; metrics scraping / winner learning; n8n / OpenClaw total orchestration.
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md); every change goes through a PR, never a direct push to `main`.
- **Maintainer and help:** maintained by Xander-Xai. Run `python scripts/doctor.py` first for environment or runtime problems; see [SECURITY.md](SECURITY.md) for security issues; open an issue for features and defects.

## Appendix: Easel pin

| Property | Value |
|---|---|
| Repo | https://github.com/ZJU-REAL/Easel |
| Tag | v0.3.0 (production); v0.2.1 (rollback) |
| Commit | `bb3c8ff0463f36c202454d74171682ba6e470cb1` |
| Local path | `.runtime/easel-v030/`; rollback tree `.runtime/easel/` |
| Source of truth | `runtime/easel-pins.json` — code reads its `active` engine instead of carrying a commit |
| Lock file | `runtime/easel.lock.json` (derived from the pins) |
| Upgrade | Requires Founder approval + regression suite; the upstream tag was force-replaced, so identity is commit + tree digest |

See [docs/UPSTREAM-EASEL.md](docs/UPSTREAM-EASEL.md) for full policy.
