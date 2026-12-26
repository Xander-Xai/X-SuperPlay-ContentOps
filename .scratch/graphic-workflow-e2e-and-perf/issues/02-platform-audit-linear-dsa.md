# 02: Linear-Time Keyword Scoring and Single-Pass Platform Audit

**What to build:** Replace the $O(K^2)$ nested substring deduplication scan in platform keyword scoring with an $O(K)$ hash-set algorithm and eliminate redundant full-body markup stripping and title scoring inside platform auditing, while maintaining 100% exact output equivalence across Chinese and mixed-Latin articles.

**Blocked by:** 01

**Status:** done

- [x] Output-parity tests prove `platform_audit.keyword_scores()`, `suggest_tags()`, `build_digest()`, `title_terms_missing_from_body()`, and `audit()` produce identical keys, scores, ordering, and tie-breaking compared to the baseline behavior on Chinese, English, and mixed technical articles (including long 5k–10k char inputs and Latin identifiers > 16 chars)
- [x] Substring redundancy elimination runs in $O(K)$ using a `covered_substrings` hash set (leveraging descending score order) plus a bounded fallback only for rare long tokens
- [x] `platform_audit.audit()` strips body markup and scores the title once, reusing the results across tag suggestion, digest building, and title-term checks
- [x] Isolated benchmark spike in `.scratch/spikes/H1/` measures before/after latency on a 5k–10k char Chinese technical article; measured result is recorded below (note: `spec.md` left untouched per parallel-ticket file isolation for Coordinator sync)
- [x] All relevant existing tests (`test_platform_audit*` / `test_graphic_compliance_seo_ops.py` / `test_graphic_workflow.py` / `test_graphic_e2e_offline.py`) pass

## Comments

### 2026-12-26 — Implementation & H1 Verification

- **Files modified:**
  - `src/contentops/platforms/platform_audit.py`: replaced $O(K^2)$ nested substring scan in `_keyword_scores_from_clean()` with $O(K)$ `covered_substrings: set[str]` (`_COVERED_SUBSTR_MAX_LEN = 16`) + `kept_long: list[str]` exact fallback for rare >16-char tokens; refactored `audit()` and `audit_search_readiness()` to strip body markup once and score title once while keeping all public function signatures unchanged.
  - `tests/test_graphic_compliance_seo_ops.py`: added `PlatformAuditLinearAndSinglePassTests` covering exact key/score/order/tie-break parity (empty, markup-only, pure Chinese, pure English, >16-char boundary tokens, tie-breaks, >5.5k-char mixed article) and single-pass call-count assertions.
  - `.scratch/spikes/H1/bench_h1.py` (gitignored spike): 6,191-char realistic Chinese + mixed-Latin technical article (1,442 kept keywords, 10 long >16-char tokens), 5 timed runs after 1 warmup.

- **TDD RED / SHA-256 Anti-Cheating Proof:**
  - RED run before modifying `platform_audit.py`: `Ran 23 tests in 0.184s — FAILED (failures=2)`:
    - `test_audit_strips_body_markup_once_and_scores_title_once`: `AssertionError: 3 != 1 : expected _strip_markup(body) once, got 3`
    - `test_audit_search_readiness_derived_strips_body_markup_once`: `AssertionError: 2 != 1 : expected _strip_markup(body) once in audit_search_readiness, got 2`
  - Pre-implementation SHA-256 of `tests/test_graphic_compliance_seo_ops.py`: `8a6a89846fd7e06e4a0c14c2229d7ef4d0886b9fea6aa252b52e7f25fd515303`
  - Post-implementation SHA-256 of `tests/test_graphic_compliance_seo_ops.py`: `8a6a89846fd7e06e4a0c14c2229d7ef4d0886b9fea6aa252b52e7f25fd515303` (IDENTICAL)

- **H1 Measured Results (`.scratch/spikes/H1/bench_h1.py`, 6,191 chars, 1,442 kept keywords, 10 >16-char tokens, 5 runs):**
  - `keyword_scores()` median: **222.35 ms -> 12.02 ms** (**18.50x speedup**; before runs `[221.96, 223.43, 221.89, 223.36, 222.35]`, after runs `[12.01, 12.33, 12.08, 12.02, 11.92]`)
  - `audit()` median: **225.43 ms -> 14.03 ms** (**16.07x speedup**; before runs `[225.43, 259.5, 245.89, 224.46, 225.29]`, after runs `[14.03, 13.93, 14.16, 14.15, 13.99]`)
  - Output parity: `keyword_scores_exact_order_and_values=true`, `suggest_tags_exact=true`, `build_digest_exact=true`, `title_terms_missing_exact=true`, `audit_exact=true`.

- **Test Results:**
  - `python tests/test_graphic_compliance_seo_ops.py`: `Ran 23 tests in 0.169s — OK`
  - `python tests/test_graphic_workflow.py`: `36/36 ok`
  - `python tests/test_graphic_e2e_offline.py`: `All 5 offline graphic E2E tests passed in 2.89s.`
