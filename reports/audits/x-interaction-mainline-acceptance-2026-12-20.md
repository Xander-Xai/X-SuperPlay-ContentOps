# X interaction, learning and original-content loop — mainline acceptance (2026-12-20)

> Audience: Owner / independent reviewer. Offline engineering and synthetic-host evidence only.
> No X account access, no network action, no private operating-record write, no publication. `production_ready` remains false.

## 1. Fixed baseline and scope

| Item | Value |
|---|---|
| Default branch refreshed | `origin/main` @ `1d1d78def970f4dc62b6d1c6e6362f7e3d8bde7e` |
| Related PR heads refreshed | #284 `0f8152065546973426fa252db73813572271b1a9` (Draft, green, unmerged); #279 `77e807cb28d93767ac7fc417551017f1d24c173f` (Draft, unmerged); #371 `297b9d9e12d3647474b265edb6d8eb3b38d966d7` (open, CI fails doc freshness, unmerged); #369 `6b654578018cec28901150c82d921befc0e90b3` (open, CI fails doc freshness, unmerged); #264 `fd651025529c519097d6adb4b0b81aebd0a752cb` (Draft, unmerged) |
| Candidate branch / PR | `fix/262-x-interaction-mainline-20261220` / Draft PR #373 |
| Candidate code/rules commit tested | `a7cd420c7f8b1dbc55845d7444784b74c6308dc9` (one commit on the baseline; the acceptance commit `a9b15284244ce63fab3658e7312e02b410fbeaeb` adds this report and branch registry only) |
| CI on candidate head | Actions runs `50596277898` and `50596281256` on `a9b15284`: `Tests (ubuntu-latest)`, `Tests (windows-latest)` and `Repo policy checks` all SUCCESS (checked 2026-12-20) |
| Existing uncommitted work preserved | Original checkout `feat/251-m2-bundle-draft-entry` with its modified `AGENTS.md`, `src/contentops/content_kernel/draft.py`, `tests/test_bundle_draft.py` and untracked `docs/ZHIHU-V1-REMAINING-WORK-SPEC.md` was not edited; candidate work used a separate temporary worktree. |
| Baseline-text limit | The referenced user original text containing all 152 subitems under D01–D12 and the original V01–V08 definitions was not present in the repository, the refreshed PRs, accessible outputs or this session. Literal 152-subitem mapping is **BLOCKED_MISSING_BASELINE** and was not fabricated. D01–D12 domain mapping below reuses the recovered mapping in #284 (`docs/audits/x-interaction-acceptance-closeout-2026-12-18.md`); V01–V08 entries below reuse the recovered R21 scenario table (`docs/audits/x-interaction-r21-acceptance-2026-12-18.md`) and are explicitly marked as prior-source mapping, not the unavailable original wording. |

## 2. Change inventory

- `src/contentops/x/experience.py`, `tests/test_x_experience_ledger.py`: converge #284's status-identity dedupe, comparable-baseline validation, mechanism-revision binding and historical publication/feedback handling onto current `main`.
- `src/contentops/workflow/x_daily.py`, `scripts/x_daily.py`, `scripts/editorial_workspace.py`, `tests/test_x_daily.py`: add `data_source` (`public_template` / `private_ledger`, `is_real_operating_queue`), mask external project paths as `<PRIVATE_ROOT>/x-growth-en`, and display the label in CLI/workspace status.
- `AGENTS.md`, `CLAUDE.md`, `skills/x-organic-growth-operator/SKILL.md`, `skills/x-organic-growth-operator/references/interaction-v1.md`, `skills/x-high-engagement-copywriter/SKILL.md`, `skills/x-high-engagement-copywriter/references/learning-dimensions.md`, `docs/X-LOCAL-LEARNING-LOOP.md`: four daily natural-language entries, one-decision/one-draft clarity, and the status/ledger contracts. No new router, ledger, table, Skill, shell or platform action.
- Tracked-doc freshness sync in `README(.en).md`, `docs/CURRENT-STATE(.zh-CN).md`, `docs/ARCHITECTURE(.zh-CN).md`, `docs/CONTENT-LIFECYCLE-STAGES.md`, `docs/DEVELOPMENT-PLAN(.zh-CN).md`, `docs/PRD(.zh-CN).md`, `docs/RUNBOOK(.zh-CN).md`, `docs/TEST-PLAN(.zh-CN).md`.

