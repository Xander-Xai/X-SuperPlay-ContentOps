---
translation_of: README.md
language: en
translation_status: synced
---

# X-SuperPlay-ContentOps

> A multi-platform workflow for independent creators, from topic selection to post-publication review.

[简体中文](README.md) · English

> Last verified: 2026-12-21, GitHub `main` @ `1d1d78de`. This review checked repository entry points, platform configuration, and GitHub governance.

ContentOps turns topics, sources, and original material into reviewable articles and videos, prepares each platform handoff, and brings publication receipts and performance data into the next editorial cycle. The long-term goal is to automate the full lifecycle, validating each platform, account, and action in turn.

**The current publishing policy is manual.** X uses a manual handoff package, and WeChat Official Account has an authorization-gated draft workflow. Consult the [platform registry](config/registry/platforms.json) and [integration status](docs/PLATFORM-INTEGRATION-STATUS.md) for other channels. Draft readback, human publication, and performance review each require their own evidence.

## Workflow

```mermaid
flowchart LR
  A["Topic and account"] --> B["Sources, assets and research"]
  B --> C["Article or video production"]
  C --> D["Quality, rights and editorial review"]
  D --> E["Platform handoff"]
  E --> F["Publication receipts and metrics"]
  F --> A
```

| Layer | Responsibility | Repository entry points |
| --- | --- | --- |
| Topic and evidence | Bind the account, content intent, sources, and research approval | [Routing](src/contentops/routing/) · [Content contracts](src/contentops/content_kernel/) |
| Production | Produce reviewable article, video, and X editorial outputs | [make_content.py](scripts/make_content.py) · [Easel runtime](docs/UPSTREAM-EASEL.md) |
| Review and handoff | Apply production gates, package for the platform, and check account permissions | [Production gates](scripts/production_gates.py) · [Platform adapter contract](docs/PLATFORM-ADAPTER-CONTRACT.md) |
| Operations | Record actual publication and review metrics by account and reporting window | [Operations loop](docs/PLATFORM-LOCAL-LEARNING-LOOP.md) · [Metrics review](docs/METRICS-REVIEW.md) |

## Quick start

Run these commands with Python from the repository root. They check the local registries, delivery configuration, and development gates.

```bash
python scripts/platforms.py check
python scripts/platforms.py route --platform wechat_article
python scripts/platform_delivery.py list
python scripts/dev_check.py
```

See the [runbook](docs/RUNBOOK.md) for production and delivery with real material. The [current state](docs/CURRENT-STATE.md) and linked receipts describe verified capabilities.

## Platform rollout

The proposed first pilot uses **one WeChat Official Account with draft write and readback permissions, one article, and one agreed handoff target**. It covers topic selection, research, production, quality review, and draft readback. The X manual package, other article channels, video, and operations automation have their own milestones.

- [Platform rollout spec (Chinese)](docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md) — pilot scope, architecture boundaries, acceptance tests, and GitHub governance.
- [Architecture](docs/ARCHITECTURE.md) · [Documentation index](docs/INDEX.md) — component boundaries, workflows, and earlier decisions.
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE).
