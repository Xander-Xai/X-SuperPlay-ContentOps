# Current State

[English](CURRENT-STATE.md) | [简体中文](CURRENT-STATE.zh-CN.md)

> Last verified: 2026-12-26 (`bf1a62f2`, stacked on Draft #423). Video production, QC, motion, multimodal packet and delivery modules reuse `probe.py` media facts/digests, single-pass FFmpeg QC/thumbnails, `video_delivery_ops`, and conditional VIDEO `creator_grill` gates. All live platform acceptance remains `NOT_RUN`.
> Last verified: 2026-12-25 (`bf1a62f2`). Video-chain candidate #423, not main: native target scaffolding and current-file QC ownership have been exercised offline, with separate 1920x1080 Bilibili and portrait Douyin/Channels/Xiaohongshu diagnostic files according to the account. No real platform, human listening or works-quality acceptance is claimed.
> Last verified: 2026-12-24 (`feat/x-articles-wechatsync-draft`, PR #420, now merged at `main` @ `bf1a62f2`). Adds X Articles draft-only sync (`wechatsync:x`), first-release distribution planning (`graphic_daily.py`), platform compliance/provenance ledger (`graphic-platforms.yaml`), offline channel health (`platform_delivery.py health`), and unified `image_router`, `browser_runtime`, `creator_grill` gate, `batch_deliver.py --manifest`, and `draft_attempts.py supersede`; isolates Juejin profile (`.runtime/juejin-browser`) and enforces WeChatSync extension `>= 2.0.11`. Live platform acceptance, Juejin login, and token rotation remain external operator steps.
> Last verified: 2026-12-22 against production code on `main` at `dc1620d5`. Live platform acceptance is recorded separately from repository verification.

## What runs

| Area | Verified repository capability | Operational reference |
| --- | --- | --- |
| Research and shared production | Account routing, signed pre-copy research, linked claims and evidence, reviewed copy, and Bundle handoff. `make_content.py` is the stable production entry. | [Lifecycle](CONTENT-LIFECYCLE-STAGES.md) · [Research](PRECOPY-RESEARCH.md) · [Runbook](RUNBOOK.md) |
| Graphic and text | Seven platforms and two accounts can be planned as 14 targets. The shared delivery brief, native packaging, applicable draft checks and account lock are implemented. Offline validation has passed. | [Platform delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) · [Platform status](PLATFORM-INTEGRATION-STATUS.md) |
| X editorial | Manual posting for short posts (`MANUAL_ONLY`) plus draft-only `wechatsync:x` sync for X Articles (never publishes), with account-scoped packaging, draft suggestions and local metrics review. Confirmed handles and alias rules are maintained in the delivery spec. | [X entry and identity](SPEC-PLATFORM-DELIVERY-AUTOMATION.md#24-x-身份隔离) · [X local learning](X-LOCAL-LEARNING-LOOP.md) |
| Video | The pinned Easel path, video production and QC, native delivery packs and human review are available. Dual-account real delivery has acceptance work pending. | [Quality standard](QUALITY-STANDARD.md) · [Real video acceptance](REAL-DELIVERY-ACCEPTANCE.md) |
| Operations | The daily brief reads editorial and platform planning, the graphic target matrix and account style samples. Local metrics intake, experiment review and reader feedback intake are available. | [Editorial operations](EDITORIAL-OPS.md) · [Metrics review](METRICS-REVIEW.md) |

The current Easel pin is `v0.3.0` at `bb3c8ff0463f`. TrendRadar is pinned to `v6.11.0` at `ceabb027`. Availability on a given host depends on its installed runtime and permitted configuration. [Easel lock](../runtime/easel.lock.json) · [TrendRadar lock](../runtime/trendradar.lock.json)

## Live acceptance

- **Graphic and text.** WeChat Official Account, Zhihu, CSDN, X, Juejin, Toutiao and Weibo use a common set of acceptance outcomes: native handoff, human publication and URL, observed metrics, feedback review and asset capture. Live acceptance lacks recorded completion on the reviewed baseline (`NOT_RUN`). See the [delivery spec](SPEC-PLATFORM-DELIVERY-AUTOMATION.md) and [open issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) for work scoped by platform, account and action.
- **Video.** Review the exact final artifact, including subtitles, audio and footage rights. Record human acceptance and actual delivery separately. The dual-account case is tracked in [#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199).
- **Learning and assets.** Use verified publication, metrics and consented feedback as input to the next editorial decision. Knowledge projection and derived analytics are proposed. [Audience feedback #224](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/224) · [Knowledge and analytics spec](SPEC-KNOWLEDGE-AND-ANALYTICS.md)

## Where to verify

| Question | Source |
| --- | --- |
| What is open or merged? | [GitHub Issues](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues) · [Pull requests](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pulls) |
| Which platform actions and account scopes are supported? | [Platform status](PLATFORM-INTEGRATION-STATUS.md) · [Graphic config](../config/platforms/graphic-platforms.yaml) · [Video config](../config/platforms/video-platforms.yaml) |
| What proves a run or policy change? | A receipt for the exact operation and artifact, the adopted spec or ADR, and the linked acceptance issue. Use the [test plan](TEST-PLAN.md) for verification scope. |
| Where are older states and validation details? | [2026-12-22 frozen English record](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.md) · [Chinese record](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/dc1620d54c11d3d20770a690f44aa6bc57a43836/docs/CURRENT-STATE.zh-CN.md) · [Documentation index](INDEX.md) |

### Git — 2026-12-26

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `bf1a62f2` |
| Video candidate | `refactor/251-video-chain-ai-hero` stacked on Draft #423, not merged |

### Git — 2026-12-25

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `bf1a62f2` |
| Video candidate | Draft #423, not merged |

### Git — 2026-12-24

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `63b46a20` |

### Git — 2026-12-22

| Item | Verification baseline |
| --- | --- |
| Default branch | `main` @ `dc1620d5` |

Draft #423 additionally verifies an explicit HyperFrames local-export import into the existing M5 timeline, two native six-second silent shots. No approved general renderer or complete work is claimed. Main remains separately identified above.

**Draft #423 AB08（未进入 main）**：统一 `make_content.py run --mode STRICT` 正式视频入口，旧三种直接生产停用；当前研究、账号与独立平台槽一致。1024 含快手五个本地目标、未来智能三个，YouTube 无账号。实测画轨采用当前账号45–60／30–300秒约束。无真实草稿、上传、发表或运营验收；详见 [SPEC](SPEC-VIDEO-AROLL-BROLL.md)。

**Draft #423 AB07（未进入 main）**：本地 whisper.cpp 固定源和多语模型/当前源音权益与指纹、独立检测、精确真人听审、实际录屏割合/构图角色/静态时长/最终音轨验证已接当前工程门。本云未安装模型/CLI，无有声真实验收；未发配置、权重或私材，无线上检测。

**Draft #423 AB07/09 最终移交（未进入 main）**：当前所有显式镜头重算实际 cue 时窗，正式合成及复核只接受本项目获权配音、同源检测、字幕及已审核支持音轨；native/KEEP 拒绝。五平台、八账号目标本地制作/人工交接及同龄回填合同已列于 [SPEC](SPEC-VIDEO-AROLL-BROLL.md)。原声 A-roll 未支持；自动草稿0/5、真实平台0/8。无新素材及合法实际音源/检测器、真人审片与账号实测，不能宣称全部完成。
