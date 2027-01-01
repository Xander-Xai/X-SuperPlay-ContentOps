---
translation_of: docs/OSS-CAPABILITY-INTERFACES.md
language: zh-CN
translation_status: synced
---

# OSS 能力接口

[English](OSS-CAPABILITY-INTERFACES.md) | [简体中文](OSS-CAPABILITY-INTERFACES.zh-CN.md)

> 最后验证：2027-01-01（统一视频主链入口切换 #586/#587 后复核：六个 Phase 1 只读 OSS 辅助与七个默认关闭 Phase 2 接口均未改变；`scripts/contentops.py` 保留相同只读 OSS 子命令，并改为导航统一 v2 视频回执；仅离线，远端 Actions 因账单/限额 `NOT_RUN`）。

本页列出 OSS 工作（epic #251）交付的 Phase 1 只读辅助与默认关闭的 Phase 2
受门禁钩子。它说明今天可以离线检查什么、哪些仍为 `NOT_RUN`。这里的一切都是
本地、离线的；只读辅助不执行真实平台草稿、回读或发布，也不做实机渲染或
Provider 外发；实机动作仍为 `NOT_RUN`。

## 1. Phase 1 — 六个只读交付物

| Issue / PR | 模块 | CLI | 只读边界 | 实机状态 |
| --- | --- | --- | --- | --- |
| #520 / PR #526 | `src/contentops/platforms/unified_matrix.py` | `scripts/platform_matrix.py`（`--json`、`--track`、`--platform`、`--account`、`--grant-scope`） | 把平台注册表、图文规格与视频规格合成一张矩阵；只写 stdout；不触网、不读凭据、不写文件、不升级注册表状态 | 实机账号结果与证据 `NOT_RUN` |
| #522 / PR #527 | `src/contentops/platforms/dual_draft_view.py` | `scripts/dual_draft_view.py` | 基于调用方提供的脱敏记录与可选只读 `draft_attempts` 状态目录扫描生成本地运营/双草稿箱视图；通过 publish-backfill 权威校验原始 `publish_backfill` 回执；仅对经校验的 `PUBLISHED_VERIFIED` 回执且回读为 `VERIFIED` 时主张 `platform_readback`，其他发布回执保持 `manual_backfill`（调用方提供的 `readbacks` 仍为 `platform_readback`，`cache_entries` 仍为 `cache`）；不触网、不读凭据、不写文件 | 实机草稿回读与真实发布回执 `NOT_RUN` |
| #523 / PR #528 | `src/contentops/evidence/diagnostic_bundle.py` | `scripts/diagnostic_bundle.py` | 白名单健康、门禁、回执与观测摘要的脱敏诊断包；密钥模式、URL 凭据与宿主本地路径会被脱敏或拒绝；缺失的成本/延迟保持 `unknown`、汇总保持 `None`；不触网、不发 webhook、不写文件 | 实机支持诊断包使用 `NOT_RUN` |
| #524 / PR #529 | `src/contentops/media/content_breakdown.py` | `scripts/content_breakdown.py`（`--srt`、`--asr-segments`、`--json`） | 离线三层拆解：提供字幕 → 本地 ASR 片段 → 可选 OCR（默认关闭；需显式授权）。`--asr-segments` 接受有界、非符号链接的 JSON，兼容真实 `asr_local` 的 `{start_ms,end_ms}` 与旧版 `{start,end}` 形状。口播转写、屏幕文字与建议性解释分层保存。不调用在线 ASR、不触网、不调用付费 API | 在线 ASR 与 OCR `NOT_RUN` |
| #521 / PR #531 | `src/contentops/gzh/m1_readiness.py` | `scripts/gzh_m1_readiness.py`（`--account`、`--content-version`、`--json`） | 离线 M1 单账号就绪预检与脱敏证据绑定（`run_id`、`commit_sha`、`action`、`gate_result`、`owner_verdict`、`platform`、`account`）。缺失输入保持 `NOT_RUN`/`unknown`；无效或不匹配的提供值被阻断。仅限单账号；永不授权发布或群发；不触网、不读凭据、不写文件 | 实机 M1-C/D/E `NOT_RUN` |
| #173 / PR #532 | `src/contentops/easel/handoff_audit.py` | `scripts/easel_handoff_audit.py` | 离线工作台交接审计，动态从 `runtime/easel-pins.json` 读取 Easel 固定版本身份；检查双账号隔离、受限授权动作（`plan_handoff`、`verify_receipt`、`prepare_brief`）、请求可追溯与 `gzh-design` AGPL 排除；`skill_proof` 阶段永不高于 `NOT_RUN`；不触网、不实机渲染、不改上游、不写文件 | 实机工作台交接与渲染 `NOT_RUN` |