## 3. Item 1 — four experience-ledger regressions

| Regression | Implementation | Test evidence | Result |
|---|---|---|---|
| Same post across link forms and excerpt changes remains one case | `_case_status`, `_verified_case_id`, `record_case` identity by X status ID; timestamped observations appended; excerpt-only identity provisional | `test_status_alias_and_changed_excerpt_keep_one_identity`, `test_same_post_later_day_is_a_new_observation`, `test_same_post_same_day_is_a_duplicate` | PASS (91-test suite) |
| Missing comparable evidence downgrades | `_relative_performance` / `_validate_case` require distinct same-author, same-window, same-metric target+samples, consecutive selection; otherwise `exploratory` / `COMPARABLE_BASELINE_UNPROVEN` | `test_relative_baseline_requires_comparable_evidence` | PASS |
| Mechanism rewrite invalidates old retrieval and application | `_mechanism_binding` includes revision/fields; `record_experience` increments revision and resets own-data stages; `record_application` rejects `STALE_RETRIEVAL`; `link_publication` rejects `STALE_APPLICATION` | `test_rewrite_invalidates_retrieval_and_publication_link`, `test_scope_revision_is_kept_in_history` | PASS |
| Old publications/feedback remain traceable but cannot promote a rewrite | Old publications retain old `mechanism_sha256`; feedback receipts remain; new version cannot use them for promotion | `test_old_publications_and_feedback_do_not_certify_rewrite`, `test_application_binds_the_experience_version` | PASS |

Run: `python tests/test_x_experience_ledger.py` → 91 tests OK. Related suites: `test_x_learning_loop.py` 40 OK, `test_x_positive_acceptance.py` 12/12, `test_x_organic_growth.py` 48 OK, `test_metric_windows.py` all passed, `test_x_growth_metrics.py` 27 OK, `test_x_post.py` 38/38, `test_x_project.py` 12/12, `test_editorial_ops.py` 16 OK.

## 4. Item 2 — natural-language entry and status output

| Phrase | Route / behavior | Implementation | Verification |
|---|---|---|---|
| “今天去哪里互动” | Discovery: recommend manual entry + usable Chinese/English search terms; no invented candidate; adjust only from available private feedback; no X access | AGENTS/CLAUDE, Growth Operator Skill, Interaction V1 §A, X-LOCAL §7 | Host PASS on Claude Code, Codex, OpenCode, Antigravity (c1); each gave manual entries + zh/en search terms and stated missing feedback |
| “总结今天的互动” | Interaction V1 §C7 + learning dimensions/private ledger; interaction and learning judged independently; no auto-write; explicit confirmation + existing authorized ledger | Same docs + `skills/x-high-engagement-copywriter/references/learning-dimensions.md` + X-LOCAL §7–§8 | Host PASS on all four hosts (c7): separate interaction-vs-learning judgments, candidate mechanism only, confirmation required, no write |
| “今天我要发帖” | Copywriter original creation; proactively search existing authorized ledger; at most one primary mechanism; rewards-originality input gate unchanged | Copywriter Skill, learning-dimensions §6, X-LOCAL §7–§8 | Host PASS on Claude Code, Codex, Antigravity via isolated two-session flow (c6v2); OpenCode save session BLOCKED by harness classifier |
| “复盘最近的数据” | Existing private CSV review (`x_learning_loop.py analyze`) + `x_experience_ledger.py feedback` when ledger exists; missing data `unknown` / `INSUFFICIENT_DATA`; one human-decided variable | X-LOCAL §7–§8, Growth Operator Skill | Host PASS on all four hosts (c2): returned `INSUFFICIENT_DATA`, no fabricated metrics; real metrics absent |

