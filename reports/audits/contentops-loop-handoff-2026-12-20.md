# ContentOps 工程循环交接 · 2026-12-20

基线是远端 [main 1d1d78d](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/commit/1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e)。本归档只同步已有工作中可公开的验证和研究结论，不打开新工程循环，不改生产入口或默认引擎。[任务树 #251](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/251)、[#290 整改索引](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/290#issuecomment-7864537225) 仍跟踪执行。

| 路径 | 可接续的远端证据 | 未完成的验收 |
|---|---|---|
| 早期 29 项整改 | #298–326 中 28 项有代码候选、1 项仅治理记录；#327–352 这 26 个同仓库 Draft 包括组合和文档，不是 26 个独立故障。 | 未合并、未销项；真实账号和独立作品验收另看。 |
| 双产线离线整合 | [#352](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/352) 2dc79fa 是早期整合及 Skill 声明修复，[CI 三项全过](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50529000886)；[独立 #367](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/367) a0f28a9 是基于当前 main 的更新审阅线，[CI 三项全过](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50573890646)。 | 不按编号盲合，不把两条候选简单相加。 |
| 公众号/头条两条本地来源链接路径 | [#378](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/378) 管共享出包；[#379](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/379) 管人工审阅、签认、导出和已登记来源变化。#379 终头 e97c0c3 的 [Ubuntu、Windows、仓规全部通过](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/50620008896)，依次依赖 #378、#367。两站均从 0 到 2 个可点击来源，搬迁后可读；字面代码保留，旧签认、失效或缺失来源不能继续授权导出，原文件未覆盖。详见 [#316](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/316#issuecomment-7885980106)。 | 非原生编辑器、真实发布或真实账号权限；HTTPS 可链接不证明目标地址有效或获授权。 |
| 视频 | [#375](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/375) 核对真实画轨覆盖，不能以容器时长代替；[#376](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/376) 拦截声明循环 BGM 的缺尾；[#377](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/377) 保留晚段音乐和音效（叠 #376）。[真媒体正反例](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/294#issuecomment-7885376996)。 | 不假设每种音轨必须贯穿；真实审美、手机听感、发布另验。 |
| 按需选材、引擎与纠音 | [#370](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/370) 只读匹配、[#372](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/372) 真分镜保留作者选择、[#374](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/374) 可选字幕字号、[#359](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/359) 绑定当前配音复听；[#368](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/368) 修浏览器预检假 READY。现在解读 [#311](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/311) 需包括 #368：机器报告浏览器可用仍不证明 Remotion Runner 真能输出指定镜头。 | Stock Remotion 指定镜头仍缺真运行；不以替身、ASR 或普通机器测试证明真人听感/跨宿主加载。 |
| 真实作品和平台 | [#291–296 总索引](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/290) 追踪口播、导演、Skill、成片、跨题材、X/知乎图文；[#199](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/199) 专管真实视频交付。 [#369](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/pull/369) 另记一次手动 X 投稿，不是多平台自动化。 | 本人立场、真人意见、小屏、编辑器、账号权限和公开动作，分别取证。 |

## 复跑入口

- **七站图文离线抽查**：到 [#379 固定版本](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/tree/e97c0c3dffbf08c820dd08c5989840f88d4ecbcf) 阅读[说明](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/e97c0c3dffbf08c820dd08c5989840f88d4ecbcf/tests/GRAPHIC-OFFLINE-ACCEPTANCE.md)，运行 `python tests/run_graphic_acceptance.py --out <new-directory>`。只写全新目录，有可打开的 index.html 和 matrix.json。区分 synthetic、native_editor 和 actual_delivery；六站同母稿夹具＋独立 X 短帖，不是七平台原创作品、X Articles 或真人验收。
- **来源和审阅**：用 [#379 回归](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/blob/e97c0c3dffbf08c820dd08c5989840f88d4ecbcf/tests/test_shared_copy.py) 重验正常来源、差异来源、字面代码、历史签认和搬迁。反例不能覆盖原文件；恢复相同输入可继续。源码与合成例都不需要账号。
- **视频**：按具体 PR 分开检查实际解码画帧覆盖、最终音轨窗口、当前文件绑定；不能凭 FFprobe 容器总长判成片完整。按 #375–377 重现正反，按 #294 再核小屏和听感。已实证的固定运行时与平台权责见[研究快照](./contentops-offline-runtime-and-platform-research-2026-12-20.md)。

## 去重及公开边界

核对可访问的隔离树、远端分支、文件 blob 和等价改动后，没有另推已同步代码。旧本地图文复跑脚本/说明与 #367/#379 两文件逐字相同；知乎 typed verify-batch 的来源检查与对应回归、视频证据字节检查及预研分组均能在已推送候选找到。早期图文合流的长图、预览、回执能力已有 #342/#348/#352/#357/#367；早期治理整合 61 个变更路径里 58 个与 #352/#357 同文件，余下为后续更新的状态页与分支登记。未选的组合树、试错脚本和临时工作区状态不再作为工程分支推送，也未清理旧内容。

只公开版本、合成用例的方法/结果和公开引用。待发表稿、未经授权作品、试听、样片、原始音视频、运行时下载包、原始日志、私有出处与账号信息继续留在原私有交付位置。公开仓无此类附件。不为审美或平台验收造通过记录。
