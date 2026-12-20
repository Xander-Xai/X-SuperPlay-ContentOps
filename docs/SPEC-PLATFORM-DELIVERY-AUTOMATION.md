# Spec：多平台自媒体端到端自动化交付与仓库治理

> **文档状态**：Active Baseline（v1.0，2026-12-20）
> **最后更新**：2026-12-20
> **适用范围**：`X-SuperPlay-ContentOps` 全部图文、视频产线、双账号矩阵与 GitHub 仓库治理。
> **变更规则**：任何里程碑推进过程中，禁止临时扩大验收范围或新增未登记分支；如需调整目标、架构或退出门禁，必须先更新本 Spec 版本号并经 Owner 确认。

---

## 1. 目标与非目标

### 1.1 目标

围绕双账号矩阵，构建一套**从零制作到运营闭环、可逐平台验收、防漂移**的自媒体自动化运行时：

- **`x-superplay-future-intelligence`（X超玩·未来智能 / Build）**：面向 AI 应用开发者、工程师与独立开发者，聚焦把 AI 做成能运行、上线和解决问题的项目。
- **`x-superplay-1024`（X超玩·1024 / Explore）**：面向 AI 产品、新能力与商业机会探索者，聚焦亲自实测新工具、新玩法与落地边界。

核心交付顺序：**先图文、后视频；一次只打通一个平台；上一平台通过冻结门禁后，再进入下一平台。**

### 1.2 非目标与防漂移铁律（Anti-Drift Rules）

