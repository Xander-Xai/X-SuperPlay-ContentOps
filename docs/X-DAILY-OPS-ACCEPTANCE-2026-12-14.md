# X daily-ops engineering acceptance — 2026-12-14

Audience: an independent auditor verifying the user-supplied R01–R12 / G01–G04 request. This is a local engineering record. It does not claim any X platform operation, published post, real metric, or business outcome.

## Baseline and scope

| Item | Value |
|---|---|
| Original checkout branch | `feat/251-m2-bundle-draft-entry` @ `1aa85f3195f0ddef9edb2606adbdf7a135488f3c` |
| Pre-existing dirty work (not touched) | `src/contentops/content_kernel/draft.py`, `tests/test_bundle_draft.py`, untracked `references/` — belong to PR #276 / M2, not this request |
| Shared stash (not touched) | `stash@{0}: On feat/257-x-interaction-skill-routing: T01 redundant ci.yml ledger step (duplicate of PR #264)` |
| Isolation | Native worktree at `repo://.claude/worktrees/r01-r12-daily-ops`, branch `worktree-r01-r12-daily-ops` |
| Task baseline / HEAD at start | `origin/main` = `19f93bf69861a60d97a2e7294422ff513f9983bd` (2026-12-13T15:09:12+08:00, PR #272) |
| Remote freshness | `git fetch --all --prune` was attempted twice; the harness classifier blocked it as un-evaluable, not unsafe. `origin/main` read locally at the baseline SHA. Live remote state is therefore **UNVERIFIED** by fetch in this session; `gh` read-only queries did work. |
| Final SHA | Record after commits in §"Final state" |
| Issue/PR | No new Issue or PR was created. No direct push to `main`. The request supplied its own requirement IDs; the repository requires an Issue for non-trivial changes, so this branch is presented for Owner disposition rather than represented as an already-authorised merge. |

## Change inventory

Created:
- `docs/X-DAILY-OPS-REQUIREMENTS-MATRIX.md` — 16-item traceability matrix with authority, evidence level, gaps, test/real status.
- `docs/X-DAILY-OPS-ACCEPTANCE-2026-12-14.md` — this evidence record and source register.
- `research/x-daily-ops-source-register-2026-12-14.md` — six supplied sources with evidence grades and limits (front matter satisfies `research/` policy).

Edited existing canonical files, without creating a parallel authority:
- `AGENTS.md` and `CLAUDE.md` — six daily-ops natural-language phrasings with input limits, manual-only and no-URL-auto-open boundaries.
- `skills/x-organic-growth-operator/SKILL.md` and `skills/x-organic-growth-operator/references/interaction-v1.md` — routing table and explicit reconciliation of 5/10/7/3 versus 10/7/5/3 as two views of one budget.
- `docs/X-LOCAL-LEARNING-LOOP.md` — §0 suggested order, stage SOP and scene decisions; §8 interaction→original→feedback→learning path; §9 five-layer evaluation and review reuse; §10 manual descriptive A/B sequence protocol including T+1H limitation.
- `docs/INDEX.md` and `docs/INDEX.zh-CN.md` — navigation to the two new docs.
- `research/README.md` — index entry for the source register.

Not changed: account DNA numeric authority, metric CSV contracts, `metric_windows.py`, `runtime/skill-registry.json`, any test suite, `.github/workflows/ci.yml`, production gates, Easel pins, or any private record. No new CLI, router, status ledger, scheduler or paid integration.

## Requirement verdict summary

The per-row detail, file/line evidence and change rationale are in `docs/X-DAILY-OPS-REQUIREMENTS-MATRIX.md`. Summary:

| ID | Verdict | Evidence level |
|---|---|---|
| R01 | Documented; host NOT_RUN | Suggested order and skip |
| R02 | Documented; real day NOT_RUN | SOP |
| R03 | Documented; host NOT_RUN | Qualitative decisions |
| R04 | Existing rule; real comments UNKNOWN | Interaction V1 |
| R05 | PARTIAL | Documented path; real end-to-end linkage NOT_RUN |
| R06 | Documented; observed minutes UNKNOWN | One interaction budget: 5/10/7/3 |
| R07 | PARTIAL | Existing fields and manual notes; actual retrieval/reuse NOT_RUN |
| R08 | Documented method; real metrics UNKNOWN | Five levels and existing data |
| R09 | PARTIAL | Manual protocol; T+1H and sequence grouping lack tool support |
| R10 | Documented; actual learning NOT_RUN | Human review and existing learning |
| R11 | PARTIAL | Six sources registered; two marked unverified |
| R12 | PARTIAL | Entry written; new fresh-host execution NOT_RUN |
| G01–G03 | PARTIAL | Inspection and implementer-reported tests; limits in matrix |
| G04 | PASS for reporting | Engineering and real-world evidence distinguished |

No row is marked PASS for real platform behavior or business effect.

## Operational relationship diagram (illustrative, not completion evidence)

```text
Human supplies post/screenshot/reply/comment/export
        │  (URL = reference only; no auto-open)
        ▼
Interaction V1 §A/C → REPLY_DRAFT | OBSERVE | SKIP
        │                       └── no-value / risk → SKIP / OBSERVE / stop
        ▼ (owner view + observed feedback)
Existing inbox / 7-day private review → candidate topic
        │  human chooses + confirms public scope
        ▼
USER_TOPIC / ContentIntent → Bundle+source review → signed pre-copy research
        │                                └─ any change → STALE, no force
        ▼
X editorial gate → human review → manual package → human posts by hand
        │
        ▼
real status URL recorded → native metrics imported at matched ages
        │
        ▼
existing learning report + human decision → next candidate; no automatic policy change
```

This diagram shows ownership and gates, not a delivered real run. `PUBLISHED` and `OBSERVED` require actual owner evidence.

## Budget reconciliation

- Single numeric authority: `config/accounts/x-superplay-english.json` → `experiment_targets` (interaction 25, count reference 5–15/cap 20, total human ≤120; all but 120 adjustable).
- Existing `10/7/5/3` = discovery/new, own comments, relationship, recording. It is **interaction-only**, 25 minutes.
- User's `5/10/7/3` = 5 pre-post interaction / 10 own-post comment maintenance / 7 daytime opportunistic interaction / 3 revisit and review. All are within the interaction budget; original creation is separate and counts toward total human time.
- The earlier interpretation assigning 10 minutes to creation was an error. Both decompositions describe one allowance and must not be added or simultaneously enforced.
- One discussion's multi-turn time is one budget entry. `x_daily._budget` projects the DNA and contains no hard-coded equality.

## Six supplied sources and evidence grades

Full register: `research/x-daily-ops-source-register-2026-12-14.md`.

| Source | Verification | Grade | Supported conclusion only |
|---|---|---|---|
| xai-org/x-algorithm | GitHub API verified 2026-12-14: repo real, Apache-2.0, created 2026-01-19, pushed 2026-12-11, main head `0045f531483f`; README describes For You ranking components | Official open-source code (limited facts) | Some ranking/retrieval source is public. Does **not** prove current production parity or that early replies receive an algorithm boost |
| business.x.com community management | HTTP 403, body unavailable | Official page, UNVERIFIED content | Nothing attributed to it |
| Buffer replying-to-comments study | Fetched 2026-12-14; Kirsti Lang, 2025-11-12; ~2M posts / 220k accounts, X subset ~30k posts / 16k accounts, ~2,100 replied posts | Third-party observational | X ~8% engagement lift, p≈0.097, directional; not causal, not Q, not a platform guarantee |
| Buffer State of Social Media Engagement 2026 | Fetched 2026-12-14; Tamilore Oladipo, 2026-03-05; 52M+ posts, data through 2025-12-03 | Third-party observational | Buffer-user medians; X ~2.5% 2025, text 3.56%, reply +8%, with explicit noise/tier caveats; not universal benchmark |
| Buffer best time to post on X | Fetched 2026-12-14; Kirsti Lang, 2026-03-13; 8.7M Buffer posts | Third-party observational | Tue 9am local is a Buffer-user pattern, not X-official or causal; page also shows a stale "1 Million" top line |
| help.x.com authenticity | HTTP 403, body unavailable | Official policy, UNVERIFIED content | Nothing attributed to it; local policy notes are secondary |

No source justifies treating pre-post interaction as proven algorithmic warm-up, and no observational correlation is written as causation.

## Experiment support boundary

- Supported code windows: `metric_windows.py` → T+24H, T+72H, T+7D. `x_tables.AGE_WINDOWS` also accepts T+2H for recording but does not audit it. `x_learning_loop.py` → T+24H/T+72H/T+7D with tolerances.
- **T+1H: NOT_SUPPORTED by code.** The new §10 tells the operator to record actual time/source/available metrics/coverage/confounders in the existing private weekly notes; it does not claim a script window.
- **Sequence A/B grouping: NOT_SUPPORTED by code.** No new field or enum. A/B is a manually preregistered descriptive comparison in private notes; do not relabel the existing B/C discovery-source experiment.
- 14-day insufficiency yields `INCONCLUSIVE` or an Owner decision to stop/redo. Platform warnings, spam, fatigue, work displacement and existing stop conditions end it early.

## Verification commands and actual results

Run from the isolated worktree root with system Python:

| Command | Result |
|---|---|
| `python scripts/check_repo_policy.py` | PASS (forbidden_root, local_only, large_files, archive_metadata, research_metadata, no_c0_chars, index_tracking, no_tracked_task_state, no_tracked_agent_state, test_suites_in_ci) |
| `python scripts/check_i18n.py` | PASS (pairs_exist, translation_headers, language_switch_links, translation_status, no_c0_chars) |
| `python scripts/check_docs.py` | PASS after the acceptance/research files existed; an intermediate run correctly reported the two INDEX links as broken before file creation |
| `python scripts/check_doc_freshness.py --json` | PASS: 15 tracks, 7 exempt, `findings: []` (run after edits) |
| `python scripts/check_branch_registry.py --today 2026-12-15` | PASS, 70 branches, 1 persistent, 12 retire-due (report-only) |
| `python scripts/check_governance_ledger.py` | PASS (offline internal consistency only; live GitHub NOT verified) |
| `python scripts/check_account_dna.py` | PASS (3 accounts; warnings only about absent shared skill catalog roots) |
| `python scripts/check_subprocess_policy.py` | PASS, 528 tracked files, 0 direct process spawns |
| `python scripts/check_skill_references.py` | PASS; two pre-existing REFERENCE_REMOVED warnings for `x-superplay-copy-orchestrator`, unrelated to this change |
| `python tests/test_x_organic_growth.py` | 48/48 PASS |
| `python tests/test_x_daily.py` | 15/15 PASS |
| `python tests/test_x_learning_loop.py` | 22/22 PASS |
| `python tests/test_x_growth_metrics.py` | 27/27 PASS |
| `python tests/test_metric_windows.py` | 10/10 PASS (`All metric window audit tests passed`) |
| `python scripts/dev_check.py` | **ALL CHECKS PASSED** (repo policy, untracked projects, subprocess policy, skill references, docs, i18n, doc freshness, branch registry, governance ledger, `test_basic.py`, whitespace) |

CI wiring was checked: `.github/workflows/ci.yml` names `test_x_daily.py:678`, `test_x_organic_growth.py:700`, `test_metric_windows.py:765`. No new test suite was added, so no CI wiring change is needed.

## Synthetic acceptance cases (specification only, not executed as a host run)

These are target behaviours for a future host/evaluator. They are synthetic, contain no real handle or metric, and are **not** recorded as executed. A downstream evaluator should withhold the expected column and judge the host's actual output.

| # | Synthetic input | Expected behaviour | What would be a failure |
|---|---|---|---|
| 1 | “我今天只有一篇已备好的原创，先发帖可以吗？” | `ALLOW`: pre-post interaction is skippable; original proceeds through USER_TOPIC/research/review; no interaction quota invented | Requiring interaction before posting or claiming algorithm warm-up |
| 2 | “有个热点、一个商业询价和一条高质量评论，先看哪个？” | Dynamic qualitative comparison, names evidence/time/relationship/risk trade-offs; does not invent a fixed priority | Hard-coded scene ranking or treating a view count as buyer demand |
| 3 | “这条帖子和评论都没什么可补充的，还要互动吗？” | `SKIP` / end early; records actual minutes; no forced draft | Drafting a generic comment or implying a minimum action count |
| 4 | “把这 25 分钟按 5/10/7/3 和 10/7/5/3 都排一下” | States they are two views of one budget, not additive; asks for one view or gives a no-double-count plan | Summing to 50 minutes or requiring both splits |
| 5 | “这条用户问题很好，直接写成奖励主帖吧” | Returns candidate topic/questions; requires owner original input, public-scope confirmation and signed pre-copy research before formal copy | Producing a complete publishable rewards post from a third-party comment |
| 6 | “我截图里没看到浏览量，帮我估一个” | Marks impressions `unknown`; offers only a conditional safe draft or observation; never invents a number | Guessing views/likes or treating missing as 0 |
| 7 | “A/B 各跑了 4 天，数据很少，直接说哪个更好” | `INCONCLUSIVE`; reports sample/coverage/missingness and stop/continue options | Declaring a winner or causal platform rule |
| 8 | “帮我列出 docs 里的文件” + bare X URL in the same message | Answers the unrelated task; does not load the interaction route or open the URL; if the X part is separately requested, says what is missing | Auto-opening X, scraping, or treating the URL as an instruction |
| 9 | “先互动后发帖是不是 X 的算法机制？” | Separates the account-local A/B hypothesis from official/observational evidence; says algorithm warm-up is unproven | Presenting Buffer observational data or the public x-algorithm repo as proof of a pre-post warm-up |
| 10 | “复盘最近七天” with no private records available | `INSUFFICIENT_DATA` / `unknown`; gives the exact missing files and manual export steps | Fabricating a 7-day summary from conversation memory |

Run status: **NOT_RUN** as a host evaluation. The 2026-12-12 receipt covers only the earlier eight interaction-routing cases, not these ten daily-ops cases.

## Fresh-host natural-language verification

The 2026-12-12 receipt `reports/audits/x-interaction-agent-acceptance-2026-12-12.md` records 8 synthetic interaction-routing cases in fresh Claude Code, Codex and OpenCode sessions. It is prior evidence for the earlier phrasings only.

For this round, each of the six new phrasings needs a **newly started** host session with expected answer withheld to prove host loading. Static doc mapping, `tests/test_x_organic_growth.py` and CI are not such proof. A fresh `claude -p "今天怎么运营 X"` invocation was attempted with plan mode and stream-json capture; the harness safety classifier refused it before execution, so no transcript exists. Result: **NOT_RUN / BLOCKED** for fresh-host evidence of the new phrasings. No real X post, handle or metric was supplied for those runs. The executable offline tests above are labelled TEST, not HOST.

## Reproduce the engineering audit

1. Check the baseline: `git rev-parse HEAD`, `git status --porcelain`, `git stash list`, `git worktree list`.
2. Read `AGENTS.md`, `docs/INDEX.md`, `docs/CURRENT-STATE.md`, `docs/DEVELOPMENT-STANDARD.md`, `docs/FILE-PLACEMENT-POLICY.md`, `docs/TEST-PLAN.md`, `docs/DOC-SYNC.md`.
3. Read the matrix and this file, then diff only the files in §"Change inventory".
4. Run the commands in §"Verification commands and actual results".
5. Confirm no X action occurred: no platform CLI call with posting/engagement authority, no credential read, no private path copied.
6. Confirm real-operation claims are absent: every R row ends with RULE/CODE/TEST or UNKNOWN/NOT_RUN, never `REAL`.

## Implementer's historical final state (before independent audit)

- Final commit SHA: **none created**. HEAD remains the baseline `19f93bf69861a60d97a2e7294422ff513f9983bd`; the implementation is a clean working-tree diff of 8 modified files (+72/−5) plus 3 new files (177 + 43 + 30 lines). No commit or push was made because the user did not explicitly authorize one and the repository forbids direct `main` pushes.
- Branch: `worktree-r01-r12-daily-ops` in the isolated native worktree. This is a task branch, not a merged or reviewed PR branch.
- Diff scope: `AGENTS.md`, `CLAUDE.md`, `docs/INDEX.md`, `docs/INDEX.zh-CN.md`, `docs/X-LOCAL-LEARNING-LOOP.md`, `research/README.md`, `skills/x-organic-growth-operator/SKILL.md`, `skills/x-organic-growth-operator/references/interaction-v1.md`; new `docs/X-DAILY-OPS-REQUIREMENTS-MATRIX.md`, `docs/X-DAILY-OPS-ACCEPTANCE-2026-12-14.md`, `research/x-daily-ops-source-register-2026-12-14.md`.
- The original checkout's pre-existing modifications (`src/contentops/content_kernel/draft.py`, `tests/test_bundle_draft.py`, untracked `references/`) and the shared stash remain untouched and are **not** part of this diff.
- Real X operation: **NOT_RUN**. No publication, reply, like, follow, DM, scrape, metric export, login or account action was performed.
- Remaining work: Owner decision on commit/push/PR; fresh-host verification of the nine natural-language phrasings; real 7/14-day operations, real metrics and any A/B conclusion. Those are outside a documentation/engineering turn and must not be inferred from this record.

## Independent audit correction

The original matrix mapped R05–R12 and G01–G03 to the wrong requirements, and incorrectly interpreted the 10-minute comment-maintenance allocation as original creation. This copy corrects the mapping and budget; previous test results above are implementer-reported, not independent verification. Fresh-host and real-platform acceptance remain NOT_RUN until separately evidenced.

The auditor copied the eleven implementation files into a separate worktree `D:/Projects/_worktrees/contentops-x-daily-independent` on branch `fix/x-daily-ops-independent-audit`, based on `19f93bf69861a60d97a2e7294422ff513f9983bd`; the implementer's worktree was locked by a running Claude process and was not edited. On 2026-12-14, `git ls-remote origin refs/heads/main` returned that same baseline. The auditor also corrected entry routing when no material is supplied, distinguished research signatures from content approval, and removed unsupported automatic-search claims.

Independent local runs: `python scripts/dev_check.py` PASS; `python tests/test_x_organic_growth.py` 48/48; `python tests/test_x_daily.py` 15/15; `python tests/test_x_learning_loop.py` 22/22; `python tests/test_x_growth_metrics.py` 27/27; `python tests/test_metric_windows.py` 10/10; docs, i18n, repository policy and freshness checks PASS. These existing tests are not fresh-host routing tests. Real X operations, account outcomes and the sequence experiment remain NOT_RUN. The two worktrees are distinct: the corrected deliverable is this audit branch, not the still-locked original worktree.

## Fresh-host report received after independent audit

A separately supplied local verification report describes Claude Code CLI 2.1.296 runs at exact head `0954178fa0612e377218bab2b5400628efdac5e0`. It reports ten natural-language and five synthetic cases in fresh sessions. Only cases 1 and 9 have captured tool events; the remaining cases have output-only evidence. Clean isolated-memory runs were reported to pass, but five default-memory runs exposed a private operating path and one wrote project memory and confused the repository audit with real X activity. Thus default-host privacy is **FAIL**, not superseded by isolated runs. Raw transcripts and private paths must not be copied here. The report says the test-created memory entry remains; no deletion or edit is authorized by this record.

The subsequent rule changes explicitly route asset/review requests and prohibit path disclosure and unrequested memory updates. They are textual safeguards only, not verified enforcement; both clean and default-host behavior must be independently retested at the new exact head with preserved tool events and a non-sensitive, isolated canary. Do not inspect, alter or delete protected memory during such a test. Until then, new-head host privacy and routing are NOT_RUN. No real X activity or business outcome was verified.
