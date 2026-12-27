# Remotion React 片段：仓内薄指引

Contract: remotion/react-clip
Reference: 4.0.543

这是本仓自写的创作回退说明，参考仓内历史依赖版本，不是安装、上游技能加载、联网或渲染授权。

- 只在数据驱动的计数、公式、高亮或多版本展示值得复用时选择 React 片段；保持脚本和素材沿用既有审批与权利流程。
- 保持 props 可序列化，并从帧号与固定 fps 推导动画，不直接依赖计时器或系统时钟；用相对帧定位片段内高亮。
- 在截取首中尾时确认动画首帧与末帧状态，缩到手机尺寸检查数字、源与字幕；不要把单个 clip 当成片验收。

`NOT_RUN`（未运行，不属于本指引的验证范围）：real-host skill discovery（真实宿主技能发现）、a consumed artifact from two live hosts（两台真实宿主各自消费的产物）、visual review（视觉复核）。

对已有 `rag_flow` 顺序解释模板，可填写已审 `focus_notes` / `focus_weights`（逐状态的短解释/相对讲解时长）。保持节点位置，固定帧推进当前解释关系，短片也须覆盖末态。它表示讲解顺序，不等于任意系统依赖图；复杂图谱仍按镜头选用其它 backend。