1. **禁止未过门禁就多平台并行铺开**：当前里程碑未达 Exit Gate 前，不得同时重构其他平台主链路。
2. **禁止无限离线 Draft-PR 循环**：PR 必须服务于明确里程碑与真实交付问题；避免堆积大量未合并的自动化 Draft PR（`#328–#380` 教训）。
3. **禁止绕过平台授权、ToS 或实名限制**：无官方写接口或未实名账号，必须显式走预览包/隔离浏览器桥，不得静默伪装已打通或强行逆向高风控接口。
4. **禁止在里程碑执行期临时扩验收标准**：新发现但非当前里程碑阻塞的问题，统一登记为新 Issue 并排入后续里程碑，不阻塞当前收口。
5. **禁止多会话共用同一工作检出目录**：所有并行开发/治理任务必须在 `D:\Projects\_worktrees\` 下创建独立 worktree（严禁占用 `C:` 盘）。

---

## 2. 自动化成熟度模型（L0–L3）

为解决“全自动化运营”与“失败即拒绝（fail-closed）安全边界”之间的张力，本 Spec 定义 4 级成熟度；**每个平台独立评级、逐级解锁**，不得跳级：

| 等级 | 名称 | 定义 | 人工介入点 | 准入条件 |
|---|---|---|---|---|
| **L0** | 手工期（Manual） | 零散脚本、人工排版、人工配图 | 全流程人工 | 默认初始态 |
| **L1** | 单命令到可发布草稿（Automated Draft） | 主题立项 → 写稿 → Codex 出图 → 平台渲染/封面 → 校验 → 连通探测 → 图床上传 → 写入草稿箱并二次回读；产出**零返工成品** | 仅最终点击「发布」 | 格式/视觉自检过关 + 真实平台草稿回读 `ok: true` + CI 全绿 |
| **L2** | Bot 定时队列 + 人工审批（Bot-Operated Queue） | Orca 平台 Bot 按节拍自动跑完 L1，将待审成品推入人工队列（`Needs you`）等待确认 | 审批队列确认发布 | L1 连续稳定运行且无低级故障 + 独立 Bot/隔离登录态就绪 |
| **L3** | 授权自主发布 + 指标闭环（Autonomous Ops） | 按平台官方 API 与 ToS 合规前提，经 Owner 显式授权自动发布并回读数据指标 | 异常告警与周度复盘 | L2 稳定运行 >= 14 天 + 官方合规接口 + Owner 书面授权 |

> **当前仓库默认安全基线**：代码路径保持 `draft_only` / `MANUAL_ONLY`（不越权群发）；只有当某平台达到 L3 且获得显式运营授权时，才单独开放自动发布开关。

---

## 3. 统一 5 层系统架构（Single Golden Path）

每条产线严格收敛为一条唯一主链路，杜绝同平台多套冗余入口：

```text
L1 立项与 DNA 绑定       scripts/gzh_brief.py | scripts/content_route.py | config/accounts/*.json
        │                锁定 topic / account_slug / pillar / audience / forbidden / cover_hook
        ▼
L2 证据化写稿与质检       x-superplay-copy-orchestrator + shuorenhua + scripts/copy_quality.py
        │                产出真实有来源的 article.md / post draft（无凭空捏造数据）
        ▼
L3 视觉与封面生产         scripts/codex_imagegen.py (Codex image_generation: xiaohei / x-1600x900)
        │                src/contentops/graphic/wechat_theme.py (Editorial×Swiss 1800×766 + 1:1安全区)
        ▼
L4 确定性平台交付         公众号: scripts/gzh_deliver.py（唯一主入口）
        │                X:      scripts/x_deliver.py（唯一主入口）
        │                浏览器桥图文: scripts/graphic_deliver.py + scripts/wechatsync_browser.py
        │                视频:   scripts/make_content.py + scripts/qc_video.py + scripts/video_deliver.py
        ▼
L5 探测、回读与运营闭环   wechat_draft.py probe / draft/get 回读 | *_metrics.py | Orca Bot & Automations
```

### 3.1 关键设计决策

- **确定性渲染替代模型手拼 HTML**：大模型只输出结构化 `brief.json` 与 `article.md`；微信内联 CSS、外链文末编号脚注、`> [!TIP]/[!WARNING]` 提示卡、375px 横向滚动代码块全部由 `src/contentops/graphic/wechat_theme.py` 生成并通过 `validate_gzh_html.py` 校验。
- **Codex 订阅作为主力生图路由**：在 MiniMax 本周额度耗尽或 SiliconFlow 失效场景下，统一通过 `scripts/codex_imagegen.py`（强制经 `scripts/process_utils.py::hidden_run` 调用，符合 Windows 无弹窗策略）驱动 `ian-xiaohei` 手绘插图与 `1600×900` 配图。
- **公众号双尺寸封面标准**：固定采用 Editorial × Swiss 暖纸白 `#F5F4F0` + 4–8 字反差钩子（不照搬文章原标题）+ `multiply` 叠印 X•超玩手绘稿；尺寸锁定 `1800×766`（`2.35:1`），所有关键信息严格处于正中 `766×766`（`1:1` 安全区）。
- **双账号凭证与隔离槽位**：
  - 公众号：`x-superplay-future-intelligence` → `WECHAT_1_APPID` / `WECHAT_1_APPSECRET`；`x-superplay-1024` → `WECHAT_2_APPID` / `WECHAT_2_APPSECRET`。
  - X：已拆分为独立中/英双账号配置（`x-superplay-1024` 中文 / `x-superplay-future-intelligence` 英文），通过 `scripts/x_deliver.py` 分流。

---

## 4. 分阶段逐平台打通路线与冻结验收标准

### 4.1 里程碑状态总览

| 里程碑 | 平台 | 账号 | 唯一主入口 | 当前等级 | 关键阻塞 / 下一步 |
|---|---|---|---|---|---|
| **M1** | 微信公众号（`wechat_article`） | `x-superplay-future-intelligence` | `scripts/gzh_deliver.py` | **L1 Verified** | 已真实打通图床 + `draft/get` 回读 + 新封面验收 |
| **M1** | 微信公众号（`wechat_article`） | `x-superplay-1024` | `scripts/gzh_deliver.py` | **L1 Preview / API Blocked** | 账号尚未完成微信实名认证，无法启用 `AppSecret`；现已产出 `preview.html` 一键复制包 |
| **M2** | X（`x`） | `x-superplay-1024`（zh）/ `x-superplay-future-intelligence`（en） | `scripts/x_deliver.py` | **L1 Candidate** | 完成双账号真实 `MANUAL_PACKAGE` 端到端交付验收（280 加权字符 + `1600×900` 配图） |
| **M3** | 浏览器桥图文矩阵（`zhihu`, `csdn`, `juejin`, `toutiao`, `weibo`） | 双账号按平台映射 | `scripts/wechatsync_browser.py` + `scripts/graphic_deliver.py` | **L0 Blocked** | 在隔离 Chromium 中完成一次扫码登录持久化 + 去掉测试包 `PLATFORM_PLACEHOLDER` |
| **M4** | 视频产线（`douyin`, `bilibili`, `xiaohongshu_video`, `shipinhao`, `youtube`） | 双账号 | `scripts/make_content.py` + `scripts/video_deliver.py` | **L0 Planned** | 基于 Easel v0.3.0 单一引擎与真实素材过 `qc_video.py` |
| **M5** | Bot 自主运营与指标闭环 | 全平台 | Orca Bot + `orca automations` + `*_metrics.py` | **L0 Planned** | 前置平台达标 L1 后逐个挂载 Bot 队列与定时指标回读 |

### 4.2 冻结验收门禁（Exit Gate，未达标不得宣布完成）

| 里程碑 | 必过条件（全部满足才算 Done） |
|---|---|
| **M1 公众号** | 1) `gzh_brief.py` 绑定账号 DNA；2) `article.md` 过实质内容与去 AI 味检查；3) `cover-235.png`（`1800×766` 且 `1:1` 安全区不裁字）+ `ian-xiaohei` 配图就绪；4) `validate_gzh_html.py` 0 错误；5) `wechat_draft.py probe` 通过且 `draft/get` 回读 `ok: true`；6) `dev_check.py` 与相关单测全绿；7) Owner 后台目视通过。 |
| **M2 X** | 1) 双账号（zh/en）各自通过 280 加权字符校验（CJK 计 2，URL 计 23）；2) `1600×900` 配图与 ALT 齐全；3) 人工 `originality` / `review` 签名齐全并产出 `MANUAL_PACKAGE`；4) `test_x_deliver.py` 与 `dev_check.py` 全绿；5) Owner 验收发布 1 条真实帖子并登记 URL。 |
| **M3 浏览器桥图文** | 1) `.runtime/wechatsync-browser` 持久化完成扫码登录；2) 无 `PLATFORM_PLACEHOLDER` 正式稿经 `graphic_deliver.py` 推入对应平台草稿箱并返回真实草稿 URL/ID；3) 处理微博 140 字摘要与各平台推荐 tags 规则；4) Owner 逐平台抽检通过。 |
| **M4 视频产线** | 1) 单一 Easel v0.3.0 引擎渲染真实成片（非合成 fixture）；2) `qc_video.py` 全项无阻断、全流解码与 SHA-256 绑定；3) `video_deliver.py pack` 产物通过 Owner 审片。 |
| **M5 Bot 与指标** | 1) 每个已达 L1 的平台挂载独立 Orca Bot；2) `orca automations` 周期执行零静默失败；3) 指标脚本（`wechat_metrics.py`、`bilibili_metrics.py` 等）回读落盘真实回执。 |

---

## 5. GitHub 与多 Agent 仓库治理规范

为防止再次出现“93 个远程分支 / 79 个开放 PR / 多会话互相踩工作区”的失控局面，执行以下硬性治理标准：

1. **主干优先（Mainline-First）**：`main` 分支必须始终绿色、受保护（必需检查：`Tests (ubuntu-latest)`、`Tests (windows-latest)`、`Repo policy checks`），一切改动通过小粒度 PR 合入。
2. **Worktree 物理隔离**：不同会话或 Agent 必须各自在 `D:\Projects\_worktrees\<name>` 开独立 worktree，禁止多人/多 Agent 共用主检出目录切换分支。
3. **分支数量与生命周期硬限**：
   - 同时处于活跃状态的非持久分支 **不超过 5 个**；
   - 单个 PR 生命周期建议 **<= 7 天**，只解决 1 个明确 Issue 或里程碑切片；
   - 超过 14 天未合并的 Draft PR 必须明确执行「合并 / 拆小重开 / 关闭归档」三选一。
4. **标准 Labels 与 Milestones**：
   - Milestones：`M1`–`M5` 与第 4 节严格一一对应；
   - Labels：`track:graphic` / `track:video` / `track:governance`、`platform:wechat` / `platform:x` / `platform:zhihu`、`type:spec`、`priority:p0` / `priority:p1`。
5. **文档单一事实源**：
   - `README.md` / `README.en.md`：只做高质量门面与快速开始（顶部**只保留一行**验证日期，禁止堆叠变更日志墙）；
   - 本文（`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md`）：唯一架构路线与冻结验收标准；
   - [docs/CURRENT-STATE.md](CURRENT-STATE.md)：唯一当前运行事实快照；
   - 任何新增 `tests/test_*.py` 必须同步具名接入 `.github/workflows/ci.yml`（由 `scripts/check_repo_policy.py` 强制校验），任何后台子进程必须经 `scripts/process_utils.py` 调用（由 `scripts/check_subprocess_policy.py` 强制校验）。

---

## 6. 关联文档

- [README.md](../README.md)（[English](../README.en.md)）
- [CURRENT-STATE.md](CURRENT-STATE.md)
- [PLATFORM-INTEGRATION-STATUS.md](PLATFORM-INTEGRATION-STATUS.md)
- [RUNBOOK.md](RUNBOOK.md)
- [QUALITY-STANDARD.md](QUALITY-STANDARD.md)
- [DOC-SYNC.md](DOC-SYNC.md)
