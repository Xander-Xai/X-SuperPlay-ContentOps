# 05: Deepen 7-Platform Delivery into Shared GraphicDeliveryRunner and Thin Adapter Seam

**What to build:** Consolidate the duplicated ~150-line preflight, gate, regen guard, attempt precheck, receipt envelope, and stdio setup skeleton across the 7 graphic delivery scripts into a deep shared delivery runner module behind a small platform adapter interface, and update `batch_deliver` to invoke the runner's Python interface directly instead of faking CLI `argv` arrays and capturing `stdout`.

**Blocked by:** 01, 03

**Status:** ready-for-agent

- [ ] Shared `contentops.platforms.delivery_runner` module owns common preflight evaluation, `delivery_gate.authorize_delivery`, optional image-regen guard, `draft_attempts` precheck, receipt envelope + pure sanitization, and receipt path resolution (`*-receipt.json` vs `*-attempt.json` / `*-preview.json`)
- [ ] All 10 duplicate `_configure_stdio()` definitions across graphic delivery scripts are consolidated onto `scripts/console_io.py`
- [ ] All 7 `scripts/<platform>_deliver.py` entrypoints delegate shared orchestration to the runner while preserving 100% of existing CLI flags, exit codes, blocker codes, and receipt schemas (backward compatibility verified by every platform test suite)
- [ ] `scripts/batch_deliver.py` invokes the shared runner Python interface directly (no fake `argv` construction or `redirect_stdout` scraping where runner interface applies) while preserving Stage 1–4 ordering, shared WeChatSync browser session, manual fallback cards, and `batch-delivery-receipt.json` contract
- [ ] All 7 per-platform test suites, `test_batch_deliver.py`, `test_unified_graphic_gates.py`, `test_account_profiles.py`, and `test_graphic_e2e_offline.py` pass without modifying existing assertions
