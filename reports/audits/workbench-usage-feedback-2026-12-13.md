# Dev-Workbench usage feedback — 2026-12-13

Consumer-side feedback for Dev-Workbench, recorded after the PR #259 closeout
round. Follows the existing WB mechanism in
`SPEC-WB-BROWNFIELD-PILOT-REMEDIATION` (findings `WB-F##`, tasks `WB##`,
acceptance `WAC##`): each item is attributed, desensitized, deduplicated against
`WB-F01`–`WB-F06`, and stated so it can be triaged into a Workbench task.

## Scope and attribution

| Field | Value |
|---|---|
| Consumer | one ContentOps repository (private business content omitted) |
| Host | Claude Code, single top-level session |
| Round | VNext P0 closeout + M1 integration, post-merge verification (2026-12-13) |
| Workbench baseline referenced | the remediation SPEC in `docs/requirements/2026-12-10-wb-brownfield-pilot-remediation.md` |
| Desensitization | no target repo paths, account handles, credentials, task text or business data are reproduced here |

## Dedupe check

`WB-F01`–`WB-F06` cover routing/stack detection, evidence-schema docs, audit
probes, investigation routing, path resolution and ledger parsing. None of the
five items below is a restatement of those. `WAC07` (independent review) and
`WAC08` (human gates) are the closest neighbours: item F08 extends their
*coupling to the code host*, and F07 is a positive confirmation that the same
gates held in practice, not a new defect.

## Findings

### WB-F07 — Merge-without-review gate held (POSITIVE_CONFIRMATION, no task)

**Observation.** During the closeout round the harness refused an agent-initiated
merge because no formal review had been recorded. The refusal was correct and
prevented an unreviewed change from landing.

**Attribution.** Existing `NEEDS_INDEPENDENT_REVIEW` / `OWNER_DECISION` gates.

**Disposition.** Keep as a regression-preservation case under `WAC07`/`WAC08`.
No new task. Explicitly: this feedback must **not** be used to relax the gate to
reduce operator effort.

### WB-F08 — Independent-reviewer evidence is not linked to the code-host review (REAL_GAP)

**Observation.** The independent reviewer agent produced a substantive evidence
record (per-criterion verdicts, test output, defect list), but that record lived
only in the agent transcript / local report. The code-host review artifact showed
no link to it, so a human reader could not tell from the review page that an
independent review had happened or what it concluded.

**Root cause (hypothesis).** The harness treats "review evidence exists" and
"review is attached to the change" as separate facts with no binding step.

**Proposed smallest fix.** Add a required, machine-checkable pointer from the
review decision to an evidence artifact (path or hash), and fail the review gate
when the pointer is absent. Do not auto-approve; only require the link.

**Dedupe.** Extends `WAC07`; not covered by `WB-F01`–`WB-F06`.

### WB-F09 — Three approval layers have no unified visible state (UX_GAP)

**Observation.** In one change the operator had to reason about three distinct
states — owner approval, engineering acceptance, and harness authorization — with
no single surface that showed all three and which one was blocking.

**Root cause (hypothesis).** Each layer reports its own status; the harness does
not compose them into one "what is the next human action" view.

**Proposed smallest fix.** A read-only composed status per change: owner
approval, engineering verdict, harness authorization, and exactly one next
action, with missing inputs named. No new authority and no auto-resolution.

**Dedupe.** Related to `WAC04`/`WAC08` but about operator legibility across
layers, not about preventing premature completion.

### WB-F10 — Multi-round review missed crash-recovery and persistence consistency (REVIEW_COVERAGE_GAP)

**Observation.** Several review rounds on the same change passed while two
classes of defect were still present: (a) a process crash leaving a durable
record in a non-terminal state, and (b) an ordering bug where success was
recorded before the persisted artifact existed. Both were found only by a later,
targeted pass.

**Root cause (hypothesis).** The review checklist verifies the happy path and
named negative inputs but has no explicit "kill the process mid-step / restart"
and "persist-before-success ordering" cells.

**Proposed smallest fix.** Add two mandatory review cells for any change that
writes durable state or has external side effects: crash/restart recovery, and
persist-then-declare-success ordering. Evidence must name the test that kills
the process or proves the ordering.

**Dedupe.** New; `WB-F01`–`WB-F06` do not cover review-checklist completeness.

### WB-F11 — Recovery-CLI existence and operability must be an acceptance criterion (ACCEPTANCE_GAP)

**Observation.** The change shipped a recovery console for stranded durable
records, but the acceptance criteria did not require proving that the console
exists and actually performs the recovery. A CLI can exist yet be inoperable or
reachable only through an undocumented path; without an AC, "recovery is
supported" is an unverified claim.

**Root cause (hypothesis).** Acceptance criteria are derived from the feature's
positive behavior, not from the operator's recovery path.

**Proposed smallest fix.** Whenever a change introduces a blocked/durable state,
add an AC that (1) the recovery entry point is listed in the runbook, (2) a
negative test proves the entry point refuses without the required operator
evidence, and (3) a positive test proves it transitions the record. Record the
command, not just the module name.

**Dedupe.** New; related to `WAC06` (dependency/recovery) but about AC coverage,
not path parsing.

## Summary table

| ID | Class | Action | Gate impact |
|---|---|---|---|
| WB-F07 | POSITIVE_CONFIRMATION | preserve as regression case | none (keep gate) |
| WB-F08 | REAL_GAP | require evidence link on the review artifact | strengthens `WAC07` |
| WB-F09 | UX_GAP | composed read-only status + one next action | strengthens `WAC04` |
| WB-F10 | REVIEW_COVERAGE_GAP | two mandatory review cells | strengthens review |
| WB-F11 | ACCEPTANCE_GAP | recovery-path AC + tests | strengthens `WAC06` |

No item proposes weakening a security, evidence or approval gate.
