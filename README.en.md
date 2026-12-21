---
translation_of: README.md
language: en
translation_status: synced
---

# X-SuperPlay-ContentOps

> A multi-platform workflow for independent creators, from topic selection to post-publication review.

[简体中文](README.md) · English

> Last verified: 2026-12-21, GitHub `main` @ `aea566ef` (PR #385). Syncs graphic-line status: all 7 graphic platforms are built locally or on feature branches and are being consolidated onto `main` one small PR at a time (without raw receipts containing host paths or signed URLs), unlocking graphic Orca Bots alongside video-line (M4) development.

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
        │   entry: make_content.py (6 gates) → render_cards / render_article
        │          → graphic_package / graphic_offline → delivery_gate.py
        │
        ├── VIDEO line (contentops.copy-to-video/v1, 10 stages)
        │   brief → audience → research → script → audio → storyboard
        │   → assets → compose → quality → delivery
        │   entry: ingest_recording.py (1024 cropped; FI forbidden)
        │          → make_content.py (8 gates) → Easel v0.3.0 / Huashu
        │          → qc_video.py / ASR backcheck → platform_adapt.py → video_deliver.py
        │
        └── X manual editorial track X_EDITORIAL (MANUAL_ONLY)
            entry: x_post.py / x_daily.py (280 weighted chars + 1600×900/ALT)
        │
        ▼
┌─ DELIVERY (packs or drafts only, never auto-publishes) ──┐
│ GRAPHIC / TEXT (graphic-platforms.yaml, 7 platforms):    │
│   API draft    wechat_article (wechatpy:draft)           │
│   Bridge       Wechatsync (127.0.0.1:9527):              │
│                zhihu · csdn · juejin* · toutiao* · weibo*│
│                wechat_article (fallback)                 │
│   Manual only  x (MANUAL_ONLY; no publish API)           │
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
| WeChat Official Account | `wechat_article` | `PLANNED` (`DRAFT_ONLY`) | `GZH_EDITORIAL` / HTML | `wechatpy:draft` (API), `wechatsync:weixin` | Title 64 hard / 25 soft, `2.35:1` cover; `wechat_metrics.py` data cube |
| Zhihu | `zhihu` | `PLANNED` | `ARTICLE_EDITORIAL` / MD | `wechatsync:zhihu` | Title 100 / 60, `16:9` cover; no official write API (bridge only) |
| CSDN | `csdn` | `PLANNED` | `ARTICLE_EDITORIAL` / MD | `wechatsync:csdn` | Title 100 / 60, `16:9` cover; keep code fence language tags |
| X | `x` | `INTEGRATED` (`MANUAL_ONLY`) | `X_EDITORIAL` / Text | Manual post (`tweepy` unused) | **280 weighted chars** (CJK=2, URL=23); optional `1600×900` + ALT |
| Juejin | `juejin` | none (delivery-only) | `ARTICLE_EDITORIAL` / MD | `wechatsync:juejin` | Title 100 / 50, `16:9` cover; category & tags required |
| Toutiao | `toutiao` | none (delivery-only) | `ARTICLE_EDITORIAL` / HTML | `wechatsync:toutiao` | Title 30 / 24, `16:9` cover |
| Weibo | `weibo` | none (delivery-only) | `TEXT_EDITORIAL` / Text | `wechatsync:weibo` | `main` baseline is short-post teaser (body 2000 / 140) |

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
python scripts/platforms.py route --platform wechat_article
python scripts/platform_delivery.py list
python scripts/platform_delivery.py self-test
python scripts/dev_check.py
```

See the [runbook](docs/RUNBOOK.md) for production and delivery with real material. The [current state](docs/CURRENT-STATE.md) and linked receipts describe verified capabilities.

## Platform rollout and Orca Bot roadmap

Roll out in order — **Architecture → Spec → Per-platform Dev → Real Verification & Tuning → Orca Bots** — verifying one platform at a time before expanding automation:

1. **Consolidate the 7 graphic platforms onto `main` (M1 / M2 / M3)**: all 7 graphic platforms are built locally or on feature branches (local `DRAFT_VERIFIED` readback receipts for Zhihu, Juejin, and Toutiao; `DRY_RUN_READY` for CSDN; packed deliverable for Weibo; WeChat and X on pushed feature branches). Land them one small PR at a time: `wechat_article` → `x` → `zhihu` → `juejin` → `toutiao` → `csdn` → `weibo` (code, themes, tests, and CI wiring only — no raw sensitive receipts).
2. **Graphic Orca Bots (M6-Graphic)**: once a graphic platform lands on `main` with a stable CLI, enable its Orca Bot (stopping at draft readback or manual-review gates).
3. **M4 · Video line (primary next development focus)**: pick one eligible target (WeChat Channels `--draft` or Bilibili recommended) and run a real film through QC and handoff, then expand to Douyin / Xiaohongshu video / Kuaishou / YouTube.
4. **M5 · Operations loop**: add a pausable review queue, publication receipts, and authorized metrics feeding the next topic cycle.
5. **M6-Video · Video Orca Bots**: once a video platform passes real verification and tuning, enable its dedicated Orca Bot (gated entries only, stopping at human review, writing receipts).

- [Platform rollout & Orca Bot Spec (Chinese)](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — dual-line contracts, M1–M6 acceptance criteria, Orca Bot responsibilities, and GitHub governance.
- [Architecture](docs/ARCHITECTURE.md) · [Platform integration status](docs/PLATFORM-INTEGRATION-STATUS.md) · [Documentation index](docs/INDEX.md).
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE).
