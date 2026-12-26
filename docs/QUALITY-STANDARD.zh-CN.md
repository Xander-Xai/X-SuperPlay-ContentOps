---
translation_of: docs/QUALITY-STANDARD.md
language: zh-CN
translation_status: synced
---

# 质量标准

[English](QUALITY-STANDARD.md) | [简体中文](QUALITY-STANDARD.zh-CN.md)

> 最后验证：2026-12-26。视频质检以编码尺寸、像素宽高比和旋转计算准确显示比例；无法确定尺寸或旋转元数据冲突时拒绝通过。
> 最后验证：2026-12-25。正式质检 PASS 绑定所选文件的实际字节。可解码、真实显示画幅符合要求，仅是技术检查，不代替镜头与听审、真人审核或平台验收。
> 最后验证：2026-12-13——未新增评分项；失败或未知的付费请求不能被静默重建，成功状态只有在产物已持久化（原生 T2A）或任务引用完好（H3）时才会记录。
> 最后验证：2026-12-12（整合分支）——未新增质量评分项；三项硬门行为收紧：被人审拒绝的派生素材在 derived 短路前判为 `REJECTED`；媒体类型按文件核验（图片嗅探 / ffprobe），错标文件不能通过；每个证据 beat 写自己的回执。
> 最后验证：2026-12-11（P0 安全分支）——未新增质量评分项；防重复计费（P0-07）与仅消费 approved Bundle（V7）属于硬性生产门，不进入评分。
> 最后验证：2026-12-09，#215 已验收：Future Intelligence 单片 30–300 秒，实测 300 秒硬上限。
> 最后复核：2026-11-17，对照 `scripts/qc_video.py`、`scripts/qc_visual.py`
> 与 `src/contentops/media/` 的媒体 QC 归一化逻辑。

> 视频和内容质量门控。无凭证 = 任务未完成。

## 视频质量门控

| 门控 | 要求 |
|---|---|
| 分辨率与画幅 | 默认 1080×1920、9:16；明确声明 B 站原生横版时为 1920×1080、16:9，裁切或模糊补边不能冒充原生版 |
| 帧率 | ≥30fps |
| 音频 | 48kHz / 立体声 |
| 时长 | ≤5min（短视频标准） |
| 字幕 | 正确显示，无遮挡 |

本轮视频链候选（#423）使生产与两个 QC 入口复用同一项目 OS 锁。M5 在
同进程对当前成片质检，校验函数返回与新落盘回执一致。若项目已经持有生产或
真人审核回执，独立质检在 `work/video-transactions/quality/` 留单独诊断证据，
不改写正式回执。并发写入拒绝；生产异常退出后须先恢复才允许再次质检。

接触表仅由本次抽帧生成并在替换前实际解码，保留原画幅比例；逐镜头图片
按尝试独立存放，不覆盖上一版审片材料。缺失镜头抽帧或当前接触表不得标
视觉 PASS。诊断失败如实记录，不能拿旧 PASS 顶替。本地静音工程诊断不等于
真人听审、视觉审美或真实平台展示验收。

## 仅用于测试的视频时长策略

**本策略只约束开发、研究、冒烟与回归用的视频请求，对生产镜头时长没有任何约束力。**
生产镜头由叙事与北极星决定，不由本规则决定。

视频是 MiniMax M Plan Explore 订阅中最贵的模态：一次 4 秒 768P 的 H3 任务消耗了
**周窗口的 7 个百分点**，而视频只计入周窗口。因此一次随意的 10 秒"快速检查"，
成本会高于最短的合法检查。

```yaml
TEST_VIDEO_DURATION_POLICY:
  preferred_seconds: [1, 3]
  effective_duration:
    if provider_min <= 3: 1-3 秒区间内最短的受支持时长
    else:                 provider_min
  never: 绝不因为"更便宜"就发送不被支持的 1 秒 / 2 秒 / 3 秒请求
  longer_than_minimum_requires:
    - test_objective
    - why_minimum_is_insufficient
    - quota_budget
  production_duration: NOT_CONSTRAINED_BY_THIS_POLICY
```

已核验的输出时长范围，2026-10-04 对照当前公开 API schema、官方 CLI 帮助与 M2.0
真实回执复核：

| 模型 | 范围 | 类型 | 有效测试时长 |
|---|---|---|---|
| `MiniMax-H3` | 4-15 | 整数枚举 | **4 秒** |
| `MiniMax-H3-Max` | 5-15 | 整数枚举 | **5 秒** |

