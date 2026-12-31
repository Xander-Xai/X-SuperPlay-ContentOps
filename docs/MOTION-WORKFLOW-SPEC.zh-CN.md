---

> Last verified: 2026-12-31 — #550 Round 10 清理：视频主链与已声明 Easel 引擎。视频主链是引擎中立的 shot spec（HyperFrames 0.10.75 shot-spec 渲染加 FFmpeg 合成，Pillow 12.3.0 + FFmpeg 作独立交叉校验与显式离线回退）；v0.2.1 Easel 回滚引擎已退役，只声明 v0.3.0。

> Last verified: 2026-12-27 — 整合 Draft 仍只有同一物理口播/镜头时钟。SOURCE 和已登记、具名 ANIMATE 素材不是隐含的二次渲染请求；传统自动计划只对未分型槽生成，并保留全时钟摘要。显式/保留计划不得覆盖作者槽、素材 ID 或实际文件名（含大小写别名）；缺具名衍生素材阻断，先利用现有工具准备实际本地素材，再走审核。只读建议、导出或舞台状态不是渲染/付款权。需要时显式选既有 motion=none，不自动降运行时预检。衍生解释仍不能冒充实证。测试仅合成夹具与已有本地素材，并非本人真实正式审核。
translation_of: docs/MOTION-WORKFLOW-SPEC.md
language: zh-CN
translation_status: synced
---

# 动效工作流规范

[English](MOTION-WORKFLOW-SPEC.md) | [简体中文](MOTION-WORKFLOW-SPEC.zh-CN.md)

> 双账号视频工作流的可执行契约。记录 `main` 上代码**实际强制**的内容,不是愿望。
> 根目录的 `VIDEO-WORKFLOW-OPTIMIZATION-PLAN.md` 是 Owner 草稿;本文件是代码与 CI
> 指向的规范版本。下述候选方案中的剪辑建议，不代表 main 已增加新的执行门禁。

> 最后验证：2026-12-27 — 核对本仓当前冻结版本和实测素材时长门；候选剪辑建议仅供只读检查。其新检查项在成片可实际检查前均为 NOT_RUN。

## 1. 边界

- **视频主链是引擎中立的 shot spec。** HyperFrames 0.10.75 渲染 shot spec
  （`scripts/engine_render.py --engine hyperframes`），FFmpeg 合成画面与音频
  （`scripts/engine_render.py --compose`）；Pillow 12.3.0 + FFmpeg 作独立交叉校验与
  显式离线回退（`--engine pillow-ffmpeg`）。`engine_registry.py` 与 `shot_engine.py`
  保持引擎中立：不硬绑定默认引擎，账号 DNA 不选择后端。Remotion 4.0.551
  （`remotion-film` 与 clip 模板）、Manim 0.22.1、Motion Canvas 3.17.2、Huashu Art
  Motion、Huashu Motion 与 `runtime/easel-pins.json` 中冻结的 Easel v0.3.0（自
  v0.2.1 回滚引擎于 2026-12-31 退役后，它是唯一已声明引擎）保留为已注册的专项/暂停
  待补测引擎。Easel pin 以固定版本锁为准，不把旧安装回执当成当前版本。
  MotionClone 和其他经批准的局部引擎只供应经授权镜头，不替换整片合成器、
  不混用运行时、也不授予素材权利。
- VIDEO 与 GRAPHIC_TEXT 是两条独立产线;本规范只覆盖 VIDEO。
- 本规范不授权 provider 花费、凭据使用、依赖安装、升级或发布。

## 2. 已交付契约

| 契约 | 代码 | 强制内容 |
|---|---|---|
| 动效样片门 | `src/contentops/media/motion_sample.py`、`scripts/check_motion_sample.py` | 4–8 秒、静音、1080×1920、H.264/yuv420p、**由帧时间戳验证 CFR 30**、SHA-256 绑定;`TECHNICALLY_CHECKED` 仍是 `PENDING_FOUNDER_REVIEW` |
| 动效交接 | `src/contentops/media/motion_handoff.py` | 仅 `project://`、哈希绑定的 MP4、MotionClone 2.0.0 / HyperFrames 0.8.33、工程哈希、源窗口 ≤8 秒、仅内部权利、所有权限标志为 false |
| 真实素材时长 | `src/contentops/media/real_source_duration.py`、`scripts/qc_video.py` | 录屏演示等实拍类格式和证据优先账号 DNA 保留既有 ≥70% 可见秒数门；解释型按现有 `_real_source_floor(project)` 规则可为 0，不免除事实与权利门。图解、卡片、生成与动效不计真实拍摄，重叠只算一次 |
| Driver QC 绑定 | `src/contentops/easel/driver.py` | `receipts/qc-report*.json` 在计划期由 `_step_receipts_ok` 解析;匹配但未评分或 `FAIL` 不算完成 |
| Router → brief → M5 | `src/contentops/routing/`、`src/contentops/script/`、`scripts/content_route.py`、`scripts/brief_to_m5.py`、`scripts/m5_production.py` | 账号 DNA → 候选 → 已批准 brief → `script/script.json` + claims + source refs;`copy_review.require_if_brief_driven` 拦截未审文案 |
| S4 阶段策略 | `src/contentops/workflow/{audience,duration,copy_strategy,platform,delivery,visual_route}.py` | 受众/时长/策略/平台限制、人工交付清单与视觉路由;不授予发布权 |

### 导演交接与完整成片检查（仅 VIDEO 建议）

