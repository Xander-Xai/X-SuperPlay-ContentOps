---
status: experiment
canonical: false
issue: "#582"
date: 2027-01-01
---

# 统一 v2 主链正式路径零付费真实渲染冒烟实录（2027-01-01，T3 #585 验收）

> **分支 / 代码**：`feat/unified-video-master-chain`（验证时 HEAD 含 `f75ad616`、`49225970` 与 `cf0535e2`，Spec #582 / 票 #585）
> **性质**：本地机制冒烟。走正式 `video_production.produce_video_v2(..., preview=False)` 路径（真实 `evaluate_v2_prerelease_gates` 前置门校验、真实 `m5_transaction.production` 事务锁、真实 HyperFrames 0.10.84 `check` 与 Chrome 渲染、真实 `master_chain_qc` 两遍 loudnorm、真实 in-process canonical `qc_video` 与 `qc_visual`、真实人审回执生成）。
> **外呼诚实声明**：旁白使用本地既有干声素材循环拼接的 WAV（`tts_source: "given"`，**未调用 MiniMax TTS**）；ASR 词时间戳由本地按文本确定性生成的 segments 注入（`asr_source: "injected"`，**未调用 MiniMax ASR**）；前置研究签署与文案审批由公开 API 以明确的离线验证者标识 `offline-smoke-verifier` 完成（仅证明门禁机制，不构成发布批准）。真实在线 MiniMax TTS/ASR 与具名 Founder 视听审片仍为 `NOT_RUN`。

## 1. 验证的三组用例

### A. 正式正向链路（账号 `x-superplay-future-intelligence`，`EXPLANATORY` / `technical_explainer`）
- 项目输入：6 个镜头（4 类 Native 卡片 `title_card` / `formula_reveal` / `derivation` / `annotation` + 2 个 `media` 镜头使用仓库已跟踪的真实截图文件并如实声明 `permission: CREATED_BY_OWNER`），本地循环干声旁白约 32 s。
- 结果：退出码 0，返回 `state: "QC_PASSED"`，回执 `schema: "contentops.produce-video/v2"`。

| 指标 | 实测值 |
|---|---|
| 成片大小 / SHA-256 | `2204509` bytes / `0d1a530e20ec4aacb629235fd8cf46c82bf4391dc1bfe123b318a8b124eed962` |
| 渲染引擎 / 版本 | `0.10.84`（HyperFrames 唯一主链） |
| `tts_source` / `asr_source` / `timing_source` | `given` / `injected` / `asr-aligned`（ASR 对齐镜头边界，不按字数比例猜） |
| 两遍 loudnorm 后实测响度 / 真峰值 | `{'integrated_lufs': -14.3, 'true_peak_db': -1.7}`（目标 −14±1 LUFS，TP ≤ −1.5 dBTP），`audio_qc` = `PASS` |
| 交付容器/编码 QC | `delivery_qc` = `PASS`（yuv420p / BT.709 / +faststart / 全解码） |
| canonical `qc_video` 总分 / `blocked` / WARN-FAIL 项 | `overall: "PASS"` / `blocked: False` / `0` 项（账号绑定项目 WARN 也会拦，本次零 WARN） |
| 字幕检查 `subtitle_burned_or_track` | `method: hyperframes_captions_track/v1`，`severity: PASS`（原生 HTML captions track 绑定合成摘要与成片 SHA，无 ASS 烧录） |
| 参考软字幕 sidecar | `assets/captions/default.srt` 已生成，`caption_srt_present` PASS（仅作软字幕参考，不作烧录证明） |
| 真实素材时长占比 / 真实证据存在 / 分镜检查 | `real_source_duration_ratio` = `PASS`（卡片如实标非真实），`storyboard_exists` PASS |
| 视觉 QC 门 `visual-gate.json` | `state: "PASS"`（注：主链 `master_chain_qc` 的 suggested 节奏指标为 `ADVISORY_FAIL`，`hard_gate: false` 不阻塞） |
| 人审包 `human-review.json` | `state: "PENDING_FOUNDER_REVIEW"`、`engine: "hyperframes"`、`production_ready: false`、`publish_authorized: false` |
| 人审谓词 `current_human_review` | 未签时 `approved: false`；在临时测试副本签 APPROVE 后 `approved: true`（`CONTENT_REVIEW_APPROVED`）；给 MP4 追加 1 字节立即变 `approved: false`（`VIDEO_REVIEW_STALE`）；恢复原字节与原件后回到未签 pending |
| `final_identity` 与 storyboard | 绑定 `work/v2-storyboard.json` 的 `storyboard_path`（生产中不创建 `script/storyboard.json`，`copy_review` 保持 `APPROVED` 不变 STALE），`check_final` 为 True |
| 抽帧像素目检 | 两帧目检确认：DNA 浅纸色 `#E9EDEF` 底 + 深色字 + 青色强调条；字幕为白底深字高对比胶囊且完整落在官方安全区；`media` 截图 `object-fit:contain` 完整显示在上方舞台区不被字幕遮挡；`caption-track.json` 全部 cue 均位于单个镜头窗口内、连续无重叠、无跨镜头串句（`cue_count` 与 HTML `id="caption-cue-` 数量一致） |