分辨率不改变该范围（H3 的 `768P` 与 `2K` 都接受 4-15）。参考**输入**素材是另一条
约束：每段 2-15 秒，合计不超过 15 秒。

实现与测试：`src/contentops/media/test_duration_policy.py`，由
`tests/test_minimax_speech.py` 覆盖。CI 不发起任何 provider 请求。

> "测试用 4 秒"指的是该 provider **最短的合法测试时长**，
> **不表示**生产视频只能有 4 秒。

## 证据优先原则

所有声明必须可追溯到真实执行凭证。无凭证 = 声明无效。

成片硬门：真实素材**可见时长** ≥ 渲染文件的 70%（`qc_video.py` 中的
`real_source_duration_ratio`）。重叠区间只计一次；图解、标题卡、生成画面与动效画面不计；
来源不明的区间按非真实计。缺少时段、来源或权利记录是 `BLOCKED`，不得静默从分母中排除。
旧的镜头数比例（`real_source_ratio`）仅保留为历史诊断。

## 人工审查门控

发布前必须有人工审查。自动化检查通过 ≠ 可发布。

## 生成图片质量（M3，Issue #20）

生成图片可以支持视频，但绝不能作为证据。

| 要求 | 规则 | 实现位置 |
|---|---|---|
| 容器已知 | PNG、JPEG 或 WEBP，仅根据魔数字判定 | `image_container.py` |
| 请求与实际均记录 | `requested_extension` 与 `detected_container` | `minimax_image.py` |
| 保留 provider 原始字节 | 只改名，绝不转码 | `minimax_image.py` |
| 尺寸合法 | `[512, 2048]`、8 的倍数，本地校验 | `image_fingerprint.py` |
| 计费可证 | 订阅、四项付费余额均为零、5 小时与周度均大于零 | `billing_guard.py` |
| 凭据绑定 | 门禁与子进程使用同一密钥 | `credentials.py` |
| 可解码且非均匀 | 亮度标准差与极差下限 | `image_qc.py` |
| 容异比 | 允许误差，不要求完全相等 | `image_qc.py` |
| 不得作为证据 | 生成资产拒绝所有事实引用角色 | `image_contract.py` |

**技术 QC 绝不对美术做肯定。** `approved` 只表示“技术上可用”，不表示美观、符合品牌或可发布。那些是人类判断；
一个能报出“可发布”的自动门禁，会训练流程去相信自己。

**空白或近乎均匀的图片不通过。** 纯色填充能正常解码，在所有天真检查眼前跟真图一样，
因此改用像素统计捕获，而不是依赖文件读不出来。

**不向模型索取关键文字。** 若询问“一张基准比较图”，模型会凭空绘制，
而假造的字形会被当成数据阅读。关键文字由后续的确定性叠加层生成。
`text_contamination_suspected` 是基于边缘密度的“可能含文字”信号，而非定论。

### 硬性失败：仅装饰用资产被当作证据

可承载事实的类型，且仅限于这三种：

| 类型 | |
|---|---|
| `REAL` | 真实录制、照片或采集 |
| `SCREENSHOT` | 真实屏幕截图 |
| `SCREEN_RECORDING` | 真实屏幕录制 |

仅装饰用的类型：

| 类型 | 可以 | 绝不可以 |
|---|---|---|
| `DIAGRAM` | 解释架构、流程、关系、概念、序列 | 作为基准、测试结果、分析指标、客户结果、UI 状态、源码事实或生产行为的证人 |
| `GENERATED_IMAGE` | 引子、封面、概念、软试、背景、过渡 | 承载任何事实声称 |
| `GENERATED_VIDEO` | 引子、主视觉、概念、过渡、难以实拍的镜头 | 承载任何事实声称 |

图表是合法且有用的资产。它负责**解释**，而不负责**证明**。
当图表用于说明某个声称时，其后的真实来源必须通过 `claim_refs` 单独可追溯。

将上述任一类登记为 `EVIDENCE`、`CLAIM_SOURCE`、`BENCHMARK_PROOF`、`TEST_RESULT`、
`ANALYTICS_PROOF`、`UI_SCREENSHOT`、`CUSTOMER_PROOF` 或 `SOURCE_CODE_PROOF`，会抛出
`GeneratedAssetEvidenceError`，**即使调用方传入 `evidence_capable=True` 也一样**。
生成资产还要求 `evidence_capable=False` 与 `receipt_ref`。

能力只能下调，不能上调：

```
调用方可以降低能力
调用方绝不能提升能力
```

“是否生成”是**内在溯源属性**，由 `kind` 推导，绝不允许覆盖：

