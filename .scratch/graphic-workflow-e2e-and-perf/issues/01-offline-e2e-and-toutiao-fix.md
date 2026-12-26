# 01: Standardized Offline E2E Graphic Pipeline Suite & Toutiao Gate Fix

**What to build:** Fix the live `UnboundLocalError` in Toutiao image-review failure handling (`gate_dict` referenced before assignment) and add a single fast, deterministic offline end-to-end test suite (wired into CI) that verifies the entire 7-platform graphic workflow (`daily-manifest` → `preresearch` → `creator_grill` → `writing-context` → `master-article` → `graphic_brief` → `copy_review` → real `*_deliver` dry-run and fake-transport `--execute` → `batch_deliver` → sanitized receipts) including fail-closed negative gates.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Reproducing test demonstrates Toutiao `image_review` failure returns a structured fail-closed receipt (`IMAGE_VISUAL_REVIEW_REQUIRED`) with non-zero exit code instead of raising `UnboundLocalError`
- [ ] Single offline E2E suite (`tests/test_graphic_e2e_offline.py`) executes the real, unmocked upstream gates (`preresearch`, `creator_grill`, `graphic_brief`, `copy_review`, `writing-context`) and all 7 real platform deliverers in dry-run plus `batch_deliver` orchestration (using fake transport adapters for `--execute`, zero network, zero real browser login)
- [ ] E2E suite verifies positive sanitized receipts (no secrets, no host absolute paths, `publish_authorized: false`, `published: false`, `production_ready: false`) and receipt filename separation (`*-receipt.json` vs `*-attempt.json` / `*-preview.json`)
- [ ] E2E suite verifies fail-closed negative gates: stale/missing `creator_grill`, missing reference URL vs `master-article.md`, leaked internal metadata (`production_ready: false` in prose), and unreviewed generated image on Toutiao
- [ ] `tests/test_graphic_e2e_offline.py` runs standalone via `python tests/test_graphic_e2e_offline.py` in < 5 seconds and is wired into `.github/workflows/ci.yml`
- [ ] Existing affected tests (`test_toutiao_deliver.py`, `test_batch_deliver.py`, `test_unified_graphic_gates.py`, `check_repo_policy.py`) pass with zero regressions