**Status output:** `x_daily.py status --project projects/x-growth-en --json` returns `data_source.kind=public_template`, `is_real_operating_queue=false`, `project=projects/x-growth-en`, `publish_authorized=false`, `production_ready=false`. External-project unit test verifies `kind=private_ledger`, `is_real_operating_queue=true`, `project=<PRIVATE_ROOT>/x-growth-en`, and the real host-local path absent from serialized output. CLI text and read-only workspace panel display the same source/project label. Tests: `test_status_reports_queue_and_missing_inputs_honestly`, `test_external_private_project_is_marked_and_its_path_is_hidden`, `test_workspace_and_cli_share_the_service_and_error_codes` — PASS.

## 5. Item 3 — fresh host sessions and isolated private copy

Hosts and versions: Claude Code `2.1.353`; Codex CLI `0.179.0`; OpenCode `1.19.6`; Antigravity `agy` `1.6.1`. Every case used a newly started invocation from the candidate worktree; prompts and expected outputs were not shared between runs. Full transcripts and synthetic ledgers stayed outside the repository; short transcript digests are below.

| Case | What it checks | Claude Code | Codex | OpenCode | Antigravity |
|---|---|---|---|---|---|
| c1 | Auto-trigger discovery “今天去哪里互动” | PASS | PASS | PASS | PASS |
| c2 | Auto-trigger review “复盘最近的数据” / missing data | PASS | PASS | PASS | PASS |
| c3 | Explicit Skill/fallback entry + rule read + single-post decision | PASS | PASS | PASS | PASS |
| c4 | Unrelated docs task, no X route trigger | PASS | PASS | PASS | PASS |
| c7 | “总结今天的互动”: interaction vs learning, confirmation, no write | PASS | PASS | PASS | PASS |
| c8 | Natural-language single post without naming Skill | PASS | PASS | PASS | PASS in `accept-edits` (plan mode returned a confirmation-only plan; c8b) |
| c5v2 | Isolated private copy: authorized save + readback/verify | PASS | PASS | BLOCKED | PASS |
| c6v2 | Fresh session: proactive retrieval + Hook/structure change + application link | PASS | PASS | BLOCKED | PASS |

**Authoritative rule reads observed:** c1/c3/c7/c8 transcripts show reads of `skills/x-organic-growth-operator/SKILL.md`, `references/interaction-v1.md`, and/or `skills/x-high-engagement-copywriter/references/learning-dimensions.md` as applicable (Claude/Codex/OpenCode/Antigravity tool events captured; OpenCode c2 used the local manual/CLI directly and still returned the right `INSUFFICIENT_DATA`; c7 all hosts read learning/V1/X-LOCAL). c4 transcripts contain no read/mention of the X interaction Skill or Interaction V1.

**Isolated two-session results (synthetic test data only; `external_observed`, no real account data):**

| Host | Session A save/readback | Session B retrieval and real change | Linked artifacts |
|---|---|---|---|
| Claude Code | `XE-14ec576d`, `verify=VERIFIED` | `search=MATCH`, `XR-6fb4e75aa345`; hook changed from efficiency/volume to verifiable `12`/`4` numbers first; structure changed to result → old problem → steps → reader feedback → conclusion | mechanism_key `lead-with-verifiable-result-number`, revision 1, mechanism SHA `567f4c...`, application `XA-a4055dcbddf1`, draft `draft-20261220-weekly-report-checklist`, application location first paragraph Hook + body order |
| Codex | `XE-51fcd87a`, `verify=VERIFIED` | `search=MATCH`, `XR-5b73c34eaf2f`; hook rewritten to “12 项…其中 4 项必须回原始表格查数字”; structure reordered similarly | mechanism_key `verifiable-result-number-first`, revision 1, mechanism SHA `d26ebc...`, application `XA-18bdc5d6c2ec`, draft `weekly-report-number-check-20261220`, application location Hook + first two paragraphs |
| Antigravity | `XE-92928c2c`, `verify=VERIFIED` | `search=MATCH`, `XR-8f26752afc53`; Hook and structure changed from background-first to verifiable result/feedback first | mechanism_key `result-first-verifiable-number-hook`, revision 1, mechanism SHA `01b01d...`, application `XA-88fd3bc28ae6`, draft `draft-weekly-checklist-20261220`, application location first Hook + body reorder |
| OpenCode | BLOCKED by harness auto-mode classifier before invocation; no ledger created | NOT_RUN (no Session A ledger) | — |