### B. Preview 路径逃逸负向测试
- 调用 `produce_video_v2(..., slug="../../sv/pfi/final/pfi", preview=True)`：立即拒绝（`V2_SLUG_INVALID`），未发生渲染，`final/` 已验证成片 SHA 保持不变。preview 正常路径只写 `work/v2-preview/`，不碰 `final/`。

### C. 证据硬门负向回滚（账号 `x-superplay-1024`，`EVIDENCE_LED` 纯卡片）
- 同一套纯卡片脚本（真实素材时长占比 0.0）在 1024 账号上跑正式路径：
  - `real_source_duration_ratio` = `state: "FAIL", value: 0.0, min: 0.7, severity: FAIL` → canonical QC `overall: FAIL`（`blocked: true`）。
  - 抛出 `VideoProductionError` 触发事务回滚：`prior_final_preserved = True`（预先放置的旧 `final/` 哨兵字节 SHA 完全一致），且 `compose-v2-last-failure.json` 如实记录 `state: "FAILED"`、`promoted: false`、`production_ready: false`。

## 2. 尚未验证（`NOT_RUN`）
- 在线 MiniMax 订阅 TTS（`founder_primary_v1` 逐行合成）与 `asr-1.0` 真实词级转写（本轮按要求零付费，未发请求）。
- 具名 Founder 对真实题材成片的视/听人审与 `video_deliver.py` 打包（打包链路在 T4 #586 接入后在 T5 统一验收）。
- 时长 ≥30s 的双账号正式业务题材终态审片（#550/#199 跟踪）。

## 附录：状态认账实测（2027-01-01，合并后复审跟进 PR #589 补记）

> 本附录由合并后复审跟进（PR #589，分支 `fix/582-final-review-20270101`）补充，记录 Spec #582 验收项「`contentops.py` status/next 状态认账」的实测读数。`scripts/contentops.py status` 没有 `--project` 参数；v2 回执的状态认账读取入口是 `python scripts/contentops.py next --project <dir> --json`（只读）。两个冒烟项目保存在 gitignored 的 `.scratch/sv/` 下，未提交二进制。

### 正例 `.scratch/sv/pfi`（正式 v2 链路，QC_PASSED）

命令：

```bash
python scripts/contentops.py next --project .scratch/sv/pfi --json
```

实测字段（2027-01-01 本机只读复跑）：

| 字段 | 实测值 |
|---|---|
| `production.ok` | `true` |
| `production.state` | `QC_PASSED` |
| `production.receipt` | `receipts/produce-video.json` |
| `production.detail` | `current unified v2 production receipt bound to the final bytes` |
| `qc.ok` | `true` |
| `qc.state` | `PASS` |
| `human_review.ok` | `false` |
| `human_review.state` | `VIDEO_REVIEW_REQUIRED` |
| `production_ready` / `publish_authorized` | `false` / `false` |
| `missing_gates` | `["creator-grill", "human-review", "publish-backfill"]`（`produce`/`qc` 已认账，不在缺失门列表中） |

### 负例 `.scratch/sv/p1024`（证据硬门失败关闭回滚）

命令：

```bash
python scripts/contentops.py next --project .scratch/sv/p1024 --json
```

实测字段（2027-01-01 本机只读复跑）：

| 字段 | 实测值 |
|---|---|
| `production.ok` / `production.state` | `false` / `MISSING` |
| `production.detail` | `no production receipt exists; run make_content.py run --mode STRICT` |
| `qc.ok` / `qc.state` | `false` / `MISSING` |
| `human_review.ok` / `human_review.state` | `false` / `MISSING` |
| `missing_gates` | `["creator-grill", "produce", "qc", "human-review", "publish-backfill"]`（失败关闭回滚后 `produce`/`qc` 仍缺失，状态未虚报） |