| 内在（由 `kind` 推导） | | 用法（调用方，有边界） | |
|---|---|---|---|
| `generated` | **绝不允许覆盖** | `evidence_use` | 可覆盖 |
| | | `evidence_capable` | **仅能下调** |

```
生成性由 kind 推导，不可被覆盖
调用方可以降低能力
调用方绝不能提升能力
```

`GENERATED_IMAGE` 与 `GENERATED_VIDEO` 始终是生成的；`REAL`、`SCREENSHOT`、
`SCREEN_RECORDING` 与 `DIAGRAM` 始终不是。调用方传入冲突值时**拒绝而非静默归一**，
因为冲突意味着调用方逻辑有误、迁移有误，或有人想绕过溯源。

能力与溯源互相独立。真实材料仅作装饰使用是合法的；
把图表提升为证明不是；把真实材料标成模型生成同样不是。

这是在资产进入系统的唯一入口处抛出的领域错误，而不是一条可被提示词忽略的文档说明。
## 收敛的资产门禁（M4.5，Issue #27）

所有模态共用一套词汇，使合成与最终 QC 可以提出同一个问题并得到一个答案。

| 状态 | 含义 |
|------|------|
| `BLOCKED` | 校验或技术 QC 失败 |
| `DEGRADED_FALLBACK` | 技术上正常；使用了已声明的替代品 |
| `PENDING_HUMAN_REVIEW` | 技术上正常；等待人来判断 |
| `PRODUCTION_READY` | 技术上正常**且**有人已批准 |
| `REJECTED` | 人已查看并拒绝 |

### 技术 PASS 不等于批准

这是关于不同事物的两类论断。一个文件可以完美解码，却仍然是没人愿意发布的镜头；
它也可以很美，同时对自己的尺寸描述是错的。把两者混同，正是流水线相信自己已过关的
途径。

两条规则强制这种分离，且都有测试覆盖：

- 门禁在没有**记录在案**的人工决定时，无法到达 `PRODUCTION_READY`
- **校验器**会拒绝一边声明 `production_ready: true`、一边 `human_review` 仍是
  `PENDING_FOUNDER_REVIEW` 的回执

没有任何自动检查会合成创始人评分，也没有任何检查会从质量推断出批准。生成的图像、
生成的视频与图表另外被标记为 `never_evidence_capable`，因此即使有人要求，它们也
无法承载论断。

### 回退是可见的，且永不自证批准

已声明的回退会说明**请求**了什么、**实际**用了什么、以及**原因**，并设置
`degraded: true`。未命名的替代品在校验阶段即被拒绝。回退会到达
`DEGRADED_FALLBACK`，可用于合成，但绝不会自行变为生产就绪。

### 门禁状态不等于 registry 状态

门禁决定一个资产是否被**合成**接纳；registry 记录**这个资产是什么**。二者必须
一致——registry 中为 `BUILDING` 与 `PENDING_HUMAN_REVIEW`，而门禁为 `BLOCKED`，
就意味着合成与来源证明对同一个文件存在分歧。

#215：Future Intelligence 按单片选择 30–300 秒，默认策划目标 90 秒，实测超过 300 秒硬 FAIL；其他账号及禁止手动录屏、证据审核和发布边界不变。旧回执不追溯改写。

### 成片时间覆盖检查
主显示画轨（不含封面）必须以实际解码帧时刻覆盖媒体首尾。0.12 秒仅用于常规编码/帧舍入，不允许借容器时长或解码成功掩盖缺失片尾。显式启用且未静音的循环音乐，或带完整原声底轨的原声镜头/旁白/伴奏混合，还要求最终候选的实际解码音帧覆盖画面。刻意静音、无循环底音的短旁白不触发该音轨门。烧字幕之后以及无字幕直出均在原子替换之前验证；打包时重测所选实际文件，不信任旧版回执。无法取得时刻数据则阻断。冻结引擎未变，原声混合只消费已有且获权的声明素材。时长合格不代表读音、声音听感、字幕可读性或作品审美合格。

**本次运行身份。** 完整的历史视频不能证明重新渲染成功。Easel 适配层每次独占新的临时候选目录，拒绝 exit 0 却没有本次新普通文件；有效渲染计划及实际使用素材以 SHA-256 绑定，原子替换前重验候选成片和输入未变化。既有 M5 compose 回执也须与晋升后的实际文件和当前分镜摘要相符。这并不代表同项目并行的完整生产事务或各平台独立分版已验收。

