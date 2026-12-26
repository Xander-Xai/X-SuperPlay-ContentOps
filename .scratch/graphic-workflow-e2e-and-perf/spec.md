# Spec: Graphic Workflow Standardized Offline E2E Verification, Structural Deepening & Algorithmic Efficiency

**Status:** ready-for-agent
**Baseline Commit:** `14410bc0` (`origin/fix/426-graphic-chain-tests-perf`, including PR #425 + Issue #426)
**Workflow:** AI Hero (`mattpocock/skills@255351f0a1d3a3a1b6fcf87200c1110f5e8c5777`)

## Problem Statement

The 7-platform graphic workflow (`wechat_article`, `zhihu`, `csdn`, `juejin`, `toutiao`, `weibo`, `x`) is functionally live and has been published across platforms, and Issue #426 (`14410bc0`) already resolved `image_router.load_strategy_config()` YAML caching, `CSafeLoader`, lazy PIL import, and the hardcoded experiment date. However, four concrete engineering gaps remain:

1. **No single fast standardized offline E2E verification seam**: existing tests isolate single modules or mock away all 7 delivery modules with 3-line stubs, forcing operators to either trust fragmented unit tests or verify platforms one by one. This blind spot allowed a live `UnboundLocalError` in Toutiao image-review failure handling (`gate_dict` referenced before assignment) to survive CI.
2. **Algorithmic & data-structure bottlenecks ($O(K^2)$ / $O(R\cdot I)$ / $O(F^2)$)**: keyword scoring performs an $O(K^2)$ nested substring scan over thousands of CJK n-grams and repeats markup stripping; operations reporting performs an $O(R\cdot I)$ scan of the historical content index; WeChat footnote deduplication is $O(F^2)$, article data-URI deduplication is $O(M^2)$, and copy-quality filler scanning re-joins the full text 14 times in a comprehension.
3. **Redundant disk I/O & repeated SHA-256 hashing across preflight gates**: validating a single graphic delivery target currently reads `article.md` 4–7 times, hashes generated images 3–4 times, parses `daily-manifest.json` repeatedly up parent directories, and reads the 5 pre-copy research artifacts ~31+ times across `validate_delivery_brief`, `upstream_review_state`, `creator_grill`, and `sanitize_receipt` (which also silently re-reads disk using global `ROOT`).
4. **Shallow copy-pasted orchestration across 7 delivery scripts (~4,973 LOC)**: the 7 platform delivery scripts copy-paste the same ~150-line preflight/gate/attempt/receipt skeleton and 10 copies of `_configure_stdio()`, while `batch_deliver` invokes them via synthetic `argv` lists + `redirect_stdout(StringIO())` instead of a clean Python runner interface. Additionally, HTML image rendering cold-starts a fresh Chromium process per inline image instead of reusing a scoped browser session.

## Solution

Using behavior-preserving TDD vertical slices anchored on a new standardized offline E2E suite:

1. **Standardized Offline E2E Harness + Live Bug Fix**: build a single deterministic offline E2E test suite (wired into CI) that drives the real graphic pipeline end-to-end across all 7 platforms (`daily-manifest` → `preresearch` → `creator_grill` → `writing-context` → `master-article` → `graphic_brief` → `copy_review` → real `*_deliver` dry-run & fake-transport `--execute` → `batch_deliver` → sanitized receipts) plus fail-closed negative cases, and fix the Toutiao `UnboundLocalError`.
2. **DSA & Hot-Path Efficiency Refactors**: replace quadratic/linear-scan hot paths with hash-indexed $O(K)$ / $O(1)$ data structures (keyword scoring substring set, single-pass markup stripping, operations index map, WeChat footnote map, article data-URI set, hoisted filler join, header-only image sniffing, and scoped browser reuse for multi-image HTML rendering).
3. **Single-Pass Preflight Gate & Pure Receipt Sanitizer**: introduce a request-scoped preflight evaluation module so brief validation, upstream review (`preresearch` + `creator_grill` + `copy_review`), writing context, image review, and link parity run once per delivery invocation with zero silent disk reads inside receipt sanitization.
4. **Deepened Shared Delivery Runner (Zero Behavior Regression)**: extract the duplicated preflight/gate/attempt/receipt skeleton and stdio configuration into a deep shared delivery runner module with a thin platform adapter interface, letting each CLI script remain a thin entrypoint and letting `batch_deliver` call the Python interface directly.

## User Stories

1. As a ContentOps operator, I want to run one fast offline command that verifies the entire 7-platform graphic pipeline end-to-end (including positive delivery paths and fail-closed negative gates), so that I do not have to manually test each platform one by one after refactors.
2. As a ContentOps operator, I want Toutiao image-review failure handling to return a structured fail-closed receipt instead of crashing with `UnboundLocalError`, so that unreviewed generated images are cleanly blocked and reported.
3. As a ContentOps operator, I want keyword extraction and platform auditing on long Chinese/mixed articles to run in linear $O(K)$ time with exact output parity, so that multi-platform packaging and copy review stay fast as article length grows.
4. As a ContentOps operator, I want single-target and batch graphic delivery preflight checks to read each source file and hash each image once per invocation rather than 3–7 times, while preserving every fail-closed tamper and staleness check (`STALE`, `IMAGE_VISUAL_REVIEW_REQUIRED`, `REFERENCE_LINKS_MISSING`, `PRECOPY_RESEARCH_STALE`, `CREATOR_GRILL_REQUIRED`).
5. As a ContentOps operator, I want receipt sanitization to be a pure transformation over provided data (never silently reading disk against global `ROOT`), so that tests and isolated workspaces remain deterministic and hermetically isolated.
6. As a ContentOps operator, I want `preresearch` and `creator_grill` verification to read the 5 research artifacts once as bytes and compute the exact historical SHA-256 fingerprint without changing a single digest byte, so that previously signed research packages never falsely turn `STALE`.
7. As a ContentOps operator, I want multi-image HTML rendering to reuse one scoped headless Chromium browser (with an isolated fresh page per image) instead of spawning a new browser process per image, while falling back cleanly to single-shot execution for standalone calls.
8. As a ContentOps operator, I want operations reporting, WeChat theme rendering, article packaging, and copy-quality checks to avoid quadratic scans and repeated full-text joins as publication history and link counts grow.
9. As a maintainer, I want shared delivery orchestration (brief loading, preflight gates, `delivery_gate`, `draft_attempts` precheck, receipt envelope, and stdio setup) centralized in one deep module behind a small platform adapter interface, so that adding or fixing a gate takes one edit rather than shotgun surgery across 7 scripts.
10. As a maintainer, I want `batch_deliver` to call the shared runner interface directly rather than faking CLI `argv` arrays and capturing `stdout`, while keeping the `batch-delivery-receipt.json` contract and stage ordering (`Stage 1` dry-run → `Stage 2` WeChat/X → `Stage 3` shared WeChatSync → `Stage 4` Juejin) unchanged.
11. As a maintainer, I want every newly added test suite wired into `.github/workflows/ci.yml` and passing `python scripts/dev_check.py`, so that CI green is honest evidence of full coverage.
12. As a ContentOps operator, I want before/after latency and call-count measurements collected via isolated `.scratch/spikes/` scripts (never fabricated), so that performance gains are backed by real evidence on this machine.

## Implementation Decisions

- **Preserve all governance invariants**: do NOT alter `precopy-research/v1` SHA-256 framing, `creator-grill/v1` signing/staleness rules, `delivery_gate` fail-closed semantics, `DRAFT_ONLY` / `publish_authorized: false` ceilings, `.private/wechat.env` isolation, or receipt filename contracts (`*-receipt.json` vs `*-attempt.json` / `*-preview.json` introduced in PR #425).
- **Avoid duplicating Issue #426 work**: `image_router.load_strategy_config()` mtime caching, `CSafeLoader`, lazy PIL imports, and `test_graphic_experiments_fallback.py` UTC dates are already present at baseline `14410bc0`; do not re-implement them.
- **Highest testing seams**:
  - Standardized E2E seam: full offline graphic pipeline through public module/script entrypoints (`graphic_daily`, `preresearch`, `creator_grill`, `graphic_brief`, `copy_review`, all 7 `*_deliver` entrypoints, and `batch_deliver`) using `tmp_path` and injected fake transport adapters (zero network, zero real browser login).
  - Algorithmic/DSA seam: pure in-process public functions (`platform_audit.keyword_scores`, `platform_audit.audit`, `copy_quality.diagnose`, `wechat_theme` renderer, `graphic_operations` aggregator, `articles` planner/runner) tested for exact behavioral equivalence + bounded complexity.
  - Preflight seam: single-pass `evaluate_preflight(...)` returning an explicit `PreflightReport` passed into delivery runners and receipt construction.
  - Delivery runner seam: shared `GraphicDeliveryRunner` module taking a thin `PlatformDeliveryAdapter` interface; existing CLI scripts (`*_deliver.py`) remain thin wrappers preserving all existing CLI flags, exit codes, and receipt schemas for backward compatibility.
- **Scoped HTML render session**: expose an optional `HtmlRenderSession` / `browser` handle on the HTML image provider so batch inline-image generation reuses one Chromium process with an isolated fresh page per image, closing pages in `finally` and closing the browser on exit.

## Testing Decisions

- **What makes a good test**: assert external observable behavior (receipt schemas, status codes, exact blocker codes, sanitized logical paths, fail-closed rejections, output equivalence on real Chinese/mixed-Latin fixtures) rather than internal helper names.
- **TDD anti-cheating gate**: for every ticket, write failing tests first, confirm red output, stage tests (`git add tests/`), implement until green, and verify `git diff tests/` is empty before completion.
- **Benchmarks as isolated spikes**: measure before/after latency and disk/hash counts using throwaway scripts under `.scratch/spikes/` (gitignored) and record measured numbers honestly; never write unmeasured claims.
- **Prior art**: follow the standalone script + `TESTS` / `unittest` pattern used across `tests/test_graphic_daily.py`, `tests/test_batch_deliver.py`, `tests/test_unified_graphic_gates.py`, and wire every new `tests/test_*.py` into `.github/workflows/ci.yml`.
- **Final verification**: run targeted suites per ticket, then run `python scripts/dev_check.py` once before final closeout.

## Out of Scope

- Live platform login, real account draft write/readback, WeChatSync token rotation, or Juejin live browser login (external operator steps).
- Frozen Easel v0.3.0 engine (`.runtime/easel*`, `runtime/easel-pins.json`, `runtime/easel.lock.json`) and video pipeline tracks (Stage 2 of the broader project roadmap).
- Unifying legacy Track A (`bundle.json` / `graphic_studio.py`) with Track B (`daily-manifest.json`) — requires a separate Founder product decision.
- Rewriting all 8 Markdown renderers into a unified IR in this first wave (deferred to a follow-up wave unless requested after the core tickets land).
- Modifying `config/registry/platforms.json` live statuses or authorizing automatic publication.

## Further Notes

### Step 0 Demo Sentence & Hypothesis Ledger

**Demo Sentence:** Running one standardized offline E2E test command verifies the entire 7-platform graphic workflow (positive + fail-closed negative paths) with zero network/browser login, while eliminating the Toutiao `UnboundLocalError`, quadratic keyword/operations scans, and multi-pass preflight I/O duplication — with all existing graphic suites and `dev_check.py` green.

| ID | Hypothesis | Impact if Wrong | Verification Method | Deadline | Measured Result |
|---|---|---|---|---|---|
| H1 | Replacing `platform_audit.keyword_scores()` $O(K^2)$ scan with `covered_substrings` set yields 100% identical outputs and significantly lower latency on 5k–10k char articles | Must adjust tie-breaking or substring-length bound before merging | Property/parity test across real Chinese + mixed-Latin fixtures + `.scratch/spikes/H1/` timing probe | Before closing Ticket 02 | **CONFIRMED (2026-12-26, 6,191-char mixed article, median/5):** `keyword_scores` 222.35ms → 12.02ms (18.50×), `audit` 225.43ms → 14.03ms (16.07×), 100% exact parity |
| H2 | Single-pass `evaluate_preflight()` + single-read `preresearch.check()` preserves 100% of existing `STALE`/tamper/fingerprint contracts while cutting file reads & SHA-256 calls per target by ≥50% | Must revert any caching that risks stale/TOCTOU miss | Full existing graphic test suites + call-count spy in `.scratch/spikes/H2/` | Before closing Ticket 03 | **CONFIRMED (2026-12-26, CSDN fixture w/ 2 generated images):** preflight+sanitize reads 138 → 33 (-76.1%), image SHA-256 6 → 2 (-66.7%), latency 44.17ms → 19.52ms (-55.8%), `00_preresearch/*` reads 32 → 5 (-84.4%), `build_delivery_brief` 31 → 8 (-74.2%), exact fingerprint parity |
| H3 | Sharing one headless Chromium browser across `ensure_inline_images()` (fresh page per image) preserves pixel-identical / deterministic PNG output with lower multi-image wall time | Keep isolated browser-per-image if Playwright page state leaks | Isolated spike in `.scratch/spikes/H3/` + `test_image_router.py` regression | Before closing Ticket 04 | **CONFIRMED (2026-12-26, real headless chromium-1254, 4× 1600×900 HTML assets):** launches 4 → 1, total wall time 6,746.73ms → 2,361.74ms (2.86×, -65.0%), 4/4 PNG SHA-256 & pixel exact match |
| H4 | Extracting shared `GraphicDeliveryRunner` preserves all CLI flags, exit codes, and receipt filename contracts (`*-receipt.json` vs `*-attempt.json`) across all 7 platforms | Keep platform-specific hook overrides at the adapter seam | Full `test_*_deliver*.py`, `test_batch_deliver.py`, `test_unified_graphic_gates.py`, and new `test_graphic_e2e_offline.py` | Before closing Ticket 06 | **CONFIRMED (2026-12-26, Ticket 05):** `delivery_runner.py` extracted, all 7 deliverers expose `run_delivery` + single-pass preflight, 10+ duplicate `_configure_stdio` consolidated onto `console_io.configure_stdio`, `batch_deliver` invokes `run_delivery` directly on real modules; all 20 graphic suites (incl. 5 offline E2E + 56 pytest) and repo/subprocess policy checks PASS |
