---
translation_of: SECURITY.md
language: zh-CN
translation_status: synced
---

# 安全策略

[English](SECURITY.md) | [简体中文](SECURITY.zh-CN.md)

## 支持版本

| 版本 | 支持状态 |
|---|---|
| main | ✅ |

## 报告漏洞

**不要为安全漏洞创建公开 Issue。**

联系：使用 GitHub 私密漏洞报告（如可用），或直接联系仓库 owner。

## 报告内容

立即报告：
- API Key、Token 或凭据被提交到仓库
- 私有仓库内容暴露在公开文件中
- Cookie 或会话泄露
- 通过未验证输入的任意命令执行
- 路径遍历漏洞
- Provider 密钥暴露
- 主机绝对路径或本地浏览器 profile 被提交到仓库

## 本地运行安全模型

本仓库在本机运行，对 Provider、浏览器与第三方素材边界一律默认关闭。新代码必须保持以下模型。

### 凭据隔离

- 真实凭据只放在被 Git 忽略的本地文件中：Provider 密钥放在 `.env`，两个微信公众号账号槽位使用唯一规范路径 `.private/wechat.env`（`WECHAT_1_*` 对应未来智能，`WECHAT_2_*` 对应 1024）。被 Git 跟踪的 `.env` 会被仓库加载器拒绝读取。
- `.env.example` 只包含变量名与空占位值，绝不包含真实值。凭据每次调用只解析一次，并绑定到使用它的计费门禁与 Provider 传输。
- 脚本、回执与诊断不得打印凭据值，只报告形状、状态与脱敏结果。不要把匹配到的值粘贴到 Issue、测试夹具、提交信息或报告中。

### 浏览器 profile 隔离

- 每个运营账号拥有自己的持久化 Chromium profile 与桥接 token 缓存，位于被 Git 忽略的 `.runtime/` 下：`-1024` 后缀的 profile 属于 1024 账号，旧目录继续绑定未来智能。一个账号的 profile 绝不作为另一账号的回退。
- 自动发送草稿前，会从浏览器读取实际登录账号身份并与预期账号比对；不匹配时失败关闭（`ACCOUNT_IDENTITY_MISMATCH`）且不发送。该检查只是防止会话串号的护栏，不证明账号归属。
- 非 X 平台的直接交付在没有当前正式草稿授权时，会在读取任何文件或凭据前拒绝。浏览器状态、Cookie 与 profile 目录永不提交。

### 付费调用失败关闭租约

- 每个计费 Provider 请求都会在机器级、按账号隔离的状态目录（`CONTENTOPS_BILLING_STATE_DIR`，否则使用平台默认值）中，于 OS 咨询锁下取得一份持久且不自动过期的跨进程预留。状态为 RESERVED、RUNNING、SUCCEEDED、DEFINITELY_NOT_SUBMITTED 与 AMBIGUOUS。
- Provider 创建请求必须持有 RUNNING 租约。未知的传输结果记为 AMBIGUOUS，在具名人员完成核对前阻止同一请求身份重试。订阅计费门禁与 `allow_payg: false` 继续生效；只尝试一次、不自动重试；配额只作为观测到的变化量报告，绝不折算为价格。
- 该锁只协调单机单 OS 用户，不是分布式锁；不要把状态复制到其他机器，也不要靠删除状态文件来解除阻断。

### 第三方素材权利红线

- 生成式与 Provider 产出的媒体永远不是证据（`generated=true`、`evidence_capable=false`），不能支撑事实性断言。
- 图库素材（Pexels/Pixabay）默认关闭，只能作为 B-roll 的 context/transition 角色，永远不是事实证据。配置 API Key 并不授权联网或下载：每次调用都需要显式授权，其权利记录以 `PENDING_HUMAN_REVIEW` 和空审核人开始，在具名人员清权前由 Rights Gate 拒绝。
- 本地 BGM 音频与 `contentops.media-rights-review/v1` sidecar 只留在本机并被 Git 忽略。M5 只在权利记录绑定当前 `audio_sha256` 时才复制曲目；缺文件或权利未绑定会失败关闭。
- media-use 默认关闭：不联网、不调用付费 Provider、不跨项目复用、不自动批准许可、不自动发布。在人工写入审核回执之前，输出保持 `production_ready: false` 与 `publish_authorized: false`。

### 静态扫描覆盖范围与边界

- `scripts/check_repo_secrets.py` 是对 Git 跟踪文本文件的离线只读扫描，只报告文件路径、行号与规则名，绝不回显匹配值，也绝不验证真实凭据。它检查合成凭据形状（Provider 密钥前缀、私钥块、携带凭据的 URL、硬编码 appsecret 赋值）与主机绝对路径（Windows 用户/项目根路径、POSIX 家目录路径）。
- `projects/*/receipts/` 与 `research/providers/receipts/` 下的已跟踪回执由 `scripts/check_receipt_secrets.py` 单独治理：它对照可信基线比较字段值，拒绝新增或变化的敏感值。既有文档示例、历史审计记录与合成测试夹具记录在逐条核对过的允许列表中，并固定到精确路径、规则与行号；任何新增匹配，或匹配因行号移动而变化，都会失败关闭。
- 覆盖范围刻意有限：未跟踪及被 Git 忽略的本机文件（`.env`、`.private/`、`.runtime/`、浏览器 profile、本地媒体）、二进制文件、编码或未知的密钥格式，以及已存在于 Git 历史中的凭据都不在该静态扫描内。CI 与仓规结果只是单个版本的治理信号，不等于安全处置结案。
- Issue #314 的覆盖缺口仍开放，仍由仓库安全维护者分流（`ready-for-human`）。受限证据按 `docs/RUNBOOK.md` 记录在现有私有安全事件或权限受控的告警界面；公开报告只给出聚合处置状态，绝不包含案号、位置、数值或原始输出。

## 不应报告

- “代码可以更高效”——请开普通 Issue
- 功能请求——请开普通 Issue
- 项目使用问题——请开 Discussion

## 报告时请包含

1. 漏洞描述
2. 复现步骤
3. 潜在影响
4. 任何修复建议（可选）

## 披露

我们遵循负责任披露模型。请给予合理时间修复漏洞后再公开披露。
