# 宿主 Skill 多引擎路由同步修订说明（HOST-SKILL-SYNC-NOTES）

> 状态：同步说明（SSOT 对齐指南）  
> 单一事实来源：[`config/engine_registry.json`](../config/engine_registry.json) + `src/contentops/media/engine_router.py`（`EngineRouter`） + 账号 DNA `config/accounts/*.json`（`render.engine_policy`）

宿主共享 Skill 存储（例如 `C:\Users\Administrator\.agents\skills\`）位于仓库外部，且其中两份第一方视觉/B-roll Skill 仍残留“Remotion/Manim 主导、HyperFrames 仅作场景或透明叠层”的旧版指令，已与当前仓库的 **“账号 DNA + 能力槽位多引擎路由（`EngineRouter`）”** 冲突。以下为精确修订对照与替换文本。

---

## 1. `x-superplay-design-direction`（`SKILL.md`）

### 需修正的冲突原文
- Line 27: `cs-board / Manim: continuous whiteboard narratives and exact mechanism animations...`
- Line 33–34: `Remotion: data-driven or kinetic scene renderer only. HyperFrames remains a scene renderer, never the episode-wide visual owner.`
- Line 53–55: `Produce 04_video/design-direction.json... The direction must name its source projects, palette, typography, layout, motion renderer...`

### 替换为（引用 `EngineRouter` + `config/engine_registry.json`）
```markdown
## Engine Ownership & Capability Routing (SSOT)

Do NOT choose or swap rendering engines ad hoc. All video engine selection MUST obey `config/engine_registry.json` and the target account DNA's `render.engine_policy` resolved via `EngineRouter` (`src/contentops/media/engine_router.py`):

- **Compositor & Editorial Scenes (`hyperframes`)**: `episode_composition`, `tech_demo_pip`, `ui_callout`, `kinetic_caption`, `hook_card`, `insight_cards` — routed through `scripts/render_hyperframes.py` and locked templates (`templates/video/`).
- **Math & Algorithm Derivations (`manim`)**: `formula_derivation`, `algorithm_diagram`, `math_graph`, `math_formula_reveal`, `attention_matrix_flow` — routed through `scripts/manim_render.py` (isolated venv / Pango Text).
- **Deprecated Engines (Forbidden for new plans)**: `remotion`, `huashu-art-motion`, `huashu-motion`, `motion-canvas`, `easel`. Never instruct generating `easel.yaml` or Remotion timelines.
```

---

## 2. `x-superplay-broll-production`（`SKILL.md`）

### 需修正的冲突原文
- Line 92: `4. deterministic charts, diagrams, HTML, Remotion, or HyperFrames;`
- Line 137–138: `- let Remotion own the editable master composition/timeline; let HyperFrames provide only its transparent overlay;`

### 替换为（引用 `config/engine_registry.json` 与账号 DNA 能力槽位）
```markdown
### 2. Route to the right source
...
4. deterministic visual-support clips routed strictly through `EngineRouter` (`config/engine_registry.json` + account DNA `render.engine_policy`):
   - use `hyperframes` (`scripts/render_hyperframes.py`) for `tech_demo_pip`, `ui_callout`, `hook_card`, `kinetic_caption`, `insight_cards`, and episode master composition (`default_compositor: "hyperframes"`);
   - use `manim` (`scripts/manim_render.py`) for `formula_derivation`, `algorithm_diagram`, and `math_graph`;
   - do NOT route to `deprecated` engines (`remotion`, `huashu-*`, `motion-canvas`, `easel`).

### 5. Acquire, clear, assemble, verify
...
- let `render.engine_policy.default_compositor` (`hyperframes`) own the master Audio-First composition and timeline (`timeline.json` aligned to MiniMax `word_timestamps.json`); insert Manim scene clips strictly as resolved per-beat visual assets under the account's `beat_routing` policy.
```

---

## 3. 同步检查清单

- [ ] 同步更新 `C:\Users\Administrator\.agents\skills\x-superplay-design-direction\SKILL.md` 后，在仓库根目录运行 `.venv\Scripts\python.exe scripts/check_skill_references.py` 确认无悬空引用。
- [ ] 更新后确保 Skill 中不再出现“Remotion owns master composition”或 `easel.yaml` 指令，且提及的脚本路径均存在于 `config/engine_registry.json` 的 `adapter_script` 字段。
