# X writing-experience loop — P0 acceptance matrix (2026-12-12)

> Issue: #262 · Branch: `feat/262-x-learning-loop` · Base: `origin/main` @ `0979a9d`
> Scope: the learning half of the X loop (case extraction, private ledger,
> retrieval into original creation). The interaction decision stays with the
> Growth Operator Skill. This report covers P0 only; P1/P2 requirements stay in
> the Issue and are not deleted.
>
> Status vocabulary: `TEST_PASS` (a test exercised the behavior),
> `STATIC_PASS` (documented and reviewed, not machine-executed),
> `PARTIAL`, `BLOCKED`, `NOT_RUN`, `REAL_WORLD_UNVERIFIED`.
> Green CI is not runtime acceptance.

## What was implemented this round

- `src/contentops/x/experience.py` — eight-dimension case contract, private
  ledger with dedupe, evidence stages, publication links, retrieval with
  receipts, application receipts, and read-back `verify`.
- `scripts/x_experience_ledger.py` — offline CLI (`init`, `record-case`,
  `record-experience`, `search`, `record-application`, `link-publication`,
  `set-stage`, `digest`, `verify`). No network, no platform action.
- `skills/x-high-engagement-copywriter/references/learning-dimensions.md` — the
  Agent-facing eight-dimension input/output contract and the two-channel 2x2.
- Growth Operator `SKILL.md` and Copywriter `SKILL.md` — minimal additive hooks:
  interaction triage and learning extraction are independent; the Copywriter
  retrieves before choosing an angle and records the application.
- `research/x-writing-experience-evidence-2026-12-12.md` — four verified
  sources with scope, limits and design implications.
- `.github/workflows/ci.yml` — the new suite is wired into CI.
- `tests/test_x_experience_ledger.py` — 38 tests, including cross-process
  round-trip, application receipts, privacy and contract checks.

## A01–A20 acceptance matrix

| ID | Requirement | Status | Evidence |
|---|---|---|---|
| A01 | 八维、40 项观察要素可调用 | TEST_PASS | `DIMENSIONS` = 8 × 5 = 40; `test_eight_dimensions_and_forty_observation_elements` |
| A02 | 输入/输出契约（case/experience/application + CLI） | TEST_PASS | schema validation + `test_cli_exposes_the_contract_commands` + invalid-payload tests |
| A03 | 区分事实、观察、推断、假设 | STATIC_PASS | learning-dimensions §3; semantic labeling is Agent work, not machine-checked |
| A04 | 互动价值与学习价值双通道（2x2） | STATIC_PASS | learning-dimensions §1 + Growth Operator "Learning half" section |
| A05 | 重复案例去重（同帖同日） | TEST_PASS | `test_same_post_same_day_is_a_duplicate`, `test_same_post_later_day_is_a_new_observation` |
| A06 | 重复经验不无限增长规则 | TEST_PASS | `test_repeated_mechanism_merges_and_does_not_grow_rules` |
| A07 | 适用受众/题材/语言/目的/迁移 | TEST_PASS | `applies_to` full-contract validation + `test_experience_requires_the_full_applies_to_contract` |
| A08 | 第三方数据不足不作 verified-viral | TEST_PASS | `self_supported` needs a real status URL; `external_observed` needs a case |
| A09 | 一次学习结果能保存 | TEST_PASS | `test_application_records_and_counts_in_verify`; synthetic transcript below |
| A10 | 保存后能重新读取（新进程） | TEST_PASS | `test_a_fresh_process_reads_back_the_persisted_ledger`, `test_case_to_application_round_trip_across_fresh_processes` |
| A11 | 原创任务检索并实际应用经验 | TEST_PASS (contract) / NOT_RUN (semantic) | `search` + `record-application` receipt; a real Agent's semantic application is not yet independently observed |
| A12 | 表达证据阶段及历史反馈 | TEST_PASS | `set_stage` history; `test_publication_link_unlocks_self_supported_and_keeps_history` |
| A13 | 关联实际原创内容记录 | TEST_PASS | `link_publication` requires a real `x.com/<handle>/status/<digits>` URL |
| A14 | 同龄指标反馈更新阶段 | PARTIAL | `set-stage` exists; same-age snapshots stay in the existing metric CSVs and are **not** wired into the ledger |
| A15 | 数据不足显式 | TEST_PASS | `NO_MATCH` receipt; existing `INSUFFICIENT_DATA`; `test_no_match_is_honest_and_still_receipted` |
| A16 | 负面案例 | TEST_PASS | `anti_pattern` persisted; `test_anti_pattern_flag_is_persisted_not_dropped` |
| A17 | TEST_ONLY 隔离，不探测被拒目录 | TEST_PASS | temp dirs only; repository paths refused; `test_cli_blocks_an_in_repository_directory` |
| A18 | 原始文本不落盘 | TEST_PASS | `source_sha256` only; `test_raw_text_is_hashed_and_never_stored`; transcript grep |
| A19 | 私有记录不入公共 Git | TEST_PASS | `.local/` gitignored; `test_repository_paths_outside_local_are_refused` |
| A20 | 独立顶层 Agent 跨会话验收 | BLOCKED_RUNTIME | host cannot launch an independent top-level session from here; Owner instructions below |