**生产事务与最终成片身份。** 正式生产、直接 M5/普通合成与本地打包共同使用一个非阻塞项目锁（复用已有 OS 锁）。本地已忽略的 work/video-transactions 日志保存上一规范成片、QC/视觉产物及人审/生产回执；失败或进程中断的变化文件留存，下一写入前恢复旧版。首次失败而无历史生产回执时保留明确 BLOCKED 且未渲染的回执。头像书签当前仅验竖版：声明横向原生目标时在供应商前阻断，不静默取消。后处理实际成片、主体与片头片尾指纹、技术/视觉质检及待本人审片必须一致。新鲜 QC 还要求当前子进程输出、落盘报告和实际成片一致，不信 exit0。只证明身份与本地恢复，不代表听感和作品审美。外部文件编辑器及机器断电的全量持久性不在本次协作锁验收内。


当前技术报告、视觉门、接触表、后处理实际成片及八项人工评分共用同一审核判定。须具名与带时区时间、总分至少80、明确无硬伤及 APPROVED 决策/状态；待审模板绝不是审批。技术与视觉证据、母源/Bundle/文案及最终成片摘要变动使旧签审失效。独立 QC 现已协作锁保护，诊断不覆盖规范证据。本地审片批准不授权公开发布。


### 视觉与语义审查（沿用原评分卡）
动效必须确实表达正确关系，而非只判“有动画”。检查实际解码关键帧中的
根号、上下标等公式符号；渲染器 exit0 也可能漏掉关键字形。按教学节点与转场
抽取原生尺寸和手机缩屏画面，核对来源身份、数值贡献及中间状态、文字停留时长；
无新信息的动表格不证明质量。保留工具警告，再做独立冷审。静音视觉预演不
覆盖真人听审、中英文字幕同步及原生平台验收。维持原100分评分与发布边界。

HyperFrames 本地动效导入：原生真实画幅、静音实际帧、来源和当前分镜身份、完整解码、实测时间轴是技术前置，生成镜头只做解释，不代替事实或真人审美/听审。


**Draft #423 逐句质量门。** 新 Bundle/平台槽要求逐句判音、已审双语单行字幕或具体单语例外。严格字幕拒掉句/错序、非有限值/重叠/超实际音轨/百分秒归零、换行或缩字过关。特殊读音须绑定当前本地音频、口播、逐句时钟及具名有时间的真实听审；ASR 文字或供应商 key 都不能替代。线上 ASR 默认阻断。纯文本/SRT 回归不等于真人听感、声学纠音、手机可读性或发布批准。


**A/B-roll（Draft #423）。** 经审核的同一口播与镜头语义必须贯通桥接、素材/事实用途、SOURCE保留/ANIMATE选择、实测源画轨、分镜和当前交付。图库仅补镜，不得冒充实测，真实证据绑定本期事实。无声横竖诊断只证明选片、顺序和时钟，不代表真人听审、 native 原声或作品发布。

**录屏派生（AB05，Draft #423）。** 原件仅保留私有溯源，实际入镜必须是已执行裁切、裁时、遮挡且静音的实体派生，
有真实逐帧时序和画面校验、同一账号与事实、独立具名完整隐私与权利审查。原件别名、过期审核、不符画面与时序阻断；
不以夹具代替本人审片，不授权自动发布。


**本期图库补镜（AB06，Draft #423）。** 实际本地静音图/视频、官方来源、具名权益、本期有意义的补镜用途和原生画幅/实测时间窗，在选片、合成与交付重新绑定。不作事实 proof/demo 或主镜；拒来源别名、错媒体字段、撤权、重复片、镜头错序/错窗、实际合成时长超过批准窗。未选 pending 库存不算当前影片输入。静音几何夹具不是实际图库权益或真人作品验收。

### AB07 — current video only (Draft #423) / 当前正式视频门

Current account video requires the actual authorized local narration from the signed source, current offline detector evidence and the exact final video's named human listening. No ASR output approves voice naturalness or pronunciation. Single decoded non-silent final audio track and full timeline coverage are hard gates; no native A-roll sound is claimed. Actual typed A/B placements must retain the account's `dna_role`; 1024 requires verified reviewed physical recording derivatives for ≥70% of actual picture time, not just screenshot shares. Real visual frame sampling uses the DNA max static hold (1024 10 s / Future Intelligence 14 s), with measured uncertainty. Default ±8 pp role mix departures are recorded for specific human editorial review against current QC, not a forced universal style. These are existing-account quality constraints, not a new numerical aesthetics score. Actual human work, runtime and platform evidence remain pending. See [专项 SPEC](SPEC-VIDEO-AROLL-BROLL.md).
