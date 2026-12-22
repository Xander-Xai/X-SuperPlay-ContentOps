---
translation_of: README.md
language: en
translation_status: synced
---

# X-SuperPlay-ContentOps

> A multi-platform workflow for independent creators, from topic selection to post-publication review.

[简体中文](README.md) · English

> Last verified: 2026-12-22, `main` @ `b23c3870`. Canonical handoff is `scripts/*_deliver.py` plus `x_longform.py`. Legacy bulk delivery and dispatch are fail-closed (`DEPRECATED_ENTRY_POINT`). X stays `MANUAL_ONLY`. Registry remains 1 `INTEGRATED` / 8 `PLANNED`. Live draft readback is `NOT_RUN`.
>
> Last verified: 2026-12-21, baseline `07f10311`. The seven graphic platforms each have one canonical `scripts/*_deliver.py` entry. The registry remains 9 rows (1 `INTEGRATED`: `x`; 8 `PLANNED`) and the publication count is 0.

ContentOps turns topics, sources, and original material into reviewable articles and videos, prepares each platform handoff, and brings publication receipts and performance data into the next editorial cycle. The long-term goal is to automate the full lifecycle, validating each platform, account, and action in turn.

**The current publishing policy is manual.** X uses a manual handoff package, and WeChat Official Account has an authorization-gated draft workflow. Consult the [platform registry](config/registry/platforms.json) and [integration status](docs/PLATFORM-INTEGRATION-STATUS.md) for other channels. Draft readback, human publication, and performance review each require their own evidence.

## Workflow and dual-line architecture

Both production lines share one evidence layer, account DNA, and signed pre-copy research gate, diverge by medium during production, and fan out by platform spec at delivery. Every stage is gated and leaves a receipt.

```text
strategy & business facts (external repos)   X-SuperPlay-Strategy / OPC-Blueprint
        │  Content Bundle (must be status=approved) + read-only strategy mirror
        ▼
┌─ SHARED EVIDENCE & DECISION ─────────────────────────────┐
│ evidence/ (SourceArtifact · ClaimLedger quote checks)    │
│ hotspots/ (15 sources) / user topic → Account DNA        │
│ → ContentIntent → Brief → PRECOPY_RESEARCH (preresearch) │
└──────────────────────────────────────────────────────────┘
        │
        ├── GRAPHIC_TEXT line (contentops.copy-to-graphic/v1, 7 stages)
        │   brief → outline → draft → images → layout → quality → delivery
        │   entry: make_content.py (6 gates) → scripts/*_deliver.py
        │          (delivery_gate.py before any draft write)
        │
        ├── VIDEO line (contentops.copy-to-video/v1, 10 stages)
        │   brief → audience → research → script → audio → storyboard
        │   → assets → compose → quality → delivery
        │   entry: ingest_recording.py (1024 cropped; FI forbidden)
        │          → make_content.py (8 gates) → Easel v0.3.0 / Huashu
        │          → qc_video.py / ASR backcheck → platform_adapt.py → video_deliver.py
        │
        └── X manual editorial track X_EDITORIAL (MANUAL_ONLY)
            entry: x_deliver.py / x_longform.py (x_daily.py is the ops console)
        │
        ▼
┌─ DELIVERY (packs or drafts only, never auto-publishes) ──┐
│ GRAPHIC / TEXT (graphic-platforms.yaml, 7 platforms):    │
│   API draft    wechat_article (wechatpy:draft)           │
│   Bridge       Wechatsync: zhihu · csdn · toutiao · weibo│
│   Editor       juejin (playwright:juejin, not wechatsync)│
│   Manual only  x (x_deliver.py / x_longform.py)          │
│                                                          │
│ VIDEO (video-platforms.yaml, 6 platforms → external sau):│
│   douyin (douyin_policy_ack) · shipinhao (--draft)       │
│   xiaohongshu_video · bilibili (--tid) · kuaishou*       │
│   youtube (Shorts ≤180s)                                 │
│   * delivery-only, no registry row; excludes tiktok / ig_reels / weibo_video │
└──────────────────────────────────────────────────────────┘
        │
        ▼
   human review → manual publish → human records real URL
   metrics: wechat_metrics.py / bilibili_metrics.py (operator-gated)
            x_learning_loop.py / platform_learning_loop.py (offline CSV)
```

> Status truth: `config/registry/platforms.json` currently has **9 rows** (1 `INTEGRATED`: `x`; 8 `PLANNED`) and 0 published URLs. An uploader exit 0 records `UPLOADER_EXIT_0` only; overseas candidates `threads` / `instagram` / `facebook` remain `PRE_CANONICAL` in [channel-candidates.json](config/registry/channel-candidates.json) and are not read by runtime routing.

## Platform matrix (`main` baseline)

### Graphic / text platforms (7)

