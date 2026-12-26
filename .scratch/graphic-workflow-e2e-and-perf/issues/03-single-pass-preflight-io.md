# 03: Single-Pass Preflight Gate and Single-Read Research Verification

**What to build:** Eliminate redundant file reads, parent-directory manifest walks, and repeated image SHA-256 hashing across graphic delivery preflight, receipt sanitization, pre-copy research, and creator-grill verification, while preserving every fail-closed tamper/staleness check and keeping the historical `precopy-research/v1` SHA-256 fingerprint byte-identical.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] A single-pass preflight evaluation seam (`graphic_preflight.evaluate_preflight` or scoped context in `graphic_brief`) runs brief validation, upstream review, copy-style audit, reference-link parity, image review evidence, and writing-context check once per delivery invocation without re-reading `article.md` 4–7× or re-hashing images 3–4×
- [ ] `build_delivery_brief()` computes `writing_context_payload()` once (not twice), and `writing_context_payload()` reads each config/style-sample file once as bytes for both rendering and SHA-256 hashing
- [ ] `sanitize_receipt()` is pure over its inputs (no hidden disk read or implicit re-evaluation against global `ROOT`), with backward-compatible caller handling so no receipt field disappears
- [ ] `preresearch.check()` reads the 5 research artifacts and brief once as bytes, computing the exact byte-identical historical `precopy-research/v1` SHA-256 fingerprint; `creator_grill` avoids redundant full `preresearch.check()` re-execution and reads `creator-grill.md` once as bytes
- [ ] Regression tests confirm `STALE`, `IMAGE_VISUAL_REVIEW_REQUIRED`, `REFERENCE_LINKS_MISSING`, `PRECOPY_RESEARCH_STALE`, `CREATOR_GRILL_REQUIRED`, and historical fingerprint parity remain strictly enforced
- [ ] Isolated spy benchmark in `.scratch/spikes/H2/` records before/after file-read and SHA-256 call counts per delivery target and updates `.scratch/graphic-workflow-e2e-and-perf/spec.md` (H2)
- [ ] All graphic gate, brief, preresearch, creator-grill, and E2E suites pass
