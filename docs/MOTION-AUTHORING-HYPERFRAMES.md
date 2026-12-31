# HyperFrames 分镜时间轴：仓内薄指引

Contract: hyperframes/timeline
Reference: 0.10.84

这是本仓自写的创作回退说明，创作参考已统一到 [HyperFrames 创作规则 0.10.84](https://github.com/heygen-com/hyperframes/blob/4dd2af4ff563dc07decdb00600a71f67bc340331/skills/hyperframes/SKILL.md)（版本事实源：`src/contentops/media/hyperframes_runtime.py`，lock：`runtime/hyperframes.lock.json`），与仓内独立 media-use 离线资产适配器分开。正式执行只能经 `hyperframes_render` 受控适配器（`scripts/hyperframes_render.py`，使用仓内 `extensions/hyperframes-composer` 本地 pin 包），禁止裸 `npx hyperframes render`。也不是安装、宿主发现、联网或渲染授权。

- 从有时间锚点的旁白与字幕表开始，先确认这一段只支撑一个画面承诺；选 HTML 与时间线表达，不为了做动效加动效。
- 先排最密的关键帧。数值变化使用固定尺度及原点（[官方数据图片段](https://github.com/heygen-com/hyperframes/blob/3eaf9df9fe76660a16ca1715b683817d8ee8c83e/registry/blocks/data-chart/data-chart.html)），让旁白当前解释的那项入场。非必要边框或线条省略。
- 给字幕独立轨道并约定断句、字号和安全区。为新画幅重排，不直接裁切；按目标平台实机复核遮挡，不能用缩小横版代替竖版。
- 把解释锚点映射到具体镜头时间，同一动作的前、中、后都抽查；不只验整片时长。独立复验可看静音版能否看出当前被解释的关系。

`NOT_RUN`（未运行，不属于本指引的验证范围）：real-host skill discovery（真实宿主技能发现）、a consumed artifact from two live hosts（两台真实宿主各自消费的产物）、visual review（视觉复核）。
