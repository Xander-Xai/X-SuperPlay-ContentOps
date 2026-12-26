# 03: Single-Pass Preflight Gate and Single-Read Research Verification

**What to build:** Eliminate redundant file reads, parent-directory manifest walks, and repeated image SHA-256 hashing across graphic delivery preflight, receipt sanitization, pre-copy research, and creator-grill verification, while preserving every fail-closed tamper/staleness check and keeping the historical `precopy-research/v1` SHA-256 fingerprint byte-identical.

**Blocked by:** 01

**Status:** done

- [x] A single-pass preflight evaluation seam (`graphic_preflight.evaluate_preflight` or scoped context in `graphic_brief`) runs brief validation, upstream review, copy-style audit, reference-link parity, image review evidence, and writing-context check once per delivery invocation without re-reading `article.md` 4–7× or re-hashing images 3–4×
- [x] `build_delivery_brief()` computes `writing_context_payload()` once (not twice), and `writing_context_payload()` reads each config/style-sample file once as bytes for both rendering and SHA-256 hashing
- [x] `sanitize_receipt()` is pure over its inputs (no hidden disk read or implicit re-evaluation against global `ROOT`), with backward-compatible caller handling so no receipt field disappears
- [x] `preresearch.check()` reads the 5 research artifacts and brief once as bytes, computing the exact byte-identical historical `precopy-research/v1` SHA-256 fingerprint; `creator_grill` avoids redundant full `preresearch.check()` re-execution and reads `creator-grill.md` once as bytes
- [x] Regression tests confirm `STALE`, `IMAGE_VISUAL_REVIEW_REQUIRED`, `REFERENCE_LINKS_MISSING`, `PRECOPY_RESEARCH_STALE`, `CREATOR_GRILL_REQUIRED`, and historical fingerprint parity remain strictly enforced
- [x] Isolated spy benchmark in `.scratch/spikes/H2/` records before/after file-read and SHA-256 call counts per delivery target (H2 numbers reported for Coordinator `spec.md` update)
- [x] All graphic gate, brief, preresearch, creator-grill, and E2E suites pass

## Comments

### 2026-12-26 — Implementation & H2 Measurement Evidence

- **Modified / Created files:**
  - `src/contentops/platforms/graphic_preflight.py` (new single-pass `PreflightReport` + `evaluate_preflight(...)`)
  - `src/contentops/platforms/graphic_brief.py` (request-scoped `scoped_read_cache()`, single ancestor `daily-manifest.json` walk, single-read `_render_writing_context_and_sources`, single `writing_context_payload` in `build_delivery_brief`, pure/preflight-aware `sanitize_receipt` with Windows URI slash normalization and full backward compatibility)
  - `src/contentops/workflow/preresearch.py` (single `read_bytes()` per artifact in `check()`, byte-identical historical `precopy-research/v1` SHA-256 framing, $O(E)$ dict-indexed union-by-size source grouping in `_evidence_check()`, reuse `report["artifacts_sha256"]` in `approve()`)
  - `src/contentops/workflow/creator_grill.py` (single `read_bytes()` of `creator-grill.md`, lightweight `preresearch.fingerprint()` fallback instead of full `preresearch.check()`, optional `research_sha256` parameter)
  - `tests/test_unified_graphic_gates.py` (5 new tests covering single-pass preflight I/O, pure `sanitize_receipt`, `build_delivery_brief` single-read, `preresearch.check` single-read + historical SHA-256 parity, `creator_grill` single-read + `research_sha256` reuse, and all fail-closed negative gates)
  - `.scratch/spikes/H2/bench_h2.py` (gitignored isolated spy benchmark)

- **H2 Spy Benchmark Results (`.scratch/spikes/H2/bench_h2.py`, 2 generated PNG images + approved research + creator grill + shared master + batch copy review):**
  - Full delivery preflight + receipt sanitization: **138 total reads -> 33 total reads (-76.1%)**, `image_sha256`: **6 -> 2 (-66.7%)**, `article.md`: **11 -> 2 (-81.8%, 1 `read_text`)**, `master-article.md`: **2 -> 1 (-50%)**, `daily-manifest.json`: **5 -> 1 (-80%)**, `00_preresearch/*` artifacts: **32 -> 5 (-84.4%)**, `creator-grill.md`: **2 -> 1 (-50%)**, `config/accounts/*`: **48 -> 9 (-81.3%)**, wall time **44.17 ms -> 19.52 ms (-55.8%)**.
  - Existing untouched legacy 3-step sequence: **138 -> 73 reads (-47.1%)**.
  - `build_delivery_brief()`: **31 -> 8 reads (-74.2%)**.
  - `preresearch.check()`: **14 -> 7 reads (-50.0%, 5 `read_bytes` across the 5 artifacts)**.
  - `creator_grill.check_creator_grill()`: **17 -> 7 reads (-58.8%)** standalone; **17 -> 2 reads (-88.2%)** with `research_sha256`.

- **Verification Suites (all PASS):**
  - `python -m pytest tests/test_unified_graphic_gates.py -q` — 20 passed
  - `python tests/test_delivery_brief.py` — 26 tests OK
  - `python tests/test_precopy_research.py` — 28 tests OK
  - `python tests/test_creator_grill.py` — OK
  - `python tests/test_style_samples.py` — 5 tests OK
  - `python tests/test_graphic_daily.py` — 11 tests OK
  - `python tests/test_copy_review_integrity.py` — 29 tests passed
  - `python tests/test_graphic_e2e_offline.py` — 5 tests passed
