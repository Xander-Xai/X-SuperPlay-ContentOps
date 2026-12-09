# X Bilingual Creator Track / Original Content Rewards

> **唯一当前标准（V2.0-R1）。** 数字权威只有一个：账号 DNA
> [`config/accounts/x-superplay-english.json`](../../config/accounts/x-superplay-english.json)
> 的 `experiment_targets`。本页是人读版本；其它文档只链接到这里，不重复数字。

## 当前标准

- **原创**：每天约 2 条（起始 0–3 条，可跳过；0 条也是有效观察）。
- **互动**：每天约 25 分钟高价值互动（参考 5–15 条；当前配置参考上限 20，非 X 官方阈值）。
- **人工时间**：≤120 分钟/天。这是唯一硬预算；除它以外的数字都由 Owner 调整。
- **账号**：一个双语账号（兼容 slug `x-superplay-english`）。每条记录明确 `language=zh|en`；不创建第二个账号，不设固定中英比例。
- **发布**：`MANUAL_ONLY`。人工发布后记录真实 `https://x.com/<handle>/status/<digits>`；没有真实 URL 的一律只是草稿。
- **格式**：默认 `post_format=text`；只有 `post_format=image` 才需要真实 1600×900 PNG/JPEG 与 1–2 句准确 ALT。
- **原创边界（奖励主线）**：必须由本人提供实质原创输入（草稿、笔记、提纲或口述转写）。AI 只做检索、事实核查、选题/结构建议、数据分析和编辑反馈；缺本人输入时只输出研究与问题，不产出完整可发主帖。人审评分、手动发布、真实 URL 都不是原创证明；普通非奖励写作记 `originality.purpose=general_writing`，不得声称奖励资格。

## 单条发布门槛（`scripts/x_post.py` 会拒）

1. **长度**：≤280 加权字符（URL 算 23、CJK/全角/emoji 算 2），≤3 段，前 160 字符内给出钩子。
2. **证据**：标明 `proof_grade` P0–P3；P0 不得写 “I tested / we ran”，每条 claim 绑定 `unique_artifact_ref`。
3. **论点**：技术/新闻 ≥3 个不同论点 + 3 个红队问题；泛兴趣/短帖 ≥1 个论点 + 1 个真实反对意见。
4. **恢复字段**：`audience_job`、`proof_grade`、`unique_artifact_ref`、`experiment_variable`（只测一个变量）。
5. **人工评分**：技术/新闻 ≥24/30，且 novelty/evidence/mechanism 各 ≥4；泛兴趣/短帖 ≥20/30，且 novelty/evidence 各 ≥4。评分由人填写，AI 不能批准。
6. **发布证据**：只有真实 status URL 才算 `published`。
7. **指标**：没看到就留空；空值不是 0；不把账号级涨粉或首页曝光摊给单条。

## 内容配比与停止条件

- 编辑指南（不是配额）：约 50% 泛兴趣/生活/文化、25% 来源分析、25% 工作流/实测。
- **立即停**：平台警告、开始复制评论、内容重复或无关、时间超过 120 分钟、没有合格候选、版权/隐私风险。
- 第 7 天即可做 `CONTINUE / ADJUST / PAUSE / INCONCLUSIVE`，只调整下一轮一个主要变量。

## 文件与命令

- [90 天原创奖励资格实验](original-content-rewards-90d.md)：资格与执行结构；cadence 以上文为准。
- [资格截图模板](templates/x-rewards-eligibility-snapshots.csv)：只记录 Creator Studio 官方门槛；没有自动采集。
- [每周人工复盘模板](templates/x-rewards-weekly-review.md)。
- 数据事实源：[帖子索引](templates/posts.csv)、[账号观察](templates/x-account-snapshots.csv)、[帖子同龄快照](templates/x-metric-snapshots.csv)、[实验上下文](templates/x-experiment-context.csv)。新增计划不得覆盖旧记录。
- [项目账户契约](project.yaml)：`language: multi`、`publication_mode: MANUAL_ONLY`。
- Growth Operator: [`skills/x-organic-growth-operator/`](../../skills/x-organic-growth-operator/)；gate: [`scripts/x_post.py`](../../scripts/x_post.py)；bridge: [`scripts/x_growth_pipeline.py`](../../scripts/x_growth_pipeline.py)。

```bash
python scripts/x_post.py <PRIVATE_ROOT>/x-growth-en --new --id <id> --topic "<topic>" --language en --post-format text
python scripts/x_post.py <PRIVATE_ROOT>/x-growth-en --check --id <id>
python scripts/x_post.py <PRIVATE_ROOT>/x-growth-en --package --id <id>
python scripts/x_post.py <PRIVATE_ROOT>/x-growth-en --mark-published --id <id> --url https://x.com/<handle>/status/<digits>
python scripts/x_learning_loop.py analyze --data-dir "<PRIVATE_ROOT>/x-growth-en/templates" --account <真实handle> --window T+24H
```

## 运营位置与身份

真实运营在**仓库外受控私有项目目录** `<PRIVATE_ROOT>/x-growth-en/` 进行；本目录只是公开结构模板。`x_post.py` 与 `x_learning_loop.py` 共享同一个 `templates/`，零拷贝交接。`account_slug=x-superplay-english` 只是内部标识；真实 X 用户名由 `--mark-published` 从真实 status URL 写入 `posts.csv.account_handle`，复盘必须用真实 handle。缺值留空或记 `unknown`，不得填 0。详见 [本地运营学习手册](../../docs/X-LOCAL-LEARNING-LOOP.md)。

## 写作与离线验证

- [X high-engagement copywriter](../../skills/x-high-engagement-copywriter/SKILL.md)：对话假设、编辑草稿与 A/B 设计，**不是**已验证的爆款公式，也不是自动发布工具。中英文使用同一账号。
- 已验证来源 S01–S10 + 摘要 S11 在 [sample ledger](../../skills/x-high-engagement-copywriter/references/sample-ledger.json)；示例的 X 表现仍是用户自述，未在此认证。
- 可运行草稿样例：[synthetic JSON fixture](../../tests/fixtures/x-copywriter-draft.json)。离线检查：`python skills/x-high-engagement-copywriter/tools/check.py --corpus` 与 `python skills/x-high-engagement-copywriter/tools/check.py --check tests/fixtures/x-copywriter-draft.json`。
- 真实手动发布后，把真实 X URL 与同龄指标写入 `templates/posts.csv` 和 `templates/x-metric-snapshots.csv`；用 `cw:Pxx:hook_variant` 标记 `experiment_variable`，再运行 copywriter 的 `--review`。不自动发布，不新建分析表。

## 状态边界

ContentOps 对 X 已集成离线内容审核与人工发布门禁；X 平台真实发布、官方认证粉丝/合格首页曝光导入、最终收益资格均未在此仓自动实现。原 `X-SuperPlay-X-Growth-OS` 是待下线的迁移来源，不是执行仓。**禁止把 GitHub 文件写入视为 X 发帖成功。** 视频不属于 `post_format=text|image` 的发布门禁，须另走原创版权与人审流程。
