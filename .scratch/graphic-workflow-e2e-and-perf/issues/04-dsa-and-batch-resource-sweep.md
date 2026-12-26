# 04: Graphic DSA and Micro-Bottleneck Sweep (Operations, Themes, Articles, Scoped Chromium)

**What to build:** Replace quadratic scans, repeated text joins, double image reads, and per-image Chromium cold starts across graphic operations, WeChat/Toutiao themes, article packaging, copy quality, and HTML image routing with hash-indexed data structures and scoped resource reuse, keeping all deterministic outputs and isolation invariants intact.

**Blocked by:** 01

**Status:** done

- [x] `graphic_operations` indexes `content-index.csv` by `(platform, account, content_id)` in $O(I)$ (eliminating $O(R\cdot I)$ scan) and removes duplicate `analyze_post()` computation while preserving identical report JSON
- [x] `wechat_theme` deduplicates Markdown link footnotes via `dict[str, int]` ($O(F)$ instead of $O(F^2)$) with identical footnote numbering and HTML output
- [x] `copy_quality` hoists `" ".join(texts)` out of the filler-phrase comprehension (single-pass scan) with identical diagnostics
- [x] `articles` uses a `seen_hashes: set[str]` for data-URI deduplication ($O(M)$ instead of $O(M^2)$) and reuses the post-TOCTOU HTML digest in `build_receipt()` without weakening TOCTOU checks
- [x] `toutiao_theme` + `x_image` avoid double full-file reads of multi-MB images by inspecting in-memory bytes or headers once
- [x] `image_router` supports a scoped `HtmlRenderSession` / shared headless Chromium browser across `ensure_inline_images()` (creating and closing an isolated fresh Playwright page per image, falling back cleanly to single-shot launch when called standalone); verified by tests and H3 probe in `.scratch/spikes/H3/` (Coordinator to record measured H3 result in `spec.md`)
- [x] All affected suites (`test_graphic_operations.py`, `test_wechat_theme.py`, `test_toutiao_deliver.py`, `test_image_router.py`, `test_copy_quality*`, `test_render_article*`, `test_graphic_e2e_offline.py`) pass

## Comments

### 2026-12-26 — Ticket 04 Implementation & Verification

- **Production files modified (7):**
  - `scripts/graphic_operations.py`: built `claimed_by_key[(platform, account, content_id)]` during the single `index` pass ($O(R\cdot I) \to O(R+I)$), hoisted `max_window_hours`, and reused `post_windows[id(post)]` from the per-post `analyze_post()` call.
  - `src/contentops/graphic/wechat_theme.py`: added optional `footnote_index: dict[str, int] | None = None` to `_render_inline`, `_render_quote`, `_render_table`, `_render_list` and wired `footnote_index = {}` in `render_markdown_to_wechat_html()` ($O(F^2) \to O(F)$).
  - `src/contentops/workflow/copy_quality.py`: hoisted `joined = " ".join(texts)` out of the `FILLER_PHRASES` comprehension and filtered `filler_lines` against `filler_hits` (short-circuiting when empty).
  - `src/contentops/graphic/articles.py`: replaced linear data-URI scan with `seen_hashes: set[str]` ($O(M^2) \to O(M)$) and reused `p.html_sha256 or _sha256(p.html)` in `build_receipt()` while keeping all 3 TOCTOU `check_inputs()` calls intact.
  - `src/contentops/publish/x_image.py` & `src/contentops/graphic/toutiao_theme.py`: added `image_facts_from_bytes(data, name)` and switched `inspect_raster_image()` to parse already-loaded bytes once instead of reading each image twice.
  - `src/contentops/graphic/image_router.py`: added lazy-boot `HtmlRenderSession` context manager (1 headless Chromium browser, fresh isolated `new_page` closed in `finally` per image, clean single-shot fallback when `html_session is None`), wired into `ensure_inline_images()` / `generate_graphic_image()` / `_run_html_provider()` / `_compose_cover_overlay()`, hoisted `doc_lines` in `audit_strategy_ledger()`, and reused `state["image_sha256"]` in `record_visual_review()` (preserving HEAD `14410bc0`'s `load_strategy_config` cache & lazy PIL).

- **TDD Red-Green & SHA-256 Parity:** All 6 modified test files were verified RED before production edits and had bit-for-bit identical SHA-256 hashes after GREEN (zero post-RED test modifications).

- **H3 Probe (`.scratch/spikes/H3/bench_h3.py`, real Chromium on host, 4 inline 1600×900 HTML images):**
  - Baseline (per-image cold start): `4` Chromium launches, `6746.73 ms` (`[1792.52, 1599.59, 1740.67, 1612.58] ms`).
  - Scoped `HtmlRenderSession`: `1` Chromium launch, `2361.74 ms` (`[1384.19, 326.67, 204.57, 217.72] ms`).
  - Result: **2.86× speedup (65.0% wall-time saved)**, `sha256_exact_match_all: true`, `pixel_exact_match_all: true` across all 4 images.

- **Test Results (all PASS, exit 0):**
  - `python tests/test_graphic_operations.py`: 12/12 OK
  - `python tests/test_wechat_theme.py`: All wechat_theme tests passed (7/7)
  - `python tests/test_copy_quality.py`: 15/15 OK
  - `python tests/test_render_articles.py`: 38/38 OK
  - `python tests/test_toutiao_deliver.py`: 6/6 OK
  - `python -m pytest tests/test_image_router.py -q`: 23/23 passed
  - `python tests/test_graphic_e2e_offline.py`: 5/5 passed
  - Extra regression checks: `test_x_post.py` (39/39), `test_graphic_experiments_fallback.py` (6/6)