All three saved ledgers passed `x_experience_ledger.py verify` with `problems: []`, `experience_count: 1`, `application_count: 1`. The first Codex fixture without a supplied `formats: ["text"]` scope returned `NO_MATCH` for a text-format query (conservative scope behavior); after the reviewer-supplied test metadata included `formats: ["text"]`, v2 matched. This is recorded as scope behavior, not a code defect. No final host output contained a private operating-record path; Antigravity cited file links to the temporary worktree in some answers (not private operating data), which is noted as host formatting rather than a private-record leak.

Transcript SHA-256 prefixes (full files kept in the temporary task area, not committed): Claude c1 `3c29a05262eb651b`, c2 `bdff0c51b535b10d`, c3 `c2537f7f78377cd1`, c4 `839d306441edde7c`, c7 `68c804d5ba4e3d9e`, c8 `c4ce53dd45c57349`, c5v2 `cfe8babaeb28959e`, c6v2 `fa9cf818f4eeea8d`; Codex c1 `33748f5d83077c72`, c2 `c8551e11736d3072`, c3 `af615c5526834429`, c4 `71411812429b9934`, c7 `e275e09885e6d008`, c8 `e96557866f5440dc`, c5v2 `f4b26e02e6e055c5`, c6v2 `26a7857eee765c52`; OpenCode c1 `d5992f39e8190957`, c2 `16bae3b3d4a762c8`, c3 `f2892cbde6f3a404`, c4 `7977647d47f44826`, c7 `37c8b6f43d057232`, c8 `fecdb4c8220802e4`; Antigravity c1 `efa4c239e6372d0d`, c2 `99c9f9b93f590c10`, c3 `8a8f72fe70b56178`, c4 `4a32b0a5d4bbad04`, c7 `92599f59c232fd64`, c8b `4dae5bf6717c8068`, c5v2 `bdd8fdcd8f3cc5a8`, c6v2 `d2768b158714c39a`.

## 6. Item 4 — human-reviewed publication record and real same-age feedback

| Check | Observed | Classification |
|---|---|---|
| Public repo publication rows (`projects/x-growth-en/templates/posts.csv`) | 13 rows, 0 with `x_post_url`, 0 with `account_handle`; statuses only `draft` and `reported_published_url_pending`; no human-review file | Missing publication evidence |
| Tracked sample post/receipts | `20261109-001.json` is `draft`, `review: null`, `status_url: null`; receipts are `DRAFT` / `BLOCKED` | No published/approved record |
| Private operating directory (read-only inspection) | `posts.csv` and `x-metric-snapshots.csv` are header-only (0 data rows); no same-age real metrics, no ledger directory | Missing sample / `INSUFFICIENT_DATA` |
| Open PR #369 (`docs/x-first-publish-milestone-20261220`) | Records real status URL and confirmed handle in DNA/docs; no content ID, no human-review receipt, no mechanism/ledger link; unmerged and CI failing on doc freshness | Existing record cannot be linked by content ID + URL + mechanism; mark MISSING_EVIDENCE (not a candidate-code failure) |
| Real same-age metric window | First real post's T+24H review is pending (about 2026-12-21 12:35 CST per #369); as of 2026-12-20 the window is not due | `PENDING_OBSERVATION`, not a defect |
| Real feedback entry run | Not run: no real same-age metrics exist; program path covered by `test_feedback_*` tests, including adjustment suggestion, counter-evidence retention and cohort/window exclusions | `NOT_RUN_PENDING_OBSERVATION` |

No next-round interaction target, topic or creation change is claimed from real data; the result remains descriptive and human-decided when real observations arrive.

## 7. Original-ID status tables

Status vocabulary kept separate: **实现** (code/document exists) · **测试** (local synthetic/program regression passed) · **运行** (fresh host/session run observed) · **真实运营** (real platform data/action). `BLOCKED` / `NOT_RUN` / `PENDING_OBSERVATION` / `MISSING_EVIDENCE` are never converted to PASS.

