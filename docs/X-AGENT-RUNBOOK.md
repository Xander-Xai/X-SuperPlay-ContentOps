# X Personal Agent 运行手册（机制层）

> 2026-12-22 · 图文七平台均支持双账号，共 14 个计划目标。Owner 确认 X 中文账号 `x-superplay-1024` 对应 `XanderShi_`，英文账号 `x-superplay-future-intelligence` 对应 `Xandersenai`。`x-superplay-english` 仅作 X 兼容别名，按 handle 查询归到 1024。真实验收仍为 `NOT_RUN`，视频双账号另列 `PLANNED`，小红书仅限视频。

> 权威：[strategy/01-Strategy/X-Original-Content-Rewards-Growth-V1.md](../strategy/01-Strategy/X-Original-Content-Rewards-Growth-V1.md)（V2.0-R1 §14a Personal Agent 运行机制，已合入本仓 `strategy/`）。本手册是其在 ContentOps 的**实现映射**：把触发、队列、状态机落到既有命令与契约上。
> 本文件只写机制，不记录具体帖子、URL、指标或日期排期；实例只进仓库外私有台账，状态只进 CURRENT-STATE。
> 硬边界不变：`MANUAL_ONLY`、奖励主线原创门禁、无自动发布/互动、无抓取、私有数据不入公开仓。
> 生产打包入口是 `scripts/x_deliver.py`（复用 `x_post.py` 门禁，`x_daily.py` 是运维控制台）。X 长文（Longer Post / Article）是独立兄弟记录类型，入口为 `scripts/x_longform.py`，同样停在人工包。

## X account selection

The project’s `account_slug` selects the X identity through `src/contentops/publish/x_account.py`. `x_post`, `x_deliver`, `x_longform` and `x_daily` share that resolver. Only the editorial rubric, visual defaults and originality rules may be shared with `x-superplay-english`. Do not inherit its handle (including `XanderShi_`) or its pillars. 1024 and future-intelligence keep their own pillars and languages. Local drafts may exist while `publication.handle` is `UNKNOWN`. Recording a URL or matching metrics requires an explicit confirmed handle on that account. `x_daily.py` supports `draft`, `reply` and `--trendradar-db` (`LOCAL_SOURCE_STALE` when the local source is stale; it does not scrape). `x_longform.py` is the short-post sibling and does not use `brief.json`. Both stop at a manual package.

## 1. 运行前提

- 真实运营项目目录在仓库外：`<PRIVATE_ROOT>/x-growth-en/`（路径由 Owner 持有，不写进任何仓库文件或回复）。
- 所有命令显式指向私有项目；指向公开仓 `projects/x-growth-en` 时只是模板/夹具运行。
- `x_daily.py status` 输出的 `data_source` 标明来源：`public_template`（`is_real_operating_queue: false`）或 `private_ledger`（`true`）。Agent 汇报队列前必须先确认 `data_source`，不得把模板队列当真实运营队列汇报。
- 私有路径永不出现在输出中；外部项目统一显示为 `<PRIVATE_ROOT>/x-growth-en`。

## 2. 触发 → 命令映射

| 触发 | Agent 先跑 | 产物 | Owner 动作 |
| --- | --- | --- | --- |
| 每日开始/选题窗 | `x_daily.py status --project <PRIVATE_ROOT>/x-growth-en --json` | 四条队列汇报 + next_action + missing_inputs | 选方向或跳过 |
| Owner 原创输入到达 | Growth Operator/Copywriter Skill 路由 + `x_daily.py review --id <id>` | 编辑包与门禁结果 | 批准、改稿或放弃 |
| 发布窗 | `x_daily.py package --id <id>` | 发布包（定稿、格式、记录字段） | 手动发布并回传真实 URL |
| URL 回传 | `x_daily.py publish --id <id> --url <status-url> --reviewer <name>` | URL 登记回执 | 无（登记失败则报告原因） |
| 收到回复/通知 | Interaction V1 分流 | REPLY_DRAFT/OBSERVE/SKIP + 至多一条草稿 | 手动发送或跳过 |
| 同龄采集到期（T+24H/T+72H/T+7D） | status 的 pending_metrics 队列 | 待采集清单与提醒 | 提供截图/后台读数 |
| 截图到达 | §4 提取与校验 → `x_daily.py metrics ...` | 待确认记录 → 写入快照 | 确认异常值 |
| 周复盘 | `x_learning_loop.py analyze --data-dir <PRIVATE_ROOT>/x-growth-en/templates --account <真实handle> --window T+24H` | 描述性简报 + 单变量建议 | 阶段决策 |

