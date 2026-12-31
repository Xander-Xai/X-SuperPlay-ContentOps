# Easel Capability Inventory

> Reference document. It records what the pinned Easel runtime contains, what this
> repository actually calls, and what has actually run here.
>
> It is **not** an execution grant, **not** a second registry, and **not** a claim
> that a capability is approved for production.

Status: reference snapshot — 2026-11-02; candidate status audited — 2026-11-13
Pin: v0.3.0 / `bb3c8ff0463f36c202454d74171682ba6e470cb1` (`runtime/easel-pins.json`, `active`) — the only declared engine since the v0.2.1 pin was retired on 2026-12-31 (Issue #550 Round 10); the historical snapshot rows below describe the retired v0.2.1 tree (`runtime/easel.lock.json` now projects v0.3.0)
Related: [ADR-006](adr/ADR-006-upstream-upgrade-policy.md), [ADR-015](adr/ADR-015-platform-placeholders-and-content-bundle.md),
[ADR-016](adr/ADR-016-easel-host-adoption.md), [ADR-017](adr/ADR-017-coding-agent-driver.md),
[UPSTREAM-EASEL.md](UPSTREAM-EASEL.md), [SKILL-REGISTRY.md](SKILL-REGISTRY.md)

## 2026-12-27: use selected tools, not a second publishing system

**Decision (Matt specification / #173).** The user wants better evidence and better works on their platforms, not a second agent account, upload path or more installed skills. ContentOps owns the two production lines, original content, assets, rights, approvals, publication and feedback. Easel supplies selected, versioned creative tools. Do not move the pin, add another ledger, or silently route model calls to an external harness.

**Diagnosis.** On ContentOps `1c6f6539`, the read-only skill doctor scanned the rollback runtime as “pinned” and missed the configured active v0.3 path. Installation therefore did not even imply discovery. Conversely a file being discovered does not mean its instructions were loaded by a host, its bytes verified, or that its actions are allowed. The candidate takes the directory and skill layout from the active registry. A deliberate local checkout is labelled separately. The browser-card refusal is not a broken publish path to bypass.

| Pinned upstream domain | What to reuse / not reuse here | Acceptance / boundary |
|---|---|---|
| Discovery (9) | Feed legally obtained candidate URLs to the current research intake; no browser scraping, account or cookie migration. | Source, retrieval time, rights and deduplication. No online discovery grant was added. |
| Planning (16) | Account/audience/story planning as references after actual intent and author interview; preserve separate X/Zhihu editorial directions. | Version and loading source; a file in the catalog is not a host test. No second content calendar. |
| Creation (52) | Keep native video compositor/adapter and approved publisher-specific formatting. Reuse the paper evidence locator and source-linked visual-plan validator for both lines (below). Portrait/landscape blur reframe is a candidate; compare annotated labels on a phone. | Previous 7.2 s local compositor test below; no new release-quality assertion. Native graphic cards stay gated on browser isolation. |
| Publishing (20) | Keep legal local packages and already-authorized platform adapters. Do not delegate publication to Easel/OpenClaw merely because a publisher exists. | Local, native draft and public URL are separate. Human review and platform permissions stay with ContentOps. |
| Attribution (11) | Only consider read-only analyses over explicitly permitted data using existing 24h/72h/7d observations. | Missing is UNKNOWN; views are not sales; no second datastore or unapproved metric import. |
| Basics (6) | Keep ContentOps as entry, pin registry as identity. No new gateway, calendar, accounts, keys or paid tools. | Source identity and deny paths, not “version 0.3.0” alone. |

Counts are rows in the [frozen upstream mapping](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/docs/skill-function-mapping.md): 114 in this pin, **not 114 adopted skills**. [Upstream main inspected](https://github.com/ZJU-REAL/Easel/tree/93bf975c460eb263ced6b27a7662845cc6dee0c3) lists 118; record-card, paper2video, paper-promotion and Toutiao publisher are upstream-only additions. The two trees can report the same package version. The general [skill CLI](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/easel/commands/skill.py) dispatches to an agent, not a universal free local executor. Root Apache-2.0 does not relicense the vendored AGPL gzh-design component.

### Thin slice: locate source pages before writing a technical article or scene

During the existing routed pre-copy phase, attach one **authorized, trusted, small, text-layer PDF** under the private project's `00_preresearch/sources/`. In the existing identified primary/official evidence item add `"local_pdf":{"file":"source.pdf","sha256":"<sha256 of exact file>"}`. Do not check source documents into Git. Existing non-PDF projects need no migration. A workspace outside the checkout must explicitly export the normal CONTENTOPS_OUTPUT_ROOT path; this read-only command does not open a host .env just to discover it. Run:

```text
python scripts/preresearch.py locate-paper --project projects/<routed-project> --source-id S1 --find "literal phrase from the paper"
```

The adapter uses the source's evidence ID (never follows its URL), active verified tree, reviewed parser blob and local pdfplumber only. It runs the frozen [upstream text parser](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/paper-explainer/scripts/paper_ingest.py) on immutable copies; not its normal CLI, which can load .env and upload to MinerU. No OCR, art extraction, automatic installer or cloud fallback. Output: paper fingerprint, parser identity, physical page numbers or explicit no-match/no-text result. A reviewer opens those pages and checks claim, chart context, rights and scope before citing the paper in an article or storyboarding a shot. Pages are **leads, not verified facts**; formulas, ligatures, vector artwork, multi-column reading order and print-vs-PDF page numbering need human checks. This command neither writes copy nor approves/packages/publishes. Input limits: 16 MiB, 120 pages, 45 seconds; not a general-purpose untrusted-document sandbox.

### Optional: check a source-linked illustration plan or video storyboard before rendering

```text
python scripts/preresearch.py check-visual-plan --project projects/<routed-project> --source-id S1 --plan storyboard/visual-plan.json
```

Use an existing Easel slide plan scoped to one primary source (ordinary topics do not need slides). Each page declares `source_ref: "S1"`. Every figure, if present, uses an object with plan-relative PNG/JPEG `path`, a nonempty `alt`, and `sha256`. The command resolves only those project-local inputs and checks the reviewed active script against the pinned tree. It executes **only** native `validate_plan` in an isolated Python process, never the render, audit or CLI dispatcher. The validator checks declared hierarchy, slide types, claim text, information density, rhythm, theme and layout constraints. Figures are checked for digest, format and header dimensions, not asserted to be licensed or pixel-perfect. Receipts returned on stdout have page and issue category, not internal paths or source text. This is a planning aid for article illustrations and video storyboards, **not** a third output line or an editorial approval.

**Real public source test:** the exact [Transformer paper v7](https://arxiv.org/abs/1706.03762v7) (PDF SHA-256 `bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697`, 15 physical pages) was passed through the ContentOps CLI. The pinned text parser found “scaled dot-product attention” on page 4; independent Poppler also matched page 4 **and** pages 1 and 5. This exposed a meaningful limitation: page hits are *not exhaustive*. The same evidence item also drove a one-slide plan with one original 400×160 diagram. Removing its claim returned slide 1/claim; a changed figure fingerprint blocked the plan. The public paper and image are not committed or republished.

Real asset acceptance is separate. Independent tests of Easel's `audit` used original diagnostic PNGs: even six correctly sized high-contrast frames without an authentic native render report were rejected. Another set was rejected for a missing frame, wrong size, near-blank frames and missing report. We did **not** fabricate the missing report. No browser render or public platform write was permitted.

**Next, in business order:** (1) Try the page locator on one actual future-intelligence article or video the author is already making. (2) Trial upstream blur reframe on the same approved technical master in landscape and portrait against the existing export; compare clip length, audio tail, small-label readability on a phone and minutes of manual fixes. Reject a rendition that cuts off code or diagrams. (3) Use the optional upstream structured slide-plan validator with traceable local originals (below). Independently inspect actual rendered pages when available; do not turn on the current browser renderer until it can run isolated and deliver portable HTML with ALT. Upstream chart-visualization can send values to a remote AntV service; do not feed private values. Change default tooling only after repeatable gains, not because a tool returned zero. Read [upstream slide implementation](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/builtin/paper-explainer/scripts/render_slides.py).

**Dot cloud A/B and real parser smoke (2026-12-27; isolated exact-file projection, not a complete authenticated Git clone):** the frozen 114 SKILL.md files matched the recorded Git blobs. On an otherwise identical installation with a rollback sentinel, main exposed 0/114 genuine active skills; the changed router exposed 114/114. This is discovery only. Two locally authored PDFs exercised the frozen parser: a phrase found on physical page 2 of 2; missing phrase returned no pages; an image-only page returned NO_TEXT_LAYER; altered bytes blocked before parsing. No account, network parser, figures or production work were used. These measurements do not compare quality or time on an author's actual article.

**Matt delivery path:** [Dev-Workbench §8](https://github.com/Xander-Xai/X-SuperPlay-Dev-Workbench/blob/main/README.md) → resolve audience/stop criteria using existing requirements → this spec → tickets within [#173](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/173): (1) correct active discovery vs rollback; (2) bind one existing research source to the offline tool; (3) demonstrate positive, missing, tampered and unauthorized/no-network cases. [Frozen Matt skill definitions](https://github.com/mattpocock/skills/tree/255351f0a1d3a3a1b6fcf87200c1110f5e8c5777/skills/engineering) were inspected directly. Ticket 1 is independent; ticket 2 requires an installed, verified active parser; ticket 3 depends on both and is not permission to publish. Follow the Matt methods; native slash commands were not invoked on a personal coding host. Check the PR for the tested code identity and results. After local review compare the same technical topic with/without lookup for minutes to find the correct page, number of incorrect citations and author corrections. Do not enlarge the integration if it saves no work. New real platform drafts, audience metrics, portrait readability, multi-host loading and production quality are **not established by this change**.

## Current operating decision (2026-12-18): keep the compositor, trial one derivative

**Read this before the historical inventory.** The production identity is [the active pin](../runtime/easel-pins.json) (v0.3.0, bb3c8ff0463f36c202454d74171682ba6e470cb1), not the v0.2.1 snapshot below. The v0.2.1 pin and its `.runtime/easel/` tree were retired on 2026-12-31; only v0.3.0 is declared. This section records a technical trial on ContentOps f633d16. It does not change any default, grant, source-of-truth registry or production decision.

Recut note (`main @ 0bbe073d`): Easel v0.3.0 remains frozen at `bb3c8ff`; PR `#444` (`fa527ff5`) hardened runtime safety/preflight, while production video QC and real operational gains remain `NOT_RUN`.

| Evidence on the frozen pin | What this supports | What it does not prove |
|---|---|---|
| Clean isolated upstream checkout; all 1,073 Git blob identities matched the repository's [upstream manifest](../runtime/easel-workbench-upstream-tree.json). | Auditable, reproducible engine identity. | All skills installed or useful on the owner's machine. |
| One locally authored three-shot, 720×960 silent storyboard, 2.4 s per shot with Chinese captions. Native `skills/builtin/auto-short-video/scripts/assemble.py` and [the repo adapter](../scripts/assemble_easel.py) each emitted a decodable 7.2 s H.264 MP4 from identical inputs. The wrapper invoked the pinned composer and burned the captions in another pass. | Easel does actual composition. ContentOps owns project-local delivery, caption handling and higher-level gates. Keep both; the wrapper is not a replacement renderer. | A released episode, Linux/Windows parity, a full human review, audience response or superiority over a non-Easel engine. |
| Frozen upstream `skills/shared/scripts/reframe.py`, blur mode, generated 1280×720 and 720×1280 local review copies from the same master without model, payment or platform actions. | A concrete extra use: repurpose one owned screen tutorial or architecture explanation into landscape and portrait drafts. | An integrated production route, native app display, proof the small text is readable on a phone, or minutes saved. |
| [v0.3 card preview](../scripts/render_cards.py) explicitly returned `CANDIDATE_BROWSER_ISOLATION_REQUIRED`. | Keep this route gated. | Do not invoke a legacy/alternate route to evade that gate. |

**How to try this without expanding the stack.** Use one already approved local master and its traceable, rights-cleared assets. Keep the source unchanged. In a fresh isolated workspace verify the active engine identity and files first. Only for the above local media test, call the pinned upstream reframe tool on the master with `reframe -i <local-master.mp4> -o <new-preview.mp4> --ratio 16:9 --mode blur --size 1280x720`; for portrait use a **different new** output, `9:16`, and `720x1280`. Use only trusted self-produced inputs and a fresh output directory, never an existing deliverable. Never grant gateway/model access or publishing authority for this trial. Decode both files, check duration + audio against master, inspect titles, screenshots and captions at start/middle/end on each target device. Editing, rights, account-specific QC and named human approval remain required. The deliberately short, silent technical master in this trial **FAILED** production QC (including resolution and script checks); it is not M3 acceptance.

**Bounded decision rule (proposed, not a measured result).** Compare the normal manual edit with the review-only derivatives on two real, already planned items, within the existing time budget. Keep at least one useful derivative per item only if the owner can read it at target size, rights and QC hold, and median hands-on edit time drops by at least 20% without increasing correction rounds. Otherwise stop the derivative experiment, keep the original masters, and continue with the existing editing workflow. Do not conclude that the compositor is redundant because a reframe experiment fails.

**Do not remove or turn on by association.** No Web host, gateway, account login, remote TTS, paid image/video model or auto-publication is needed for these results. Leave those routes at their existing authorization boundaries. Move an unused local wrapper toward retirement only after mapping active callers (including older projects, CLI, UI and CI), testing a reversible opt-out and an alternative on the same input, and recording a working rollback in an isolated branch. Retain original artifacts and rights/QC evidence. Do not alter or prune the pinned upstream tree: doing so invalidates its verification.

## Branch and evidence status

The inventory below describes the **pinned v0.2.1 runtime plus the `main`
snapshot recorded below**. The v0.3.0 workbench candidate is tracked separately
in the current-candidate audit that follows; it does not change the production
pin or silently update the historical capability rows.

| Fact | Value (snapshot verified 2026-11-04) |
|---|---|
| Branch in that snapshot | `main` at `218c91d` |
| `main` | contains ADR-016, `config/registry/platforms.json`, `src/contentops/content_kernel/` and `src/contentops/graphic/` |
| PR #101 | **merged** 2026-11-02 (`92c41f4`); it carries the platform registry and Bundle code this document inventories |
| ADR-016 approval | The ADR records `Accepted — Owner authorization, 2026-11-02` (commit `8cc4c07`). That is the approval evidence in this repository; no separate approval artifact is linked here. If one is required, it is an open Owner decision. |

A capability described as present in the snapshot rows below was present in the then-pinned `.runtime/easel/` tree (v0.2.1, retired 2026-12-31) and on `main`.

## Current v0.3.0 candidate audit (2026-11-13)

The candidate is separate from the pinned production runtime:

| Fact | Evidence / status |
|---|---|
| Candidate | `D:\Projects\_worktrees\easel-v030-rebuild-20261113b` |
| Upstream identity | commit `bb3c8ff0463f36c202454d74171682ba6e470cb1`; archive/tree digest `c26fc96a653c0ff25ef3bc7486eee372c81f44e67d5ff2c30f1786c63c7d4ec8` |
| Source and overlay | On 2026-11-13 the candidate verified 1071/1071 baseline blobs and 14 declared tuning/profile files, with no missing, changed, extra or unsafe files. Both account profiles were regenerated from the then-current DNA. Code has since changed; this historical result is not a fresh verification. The preceding `easel-v030-rebuild-20261113` candidate remains separate: it has one task-created extra file whose deletion was blocked by automatic review |
| Frontend | On 2026-11-13 `npm ci` and `npm run build` succeeded with Node 24.16.0/npm 11.13.0; the five dist files and destination were verified and recorded in `runtime/easel-workbench-frontend-build.json`. Current bytes were not rechecked in the subsequent implementation work. The install reported five audit findings (one moderate, three high, one critical); they have not been remediated |
| Offline task adapter | A 2026-11-13 version passed 18 tests and a localhost HTTP task returned its draft and receipt. The adapter has since changed and the current version has not been rerun. Its executor is a deterministic scaffold, not Easel Agent or model execution |
| TTS and shared card scripts | The candidate tree contains `skills/shared/scripts/tts.py` and `render_card.py`. Their presence is discovery only: the existing V1 TTS call selects the production runtime, and the v0.3 browser-based card path remains blocked pending isolation. No v0.3 TTS or card execution is established by this inventory |
| Workbench host | Ambient Python remains `HOST_BLOCKED` on `sse_starlette`; no cleanly isolated upstream Easel host has been served. A separate candidate-local environment served `--offline-tasks-only` on loopback and was stopped after profile selection, draft creation and receipt readback over HTTP. This mode imports no Easel and makes no GitHub call. Browser E2E remains unverified |
| Production runtime | Still v0.2.1 / `3fe2d9904c1619281ef57f81d9ee0b7854998399`; `runtime/easel.lock.json` is unchanged |

These historical checks document one source and frontend rebuild plus an
offline adapter execution. They do not establish that subsequent changes pass,
a second clean-environment rebuild, real Agent isolation, gateway execution,
browser acceptance, production migration, or human/Founder approval.

## Why this file exists

ADR-016 adopts the full Easel system as the production base, but the **verified**
surface is still narrow. Without a written inventory, "Easel is the base" gets
misread as "Easel's capabilities are already integrated".

This file separates five states that are routinely conflated:

| State | Meaning | Evidence required |
|---|---|---|
| `UPSTREAM_DECLARED` | The pinned tree names the capability (SKILL.md, script or route). | the path exists in the pinned tree (`.runtime/easel-v030/`, v0.3.0); the snapshot rows below recorded the retired v0.2.1 `.runtime/easel/` tree |
| `RUNTIME_PRESENT` | The file is present and byte-verified against the pin. | `scripts/verify_easel_runtime.py` |
| `INTEGRATED` | This repository has an adapter or CLI that calls it. | a repo path in this document |
| `EXECUTABLE_VERIFIED` | It was actually run here and produced a receipt or artifact. | a receipt or artifact |
| `PRODUCTION_ALLOWED` | A human approved it for production use. | a written approval |

A capability can be `UPSTREAM_DECLARED` + `RUNTIME_PRESENT` and still be
`INTEGRATED: no`. That is the normal case in this repository.

## What is actually called

**Six** upstream scripts are executed. All are invoked as subprocesses; none is
imported as a Python module. (The earlier count of two was written before the
card and article lines landed in PRs #149 and #152; it is corrected here.)

| # | Upstream path | Adapter / caller | State | Effects |
|---|---|---|---|---|
| 1 | `skills/openclaw/auto-short-video/scripts/assemble.py` | `scripts/assemble_easel.py` (also reached from `scripts/m5_production.py`) | `INTEGRATED` + `EXECUTABLE_VERIFIED` | local render; no network |
| 2 | `skills/shared/scripts/tts.py` | `scripts/run_v1.py` | `INTEGRATED` + `EXECUTABLE_VERIFIED` (V1 only) | edge-tts; network |
| 3 | `skills/shared/scripts/render_card.py` | `scripts/render_cards.py` | `INTEGRATED` + `EXECUTABLE_VERIFIED` | local HTML→PNG; no network |
| 4 | `skills/openclaw/card-design/scripts/card_audit.py` | `scripts/render_cards.py` | `INTEGRATED` + `EXECUTABLE_VERIFIED` | local density gate; no network |
| 5 | `skills/openclaw/gzh-design/scripts/validate_gzh_html.py` | `scripts/render_article.py`, `scripts/production_gates.py` | `INTEGRATED` + `EXECUTABLE_VERIFIED` (GZH) | local validation; no network |
| 6 | `skills/openclaw/gzh-design/scripts/wrap_preview.py` | `scripts/render_article.py` | `INTEGRATED` + `EXECUTABLE_VERIFIED` (GZH) | local HTML wrap; no network |

Notes:

- `assemble.py` is run on a storyboard copy with subtitle fields stripped; the
  adapter burns subtitles separately to work around an upstream Windows path bug.
  The upstream file is never modified.
- `tts.py` is used by **V1 only**. M5 narration uses Windows SAPI and does not
  call `tts.py`.
- The card and article scripts (3–6) are pure-local: HTML in, PNG or validated
  HTML out. They carry no network, credential or provider effect.
- `scripts/package_code_animation_sample.py` was retired on 2026-12-31 (Issue
  #550 Round 10) together with the per-caption-line card collage chain
  (`scripts/build_motion_film.py`, `scripts/split_narration_lines.py`,
  `scripts/build_code_animation_sample.py`, `scripts/presenter_opening.py`).
  `scripts/render_cards.py` is the remaining card adapter caller.
- One upstream ASGI app (`web/app.py`) is served through
  `src/contentops/easel/host.py` behind `GuardMiddleware`, loopback only. The
  production host requires every module imported by `web/app.py`; a v0.3.0
  workbench additionally requires a verified frontend build manifest. Missing
  source or artifact evidence keeps it `HOST_BLOCKED`. `HOST_READY` is **not**
  publication authority and does **not** mean the OpenClaw agent is isolated.

## Inventory

Legend: U = `UPSTREAM_DECLARED`, R = `RUNTIME_PRESENT`, I = `INTEGRATED`,
E = `EXECUTABLE_VERIFIED`, P = `PRODUCTION_ALLOWED`.

| Capability | Category | Upstream path | U | R | I | E | P | Adapter / evidence | Effects | Blocker / next action |
|---|---|---|---|---|---|---|---|---|---|---|
| Video composition | render | `skills/openclaw/auto-short-video/scripts/assemble.py` | ✔ | ✔ | ✔ | ✔ | ✘ | `scripts/assemble_easel.py` | none | keep as the renderer |
| V1 narration | voice | `skills/shared/scripts/tts.py` | ✔ | ✔ | ✔ | ✔ | ✘ | `scripts/run_v1.py` | network (edge-tts) | V1 only; M5 uses SAPI |
| Card render + density gate | media | `skills/shared/scripts/render_card.py`, `skills/openclaw/card-design/scripts/card_audit.py` | ✔ | ✔ | ✔ | ✔ | ✘ | `scripts/render_cards.py` (PR #149) | none | keep as the card line |
| GZH article validate + wrap | media | `skills/openclaw/gzh-design/scripts/validate_gzh_html.py`, `wrap_preview.py` | ✔ | ✔ | ✔ | ✔ | ✘ | `scripts/render_article.py` (PR #152) | none | keep as the article line |
| Creator workbench | host | `web/app.py` | ✔ | ✔ | ✔ (guard) | ✘ | ✘ | `src/contentops/easel/host.py`; v0.3.0 candidate has a verified frontend manifest and offline task adapter | loopback only | earlier `--workbench` API run used a process without proven credential isolation; exact-allowlist `--workbench` attempt failed byte verification before bind. Exact-allowlist offline-only profile/draft/receipt flow passed and was stopped; browser E2E and real Agent remain gated |
| OpenClaw agent | agent | `easel/openclaw_*`, `openclaw/` | ✔ | ✔ | ✘ | ✘ | ✘ | CLI package metadata: v2026.10.5; no ContentOps execution adapter or active gateway verified | network, account | execution not wired; isolation and one-task authorization remain unverified |
| Gateway | agent | `easel/gateway_*` | ✔ | ✔ | ✘ | ✘ | ✘ | none | network, account | not wired |
| Persona / profile | agent | `easel/persona.py`, `profiles/` | ✔ | ✔ | ✘ | ✘ | ✘ | projection helper: `scripts/easel_profile.py`; candidate offline profile API | none | validated profiles are exposed by the offline API; browser verification pending |
| Skill library | skills | `skills/openclaw/` (114 dirs) | ✔ | ✔ | ✘ | ✘ | ✘ | discovery only via `scripts/skill_route.py` | varies | none registered as executable |
| Shared media scripts | media | `skills/shared/scripts/` (48 files) | ✔ | ✔ | ✘ (46 of 48) | ✘ | ✘ | `tts.py` and `render_card.py` are the integrated ones | varies | evaluate per production bottleneck |
| CLI (`chat/doctor/gateway/ping/skill`) | cli | `easel/cli.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none (`host.py` presence-checks only) | network, account | never invoked |
| Platform publish skills / scripts | publish | `skill-*-upload`, `skill-*-publisher`, `*_publish.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none | network, credentials | denied by guard and driver |
| Image / video / audio / ASR ops | media | `ai_image.py`, `ai_video.py`, `audio_*.py`, `asr.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none | network, paid | evaluate against existing adapters |
| Voice clone / multi-voice | voice | `voice_clone.py`, `multivoice.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none | network, paid, rights | rights-cleared sample required |
| Subtitle / reframe / background / slideshow / beatsync | media | `subtitle_ops.py`, `reframe.py`, `remove_bg.py`, `slideshow.py`, `beatsync.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none | local | evaluate per bottleneck |
| Doc convert / mindmap / card render | media | `doc_convert.py`, `mindmap.py`, `render_card.py` | ✔ | ✔ | ✔ (render_card) | ✔ (render_card) | ✘ | `render_card.py` via `scripts/render_cards.py`; doc_convert/mindmap none | local | render_card integrated; the other two are graphic-line candidates |
| Install / upgrade tooling | ops | `install_tool.py` | ✔ | ✔ | ✘ | ✘ | ✘ | none | installs deps | `install`/`upgrade` are forbidden tokens |

Exact counts are facts about the pinned tree on 2026-11-02: **114** directories
under `skills/openclaw/`, **48** `*.py` files under `skills/shared/scripts/`.
Separately, the runtime verification covers **982 blobs** — files checked against
the pin, not 982 capabilities. Blob count, skill-directory count and shared-script
count are three different measurements and must not be added together.

## Deliberately not integrated

No capability is adopted merely because it exists in the pinned tree. Each
adoption is a separate evaluation with its own acceptance and receipt
(ADR-016 D6). In particular:

- The 114 OpenClaw skills are **not** registered as executable capabilities.
  `runtime/skill-registry.json` declares only `media-use`, and that adapter is
  the HyperFrames `media-use` adapter, not an Easel skill.
- Discovery (`scripts/skill_route.py`) reads SKILL.md front matter and never
  executes anything; every resolution carries `execution_authorized: false`.
- Publishing, login, credential, environment-install, settings-write and delete
  routes are denied before upstream by `src/contentops/easel/guard.py`, and the
  coding-agent driver forbids `publish/login/credential/token/install/upgrade`
  tokens in any step (`src/contentops/easel/driver.py`).

## What this document does not do

- It does not grant execution authority. Authority stays with the adapters,
  runtime locks and grant gate described in [SKILL-REGISTRY.md](SKILL-REGISTRY.md).
- It does not replace `config/registry/platforms.json`. The platform registry
  remains the only machine-readable platform source.
- It does not approve any capability for production. None of the capabilities
  listed here has production authorization (`P = ✘`).

## Verification

Reproduce the facts above on a host with the pinned runtime:

```bash
python scripts/verify_easel_runtime.py --resolve-tag
python scripts/easel_host.py status
python scripts/skill_route.py --doctor
```

Recorded on 2026-11-02: 982/982 blobs verified; host `HOST_ADAPTER_PRESENT /
HOST_BLOCKED`; 114 OpenClaw skill directories; 48 shared scripts. The 982 blob
count is a file-integrity result, not a capability count.

## Next actions (design only)

1. **P1 — capability bridge.** Choose one read-only or purely local skill and run
   discovery → authorization → execution → receipt end to end. Do not run the
   library.
2. **P2 — media reuse evaluation.** Score image, ASR, subtitle, audio, background
   removal and reframe against the implementations this repository already has.
   Reuse only where it replaces a real bottleneck.
3. **P3 — guarded workbench / agent.** Resolve the dependency and security review
   first; then design approved agent tool calls. Publishing and login stay out.