沿用已有按需入口 `python scripts/make_content.py check --project <dir> --visual-advice`。
候选实现为每个已核并选中的镜头提供 `edit_review`，以及 `NOT_RUN` 的整片
`edit_review`。它不替作者更换正式素材，不读像素、不实测音量、不审核权利、
不改变既有生产门禁，也不宣称已渲染完成。未匹配当前主张/证据的 proof 只给核证明示，
不提示执行或动效。新增单镜检查仅适用于唯一且非空的当前口播段 ID；缺失或歧义的段
保留既有选材结果，但省略该镜检查及整片建议。若建议被阻断，保留原镜头身份，
但不再输出新增剪辑检查。
正确加载工作流的宿主可把自然语言请求
映射至此；各宿主全新会话的真实自然发现仍须单独验收。

- 先经现有研究、作者需求质询与文案批准明确观众问题和想表达的结论。按镜头信息
  职责选材：直接观察用真实来源及实际关键动作/结果；解释机制时可展示已核来源的
  局部或准确图解；清楚标记生成示意只能辅助。生成图、仿制软件界面或抽象编例不算
  实际运行，不要求所有题材使用同一视觉模板、引擎或 3D。
- 明确的证据对照应保持相同输入、对象身份、单位、尺度及条件，展示被改变的因素
  及真实反例或结果。仅当显式指定的不同素材字节在当前账本分别关联到同一主张时，
  才给有条件的对照提示；通过关联检查不等于画面实际形成有效对照。备选素材不构成
  对照。
- 只有声明的真实焦点/变化或实际观察事件需要时，才采用切镜、特写、动效或强调
  花字。让来源和证据在口播/动作发生时可读；缺证据不可用装饰性效果补。正常速度
  留出读图时间。检查观众能否复述发生了什么变化、为什么或下一步怎么做。
- 对最后实际渲染成片，检查目标横/竖屏手机版式、字幕安全区、播放器控件及证据
  是否被遮挡。按正常速度看动作与字幕同步、听实际口播、核术语读音及语言原义。
  保持已审的声线与语速；通过现有 QC 实测综合响度与真峰值，处理听不清的语音及
  适用的音乐压低，不把仪表测量冒充真人听审。音轨须有授权；无音乐/留白优于
  无权素材或不必要背景音。
- 一条时间线保留独立的原始证据、素材与审批血缘。失败时保留上一个完整可解码
  产物，改受影响的素材或镜头，沿已有固定合成器与恢复路径重试。重渲受影响依赖，
  对当前成品重做 QC；产物、来源、声音或字幕字节变化致原审批失效时重新审批。
  只读建议、离线绘制、可打开成片或成功码都不等于真实平台成品或真人 PASS。

### 图文工作流参考

用 `scripts/platform_delivery.py status --output <file>` 查看七个平台的交付入口。
`scripts/graphic_workflow.py status --workflow gzh` 根据可信锁核验本地 GZH 契约。
`--workflow x` 描述 X 短帖人工门禁。以上命令仅诊断，实际操作见
[图文交付规范](SPEC-PLATFORM-DELIVERY-AUTOMATION.md)。小红书归视频线，不存在 `--workflow xhs` 图文工作流。

## 3. 命令

```bash
python scripts/check_motion_sample.py <sample.mp4> [--sha256 <hex>]
python tests/test_motion_sample.py
python tests/test_motion_handoff.py
python tests/test_real_source_duration.py
python tests/test_s4_stages.py

python scripts/content_route.py accounts
python scripts/brief_to_m5.py --check projects/<slug>
python scripts/m5_production.py projects/<slug>
python scripts/qc_video.py projects/<slug> --video <slug>.mp4
python scripts/qc_visual.py projects/<slug> --video <slug>.mp4
```

动效交接**故意没有 CLI**:它是调用方在把资产放上唯一活动时间线之前验证的契约。
通过验证的记录不会自动进入 M5。

## 4. Always / Ask / Never

**Always**

- 一份 manifest,一个 placement 只有一个活动资产。
- 审批绑定产物与上游 digest;Bundle 变更即撤销审批。
- 在人签署之前,始终 `production_ready: false`、`human_review: PENDING_FOUNDER_REVIEW`。
- 回执只用逻辑路径(`project://`、`repo://`),不写绝对主机路径。
- 每个新 `tests/test_*.py` 必须注册进 `.github/workflows/ci.yml`。

**Ask the Owner**

- 任何真实 A/B 来源片段或第三方衍生物。
- 任何 provider 调用、花费或凭据使用。
- 任何 MotionClone / Easel / media-use 固定版本变更。
- 任何发布或外部交付。

**Never**

- 把 handoff 记录当作公开复用许可。
- 把生成、图解、卡片或动效算作真实素材秒数。
- 让技术 PASS 变成 G6 或发布批准。
- 未经明确决定重写公开历史、关闭未解决 Issue 或删除归档。

## 5. 阻塞项

| 项目 | 阻塞 |
|---|---|
| 两条真实 A/B 样片 | 真实任务录屏 / 可复现 RAG 项目及已清权的源窗口 |
| 模块扩展与整片 | 样片通过后逐账号 G6 决定 |
| 发布 | 单独的人工授权与真实平台 URL |
| GZH/XHS 接入 | 许可问题而非架构:XHS 需排除 1 个 AGPL skill;GZH 45 个 skill 无许可 |

## 6. 验证

```bash
python tests/test_motion_sample.py
python tests/test_motion_handoff.py
python tests/test_real_source_duration.py
python tests/test_s4_stages.py
python scripts/dev_check.py
```

绿灯证明契约成立,不证明真实样片存在或可用。