调度（定时提醒、事件监听）由 Personal Agent 宿主承担；本仓只定义契约，不实现调度器。

## 3. 队列汇报格式

Agent 每日只汇报四条队列与下一件事，不重复已完成事项：

```text
data_source: private_ledger | public_template（模板则明确标注非真实队列）
选题池: <候选数与方向分布>
待批准: <content_id 列表>
待采集: <content_id + 到期窗口>
待复盘: <周期与样本数>
下一件事: <next_action 一句话>
等 Owner: <缺失输入列表，无则写无>
```

## 4. 截图数据回流契约（半自动）

1. Owner 提供帖子数据截图或 Creator Studio 读数；Agent 只读图提取字段，不打开 X、不抓取。
2. 提取结果先做校验：字段齐全性、非负、曝光与互动的量级关系、同龄窗口归属（T+24H 接受 18–36h 等既有口径）。
3. 校验通过的字段生成**待确认记录**给 Owner；异常或读不出的字段标 `unknown` 并单独列出，不填 0、不估算。
4. Owner 确认后才用 `x_daily.py metrics` 写入私有台账；账号级 Q 与粉丝只记账号快照，不分摊到单帖。
5. 截图原图不进公开仓；私有台账只存字段与来源标注（`metric_source`、观察时间）。

## 5. 状态机与既有实现的对应

`IDEA → OWNER_INPUT → EDIT_PACKAGE → OWNER_APPROVED → PUBLISHED(URL) → SNAPSHOT → REVIEWED → TOPIC_FEEDBACK`

- IDEA/OWNER_INPUT：选题池与 Owner 输入，缺原创输入时只产出研究简报与问题。
- EDIT_PACKAGE/OWNER_APPROVED：`x_post.py` 门禁与人审；审批绑定具体稿件，改稿使审批失效（既有行为）。
- PUBLISHED：只认真实 status URL，经 `--mark-published` 登记；仓库写入不等于发布。
- SNAPSHOT/REVIEWED：同龄快照与学习闭环；样本不足记 `INSUFFICIENT_DATA`/`INCONCLUSIVE`。
- TOPIC_FEEDBACK：复盘结论只以选题候选回流，不直接生成成品。

## 6. 异常处理

| 异常 | 处理 |
| --- | --- |
| status 显示 `public_template` | 明确告知非真实队列，先接通私有目录再汇报运营状态 |
| 无真实素材 | 少发或跳过，记 `no_source` |
| 截图不可读/字段缺失 | 记 `unknown`，保留待采集，不估算 |
| 门禁拦截 | 报告拦截码与缺失项，不绕过、不降级冒充通过 |
| 平台警告迹象 | 按 V2.0-R1 §12 暂停外部互动 |
| Agent 中断 | 以台账与 status 队列续跑，不凭记忆重建 |

## 7. 机制验收（X 打通判据）

与 V2.0-R1 §14a.7 一致：连续 7 天触发有记录、每条已发布内容有 URL 与 T+24H 快照、周复盘产出单变量决策、Owner 人工时间在 120 分钟内且只处理输入/批准/手动动作/决策。未达到时记录具体卡点并修机制，不靠加量掩盖。

## 8. 跨平台复用

后续平台复用本手册的触发、队列、状态机与数据契约，只替换适配层：生产格式、发布方式、数据字段与门禁差异，并在 platform registry 中逐个验收状态。机制层不为每个平台重写。
