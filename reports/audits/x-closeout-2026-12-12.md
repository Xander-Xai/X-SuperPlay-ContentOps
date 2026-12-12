# X learning-loop closeout — 2026-12-12

> Scope: the T01–T08 founder directive. Read-only audits plus the deterministic
> fixes that were unowned. Branch: `fix/262-handle-dna-resolution` (PR #269,
> stacked on PR #265, `origin/main` @ `82be61e` merged in). This report is
> evidence for a review, not a merge approval.
>
> Status vocabulary: `DONE`, `TEST_PASS`, `MERGED`, `SELF_REPORTED_ONLY`,
> `PARTIAL`, `NOT_RUN`, `BLOCKED`, `REAL_WORLD_UNVERIFIED`. Green CI is not
> runtime acceptance.

## T01 — converge the duplicated experience ledger

Two copies existed: an untracked prototype in the `#263` worktree and the
candidate implementation on `origin/feat/262-x-learning-loop` (PR #264).

| Path | Old (untracked, `#263`) | New (PR #264, `6b783df`) |
|---|---|---|
| `scripts/x_experience_ledger.py` | 122 lines, `aba3c1aa…` | 133 lines, `c7be336c…` |
| `src/contentops/x/experience.py` | 651 lines, `617110e3…` | 729 lines, `cb2d4fb2…` |
| `tests/test_x_experience_ledger.py` | 324 lines, `8459503a…` | 466 lines, `55befa9c…` |
| `skills/x-high-engagement-copywriter/references/learning-dimensions.md` | 209 lines, `bdab1545…` | 219 lines, `33338599…` |

Verification:

- Real diff shows the only implementation delta is the new
  `record_application` receipt plus its CLI command and `verify` counting. The
  new version is a strict superset; no old function, error code, schema field,
  CLI command or test behaviour is missing.
- All 26 old test names are present byte-for-byte; the new suite runs
  **38/38 OK**. The old baseline ran 26/26 OK.
- Schema and file names are unchanged. A data directory produced by the old
  code is readable; `verify` raises `LEDGER_MISSING` for the new
  `application-receipts.jsonl` until `init` runs once, which creates it and
  preserves all records. This is loud and recoverable, not data loss.
- No process or worktree referenced the old copies. The `#264` worktree
  (`D:/Projects/_worktrees/contentops-262-learning-loop`) carries the superset.

Cleanup:

- Backup and restore manifest:
  `D:/Temp/AI-Agents/claude/262-ledger-prototype-20261212/` (`manifest.txt`,
  `files/` and `quarantine/`). The manifest records both hashes and line counts.
- The four untracked prototype files were moved to `quarantine/` (reversible),
  not destroyed.
- The uncommitted `.github/workflows/ci.yml` ledger step was byte-identical to
  PR #264's addition; it was stashed as
  `T01 redundant ci.yml ledger step (duplicate of PR #264)`.
- Worktree after cleanup: only `?? references/` (downloaded media, see T06).
  `#263` carries no ledger file.

**Result: DONE.** Old prototype retired; the `#264` implementation is the sole
maintenance direction. Remaining ledger gaps are listed under T04.

## T02 — natural-language semantic routing

First evaluation (same-model synthetic, expected answers withheld): 8/8
interaction cases routed correctly, but 4/8 of the required learning/operations
intents fell through to `NONE` (extract experience, recall before an original,
analyse recent data, next-round optimisation). That is a real routing gap, not
a phrasing problem: the entry only covered "judge / screen / rank / reply".

Fix (docs only, no keyword table, no new engine):

- `AGENTS.md` — a "Learning and metrics routing (2026-12-12)" paragraph with
  four bullets pointing at the existing Copywriter learning assets,
  `docs/X-LOCAL-LEARNING-LOOP.md` and `scripts/x_learning_loop.py`.
- `CLAUDE.md` — the same contract in short form.
- `docs/X-LOCAL-LEARNING-LOOP.md` §7 — a natural-language entry table.
- The study/extract boundary is named explicitly: dissecting one supplied post
  is interaction/analysis; sedimenting the lesson is the learning route.

Second evaluation with fresh paraphrases (same-model synthetic): **10/10**.
A boundary pair confirms `study → X_INTERACTION` and `extract →
X_LEARNING_OPS`. Negative controls (Python, React, document polish, git) stay
`NONE`.

**Result: DONE (semantic contract).** `PARTIAL` as runtime evidence: this is a
same-model evaluation, not a fresh top-level host session. It does not upgrade
PR #263's `SELF_REPORTED_ONLY` transcript claims.

## T03 — real handle and DNA identity

The defect: `posts.csv.account_handle` holds the real X username, while
`--account` was compared to it directly. Passing the internal slug matched
nothing and returned an empty but successful report.

Implementation (`src/contentops/x/runtime.py`):

- `resolve_analysis_identity()` returns one of `RESOLVED`,
  `SLUG_WITHOUT_CONFIRMED_HANDLE`, `UNKNOWN_IDENTITY` or
  `CONFLICTING_IDENTITY`.
- The slug is the configuration/authorization key. The real handle is the
  operational key. The only approved association is a DNA record with
  `publication.handle_status == "CONFIRMED"`; the handle must be non-empty.
- Matching is exact after stripping `@` and folding case. There is no fuzzy
  match, no adoption of a handle from `posts.csv`, and no CSV write-back.
- `x_learning_loop.analyze()` matches by the resolved handle and records
  `identity`, `account_slug` and `analysis_key` in the brief. A controlled
  comparison requires a resolvable registered identity; an unconfirmed slug
  warns instead of silently matching zero rows; a conflicting mapping is
  refused.
- `route` resolves the same identity and passes the authorized slug to
  `content_route.py`.

The real DNA still has `publication.handle = null` / `handle_status = UNKNOWN`,
so real-operation matching stays blocked until a real status URL confirms the
handle. That is the correct fail-closed state, not a code gap.

**Result: DONE, TEST_PASS.** 36 tests in `tests/test_x_learning_loop.py`,
including slug→handle, handle→slug, unconfirmed-slug warning, unknown-handle
warning, conflicting mapping refusal, controlled compare by confirmed handle,
cross-account exclusion, no-write-back, and account-context by handle.

## T04 — experience retrieval and evidence status (handoff to #264's owner)

Reviewed `origin/feat/262-x-learning-loop` read-only. These are static contract
findings; the owner must decide and implement.

| ID | Severity | Finding | Minimal recommendation |
|---|---|---|---|
| T04-01 | LOW | `hypothesis` experiences are retrievable and score +2, the same as `external_observed`; only the raw stage string distinguishes them. | Keep them retrievable; add a derived `evidence_grade` / `candidate_only` field and surface it in the note. |
| T04-02 | **HIGH** | `insufficient` is returned by default and can outrank `self_supported`, because ranking is field-match score plus a 0 stage bonus. | Order by evidence tier first and score second, or put research-only rows in a separate `research_candidates` array that never displaces verified rows. Do not delete them. |
| T04-03 | MEDIUM | The retrieval receipt stores only returned IDs, not the stage; the note does not qualify the grade. | Persist `{experience_id, evidence_stage, score}` and name the highest-confidence stage. |
| T04-04 | **HIGH** | There is no `refuted` / `revoked` / `retired` stage; `paused` is the only stop, `include_paused` re-admits it, and `boundary` is never consulted. | Treat `paused` as terminal for default application; a distinct revoked semantic is a schema change, not a quiet enum. |
| T04-05 | **HIGH** | `record_application` proves a human asserted use, not that a retrieval influenced the draft: it never checks a retrieval receipt and stores no stage. | Require the application to name a retrieval receipt (or verify the `(experience_id, query)` pair), store `evidence_stage`, optionally a draft hash; have `verify` flag applications without a matching retrieval. |
| T04-06 | **HIGH** | A `paused` or `insufficient` experience can be recorded as applied, and `verify` counts it as normal. | Refuse `paused` in `record_application`; require an explicit `allow_low_confidence` flag for hypothesis/insufficient; store the stage; count low-confidence applications in `verify`. |
| T04-07 | MEDIUM | Tests cover paused include/exclude and receipt IDs, but not hypothesis retrieval, grade persistence, or low-confidence application refusal. | Add four focused tests. |
| T04-08 | LOW | `learning-dimensions.md` says paused is "excluded from retrieval" (ignores `--include-paused`) and calls the application receipt proof of influence. | Say "excluded by default; `--include-paused` is research-only" and "attests, does not prove". |

**Result: REVIEW_COMPLETE, findings handed to #264's owner.** No #264 file was
modified here (another session owns that PR).

## T05 — independent-run acceptance evidence

- **PR #263** (`MERGED`, `82be61e`; status corrected by #267, `21a8fbc`):
  - §F invocation routing: the receipt records host versions but no commit SHA;
    no stream-json/transcript, prompt fixture or captured output is committed.
    Status: `SELF_REPORTED_ONLY`, not `RUNTIME_PASS`.
  - §E1 secondary-interaction: an independent Coding-Agent run is now recorded
    in `interaction-v1.md` — **Claude Code 15/15 PASS**, **Codex 1/15 PASS with
    14 `BLOCKED_USAGE_LIMIT` (NOT_RUN)**, **OpenCode NOT_RUN**, real-platform
    operation **NOT_RUN**. Prompts, transcripts and hashes stay private; the
    public repo carries the summary only. Status: `RUNTIME_PASS` for the
    synthetic §E1 cases, with private artifacts; not real X content.
  - The earlier contradiction (merged PR body said Codex/OpenCode `NOT_RUN`
    while the receipt described a second pass) was narrowed by #267.
- **PR #264**: 38 tests and their CI runs are verifiable by SHA; A01–A19 are
  mostly `TEST_PASS`. A20 stays `BLOCKED_RUNTIME`; A11 is
  `TEST_PASS (contract) / NOT_RUN (semantic)`; the E2E transcript is prose only;
  the private-store compatibility is `BLOCKED_STORAGE_VALIDATION`. Status:
  `PARTIAL`, correctly not inflated.
- **This branch**: the T02 recheck and T03 tests are same-model synthetic /
  process-level evidence. They do not count as independent top-level host
  acceptance.

**Result: §F PARTIAL; §E1 synthetic RUNTIME_PASS (private artifacts); A20
BLOCKED_RUNTIME.** No self-report without an artifact was upgraded.

## T06 — dependency and merge readiness

Current state (`origin/main` @ `21a8fbc`, after #267):

- #261, #263 and #267 are **MERGED**. #264, #265 and #266 are open drafts, each
  `CONFLICTING` against main in exactly one file:
  `config/governance/branch-registry.json`.
- Pairwise, the three branches conflict in 16–18 shared docs because they
  rewrite the same freshness lines and feature rows. #264 and #266 also collide
  in both X `SKILL.md` files at the same insertion anchor.
- Recommended order: **#264 → #265 → #266**, with #266 last. Each later merge
  rebases and resolves the shared doc lines once. This branch (PR #269) stacks
  on #265; do not merge it before #265.
- The branch registry on main is stale: #261/#263 are recorded `active` after
  merging, and #264/#265/#266 have no entries. This branch corrects #261/#263
  to `merged`; the #264/#265/#266 entries belong to their own PRs.
- `/references/` ignore rule: the leading `/` is correct and keeps every
  `skills/<name>/references/` tracked. But the directory itself is ~1.5 GB of
  rights-uncleared downloaded creator media at the repository root, which
  `docs/FILE-PLACEMENT-POLICY.md` assigns outside the checkout. The rule is a
  safety net, not a placement decision: either move the media to
  `D:\Downloads` / `D:\Temp\AI-Agents` and keep the rule as an empty guard, or
  classify root `references/` explicitly in the policy and add a force-add
  check. It was **not** deleted here.
- Green CI on each old head is not acceptance of the combined candidate. After
  rebasing, run `dev_check.py` and confirm CI has exactly one step each for the
  ledger, long-form and image-provider suites. This branch's own required
  checks passed at `1eae6c4` (runs 48999452402 and 48999457171: Tests
  ubuntu/windows and Repo policy all `pass`), but that is one branch, not the
  combined #264+#265+#266+#269 candidate.

**Result: DONE (report), no merge performed.** Combined-candidate acceptance
remains open until the rebases happen.

## T07 — original-content diagnosis, minimal usable path

The four steps already compose with existing pieces:

1. **Real data** — `x_post.py --mark-published` writes the real status URL and
   handle into the private `templates/posts.csv`; a human records same-age
   snapshots and experiment context in the existing CSVs.
2. **Descriptive analysis** — `x_learning_loop.py analyze --account <real
   handle or confirmed slug> --window T+24H` writes `learning/latest.json` and
   `latest.md`.
3. **Bottleneck hypothesis** — the weekly review template turns the descriptive
   deltas into a human hypothesis.
4. **One-variable next round** — the same template chooses one variable and the
   human decision `CONTINUE / ADJUST / PAUSE / INCONCLUSIVE`.

Two deterministic gaps were fixed:

- An exploratory/original brief no longer asserts `discovery_source` as the
  next variable; a non-controlled brief returns `primary_variable: null` and
  says the variable is chosen in the weekly review.
- `x-experiment-context.csv` is read for every run, so
  `quality_per_founder_hour` is available for original diagnosis instead of
  only under `--compare`.

No five-axis engine, scoring model or second metric system was added. Status:
**REAL_WORLD_UNVERIFIED** — there are no real private CSV rows yet.

## T08 — real-operation entry

After #265 and this branch land, the next real-operation loop is:

1. Record the real published post with `x_post.py --mark-published`; confirm the
   real handle from the status URL. Set `publication.handle` and
   `handle_status: CONFIRMED` in the account DNA so the slug and handle link.
2. Fill `post_published_at` and the `source:*` / `cw:*` experiment tag for that
   post (the recorder does not infer them).
3. Import same-age metrics into `x-metric-snapshots.csv`; account-level values
   stay in `x-account-snapshots.csv` and are never attributed to a post.
4. Run `x_learning_loop.py analyze` and read `learning/latest.md`.
5. Pick one variable in the weekly review; run a 7-day single-variable
   observation.
6. Decide `CONTINUE / ADJUST / PAUSE / INCONCLUSIVE`; do not add a new
   experiment system or expand the quota.

No real data was created or read for this report. No publication, scraping or
platform action was performed.

## A01–A20 current coverage

| ID | Requirement | Closeout status | Evidence |
|---|---|---|---|
| A01 | Eight dimensions / 40 elements callable | TEST_PASS | `DIMENSIONS`; `test_eight_dimensions_and_forty_observation_elements` |
| A02 | Case/experience/application + CLI contract | TEST_PASS | schema validation; `test_cli_exposes_the_contract_commands` |
| A03 | Separate fact / observation / inference / hypothesis | STATIC_PASS | `learning-dimensions` §3 |
| A04 | Interaction vs learning two-channel 2×2 | STATIC_PASS | `learning-dimensions` §1; Growth Operator learning half |
| A05 | Same post/day dedupe | TEST_PASS | `test_same_post_same_day_is_a_duplicate` |
| A06 | Repeats merge, do not grow rules | TEST_PASS | `test_repeated_mechanism_merges_and_does_not_grow_rules` |
| A07 | Applies-to audience/topic/language/purpose/transfer | TEST_PASS | full `applies_to` contract test |
| A08 | Thin third-party data is not verified-viral | TEST_PASS (contract) | `self_supported` needs a real status URL; T04-04/06 still gate application |
| A09 | One learning result can be saved | TEST_PASS | `test_application_records_and_counts_in_verify` |
| A10 | Read back after saving (new process) | TEST_PASS | `test_a_fresh_process_reads_back_the_persisted_ledger` |
| A11 | Retrieval actually applied in creation | TEST_PASS (contract) / NOT_RUN (semantic) | search + application receipt; no independent top-level session |
| A12 | Evidence stage and history | TEST_PASS | `set_stage` history test |
| A13 | Link the real original content | TEST_PASS | `link_publication` requires a real status URL |
| A14 | Same-age feedback updates the stage | PARTIAL | `set-stage` exists; snapshots are not wired into the ledger |
| A15 | Insufficient data is explicit | TEST_PASS | `NO_MATCH` receipt |
| A16 | Negative case | TEST_PASS | `anti_pattern` persisted |
| A17 | TEST_ONLY isolation | TEST_PASS | repository paths refused |
| A18 | Raw text never stored | TEST_PASS | `source_sha256` only |
| A19 | Private records stay out of public Git | TEST_PASS | `.local/` guard |
| A20 | Independent top-level cross-session acceptance | BLOCKED_RUNTIME | Owner dual-session procedure not run |

The A08/A12 rows remain `TEST_PASS` for their original contract, but the T04
gaps mean a low-confidence experience can still be applied; treat A08 as
`TEST_PASS with an open application gate` until #264's owner closes T04-04/06.

## Delivered / tested / merged / run / business-verified

| Level | What it means here |
|---|---|
| **Developed** | T01 cleanup; T02 routing text; T03 identity resolver + analyzer wiring; T07 context/variable fixes; this report. |
| **Tested** | 36 learning-loop tests; `test_x_runtime` 7/7; `test_x_account` 26; `test_x_organic_growth` 48; `test_account_route` 12; `test_x_post` 38; `test_x_discussion_candidates` 11; quick dev gate 9/10 (the one failure is host skill-store drift). |
| **Merged** | #261 and #263 only. This branch and #264/#265/#266 are open. |
| **Actually run** | Local tests and a same-model semantic routing evaluation. No fresh top-level host session, no real X data, no platform action. |
| **Business-verified** | None. `REAL_WORLD_UNVERIFIED`. |

## Open items and blockers

1. **T04 fixes (#264 owner)** — T04-02, -04, -05, -06 are high-severity contract
   gaps. They need a decision and tests on #264; this branch does not touch
   that PR.
2. **T05 transcripts (Owner / #263 / #264)** — commit redacted stream-json or
   hashed transcripts and the synthetic prompt fixtures; keep A20
   `BLOCKED_RUNTIME` until the dual-session procedure runs.
3. **Rebase order (#264 → #265 → #266 → this branch)** — all open branches
   conflict with main only in the branch registry today, but pairwise they
   conflict in 16–18 docs; the combined candidate has never been tested.
4. **Root `references/` media** — decide relocate vs classify; the ignore rule
   is not a rights clearance or a placement decision.
5. **Real data** — no real post, URL or same-age metric exists; T08 is the
   first end-to-end exercise.

Refs #262 #265.