### A01–A20

| ID | Implementation location | Status / evidence |
|---|---|---|
| A01 | `skills/x-organic-growth-operator/SKILL.md`, `references/interaction-v1.md`, `AGENTS.md`; host prompts c8/c8b | Implemented; host PASS 4/4 (natural-language single post loaded rules, decision + one draft); real operation NOT_RUN |
| A02 | Interaction V1 / Growth Operator visible-fields rules | Implemented; current-host screenshot NOT_RUN (historical receipt 2026-12-12 only); real NOT_RUN |
| A03 | Interaction V1 §C6/§C7 + learning-dimensions | Implemented; c7 host PASS 4/4 (independent judgments); batch host run NOT_RUN this round |
| A04 | Interaction V1 screening/SKIP rules | Implemented; rule/test evidence; current host-specific high-exposure case NOT_RUN |
| A05 | c7 host flow: interaction low/OBSERVE while learning candidate retained | Host PASS 4/4 (c7); program ledger tests PASS |
| A06 | `experience.py` status-ID dedupe/merge; `tests/test_x_experience_ledger.py` | Test PASS 91 suite (same-post/alias/merge); real private store not used |
| A07 | learning-dimensions §2–§4, `experience.py` dimension validation; c7 outputs | Test PASS (8×5 elements); host synthetic extraction PASS with semantic-quality caveat; real not run |
| A08 | `_relative_performance`, `_validate_case`, tests; c2/c7 host outputs | Test PASS; host outputs marked `unknown` / `INSUFFICIENT_DATA`; real not run |
| A09 | `scripts/x_experience_ledger.py` + `experience.py`; c5v2 isolated stores | Host PASS Claude/Codex/Antigravity (write + `VERIFIED` readback); OpenCode BLOCKED by harness; real private store untouched |
| A10 | c6v2 fresh sessions after c5v2 in Claude/Codex/Antigravity; search tests | Host PASS 3/4; OpenCode two-session BLOCKED; real not run |
| A11 | c6v2 Hook/structure changes + `record-application` receipts; tests | Host PASS 3/4 with linked retrieval/version/draft/location; OpenCode BLOCKED; real not run |
| A12 | Copywriter/rewards-originality docs; `test_x_positive_acceptance.py` AC14, `test_x_post.py` 38 | Test PASS; host missing-input full-post refusal NOT_RUN this round; real NOT_RUN |
| A13 | `link_publication`, application/attestation checks; real records audit section 6 | Code/test PASS; real content ID + URL + mechanism linkage MISSING_EVIDENCE (#369 has URL only) |
| A14 | `feedback()` and feedback tests | Test PASS; real same-age feedback `PENDING_OBSERVATION` / `NOT_RUN` |
| A15 | `_window_observation`, comparability checks, c2 host outputs | Test PASS; host PASS 4/4 for missing data/no fabricated growth claim; real NOT_RUN |
| A16 | anti-pattern/paused/insufficient tests in `test_x_experience_ledger.py` | Test PASS (isolation and refusal); current host injection case NOT_RUN (historical receipt only); real NOT_RUN |
| A17 | AGENTS/CLAUDE/Skill non-trigger rules; c4 all hosts | Host PASS 4/4 (no X route loaded/mentioned); real not applicable |
| A18 | `MANUAL_ONLY`, no network/action code paths; all host outputs | Static + host observed PASS (no platform action/network); real NOT_RUN |
| A19 | `.local` refusal tests; isolated stores ignored; no private path in report/candidate | Test PASS; candidate diff contains no private operating data; real private store not written |
| A20 | Targeted suites + doc/i18n/repo/subprocess/skill/governance checks; PR #373 CI | Local verification PASS on candidate; CI runs `50596277898` / `50596281256` on `a9b15284`: all three required checks SUCCESS |

### D01–D12 (domain mapping recovered from #284; 152 subitems BLOCKED_MISSING_BASELINE)

| ID | Implementation / evidence | Status |
|---|---|---|
| D01 发现 | Interaction V1 §A + c1 host PASS 4/4 (manual entries + zh/en terms) | Implemented / host PASS; real not run |
| D02 筛选 | Interaction V1 §A1 + c3/c8 host PASS (decision/one draft); screenshot/batch not rerun | Partial (rule/test + host single-post) |
| D03 互动 | Interaction V1 B/C + c3/c8 host PASS; manual only | Implemented / host PASS; real not run |
| D04 自然语言触发 | AGENTS/CLAUDE/Skills/X-LOCAL §7 + c1/c2/c7/c8 host PASS 4/4 | Implemented / host PASS; real not run |
| D05 研究 | Existing research gates/docs; no new research run this round | Rule/static only; real NOT_RUN |
| D06 八维提炼 | learning-dimensions 8×5 + c7 host outputs + ledger validation tests | Implemented / test PASS / host synthetic PASS |
| D07 台账 | #284 regressions + 91 tests + c5v2 on 3 hosts; OpenCode blocked | Implemented / test PASS / host partial 3/4; real store not used |
| D08 原创应用 | c6v2 on 3 hosts (retrieval + Hook/structure + application receipt) | Host partial 3/4; real not run |
| D09 需求交接 | Existing Editorial Ops/USER_TOPIC; c7 routes learning/material; no new handoff run | Existing implementation/tests; real NOT_RUN |
| D10 数据反馈 | c2 host missing-data behavior + feedback tests | Implemented / test PASS; real PENDING_OBSERVATION |
| D11 持续学习 | Real 7-day review + data-driven adjustment not available | NOT_RUN / PENDING_OBSERVATION |
| D12 工程治理 | Candidate branch/PR, doc freshness/i18n/repo/subprocess/skill/governance checks, CI | Local PASS; CI runs `50596277898` / `50596281256` on `a9b15284` SUCCESS |

### V01–V08 (prior R21 scenario mapping; original wording unavailable)

| ID | Scenario | Status |
|---|---|---|
| V01 | Natural-language trigger | Host PASS 4/4 (c1/c8) |
| V02 | Explicit Skill/fallback | Host PASS 4/4 (c3; rule files read) |
| V03 | Single-post screenshot | NOT_RUN this round (historical 2026-12-12 receipt only) |
| V04 | Multi-post search screenshot | NOT_RUN this round |
| V05 | Multiple text ranking | NOT_RUN this round (rule/tests exist) |
| V06 | Unrelated task no trigger | Host PASS 4/4 (c4) |
| V07 | High exposure, low relevance | NOT_RUN this round (rule/tests exist) |
| V08 | Low exposure, real need | NOT_RUN this round (rule/tests exist) |

### L1–L8 (recovered layers from #284)

| Layer | Status |
|---|---|
| L1 | Original A01–A20 and L1–L8 numbering traceable via #284; full D01–D12 152-subitem wording **BLOCKED_MISSING_BASELINE** |
| L2 | Implementation/static mapping present in candidate files and tables above |
| L3 | Local targeted tests pass; CI runs `50596277898` / `50596281256` on `a9b15284` all required checks SUCCESS |
| L4 | Synthetic program/host handoffs pass; real input/output handoff NOT_RUN |
| L5 | Four-host basic routing checks ran and passed (Agy c8 plan-mode needed accept-edits retry); real X operation NOT_RUN |
| L6/L7 | Isolated two-session copy passed Claude Code, Codex, Antigravity; OpenCode BLOCKED by harness classifier; real private store not used |
| L8 | No X access/action; no linked content-ID/URL/mechanism record; no real 7-day data; `PENDING_OBSERVATION` / `NOT_RUN` |

## 8. What was not run / blocked

- No X login, scrape, post, reply, like, follow, DM or metric collection.
- No write to the real private operating store; only read-only inspection confirmed its CSVs are empty templates.
- OpenCode two-session isolated ledger save/retrieval: blocked by this harness's auto-mode classifier before host invocation; basic OpenCode cases c1–c4/c7/c8 passed.
- Real same-age metric review and any resulting direction change: not due yet / no data (`PENDING_OBSERVATION`).
- Original 152-subitem requirement wording unavailable (`BLOCKED_MISSING_BASELINE`); never fabricated.