PR #566（#565）关闭了这些交付物的离线验收缺口：GZH M1 证据绑定、`asr_local`
片段适配器与 `--asr-segments` 输入、经校验的发布回执溯源、如实的告警发送结果，
以及 `scripts/contentops.py` 对 OSS CLI 的转发。

## 2. Phase 2 — 七个默认关闭的扩展接口

七个接口都登记在 `src/contentops/extensions/policy.py`，且
`default_enabled=False`。每个都包含只读离线辅助与受门禁的钩子：除非显式启用并按
精确范围批准，否则失败关闭。状态 CLI 为 `scripts/extensions_status.py`（schema
`contentops.phase2-extensions-status/v1`）。

| 扩展 ID | 模块 | 用途 | 默认 | 批准要求 | 风险 / 回滚 | 许可边界 |
| --- | --- | --- | --- | --- | --- | --- |
| `readonly_mcp_write` | `src/contentops/extensions/readonly_mcp.py` | 只读白名单 MCP 路由（3 个只读工具）与受门禁的本地草稿提案钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：草稿提案写入路径若配置错误，可能把起草与批准混淆或触发意外本地状态变更。回滚：禁用 `readonly_mcp_write` 并丢弃未批准的本地提案；路由继续限定在 3 个只读白名单工具 | 内部纯标准库接口；不打包第三方 MCP server |
| `auto_publish` | `src/contentops/extensions/staggered_scheduler.py` | 人工提醒错峰排期器与受门禁的自动发布钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：自动发布绕过人工最后一公里审核，可能跨账号发布过期或未批准内容。回滚：调用 `pause_and_cancel_pending()` 取消待发时段；保留已记录时段供审计并退回 `remind_human_only` 排期 | 内部纯标准库接口；不导入外部调度器代码 |
| `multipost_bridge` | `src/contentops/extensions/browser_bridge.py` | 默认 WeChatSync 仅草稿的浏览器桥协议与受门禁的 MultiPost 钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：写入中途切换浏览器桥可能导致重复草稿、账号错配或未核实的第三方 Agent 执行。回滚：禁用 `multipost_bridge` 并对账待处理写入；退回默认 WeChatSync 仅草稿桥描述 | 仅协议边界；严格排除专有商店 Agent 与外部 MultiPost 代码 |
| `online_scraper` | `src/contentops/extensions/growth_monitor.py` | 离线滑动窗口增长监测与受门禁的在线抓取钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：在线抓取带来平台 ToS 风险、限流封禁与未核实的外部数据摄取。回滚：禁用 `online_scraper` 并撤销批准令牌；退回对人工提供样本运行离线 `evaluate_sliding_window()` | 内部纯标准库接口；不打包抓取运行时或爬虫代码 |
| `auto_reply` | `src/contentops/extensions/unified_inbox.py` | 按账号隔离的统一收件箱视图与回复草稿辅助，以及受门禁的自动回复钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：自动回复可能导致跨账号泄露、品牌损害并违反 X `MANUAL_ONLY` 政策。回滚：调用 `freeze_auto_reply()` 阻断全部出站回复路径；X 保持人工独用，回复限定为 `create_reply_draft()` | 内部纯标准库接口；不包含自动化社交 API 客户端 |
| `proxy_fingerprint` | `src/contentops/extensions/account_env_hook.py` | 账号 profile 身份守卫与受门禁的代理/指纹钩子 | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：代理或浏览器指纹覆盖可能触发账号锁定、身份不匹配或平台合规违规。回滚：调用 `rollback_to_standard_profile()` 恢复 `standard_isolated` 模式；任何人工会话前重跑 `verify_profile_binding()` | 内部纯标准库钩子；不打包代理或反检测工具 |
| `outbound_alerts` | `src/contentops/extensions/alert_dispatcher.py` | 脱敏本地告警预览与受门禁的白名单发送钩子（`feishu`、`telegram`、`webhook`） | 关闭 | 显式限定范围的 `ExtensionApproval` | 风险：出站通知若未脱敏或发给未批准接收方，可能泄露密钥、令牌或宿主本地路径。回滚：禁用 `outbound_alerts` 并清空接收方白名单；在 `local_dry_run` 模式下用诊断脱敏调用 `build_alert_preview()` | 内部纯标准库接口，复用本地 `diagnostic_bundle` 脱敏；不打包 webhook SDK |

### 批准要求

`ExtensionApproval`（`src/contentops/extensions/policy.py`）要求以下全部字段；
任何缺失、无效、过期或不匹配的值都会抛出 `ExtensionDisabledError`：

| 字段 | 要求 |
| --- | --- |
| `approved` | 严格布尔 `True` |
| `approver` | 非空字符串，写明人工批准人 |
| `platform` | 非空字符串；必须与请求的平台完全一致 |
| `account` | 非空字符串；必须与请求的账号完全一致 |
| `action` | 非空字符串；必须与请求的动作完全一致 |
| `data_scope` | 非空字符串，说明允许的数据范围 |
| `expires_at` | 带显式时区偏移的 ISO-8601 时间戳；必须晚于检查时的 `as_of` |

