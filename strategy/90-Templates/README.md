# Templates

这些模板只定义记录格式，不代表已有真实内容、用户、实验、MVP 或平台资格。复制模板时必须赋予唯一 ID，并把真实证据放在受控位置。

## 基础模板索引

- [Content Brief](content-brief.md)
- [Problem Log](problem-log.md)
- [Experiment](experiment.md)
- [MVP](mvp.md)
- [Explore → Build Handoff](explore-build-handoff.md)
- [Platform Receipt](platform-receipt.md)
- [Review](review.md)

## ContentOps V1 模板

- [`source-artifact.yaml`](source-artifact.yaml)：一切跨平台内容的可追溯母资产。
- [`content-bundle.yaml`](content-bundle.yaml)：把同一 Source 的证据、双账号 Treatment、复用素材、AIGC provenance、平台 Adapter 与子仓执行指针组织为跨平台母包；它不是发布状态，也不复制子仓 production 目录。
- [`content-experiment.yaml`](content-experiment.yaml)：Topic × Packaging × Platform 的可归因实验。
- [`platform-adapter.yaml`](platform-adapter.yaml)：从 Source 到平台原生包装、门禁和发布方式。
- [`metric-snapshot.yaml`](metric-snapshot.yaml)：`T+2H / T+24H / T+72H / T+7D` 指标快照。
- [X Original Content Rewards 每日资格快照和周复盘](x-original-rewards-daily-review.md)：X 单账号资格 Q / ΔQ、已认证关注者、V2.0-R1 每日原创 2 条（0–3）实验目标、约 25 分钟互动与 ≤120 分钟人工上限的记录表；V1.4 的 160+24 属于历史，含申请前资格 Gate（不替代通用`MS-*`）。
- [抖音短视频脚本卡](douyin-video-script.md)：抖音生产侧补充卡（`DS-*`），记录 Hook 三要素、逐段口播/字幕/画面、权利与合规勾选、制作工时与发布回执；字段与 `CEXP-*` / `PAD-*` / `CB-*` 对齐，不新建机器 Schema。平台规格见[抖音 Playbook](../03-Execution/Platforms/Douyin.md)。
- [每周 ContentOps 复盘工作表](weekly-contentops-review.md)：已发 URL、曝光/兴趣/有效问题分层、工时、主变量实验与人工商业交接。
- [平台指标权限核查表](platform-metric-access-checklist.md)：十平台官方后台/导出/API 可用性与真实账号 POC 审查；所有初始权限均未验证。
- [`platform-verification-register.yaml`](platform-verification-register.yaml)：登记有时效的平台/跨仓事实（资格、状态、复核人、下次触发条件）；示例条目为「待核验」，不得当作真实读数。
- [`contentops-operating-record.yaml`](contentops-operating-record.yaml)：聚合结构，便于一次查看 Source / Experiment / Metric / Market Signal / Weekly Review。

`Content Bundle` 的架构和 Authority Boundary 见 [`../01-Strategy/Content-Kernel-and-Bundle-Architecture-V1.md`](../01-Strategy/Content-Kernel-and-Bundle-Architecture-V1.md)。

独立模板用于工作流节点和单一记录；聚合模板用于审计、示例和跨对象检查。两者不得制造平行业务事实。

## 公共记录最小要求

- 不写真实联系方式、私信原文、客户资料、支付/税务和平台后台秘密。
- 使用稳定唯一 ID；ContentOps 推荐 `SRC-* / CB-* / CEXP-* / PAD-* / MS-*`。
- 所有状态变更都保留日期、owner、证据引用和原因。
- 不能因为模板字段存在，就把假设写成事实。
- 播放、收藏、评论、私信和技术完成默认只是执行证据；商业事实仍以 `X-SuperPlay-OPC-Blueprint` 为准。