## Synthetic end-to-end result (TEST_ONLY, outside the repository)

Directory: a `TEST_ONLY` temporary directory outside the repository
(`262-learning-loop-20261212/ledger`); the absolute host path is intentionally
not recorded. All input was synthetic; no real handle, post text or metric.

| Step | Command | Result |
|---|---|---|
| init | `x_experience_ledger.py init` | `READY`; 5 files created |
| extract + record case | `record-case --case case.json --reviewer Founder --confirm` | `RECORDED`, `XC-8722200055cf`, `raw_text_stored: false` |
| merge experience | `record-experience --experience experience.json --confirm` | `CREATED`, `XE-c7a4eedb`, `d04:failure-first-order` |
| new process, retrieve | `search --topic agent-tools --audience developers --language zh --purpose reach` | `MATCH`, score 11, matched topic/audience/language/purpose |
| apply in creation | `record-application --application application.json --confirm` | `APPLIED`, `XA-074e2394ae63` |
| new process, read back | `verify` | `VERIFIED`, case 1 / experience 1 / application 1, `problems: []` |

The eight-dimension labels and the mechanism sentence in `case.json` were
authored by **this same Coding-Agent session** from the synthetic text. That is a
same-session semantic check of the callable contract, **not** an independent
top-level Agent acceptance. A20 remains `BLOCKED_RUNTIME` for that reason.

Privacy checks on the stored files:

- `grep -rl "Synthetic TEST_ONLY post" <ledger>` → not found.
- case fields contain `source_sha256` (64 chars) and no `source_text`.
- application receipt fields: `application_id, applied_note, at, content_id,
  experience_id, mechanism_key, purpose, query, reviewer, schema`.

## Test commands and results

```text
python tests/test_x_experience_ledger.py
  Ran 38 tests in ~1.0s — OK

python scripts/check_repo_policy.py     — All repository policy checks passed
python scripts/check_docs.py            — All documentation checks passed
python scripts/check_doc_freshness.py   — PASS (15 tracked docs, 7 exempt)
python scripts/check_i18n.py            — All i18n consistency checks passed
python tests/test_doc_sync.py           — 24 tests OK
python scripts/check_governance_ledger.py — PASS (2026-12-12 @ 0979a9d, offline)
python scripts/check_branch_registry.py --today 2026-12-12 — PASS (63 branches; 2 unrelated retire-due, report-only)
python scripts/check_receipt_secrets.py — PASS (0 new)
```

Final-head GitHub Actions at `3b59ace` (run 48976089183): Repo policy checks
**pass**, Tests (ubuntu-latest) **pass**, Tests (windows-latest) **pass**. Green
CI is still not runtime acceptance; the two blocks below stand.

Not run in this round: `dev_check.py` full local gate (the `skill_references`
step fails locally on host-store drift in three unrelated skills; the scan is
skipped when the host store is absent, as in CI), Codex/OpenCode execution,
real X access, real private-store compatibility.

## What is genuinely blocked

- **BLOCKED_STORAGE_VALIDATION** — compatibility with the real private
  operational store is unconfirmed. This round used a synthetic temp directory
  and did not read or probe the previously denied private path.
- **BLOCKED_RUNTIME** — an independent top-level Coding-Agent session cannot be
  launched from here. Same-session self-evaluation, a subagent or a new Python
  process do not count as independent top-level acceptance.

Neither block prevents A01–A19 from being implemented and tested, which this
round did.

## Owner minimal manual acceptance (A20)

Run these two sessions by hand on a machine with the real private directory.
Use synthetic or owner-supplied material; never paste a private path into the
public repo.

1. **Session 1 — record.** Start a fresh top-level Coding Agent. Give it one
   supplied post plus the existing Skills. Ask it to judge interaction and
   learning value independently, extract the eight dimensions, and record the
   case and experience in the private ledger with `--confirm`. Capture the
   commands and JSON output privately.
2. **Exit the session.**
3. **Session 2 — create.** Start a *new* top-level session. Ask it to draft an
   original post on a related topic, with no memory of Session 1. Accept only if
   it runs `search`, names the `experience_id` it used, explains why it fits,
   applies at most one primary mechanism, and writes a `record-application`
   receipt. A `NO_MATCH` with no invented lesson also passes.
4. **Check:** no raw third-party text or handle stored; unknown dimensions stay
   `unknown`; no platform action; stage not upgraded to `self_supported` without
   a real status URL.

Record the outcome privately and update A11/A20 in this matrix. Until then,
A11 stays `TEST_PASS (contract)` and A20 stays `BLOCKED_RUNTIME`.

## Boundaries preserved

- No automated post/like/follow/DM/scrape; no network; no new metric table.
- No change to Account DNA, quotas, rewards-originality gate or publication
  permission.
- The private ledger is not the authoritative data source; it is an adapter over
  a private directory and refuses in-repository paths.
- No real third-party text, handle, screenshot or metric is committed.

Refs #262. Stack note: this branch is based on `origin/main`, independent of the
open #261/#263 interaction-routing stack.
