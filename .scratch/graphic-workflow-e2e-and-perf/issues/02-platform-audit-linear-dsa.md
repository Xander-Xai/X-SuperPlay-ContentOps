# 02: Linear-Time Keyword Scoring and Single-Pass Platform Audit

**What to build:** Replace the $O(K^2)$ nested substring deduplication scan in platform keyword scoring with an $O(K)$ hash-set algorithm and eliminate redundant full-body markup stripping and title scoring inside platform auditing, while maintaining 100% exact output equivalence across Chinese and mixed-Latin articles.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Output-parity tests prove `platform_audit.keyword_scores()`, `suggest_tags()`, `build_digest()`, `title_terms_missing_from_body()`, and `audit()` produce identical keys, scores, ordering, and tie-breaking compared to the baseline behavior on Chinese, English, and mixed technical articles (including long 5k–10k char inputs and Latin identifiers > 16 chars)
- [ ] Substring redundancy elimination runs in $O(K)$ using a `covered_substrings` hash set (leveraging descending score order) plus a bounded fallback only for rare long tokens
- [ ] `platform_audit.audit()` strips body markup and scores the title once, reusing the results across tag suggestion, digest building, and title-term checks
- [ ] Isolated benchmark spike in `.scratch/spikes/H1/` measures before/after latency on a 5k–10k char Chinese technical article; measured result is recorded honestly in `.scratch/graphic-workflow-e2e-and-perf/spec.md` (H1)
- [ ] All relevant existing tests (`test_platform_audit*` / `test_graphic_compliance_seo_ops.py` / `test_graphic_workflow.py` / `test_graphic_e2e_offline.py`) pass