此外，`ensure_enabled(...)` 要求严格布尔 `enabled is True`。
`build_alert_preview` 只在本地 dry-run 使用；未注入 sender 时发送钩子保持
`outbound_sent=False` 与 `status=NOT_RUN`，sender 结果如实汇报（抛出异常的
sender 只报告异常类型）。

## 3. 暂缓项与许可边界

Phase 2 接口只借鉴设计思路，不内嵌、不导入、不依赖任何外部项目代码：

| 参考项目 | 许可 / 状态 | 边界 |
| --- | --- | --- |
| CreatorHub | Source-Available | 仅借鉴思路；零代码复制或导入 |
| Postiz | AGPL-3.0 | 仅借鉴思路；零代码复制或导入 |
| MultiPost | 专有商店 Agent | 排除；`multipost_bridge` 接口仅作协议边界 |
| Easel | 固定 `v0.3.0` @ `bb3c8ff` | 上游冻结且不修改；不跟随上游 |
| `gzh-design`（Easel 内 vendored） | AGPL-3.0 | 由交接审计排除（`AGPL_COMPONENT_EXCLUDED`）；本仓库绝不分发 |

扩展接口均为内部、纯标准库实现。本仓库未为这些接口引入任何第三方依赖。

## 4. `scripts/contentops.py` 子命令

唯一只读创作者入口要么转发到现有脚本，要么检查本地项目文件与回执。它不创建
文件、不写回执、不批准任何人工门禁、不发布，也不调用付费 Provider。

| 子命令 | 目标 / 行为 |
| --- | --- |
| `contentops.py doctor [args...]` | 转发到 `scripts/doctor.py` |
| `contentops.py matrix [args...]` | 转发到 `scripts/platform_matrix.py` |
| `contentops.py extensions [args...]` | 只读转发到 `scripts/extensions_status.py` |
| `contentops.py diagnostics [args...]` | 只读转发到 `scripts/diagnostic_bundle.py` |
| `contentops.py breakdown [args...]` | 只读转发到 `scripts/content_breakdown.py` |
| `contentops.py handoff-audit [args...]` | 只读转发到 `scripts/easel_handoff_audit.py` |
| `contentops.py gzh-readiness [args...]` | 只读转发到 `scripts/gzh_m1_readiness.py` |
| `contentops.py status [--json]` | 离线汇总注册表、7 条图文路由与本地健康 |
| `contentops.py next --project projects/<slug> [--track auto\|graphic\|video] [--json]` | 只读项目阶段识别与唯一下一步命令 |
| `contentops.py ops [--view brief\|dual] [args...]` | 只读转发到 `scripts/ops_brief.py` 或 `scripts/dual_draft_view.py` |

转发子命令的工作目录设为仓库根目录，参数原样转发。

## 5. 诚实的证据边界

- 所有真实平台草稿创建、草稿回读、上传与发布仍为 `NOT_RUN`。
- 真实 Easel/工作台交接、实机渲染与实机 skill proof 仍为 `NOT_RUN`。
- Provider 外发与付费调用仍为 `NOT_RUN`；这些接口不触网、不读凭据。
- 离线套件通过不等于实机验收。设计或文档批准绝不会在运行时启用任何接口；启用
  任何 Phase 2 接口都需要 Owner 另行明确批准，而且每次使用仍需各自限定范围且
  未过期的 `ExtensionApproval`。
- 全程保持 `production_ready` 与 `publish_authorized` 为 `false`。

## 6. 如何检查

```bash
# 只读查看 7 个 Phase 2 默认关闭接口状态：
python scripts/extensions_status.py --json
python scripts/contentops.py extensions --json

# 离线 Phase 2 扩展套件（断言默认关闭与离线行为）：
python tests/test_phase2_extensions.py

# Phase 1 只读辅助（均接受 --json）：
python scripts/platform_matrix.py --json
python scripts/dual_draft_view.py --json
python scripts/diagnostic_bundle.py --json
python scripts/content_breakdown.py --srt <file> --json
python scripts/gzh_m1_readiness.py --account x-superplay-1024 --content-version v1 --json
python scripts/easel_handoff_audit.py --json
```

相关文档：[当前状态](CURRENT-STATE.zh-CN.md)、[运行手册](RUNBOOK.zh-CN.md)、
[创作者上手指南](GETTING-STARTED.zh-CN.md)、[架构](ARCHITECTURE.zh-CN.md)、
[测试计划](TEST-PLAN.zh-CN.md)、[文档索引](INDEX.zh-CN.md)。
