---
translation_of: docs/QUALITY-STANDARD.md
language: zh-CN
translation_status: synced
---

# 质量标准

[English](QUALITY-STANDARD.md) | [简体中文](QUALITY-STANDARD.zh-CN.md)

> 最后验证：2026-12-12，#215 已验收：Future Intelligence 单片 30–300 秒，实测 300 秒硬上限；2026-12-12 增补生图 Provider 门禁与人工产出图片规则。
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
| 分辨率 | ≥1080p |
| 帧率 | ≥30fps |
| 音频 | 48kHz / 立体声 |
| 时长 | ≤5min（短视频标准） |
| 字幕 | 正确显示，无遮挡 |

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

## 生图 Provider 门禁与人工产出图片（2026-12-12）

选择 Provider 不是质量决策，技术 QC 通过也不是批准。对每一张生成式或人工产出的
图片适用以下五条规则：

| 规则 | 原因 | 落点 |
|---|---|---|
| 没有本任务记录在案的选择，不得发起生成调用；也不得绕过唯一的派发路径 | 默认配置、上一任务的批准、代码实施授权，都不是本任务的答案 | `src/contentops/media/image_provider_route.py`（`require_selection`）；`src/contentops/media/image_execution.py`（`execute_task`），`scripts/generate_image.py` 与 `scripts/image_task.py --execute` 都经由它 |
| 轮次在派发时占用，而不是仅作描述 | 崩溃不能退还一轮可能已经花掉的额度，派发前失败也不该计费 | `image_execution` 在构造 Provider 之前写入持久 attempt 记录，只有在没有创建 Provider 任务时才退还 |
| 一个任务一个执行者；未知结果保持未知 | 两个进程可能重复付费，超时也可能已经产出无人计数的图 | `image_execution` 的 `O_EXCL` 租约与 `UNKNOWN_OUTCOME` 状态，只能由具名的人解除 |
| 人工产出的文件恒为 `generated: true`、`evidence_capable: false`、`production_ready: false`、`human_review: PENDING_FOUNDER_REVIEW` | 它来自个人订阅而不是回执，且尚无人审阅 | `image_provider_route.import_result` |
| 评审后替换文件会被拒绝，相同字节不能占用两个位置 | 否则被审阅的图与最终交付的图会静默分叉 | `import_result` 的重复与位置检查；`x_longform` 的摘要与重复文件检查 |

生成式或人工产出的图片可以承担封面、示意图或插画角色，但绝不能承担 `data` 或
`evidence` 角色：数据图必须是确定性的 HTML → PNG 渲染，证据图必须是真实截图。
长文记录对应用 `MEDIA_GENERATED_CLAIM`、`MEDIA_DATA_NOT_DETERMINISTIC` 与
`MEDIA_EVIDENCE_NOT_CAPTURE` 予以拒绝。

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
