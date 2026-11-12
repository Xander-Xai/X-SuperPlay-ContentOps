# 抖音短视频脚本卡模板

> 复制后填写并赋予唯一 ID。**这是生产规格，不是发布记录**：填完只代表"可以进入发布门禁"，`publish_status: published` 与真实 URL 必须由执行仓产生。
> 字段语义与 [`content-experiment.yaml`](content-experiment.yaml)、[`platform-adapter.yaml`](platform-adapter.yaml)、[`content-bundle.yaml`](content-bundle.yaml) 对齐，不新建机器 Schema；本卡是这三者的**生产侧补充**，不重复它们的字段定义。
> 平台规格见 [`../03-Execution/Platforms/Douyin.md`](../03-Execution/Platforms/Douyin.md)。

## 记录

```yaml
script_id: DS-YYYYMMDD-NNN
experiment_ref: CEXP-YYYYMMDD-NNN
bundle_ref: CB-YYYYMMDD-NNN
source_ref: SRC-YYYYMMDD-NNN
adapter_ref: PAD-YYYYMMDD-NNN

platform: douyin
account_treatment: explorer | thinktank
account_alias: 
topic_cluster: A | B | C
packaging: result | conflict | question

primary_variable: hook_type | first_frame | first_screen_text | duration_band | cta | posting_time_slot
controlled_constants: []          # 本次实验中刻意保持不变的东西
known_confounds: []               # 无法控制的差异（环境、素材、外部事件）

# ── 3 秒 Hook 三要素（缺一即不合格，见 Douyin.md §2）──────────────────
hook:
  hook_type: result | conflict | question
  first_frame_description:        # 第 1 帧到底是什么画面
  first_frame_asset_ref:          # 真实素材引用；没有就写 none，不许用生成图冒充实测画面
  first_screen_text:              # ≤14 字，≤2 行
  spoken_line_0_3s:               # 0–3 秒口播原文
  on_screen_caption_0_3s:         # 0–3 秒字幕原文
  visual_changes_first_3s:        # 前 3 秒的视觉变化次数与形式

# ── 正文骨架 ─────────────────────────────────────────────────────────
duration_band:                    # 起始档位，Douyin.md §4
beats:
  - beat_id: B1
    time_range: "0-3s"
    visual:                       # 这一段画面是什么
    spoken:                       # 口播原文
    caption:                      # 字幕原文
    evidence_ref:                 # 这一段对应的 claim / 实测证据引用
body:
  promise_kept: true              # 首屏承诺是否在片中真实出现并可验证
  single_topic: true              # 是否只讲一件事
cta:
  type: question | artifact_request | profile | series_next | none
  spoken: 
  on_screen: 
  placement: end | inline
audio:
  bgm_ref: 
  voice_ref: 
  bgc_license_checked: false
captions:
  full_caption_required: true
  max_chars_per_screen: 12
  key_highlights: []              # 每支最多 2 处
  occluded_region_checked: false

# ── 合规与权利 ───────────────────────────────────────────────────────
compliance:
  ai_disclosure: not_applicable | required | completed
  ai_disclosure_evidence: 
  commercial_relation: none | paid | gifted | affiliate
  commercial_disclosure: not_applicable | required | completed
  copyright_music_checked: false
  copyright_visual_checked: false
  copyright_font_checked: false
  third_party_person_in_frame: false
  absolute_superlatives_used: false
  privacy_sensitive_content: false
  claim_consistency_verified: false

# ── 生产与执行 ───────────────────────────────────────────────────────
production:
  production_lane: baseline | enhanced | experimental
  founder_minutes: 
  edited_by: 
  qc_reviewer: 
publish:
  publish_status: draft | approved | published | blocked
  published_at: 
  post_url: 
  human_approval: false
  publisher_mode: manual | authorized_api | controlled_browser_assist
  publish_receipt_ref: 
metric_windows:
  - T+2H
  - T+24H
  - T+72H
  - T+7D
metric_snapshot_refs: []
qualified_signal_refs: []
notes: 
```

## 填写规则

1. **一个主变量。** `primary_variable` 只能填一个，其余变化写进 `known_confounds`。同时改两项以上，这条只作观察样本，不参与方向性比较。
2. **`first_frame_asset_ref` 不得指向生成素材。** 抖音的证据链依赖真实画面；生成画面若必须使用，在 `evidence_ref` 里明确标注，不与实测画面混用。
3. **`promise_kept: false` 即不发布。** 首屏承诺落空比不承诺更伤账号信任。
4. **缺失写 `unknown` / `none`，不写 0，不留空蒙混。**
5. **`founder_minutes` 必填。** 成本口径要能进入 `hours_per_qualified_signal` 的分母。
6. **脚本卡不写商业结论。** 合格问题通过 `qualified_signal_refs` 交回 Strategy，脱敏后由 OPC 审核。

## 发布前检查

- [ ] Hook 三要素齐备：第 1 帧是结果/冲突画面、首屏文字 ≤14 字且 ≤2 行、0–3 秒口播说完整
- [ ] 首屏承诺在片中真实出现且可验证（`promise_kept: true`）
- [ ] 前 3 秒至少 2 次视觉变化
- [ ] 全程字幕，每屏 ≤12 字，关键结论高亮 ≤2 处
- [ ] 无"大家好"式开头、无片头 Logo、无片尾"记得点赞关注"
- [ ] 字幕未遮挡 Demo 关键区域
- [ ] 音乐、字体、画面、第三方人物版权逐项确认
- [ ] AI 标识与商业关系按平台实际入口处理
- [ ] 无绝对化用语（第一/最强/100% 有效）
- [ ] 口播、字幕、画面三者与 Source Evidence 一致
- [ ] `primary_variable` 唯一，`controlled_constants` 已写明
- [ ] 人工批准已取得，发布后回填真实 URL 与 `published_at`

## 归档

- 本卡随 `CEXP-*` 一起进入周复盘，指标写入 `MS-*` 快照。
- 连续 3 条同一 `hook_type` 且同平台同格式位于 Rolling Baseline 上位区间 → 可在周复盘把该类型升为该账号的默认 `packaging`，并在 `decision-log` 记录。
- 连续 3 条同 `hook_type` 低于自身基线且成本超标 → 优先改 `first_frame` 或 `first_screen_text`，**不砍 Topic**，并在 `MS-*` 写明改动。
