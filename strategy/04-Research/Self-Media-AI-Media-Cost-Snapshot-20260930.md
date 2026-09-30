# 自媒体 AI 文本 / 生图 / 生视频成本快照（2026-09-30）

> 类型：WS-008 / dated research evidence  
> 日期：2026-09-30  
> 用途：服务 `03-Execution/Self-Media-Production-Lanes-and-Budget-Gates.md` 的成本路由与采购判断。  
> 重要：价格、模型名称、区域可用性和套餐权益都可能变化；本文件是**日期化研究证据**，不是长期 Provider Runtime 合同，也不替代官方实时定价页。

## 1. 结论

当前自媒体低收入阶段，最值得优化的不是普通文案 token 单价，而是：

```text
生成视频秒数
+ 无效生成 / 重跑
+ Founder 人工搬运
+ Provider 切换
+ 返工
+ 发布时间延迟
```

因此继续采用：

```text
High uncertainty / high impact
→ Strong Planner / Reviewer

Stable repetitive text
→ Low-cost Worker

Deterministic media
→ Local tool / GPU

Unstable generated media
→ bounded PAYG / existing membership
```

永久保持：

```text
Cheap Token ≠ Cheap Published Video
Local Cost Minimum ≠ System Optimum
Experimental Capability ≠ Baseline Dependency
```

## 2. DeepSeek：适合低价文本 Worker，但不应因为便宜无限重试

官方中国定价页在 2026-09-30 显示 `deepseek-flash`：

| 项目 | 空闲时段 | 高峰时段 |
|---|---:|---:|
| 1M 输入 token（缓存未命中） | ¥1 | ¥2 |
| 1M 输出 token | ¥4 | ¥8 |

国际官方页对应 Flash 价格为：缓存未命中输入约 `$0.15 / $0.30 per 1M`、输出约 `$0.60 / $1.20 per 1M`，空闲时段约为高峰的一半。

官方来源：

- 中国人民币定价：https://api-docs.deepseek.com/zh-cn/quick_start/pricing/
- 国际美元定价：https://api-docs.deepseek.com/quick_start/pricing/

### 文案成本量级示例

仅作量级说明：

```text
20 条视频 / 月
每条约 5K 输入 + 2K 输出
= 100K 输入 + 40K 输出 / 月
```

按中国 Flash 高峰、缓存未命中口径：

```text
输入 ≈ 0.1M × ¥2 = ¥0.20
输出 ≈ 0.04M × ¥8 = ¥0.32
合计 ≈ ¥0.52 / 月
```

所以对于普通脚本草稿，继续把 Founder 大量时间投入“再省一点文本 token”通常没有系统价值。

但这不代表所有任务都应该交给低价模型。如果出现两次失败、明显返工或高风险事实审查，应立即升级到更强 Planner / Reviewer。

## 3. Google 生图：按张成本仍较低，适合稳定后 API 化

Google Gemini Developer API 官方定价页在 2026-09-30 显示：

- `gemini-3.1-flash-lite-image`：1K 图片约 `$0.0336 / 张`；
- Batch 1K 图片约 `$0.0168 / 张`；
- `gemini-3.1-flash-image`：1K 图片约 `$0.067 / 张`。

官方来源：

https://ai.google.dev/gemini-api/docs/pricing

示例：

```text
20 条视频 / 月
× 平均 4 张生成图
= 80 张图
```

若全部使用 Flash-Lite Image Standard：

```text
80 × $0.0336 ≈ $2.69 / 月
```

因此生成图在当前频率下可以作为 Enhanced 或稳定 Baseline 的可控变量；真正决定是否 API 化的仍应是：

```text
Prompt / 输入是否稳定
+ 是否需要批处理
+ 人工搬运是否已成为瓶颈
+ 输出验收是否稳定
```

## 4. Google 生视频：成本很快成为主要变量

同一官方价格页显示 Veo 3.1（含音频）约为：

| 模型 | 720p 价格 |
|---|---:|
| Veo 3.1 Lite | $0.05 / 秒 |
| Veo 3.1 Fast | $0.10 / 秒 |
| Veo 3.1 Standard | $0.40 / 秒 |

示例：

```text
20 条视频 / 月
× 每条 4 个生成镜头
× 每镜头 8 秒
= 640 秒生成视频 / 月
```

对应直接生成成本约：

```text
Lite     ≈ $32 / 月
Fast     ≈ $64 / 月
Standard ≈ $256 / 月
```

这还没有加入失败重跑、素材弃用和 Founder 人工处理时间。

所以当前阶段的正确策略不是“每条视频都 AI Video”，而是：

```text
Baseline
→ screenshot / screen record / diagram / existing asset / image motion

Enhanced
→ 只给少量关键镜头分配生成视频预算

Experimental
→ 小样本测试新模型 / 新 Provider
```

## 5. Web / Membership / API 的成本边界

### 已购买 Web / Membership

如果已经支付且本期存在可用权益，可以用于：

- 高价值关键镜头；
- Prompt / 风格探索；
- 新模型能力验证；
- 少量人工精修。

但必须避免：

> 因为“会员已经买了”，就为了消耗额度制造内容或把不稳定能力强塞进 Baseline。

### API

API 的价值不是“自动等于便宜”，而是：

```text
稳定输入输出
+ Batch
+ Logging
+ Retry / Receipt
+ 降低 Manual Handoff
+ 可测量的 Founder Time Saving
```

### Local

已有 GPU / CPU 优先承接：

- FFmpeg；
- 模板 Render；
- ASR；
- 可稳定运行的 TTS；
- OCR；
- 字幕 / 转码；
- 其他确定性媒体处理。

## 6. 当前预算决策

在当前收入和验证阶段：

```text
新增固定媒体订阅：默认 NO
新增 PAYG：允许 bounded experiment
已有会员：优先使用但不制造工作
视频 API：按秒设预算上限
文本 API：不作为主要降本战场
```

每个新增媒体 PAYG 实验至少记录：

```yaml
experiment_id:
provider:
model:
price_verified_at: 2026-09-30
max_cash_cny:
max_generated_seconds:
expected_published_outputs:
founder_minutes_before:
founder_minutes_after:
accepted_output_ratio:
stop_condition:
```

## 7. 与生产 Lane 的映射

```text
Baseline / RUN
→ local deterministic tools
→ existing assets
→ screenshot / screen recording / diagram
→ optional low-cost generated image

Enhanced / GROW
→ selected generated images
→ 1–3 high-value generated video shots
→ digital human only when justified

Experimental / EXPERIMENT
→ web/manual exploration
→ new model/provider
→ bounded PAYG
→ measured cost/time/quality
```

只有实验反复证明：

```text
Founder Minutes ↓
OR Accepted Quality ↑
OR Published Throughput ↑
OR Reusable Asset Output ↑
```

才允许晋级正式生产路径。

## 8. 刷新规则

下列任一条件触发重新核验：

- 采购新固定套餐前；
- 某 Provider 成为 Baseline Critical Path 前；
- 单月媒体 API 支出明显增加；
- 官方模型 / 定价 / 区域政策更新；
- 连续两周出现 `paid_work_blocked_by_compute` 或自媒体生产因媒体额度阻塞。

刷新时优先检查官方定价页和实际账户 Console，不从旧截图或第三方转述直接继承价格。
