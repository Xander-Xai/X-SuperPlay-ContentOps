# Platform Integration Status

> 2026-12-22 · Both accounts can plan all seven graphic platforms (14 targets). The Owner confirmed X handles for `x-superplay-1024` (Chinese, `XanderShi_`) and `x-superplay-future-intelligence` (English, `Xandersenai`). The X-only legacy slug `x-superplay-english` aliases 1024 for handle lookup. Live acceptance remains `NOT_RUN`. Dual-account video is separately `PLANNED`. Xiaohongshu remains video-only.

[English](PLATFORM-INTEGRATION-STATUS.md) | [简体中文](PLATFORM-INTEGRATION-STATUS.zh-CN.md)

> What this repository can actually do per platform. Data lives in
> [`config/registry/platforms.json`](../config/registry/platforms.json); the
> decision behind it is [ADR-015](adr/ADR-015-platform-placeholders-and-content-bundle.md).
> A row is a statement about **this branch**, never about the portfolio.
>
> Last regenerated from the registry: 2026-12-08, `main` at `7afd0c9d` — the
> registry still has 9 rows, one `INTEGRATED` (`x`) and eight `PLANNED`.
> Last verified: 2026-12-29 (`feat/522-local-ops-dual-drafts`, PR #527; Refs #522, #251). Added read-only local operations & dual-draft-box reconciliation view (`src/contentops/platforms/dual_draft_view.py` and `scripts/dual_draft_view.py`) annotating `data_source` (`manual_backfill` / `platform_readback` / `cache` / `unknown`), account isolation, URL normalization conflicts, version mismatches, and read-only `draft_attempts` marker scanning without auto-retry, network calls, or registry changes. Registry statuses (`1 INTEGRATED / 8 PLANNED`) and live platform execution/readback (`NOT_RUN`) are unchanged.
> Last verified: 2026-12-29 (`feat/520-unified-platform-matrix`, PR #526; Refs #520, #251). Added read-only unified matrix view (`src/contentops/platforms/unified_matrix.py` and `scripts/platform_matrix.py`) combining `graphic_specs.capability_matrix()`, `video_specs.capability_matrix()`, raw platform YAMLs (including `publish_semantics` and `supports_draft`), and `config/registry/platforms.json` into 14 rows (8 graphic with X split into `x_short_post`/`x_article` + 6 video) plus 4 excluded platforms. Flags unregistered channels, immediate-publish risks, unverified draft paths, account bindings, and unverified outcome claims without modifying the registry. Registry statuses (`1 INTEGRATED / 8 PLANNED`) and live platform execution/readback (`NOT_RUN`) are unchanged.
> Last verified: 2026-12-28 (historical X draft reconciliation guard; live status unchanged `NOT_RUN`).
> Last verified: 2026-12-27. Registered VIDEO rows point to the shared adaptation, STRICT producer and offline package. Bilibili metrics remain separate. None has a verified external draft channel. Bilibili native horizontal must be an independently reviewed external selection; native end-to-end render remains unverified in this slice (no new renderer or actual 16:9 media, no gate relaxations).
> Last verified: 2026-12-27 (main sync onto `origin/main` @ `d3f7fb43`: preserves #441 ASR egress/cost authorization, #442 compose lock/recovery, #443 graphic visual evidence and #444 Easel runtime safety). Registry platform statuses and live-readback `NOT_RUN` are unchanged; no live platform delivery was performed.
> Last verified: 2026-12-26 (re-cut of #424 on `main` @ `176973ae`; Refs #253 #255 #295; supersedes the remaining #421 graphic clauses). Current graphic briefs that declare `visual_evidence_required` enforce the declared per-image role/origin/ALT/AIGC/rights/placement contract, bind image and rights-document bytes into copy approval and receipts (`visual_binding`), and require a bound receipt before handoff (an unbound local receipt is `RECONCILE_DELIVERY`, never promoted). The Studio preview check normalises Windows newlines; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (`feat/graphic-account-isolation-image-strategy`, based on `main` @ `bf1a62f2`). `graphic-platforms.yaml` drops the unused `wechatsync:weixin` and `tweepy:api-v2` channels; WeChat `wechatpy:draft` requires `account_credential_slot`; the GZH registry row names `gzh_deliver.py` as the draft entry; graphic delivery resolves per-account browser profiles and checks the logged-in identity. Registry statuses (`1 INTEGRATED / 8 PLANNED`) and live readback (`NOT_RUN`) are unchanged.
> Last verified: 2026-12-26. Local video planning now uses the exact FFprobe display ratio of the primary display stream (excluding attached cover artwork and timed thumbnails), with sample aspect and rotation, and refuses unknown geometry or artwork-only files. A cached package without current aspect evidence must be repacked. Platform requirements are unchanged; no native account check, upload or publication was performed.
> Last verified: 2026-12-24 (`feat/x-articles-wechatsync-draft`, PR #420). X Articles long-form drafts now support draft-only sync via `wechatsync:x` (`draft_only: true`, anti-replay + readback, never publishes), while X short posts remain `MANUAL_ONLY`; `graphic-platforms.yaml` adds `rules_provenance` and `compliance` metadata; `platform_delivery.py health` adds offline pre-flight channel readiness; Zhihu records `native_format: markdown` with `sync_input_format: html`; Weibo renders headings/code/tables and pre-uploads inline images; CSDN/Zhihu linearize tables for mobile and tighten container-scoped image readback; Juejin uses `.runtime/juejin-browser`; WeChatSync enforces extension `>= 2.0.11`. Registry statuses (`1 INTEGRATED / 8 PLANNED`) and live-readback honesty (`NOT_RUN`) remain unchanged.
> Last verified: 2026-12-22, `main` @ `b23c3870`. Registry stays 9 rows: 1 `INTEGRATED` (`x`) and 8 `PLANNED`. `wechatsync:x` has `draft_only: false` (`NO_DRAFT_CHANNEL`). Juejin channel is `playwright:juejin`. Live account readback is `NOT_RUN`.
>
> Last verified: 2026-12-21, baseline `07f10311`. Zhihu and CSDN now have platform-specific delivery code (`zhihu_deliver.py`, `csdn_deliver.py`). The registry remains 9 rows at `PLANNED` (`ACCOUNT_NOT_PUBLIC`) and the publication count remains 0. `PLATFORM_CODE_ABSENT` no longer applies to those two rows.
> Last verified: 2026-12-13 (post-merge #259). Re-read `delivery_gate.py` and
> `content_kernel/handoff.py` on `main`; the permission-classified blockers and the
> approved-Bundle gate are as described below. The registry still has 9 rows, one
> `INTEGRATED` (`x`) and eight `PLANNED`; no publication count moved. This entry
> records the squash commit's 2026-12-13 date, not a new change in behaviour.
> Last verified: 2026-12-12 — `src/contentops/platforms/delivery_gate.py` now
> classifies each blocker by the permission it revokes: delivery refuses only when a
> blocker revokes `PLATFORM_DELIVERY`/`EXTERNAL_WRITE`, a production-only blocker
> becomes a recorded `required_conditions`, and an unknown code fails closed;
> `content_kernel.handoff` checks `bundle.status == approved` before the structural
> rules. No registry row changed and no publication count moved.
> Last verified: 2026-12-11 (P0 security branch) — every graphic delivery path now
> authorizes before any network/browser action, and the video uploader re-verifies
> the bound, unexpired delivery grant at the consumer. No registry row changed and
> no publication count moved.
> Last verified: 2026-12-08 — re-checked the registry rows and corrected the
> pinned Easel identity below; no registry row changed and no publication count
> moved.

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
