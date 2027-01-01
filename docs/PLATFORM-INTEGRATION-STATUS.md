# Platform Integration Status

> Last verified: 2027-01-01 (registry re-check after the unified video master chain #587: the VIDEO rows' `owner` now names `scripts/make_content.py` instead of the deleted `scripts/produce_video.py`; easel capability/blockers and statuses are unchanged — **1 `INTEGRATED` / 8 `PLANNED`**; live platform execution/readback remains `NOT_RUN`).
> Last verified: 2026-12-30 — baseline verification against `main` @ `0d95aae2` (Strategy merged into `strategy/`; `gzh-Future-Intelligence` dead refs updated to `scripts/gzh_deliver.py`; `strategy_platform_status.json` mirrored from `archive-before-merge-20261230`). Registry statuses remain **1 `INTEGRATED` / 8 `PLANNED`** and live platform execution/readback remains `NOT_RUN`.

[English](PLATFORM-INTEGRATION-STATUS.md) | [简体中文](PLATFORM-INTEGRATION-STATUS.zh-CN.md)

**Current scope (2026-12-22).** Both accounts can plan all seven graphic platforms (14 targets). The Owner confirmed X handles for `x-superplay-1024` (Chinese, `XanderShi_`) and `x-superplay-future-intelligence` (English, `Xandersenai`). The X-only legacy slug `x-superplay-english` aliases 1024 for handle lookup. Live acceptance remains `NOT_RUN`. Dual-account video is separately `PLANNED`. Xiaohongshu remains video-only.

> What this repository can actually do per platform. Data lives in
> [`config/registry/platforms.json`](../config/registry/platforms.json); the
> decision behind it is [ADR-015](adr/ADR-015-platform-placeholders-and-content-bundle.md).
> A row is a statement about **this branch**, never about the portfolio.
>
> The registry has 9 rows, one `INTEGRATED` (`x`) and eight `PLANNED` (last regenerated from the registry on 2026-12-08 at `main` `7afd0c9d`).

## How to read a status

| Status | Means | Requires |
|---|---|---|
| `PLANNED` | No bound public account and no publication authority, even when a transport exists | nothing (a placeholder) |
| `INTEGRATED` | Platform-specific code exists here and its offline tests pass | code + tests |
| `TESTED` | A real local run produced a receipt | code + tests + a run |
| `PILOT_READY` | A real platform draft was created | previous + a draft |
| `PRODUCTION_ACCEPTED` | A work was published and a receipt recorded it | previous + URL + human review |

A placeholder is not progress. `PLANNED` never means "configured", `INTEGRATED`
never means "published", and no row implies account access, metric ingestion or
publication authority. Delivery runners exist for both content lines; they raise
a row only when a real account is bound and a real receipt exists.

## Nine registry rows

| Platform | Local entry | Pipeline | Local status | Publish mode | Easel capability | Blocker |
|---|---|---|---|---|---|---|
| 抖音 douyin | `douyin` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`; the uploader needs an operator grant and Douyin's policy acknowledgement |
| 小红书 xiaohongshu (video) | `xiaohongshu_video` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`, `RIGHTS_UNRESOLVED` |
| B站 bilibili | `bilibili` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`, `PUBLISH_NOT_IMPLEMENTED` (public counters can be read into a receipt) |
| 视频号 wechat_channels | `shipinhao` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC` |
| 公众号 wechat_official_account | `wechat_article` | `GZH_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`, `RIGHTS_UNRESOLVED`; `gzh_deliver.py` stops at draft readback, the external runtime diagnostic is `VERIFY_ONLY` |
| X | `x` | `X_EDITORIAL` | `INTEGRATED` | `MANUAL_ONLY` | `ABSENT` | — |
| 知乎 zhihu | `zhihu` | `ARTICLE_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `UPSTREAM_DECLARED` | `ACCOUNT_NOT_PUBLIC`; code is `zhihu_deliver.py`; no committed redacted receipt |
| CSDN | `csdn` | `ARTICLE_EDITORIAL` | `PLANNED` | `DRAFT_ONLY` | `ABSENT` | `ACCOUNT_NOT_PUBLIC`, `EASEL_CAPABILITY_ABSENT`; code is `csdn_deliver.py`; no committed redacted receipt |
| YouTube | `youtube` | `VIDEO` | `PLANNED` | `NOT_IMPLEMENTED` | `ABSENT` | `ACCOUNT_NOT_PUBLIC`, `EASEL_CAPABILITY_ABSENT` |

`x` is the only non-`PLANNED` row, and it is deliberately narrow: the X post
gate packages a post and stops at `AWAITING_MANUAL_PUBLISH`. There is no branch
that returns `PUBLISHED`, `PublishMode.API` raises, and no metric is ingested.
That gate is this repository's own; it is not a claim of execution authority
for any other X repository.

`PLATFORM_CODE_ABSENT` no longer applies to Zhihu or CSDN: both rows have a delivery script and offline tests. They stay `PLANNED` because no public account is bound and no redacted draft receipt is committed. The publication count is still 0. CSDN and YouTube still have no upstream Easel capability.

## Planning across platforms (2026-11-16)

`scripts/platform_adapt.py plan` turns the account DNA and the delivery specs into
one row per platform the account declares: the shape required, the limits a packer
must respect, whether the master cut satisfies it or a second render is needed, and
the account's recording policy. It does not change any status above — planning is
not a publication, and every row here still reports what has actually happened on a
platform, which is nothing.

Its inputs are the two things this document already treats as authoritative: the
registry (`config/registry/platforms.json`) for evidence, the specs
(`config/platforms/video-platforms.yaml`) for shape. Where they disagree the
disagreement stays visible: a platform can have a spec and still be `PLANNED`.

## Read-only local views

- `python scripts/platform_matrix.py` — the unified `contentops.unified-platform-matrix/v1` view combines the registry, `graphic_specs.capability_matrix()`, `video_specs.capability_matrix()` and the raw platform YAMLs into 14 rows (8 graphic, with X split into `x_short_post`/`x_article`, plus 6 video) and 4 excluded platforms. It flags unregistered channels, immediate-publish risks, unverified draft paths, account bindings and unverified outcome claims without modifying the registry.
- `python scripts/dual_draft_view.py` — the read-only `contentops.dual-draft-view/v1` view (OSS-04) combines redacted local records and a read-only `draft_attempts` scan into one normalized snapshot, annotating each row's `data_source` (`manual_backfill` / `platform_readback` / `cache` / `unknown`), account isolation, URL-normalization conflicts and version mismatches. It never auto-retries, calls the network, reads credentials or writes files.

## Verified boundaries (condensed)

- **Video line.** Registered VIDEO rows point to the shared adaptation, STRICT producer and offline package. Bilibili metrics remain separate, no video target has a verified external draft channel, and native horizontal Bilibili output must be an independently reviewed external selection; native end-to-end render remains unverified in this slice (no new renderer, actual 16:9 media or gate relaxation).
- **Graphic evidence and accounts.** A current graphic brief declaring `visual_evidence_required` enforces the per-image role/origin/ALT/AIGC/rights/placement contract and binds image and rights-document bytes into copy approval and receipts (`visual_binding`); a bound receipt is required before handoff, and an unbound local receipt enters `RECONCILE_DELIVERY` rather than being promoted. Studio preview comparison tolerates Windows newlines. Per-account browser profiles and logged-in identity checks isolate the two accounts; `graphic-platforms.yaml` uses `wechatpy:draft` with an `account_credential_slot` for WeChat, and the GZH row names `gzh_deliver.py` as the draft entry.
- **Channel rules.** `graphic-platforms.yaml` records `rules_provenance` and `compliance` per platform; `platform_delivery.py health` reports offline channel readiness (`READY_LOCAL` / `MANUAL_FALLBACK`, with `live_login_verified: false`) and rule freshness. Zhihu uses `native_format: markdown` with `sync_input_format: html`; Weibo renders headings/code/tables and pre-uploads inline images; CSDN/Zhihu linearize tables for mobile and tighten container-scoped image readback; Juejin uses `.runtime/juejin-browser`; WeChatSync requires extension `>= 2.0.11`.
- **Delivery gate and handoff.** `delivery_gate.py` classifies each blocker by the permission it revokes: delivery refuses only when a blocker revokes `PLATFORM_DELIVERY` / `EXTERNAL_WRITE`, a production-only blocker becomes a recorded `required_conditions`, and an unknown code fails closed; `content_kernel.handoff` checks `bundle.status == approved` before the structural rules. Every graphic delivery path authorizes before any network/browser action, and the video uploader re-verifies the bound, unexpired delivery grant at the consumer. Formal non-X draft authority and UNKNOWN-attempt reconciliation are specified in [the delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) §2.2.
- **Planning inputs.** Local video planning uses the exact FFprobe display ratio of the primary display stream (excluding attached cover artwork and timed thumbnails), with sample aspect and rotation, and refuses unknown geometry or artwork-only files; a cached package without current aspect evidence must be repacked.
- **Platform code.** Zhihu and CSDN have platform-specific delivery code (`zhihu_deliver.py`, `csdn_deliver.py`); `PLATFORM_CODE_ABSENT` no longer applies to those rows. They, and every other non-X row, remain `PLANNED` with no publication count moved.

## Graphic delivery channels (not registry rows)

`config/platforms/graphic-platforms.yaml` shapes and hands off the graphic line
to seven platforms. Three of them have no registry row, by design — a delivery
channel is not a platform status:

| Platform | Registry row | Canonical entry | Channel | Allowed accounts |
|---|---|---|---|---|
| `wechat_article` | yes, `PLANNED` | `scripts/gzh_deliver.py` | `wechatpy:draft` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `zhihu` | yes, `PLANNED` | `scripts/zhihu_deliver.py` | `wechatsync:zhihu` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `csdn` | yes, `PLANNED` | `scripts/csdn_deliver.py` | `wechatsync:csdn` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `x` | yes, `INTEGRATED`, `MANUAL_ONLY` | `scripts/x_deliver.py`, `scripts/x_longform.py` | short posts: manual package (`MANUAL_ONLY`); X Articles: `wechatsync:x` (`draft_only: true`, never publishes) | `x-superplay-english`, `x-superplay-1024`, `x-superplay-future-intelligence` (no handle inheritance) |
| `juejin` | **no** | `scripts/juejin_deliver.py` | `playwright:juejin` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `toutiao` | **no** | `scripts/toutiao_deliver.py` | `wechatsync:toutiao` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `weibo` | **no** | `scripts/weibo_deliver.py` | `wechatsync:weibo` | `x-superplay-future-intelligence`, `x-superplay-1024` |
| `xiaohongshu_image` | **no** — `excluded` | — | — | — |

`xiaohongshu_image` was removed from the registry and excluded from the graphic
line on 2026-11-09 by operator instruction: the whole Xiaohongshu platform
belongs to the VIDEO line. The exclusion is recorded in the spec file, not left
implicit.

## GitHub — proof infrastructure, not a platform

GitHub is **not** a row in `platforms.json`. It has no pipeline, no account and
no publish target; the loader requires all three to carry a value, so a row
would force a false one. GitHub's role is recorded here instead.

| Field | Value |
|---|---|
| Row kind | `INFRASTRUCTURE` |
| Integration state | `NOT_APPLICABLE` — there is nothing to integrate |
| Publish target | `NOT_A_PUBLISH_TARGET` |
| Metrics | `NONE` |
| Local code | none; the only relation is this repository's own history and CI |

## Easel upstream coverage

Easel v0.3.0 (active production pin, `bb3c8ff`; v0.2.1 is the rollback tree)
names login, adaptation and publishing support for several platforms. That is an
upstream statement, not a verified capability here. Each registry row records
the binding as `easel_capability`: `UPSTREAM_DECLARED` with the upstream skill
path, or `ABSENT`. No row is `verified_here: true`; the host itself is guarded
and its readiness depends on the interpreter's installed packages (`HOST_READY`
in the verified workbench venv; `HOST_BLOCKED` on interpreters missing host
modules).

| Coverage | Platforms |
|---|---|
| Named upstream | douyin, xiaohongshu, bilibili, wechat_channels, wechat_official_account, zhihu |
| Not covered upstream | csdn, youtube, x |
| Upstream only, outside the portfolio | kuaishou — no local row, by design |

Six of nine platforms are named upstream. That is a fact about Easel, never a
limit on the nine-platform scope: CSDN, YouTube and X are native ContentOps
work, not gaps to be explained away. ADR-016 makes Easel the production base,
but an upstream declaration still does not raise a local platform above
`PLANNED`.

## Regenerate and check

```bash
python scripts/platforms.py check
python scripts/platforms.py list --json
python tests/test_platform_registry.py
```

Adding a platform means adding one row plus its evidence. It never means adding
a second production system.


## #219 shared copy (merged)

Merged via PR #219 (12f9065d): six-platform offline package projection from reviewed shared copy. It does not create platform drafts, authorize publication, or change registry status or publication counts. Real-account operator acceptance remains pending; #211/#208 stay open for that.
