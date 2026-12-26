# 04: Graphic DSA and Micro-Bottleneck Sweep (Operations, Themes, Articles, Scoped Chromium)

**What to build:** Replace quadratic scans, repeated text joins, double image reads, and per-image Chromium cold starts across graphic operations, WeChat/Toutiao themes, article packaging, copy quality, and HTML image routing with hash-indexed data structures and scoped resource reuse, keeping all deterministic outputs and isolation invariants intact.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `graphic_operations` indexes `content-index.csv` by `(platform, account, content_id)` in $O(I)$ (eliminating $O(R\cdot I)$ scan) and removes duplicate `analyze_post()` computation while preserving identical report JSON
- [ ] `wechat_theme` deduplicates Markdown link footnotes via `dict[str, int]` ($O(F)$ instead of $O(F^2)$) with identical footnote numbering and HTML output
- [ ] `copy_quality` hoists `" ".join(texts)` out of the filler-phrase comprehension (single-pass scan) with identical diagnostics
- [ ] `articles` uses a `seen_hashes: set[str]` for data-URI deduplication ($O(M)$ instead of $O(M^2)$) and reuses the post-TOCTOU HTML digest in `build_receipt()` without weakening TOCTOU checks
- [ ] `toutiao_theme` + `x_image` avoid double full-file reads of multi-MB images by inspecting in-memory bytes or headers once
- [ ] `image_router` supports a scoped `HtmlRenderSession` / shared headless Chromium browser across `ensure_inline_images()` (creating and closing an isolated fresh Playwright page per image, falling back cleanly to single-shot launch when called standalone); verified by tests and H3 probe in `.scratch/spikes/H3/` recorded in `spec.md`
- [ ] All affected suites (`test_graphic_operations.py`, `test_wechat_theme.py`, `test_toutiao_deliver.py`, `test_image_router.py`, `test_copy_quality*`, `test_render_article*`, `test_graphic_e2e_offline.py`) pass