| Platform | `platform_id` | Registry status | Line / format | Delivery channel | Key specs / notes |
| --- | --- | --- | --- | --- | --- |
| WeChat Official Account | `wechat_article` | `PLANNED` (`DRAFT_ONLY`) | `GZH_EDITORIAL` / HTML | `gzh_deliver.py` → `wechatpy:draft` | Title 64 / 25, `2.35:1` cover |
| Zhihu | `zhihu` | `PLANNED` (`DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / MD | `zhihu_deliver.py` → `wechatsync:zhihu` | Title 100 / 60, `16:9` cover |
| CSDN | `csdn` | `PLANNED` (`DRAFT_ONLY`) | `ARTICLE_EDITORIAL` / MD | `csdn_deliver.py` → `wechatsync:csdn` | Title 100 / 60, `16:9` cover |
| X | `x` | `INTEGRATED` (`MANUAL_ONLY`) | `X_EDITORIAL` / Text | `x_deliver.py` manual package | **280 weighted chars**; optional `1600×900` + ALT |
| Juejin | `juejin` | none (delivery-only) | `ARTICLE_EDITORIAL` / MD | `juejin_deliver.py` → `playwright:juejin` | Title 100 / 50, `16:9` cover; category and tags required |
| Toutiao | `toutiao` | none (delivery-only) | `ARTICLE_EDITORIAL` / HTML | `toutiao_deliver.py` → `wechatsync:toutiao` | Title 30 / 24, `16:9` cover |
| Weibo | `weibo` | none (delivery-only) | `GRAPHIC_TEXT` / HTML | `weibo_deliver.py` → `wechatsync:weibo` | Headline article: title hard 32, `16:9` cover |

> `xiaohongshu_image` sits under `excluded` in `graphic-platforms.yaml` on `main` (Xiaohongshu belongs to the VIDEO line; see [integration status](docs/PLATFORM-INTEGRATION-STATUS.md)).

### Video platforms (6)

| Platform | `platform_id` | Registry status | Aspect / max duration / size | Title (hard/soft) | Cover / uploader |
| --- | --- | --- | --- | --- | --- |
| Douyin | `douyin` | `PLANNED` | 9:16 / ≤900s / ≤4GB | 55 / 30 | `3:4` req · `sau (douyin)` · needs `douyin_policy_ack` |
| WeChat Channels | `shipinhao` | `PLANNED` | 9:16 / ≤1800s / ≤2GB | 22 / 16 | `3:4` req · `sau (tencent)` · **only `--draft` target** |
| Xiaohongshu (video) | `xiaohongshu_video` | `PLANNED` | 9:16 / ≤300s / ≤1GB | 20 / 20 | `3:4` · `sau (xiaohongshu)` · rights open (#51) |
| Bilibili | `bilibili` | `PLANNED` | 9:16 / ≤3600s / ≤8GB | 80 / 60 | `16:9` · `sau (bilibili)` · `--tid` required; public counters |
| Kuaishou | `kuaishou` | none (delivery-only) | 9:16 / ≤600s / ≤2GB | 30 / 24 | `3:4` · `sau (kuaishou)` |
| YouTube | `youtube` | `PLANNED` | 9:16 / ≤180s / ≤12GB | 100 / 70 | `16:9` · `sau (youtube)` · Shorts vertical window |

## Layer entry points

| Layer | Responsibility | Repository entry points |
| --- | --- | --- |
| Topic and evidence | Bind the account, content intent, sources, and research approval | [Routing](src/contentops/routing/) · [Content contracts](src/contentops/content_kernel/) |
| Production | Produce reviewable article, video, and X editorial outputs | [make_content.py](scripts/make_content.py) · [Easel runtime](docs/UPSTREAM-EASEL.md) |
| Review and handoff | Apply production gates, package for the platform, and check account permissions | [Production gates](scripts/production_gates.py) · [video_deliver.py](scripts/video_deliver.py) · [platform_delivery.py](scripts/platform_delivery.py) |
| Operations | Record actual publication and review metrics by account and reporting window | [Operations loop](docs/PLATFORM-LOCAL-LEARNING-LOOP.md) · [Metrics review](docs/METRICS-REVIEW.md) |

## Quick start

Run these commands with Python from the repository root. They check the local registries, delivery configuration, and development gates.

```bash
python scripts/platforms.py check
python scripts/gzh_deliver.py --help
python scripts/x_deliver.py --help
python scripts/zhihu_deliver.py --help
python scripts/juejin_deliver.py --help
python scripts/toutiao_deliver.py --help
python scripts/csdn_deliver.py --help
python scripts/weibo_deliver.py --help
python scripts/x_longform.py --help
python scripts/dev_check.py
```

`platform_delivery.py list` and `self-test` stay offline diagnostics. `graphic_deliver.py` and `platform_delivery.py dispatch` are fail-closed (`DEPRECATED_ENTRY_POINT`).

See the [runbook](docs/RUNBOOK.md) for production and delivery with real material. The [current state](docs/CURRENT-STATE.md) and linked receipts describe verified capabilities.

## Platform rollout and Orca Bot roadmap

Roll out in order — **Architecture → Spec → Per-platform Dev → Real Verification & Tuning → Orca Bots** — verifying one platform at a time before expanding automation:

1. **One graphic entry per platform**: each platform uses its `scripts/*_deliver.py`. `graphic_deliver.py`, `gzh_workflow_run.py`, and `platform_delivery.py dispatch` cannot write drafts.
2. **Graphic Orca Bots**: allow-lists name only those seven entries and stop at draft readback or a manual package.
3. **M4 · Video line (primary next development focus)**: pick one eligible target (WeChat Channels `--draft` or Bilibili recommended) and run a real film through QC and handoff, then expand to Douyin / Xiaohongshu video / Kuaishou / YouTube.
4. **M5 · Operations loop**: add a pausable review queue, publication receipts, and authorized metrics feeding the next topic cycle.
5. **M6-Video · Video Orca Bots**: once a video platform passes real verification and tuning, enable its dedicated Orca Bot (gated entries only, stopping at human review, writing receipts).

- [Platform rollout & Orca Bot Spec (Chinese)](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — dual-line contracts, M1–M6 acceptance criteria, Orca Bot responsibilities, and GitHub governance.
- [Architecture](docs/ARCHITECTURE.md) · [Platform integration status](docs/PLATFORM-INTEGRATION-STATUS.md) · [Documentation index](docs/INDEX.md).
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE).
