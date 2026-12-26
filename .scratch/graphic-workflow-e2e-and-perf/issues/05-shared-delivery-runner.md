# 05: Deepen 7-Platform Delivery into Shared GraphicDeliveryRunner and Thin Adapter Seam

**What to build:** Consolidate the duplicated ~150-line preflight, gate, regen guard, attempt precheck, receipt envelope, and stdio setup skeleton across the 7 graphic delivery scripts into a deep shared delivery runner module behind a small platform adapter interface, and update `batch_deliver` to invoke the runner's Python interface directly instead of faking CLI `argv` arrays and capturing `stdout`.

**Blocked by:** 01, 03

**Status:** done

- [x] Shared `contentops.platforms.delivery_runner` module owns common preflight evaluation, `delivery_gate.authorize_delivery`, optional image-regen guard, `draft_attempts` precheck, receipt envelope + pure sanitization, and receipt path resolution (`*-receipt.json` vs `*-attempt.json` / `*-preview.json`)
- [x] All 10 duplicate `_configure_stdio()` definitions across graphic delivery scripts are consolidated onto `scripts/console_io.py`
- [x] All 7 `scripts/<platform>_deliver.py` entrypoints delegate shared orchestration to the runner while preserving 100% of existing CLI flags, exit codes, blocker codes, and receipt schemas (backward compatibility verified by every platform test suite)
- [x] `scripts/batch_deliver.py` invokes the shared runner Python interface directly (no fake `argv` construction or `redirect_stdout` scraping where runner interface applies) while preserving Stage 1–4 ordering, shared WeChatSync browser session, manual fallback cards, and `batch-delivery-receipt.json` contract
- [x] All 7 per-platform test suites, `test_batch_deliver.py`, `test_unified_graphic_gates.py`, `test_account_profiles.py`, and `test_graphic_e2e_offline.py` pass without modifying existing assertions

## Comments

### 2026-12-26 — Implementation & Verification Summary

- Added shared `src/contentops/platforms/delivery_runner.py` (`DeliveryRequest`, `DeliveryResult`, `PreflightOutcome`, `canonical_receipt_path`, `run_preflight` backed by `graphic_preflight.evaluate_preflight`, `authorize_delivery`, `check_regen_image_review`, `check_existing_attempt`, `build_and_write_receipt`, `write_failure_receipt`, `write_success_receipt`, `run_platform_delivery`).
- Consolidated duplicate `def _configure_stdio()` definitions across graphic delivery scripts (`batch_deliver.py`, `gzh_deliver.py`, `zhihu_deliver.py`, `csdn_deliver.py`, `juejin_deliver.py`, `toutiao_deliver.py`, `weibo_deliver.py`, `wechat_draft.py`, `platform_delivery.py`, `gzh_wechat_sdk_adapter.py`) plus `x_deliver.py` onto `console_io.configure_stdio()` (preserving `wechat_draft._configure_stdio = console_io.configure_stdio` for existing test patch compatibility; `gzh_workflow_run.py` already used `console_io.configure_stdio()`).
- Refactored all 7 `scripts/*_deliver.py` entrypoints to delegate shared preflight, gate authorization, regen image review, attempt precheck, and sanitized receipt writing to `delivery_runner` and expose `run_delivery(request)`.
- Updated `scripts/batch_deliver.py` to call `delivery_runner.run_platform_delivery(mod, request)` directly when `run_delivery` is present (no fake `argv` or stdout scraping), falling back to `.main(argv, ...)` only for legacy/test-monkeypatched stubs.
- TDD anti-cheating proof: 4 new tests failed RED before implementation, staged via `git add tests/`, and `git diff tests/` remained empty after implementation.
- Verification results (all PASS):
  - `python -m pytest tests/test_account_profiles.py tests/test_gzh_bridge_channel.py tests/test_x_article_sync.py tests/test_batch_deliver.py tests/test_unified_graphic_gates.py -q` → `56 passed`
  - `python tests/test_graphic_e2e_offline.py` → `5 passed` (2.30s)
  - `tests/test_toutiao_deliver.py` (6), `tests/test_zhihu_deliver.py` (10), `tests/test_csdn_delivery.py` (10), `tests/test_juejin_delivery.py` (9), `tests/test_weibo_deliver.py` (11), `tests/test_wechat_theme.py` (all), `tests/test_wechat_draft.py` (25), `tests/test_x_deliver.py` (5), `tests/test_graphic_experiments_fallback.py` (6), `tests/test_delivery_brief.py` (26), `tests/test_delivery_gate.py` (14), `tests/test_graphic_audit_fixes.py`, `tests/test_graphic_compliance_seo_ops.py` (7), `tests/test_graphic_daily.py` (23), `tests/test_shared_copy.py` (11)
  - `python scripts/check_repo_policy.py` → PASS
  - `python scripts/check_subprocess_policy.py` → PASS (611 tracked files, 0 direct process spawns)
  - `git diff --check` → PASS
