# Reference Deconstruction Blueprints (`reverse-any-video` + `style-sampling`)

本目录存放由 `scripts/deconstruct_reference.py` 从标杆参考视频提炼出的结构化 Blueprint（`*.blueprint.json`），仅提取节奏与版式骨架，**严禁复用原视频像素画面与原始文案**。

## 标准三步工作流：拉片 Blueprint → 审核 → 沉淀为 `templates/video/` 新模板

1. **提取节奏证据与多模态拉片 Prompt（本地纯 FFmpeg，零 GPU）**
   ```bash
   python scripts/deconstruct_reference.py --video references/videos/demo.mp4 --name demo-ref --work-dir .verify-tmp/deconstruct-demo
   ```
   - 自动抽取前 3 秒钩子关键帧 + 镜头切换关键帧，计算镜头时长分布，生成可供云端多模态模型（Gemini / OpenAI 兼容 / Hydrogen）分析的结构化 Prompt 包及基础结构化 Blueprint 草案（若需自动调用云端视觉接口，显式追加 `--call-api`）。
2. **人工审核结构约束与去重边界**
   - 检查 `templates/blueprints/<name>.blueprint.json` 中的 `hook_0_to_3s`、`shot_duration_distribution`、`pip_geometry`、`caption_profile` 与 `restraint_motion_list`，确认无梯度/玻璃拟态/夸张弹性动效且 `copyright_guard.pixel_reuse_forbidden = true`、`copy_reuse_forbidden = true`。
3. **沉淀为锁定 HyperFrames 模板**
   - 基于审核通过的 Blueprint，在 `templates/video/<template-id>/` 下创建 `index.html` + `schema.json`，挂载账号 DNA 色板并注册到 `scripts/render_hyperframes.py` 的 `SUPPORTED_TEMPLATES`。
