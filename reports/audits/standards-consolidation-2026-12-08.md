# Standards consolidation audit — 2026-12-08

Issue: #7 (X track). Scope: repository-wide scan with X as the priority track.

## Scope and exclusions

- Tracked Markdown, YAML and JSON in the worktree, excluding `.git/`, `.runtime/`, `.claude/`, `vendor/` and generated outputs.
- X operational surfaces named in `scripts/check_x_standard.py`.
- Read-only checks: `D:/Data/X-ContentOps/private/x-growth-en` and `C:/Users/Administrator/.agents/skills`.
- No Strategy-repo, Daily OS or private account data was edited.

## Result

| Classification | Item | Action |
|---|---|---|
| FIXED | `projects/x-growth-en/README.md` | Rewritten as the single human-readable standard; the only project file allowed to state cadence. |
| FIXED | `docs/X-LOCAL-LEARNING-LOOP.md`, `docs/X-DISCUSSION-CANDIDATES.md` | Removed cadence restatements and V1.4 history sentences; now link to the README. |
| FIXED | `projects/x-growth-en/original-content-rewards-90d.md`, `templates/x-rewards-weekly-review.md` | Cadence sections link to the README; platform-eligibility thresholds (500 / 500,000) kept as platform facts. |
| FIXED | `skills/x-organic-growth-operator/SKILL.md`, `skills/x-high-engagement-copywriter/SKILL.md` | Removed fixed volume targets and history enumerations; current values come from the README / `experiment_targets`. |
| FIXED | `config/accounts/prompts/x-superplay-english.prompt.md`, `projects/x-growth-en/project.yaml` | Removed duplicated cadence numbers; authority pointer added. |
| FIXED | `config/accounts/x-superplay-english.json` | Removed historical pillar mix and V1.4 note; `experiment_targets` remains the sole numeric authority. |
| FIXED | `docs/CURRENT-STATE.md` + zh-CN mirror | Current baseline updated to `main@c0c1476`; cadence now points to the README / `experiment_targets`. |
| ARCHIVE | `research/archive/x-standard-history/2026-12-08-superseded-standards.md` | New single history file: V1.2, V1.3, V1.4 and the old image-default rule. |
| ARCHIVE | `research/archive/x-standard-history/reply-batch-and-original-post-lessons-2026-11-13.md` | Moved out of the copywriter skill because it repeated V1.4 quotas. |
| KEEP | `docs/CURRENT-STATE.md` historical snapshots | Dated snapshots stay as history; not rewritten. |
| KEEP | `projects/x-growth-en/original-content-rewards-90d.md` content-pillar table | Explicitly labelled “2026-11-03 initial hypothesis, history only”; not a cadence standard. |
| KEEP | `projects/x-growth-en/templates/posts.csv` legacy rows | 13 rows: 10 `draft`, 3 `reported_published_url_pending`, 0 real status URLs. Operational data, not a standard. |
| OWNER | Private X tables | Header-only and aligned with the repo; no real account data was read or written. |

## Machine guard

- New `scripts/check_x_standard.py`:
  - validates the account DNA with the existing `check_x_account` (including `experiment_targets` and cadence mirror);
  - scans the explicit operational surfaces;
  - allows cadence numbers only in `projects/x-growth-en/README.md` and the account DNA;
  - strips current technical tokens (`280`, `160` hook, `1600×900`, `T+24H`, `24/30`, `20/30`) before matching;
  - fails on `A40/B40/C80`, `zh20/en4`, `V1.x`, `160 回复`, `24 原创`, `168/week`, `100-reply`, `28/week`, `4/day`.
- Wired into `scripts/dev_check.py` and `.github/workflows/ci.yml`.
- `tests/test_x_account.py` now proves: active surfaces are clean, a planted old quota is rejected, and technical tokens do not false-positive.
- New `projects/x-growth-en/templates/x-experiment-context.csv`; `x_tables.CONTEXT_COLUMNS` and `verify_context_table` cross-check it against `scripts/x_learning_loop.py`.

## External verification

- Private `project.yaml`: already V2.0-R1; no change needed.
- Private CSV headers: all five tables match the repo headers exactly (posts, metric, account, experiment-context, rewards-eligibility). Private tables contain 0 rows.
- Shared skill store: no X cadence numbers found; no change made.

## Verification runs

| Command | Result |
|---|---|
| `python scripts/check_x_standard.py` | PASS |
| `python tests/test_x_account.py` | 28/28 PASS |
| `python tests/test_x_project.py` | 13/13 PASS |
| `python scripts/check_docs.py` | PASS |
| `git diff --check` | PASS |
| Repo-wide legacy-token grep (excluding `research/archive/`) | Only `research/README.md` archive-index rows |

## Not done / next

- The `refactor/p0-dna-multi-engine` branch is still 23 commits behind and carries the old X DNA. After this PR merges, rebase it and keep only its `voice_binding` / `reference_profile` additions on top of V2.0-R1.
- Non-X standards were scanned for stale version/status claims only; no unrelated business standard was redesigned. Any further platform-doc cleanup is a separate PR.
- No publication, account action, credential read or private data write occurred.
