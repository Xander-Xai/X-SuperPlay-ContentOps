# Bundle draft review — CB-20261213-001

**Status: draft — NOT approved, NOT consumable.** This packet exists so a person can approve it; this tool never does.

## Topic

squash 合并为什么会让文档保鲜门禁三项必检同时变红

## Thesis

check_doc_freshness 用提交日期和文档里的「Last verified」断言做比较：只要 squash 提交日期晚于文档检查点，PR head 上三项必检全绿也可能在合并后同一天变红，除非对应的映射文档先重读事实再更新检查点。

## Source id / claim ids

- source_id: `SRC-20261213-001`
- claims: CLM-20261213-101, CLM-20261213-102

## Sources (a permission is stated for each)

- repo://scripts/check_doc_freshness.py#CREATED_BY_OWNER
- repo://config/docs/doc-freshness.json#CREATED_BY_OWNER
- repo://docs/DOC-SYNC.md#CREATED_BY_OWNER
- repo://docs/CURRENT-STATE.md#CREATED_BY_OWNER

## Account treatments

- **thinktank** — role Build, lane baseline, hint default
  - angle: 一个按日期而不是按意图判断的门禁，以及它要求你先读代码而不是先改日期。

## Asset requirements

- AR-001: real_capture / direct_evidence (claims: CLM-20261213-102)

## To approve (a human action — this tool will not do it)

1. Read the full content above and open every cited source.
2. Only if it is truthful and rights-clear, change `status` to `approved` and record who approved it and when in the Strategy review record.
3. Approving a Bundle publishes nothing; production stays behind the handoff, copy-review and delivery gates.

A handoff and the Studio both refuse this record until it is approved.
