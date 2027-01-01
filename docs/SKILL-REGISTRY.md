# Skill Registry and Doctor

> 2027-01-01 (ADR-031, Spec #582): the legacy M5/Easel/V1/evidence-package episode routes were deleted in #587; `scripts/m5_production.py` no longer exists and the unified HyperFrames v2 producer does not import the router. The Huashu policy section below is historical only.
> 2027-01-01 (ADR-030): the `x-superplay-huashu-motion` skill, `skills/x-superplay-huashu-motion/`, and `scripts/huashu_motion_adapter.py` were removed along with the uninstalled Huashu engine; `runtime/skill-registry.json` now lists only `media-use`, `contentops-production-gates`, and `contentops-remotion-clips`. The Huashu policy section below is retained for historical context only and is not runnable.

[English](SKILL-REGISTRY.md) | [简体中文](SKILL-REGISTRY.zh-CN.md)

> One resolver, three questions: what exists, which copy wins, and what may it
> be handed to. The router never executes a skill.

## Entry point

`scripts/skill_route.py` is the only resolver. It is stdlib-only, reads front
matter and declared data, and never spawns a process or opens a network
connection.

| Command | Answer |
|---|---|
| `python scripts/skill_route.py --sources` | every declared catalog root, its rights posture, present or absent |
| `python scripts/skill_route.py --list` | every deduplicated skill |
| `python scripts/skill_route.py --match "<deliverable>"` | ranked candidates |
| `python scripts/skill_route.py --resolve <name>` | every exact copy, or a capability verdict |
| `python scripts/skill_route.py --capabilities` | every declared capability and its verdict |
| `python scripts/skill_route.py --doctor` | roots, duplicates, permissions, rights and unsafe paths |

Add `--json` for a machine-readable record. `--resolve` accepts `--account`,
`--pipeline` and `--stage` to scope a capability resolution.

## Two questions that must not be merged

| Question | Layer | Who answers |
|---|---|---|
| What exists on this host? | discovery | `skill_route.py --list/--sources/--match` |
| May this be handed to an adapter? | resolution | `skill_route.py --resolve`, against `runtime/skill-registry.json` |
| May it actually run? | execution | the adapter, the runtime lock verifier and the M5 gate |

Discovery alone never promotes a skill to executable. A declaration in the
registry never grants execution either: the router's verdict is `RESOLVABLE`,
and the returned record always carries `execution_authorized: false`.

Two fields are easy to misread and are named accordingly:

- `provider.path_permitted` means the capability's provider path is permitted by
  declared policy. It is not named `authorized`, because that word would read as
  an execution grant from the caller.
- `accounts: ["*"]` is a routing wildcard. It matches any requested account; it
  is not permission to execute on, or across, accounts.

## Catalog roots

| Priority | Root | Track | Rights posture |
|---:|---|---|---|
| 1 | `skills` | repository-owned definitions | repo-owned-unverified |
| 2 | `.runtime/easel/skills/openclaw` | pinned Easel runtime | external-pinned |
| 3 | `Easel/skills/openclaw` | working Easel checkout | external-checkout |
| 4 | `vendor/gzh-thinktank/gzh_未来智能/skills` | locally vendored 公众号 | unverified-vendor |
| — | `~/.agents/skills` | shared store, resolved separately | operator-controlled |

A name in more than one root is indexed once, from the earliest root. The later
copy is reported as `shadowed`; `--doctor` counts every collision. For a name
not declared in the registry, `--resolve` lists discovered copies rather than
issuing a capability verdict; `resolve_capability` returns `UNKNOWN_SKILL`.
Neither form grants execution authorization.

`vendor/` is gitignored. Third-party vendor material is a local operator
resource, never a redistribution grant, and must not enter the public
repository.

## Declared capabilities

`runtime/skill-registry.json` (schema `contentops.skill-registry/v1`) is a
pointer table. Each entry records:

| Field | Meaning |
|---|---|
| `id`, `name` | the exact identifiers `--resolve` matches |
| `discovery` | where the skill directory is expected (`shared` or `catalog`) |
| `source` | publisher, upstream package, version, source commit |
| `canonical_path` | the repository code that owns the integration |
| `license` | declared licence status and SPDX id; never a clearance |
| `rights` | verification status, scope and evidence |
| `accounts`, `pipelines`, `stages` | the scope this capability may serve; `accounts: ["*"]` matches any requested account **for routing only** |
| `contract` | input, output and receipt schema |
| `provider` | `path_permitted` plus the network, paid and cross-project-reuse flags; none of them is an execution authorization |
| `runtime` | dependency, approved baseline, lock environment variable, verifier |
| `verification` | status, scope and evidence |
| `execution` | adapter and M5 stage; `authorizes_execution: false` |

Undeclared tracks are deliberately absent. Resolving one returns
`UNKNOWN_SKILL`, which is the honest answer, not a gap to paper over.

## Resolution rules

| Condition | Reason code | Verdict |
|---|---|---|
| no declaration matches the exact name | `UNKNOWN_SKILL` | BLOCKED |
| more than one declaration matches | `DUPLICATE_AMBIGUITY` | BLOCKED |
| requested account/pipeline/stage is not declared | `OUT_OF_SCOPE` | BLOCKED |
| rights are not verified, or the licence is restricted | `UNVERIFIED_RIGHTS` | BLOCKED |
| provider path is not permitted, or network/paid/reuse is declared | `UNAUTHORIZED_PROVIDER` | BLOCKED |
| the skill directory is not installed | `SKILL_NOT_INSTALLED` | BLOCKED |
| the approved baseline or runtime lock is absent | `MISSING_RUNTIME` | BLOCKED |
| exactly one match, rights verified, provider path permitted, runtime ready | `RESOLVABLE` | RESOLVABLE |

Order matters: ambiguity, scope, rights and provider are decided before runtime
presence, so a blocked capability never looks runnable just because a runtime
happens to be installed. A permission field in a skill's front matter is
recorded, never treated as an authorization.

## Execution authorization

Resolution ends where authorization begins. `RESOLVABLE` means "hand this to an
adapter", not "run it". The separate decision lives in ADR-009 and in
`src/contentops/skills/authorization.py`:

```
DISCOVERED -> RESOLVABLE -> EXECUTION_REQUESTED -> AUTHORIZED -> EXECUTED
```

Operations that have external, paid or otherwise grant-managed effects must
present a grant bound to the exact skill version, account, pipeline, stage,
operations, subject and budget, with an expiry and revocation state. Every
blocked path returns `execution_authorized: false`. The adapter's runtime lock
verifier and the M5 `rights_reviewed` gate remain the authority for their own
questions. See
[ADR-009](adr/ADR-009-skill-execution-authorization.md).

### Explicit local-only Huashu policy

`x-superplay-huashu-motion` is an exception to project-level grants because its
registered effect is a pinned, project-local render with `network=false` and
`paid=false`. `scripts/huashu_motion_adapter.py` checks the account route,
installed runtime, project-contained spec, source registration and asset rights,
then writes a draft. It does not call the generic execution gate or consume a
grant. AUTO and REVIEW may render that draft; STRICT may still require copy
approval. The output never authorizes paid calls, network access, cross-project
reuse or publication and remains `production_ready=false`.

Where the grant comes from, and how it is spent, is ADR-010:

| Piece | Where |
|---|---|
| approval record | `projects/<slug>/receipts/skill-execution-approval.json`, `purpose: skill_execution` |
| optional evidence | `receipts/human-review.json`, digest-checked but never authorizing |
| issuer allow-list | `CONTENTOPS_OWNER_IDENTITIES` (unset trusts nobody) |
| executing subject | `CONTENTOPS_EXECUTION_SUBJECT` (a declared label, not authentication) |
| atomic spend | `receipts/grants/<approval_id>/use-NNNN.json` created with `O_EXCL` |
| request dedupe | `receipts/grants/<approval_id>/request-<hash>.json` created with `O_EXCL` |
| managed entry | `python scripts/skill_execute.py <project> --account <one> --operation status\|doctor` |
| receipt | `receipts/executions/<approval_id>-use-NNNN.json`, exclusive, sanitized |

A video review (`human-review.json`) is **not** an execution approval and cannot be
upgraded into one. Every scope field is read from the single approval record, so
there is no derived copy to drift. `approval_id` must be one safe path component;
traversal, symlink escapes and Windows device names are refused, not sanitised.
Consumption is atomic on one local filesystem; a spent use is permanent.

The generic grant system remains in place for operations that need it. M5's
Huashu local-render path does not depend on a project execution grant. See
[ADR-010](adr/ADR-010-trusted-grant-execution-gate.md).

An approval and execution request may additionally bind
`request_scope_sha256` as `sha256:<64 lowercase hex>`. If either side supplies
it, both values must match; older requests and approvals without the field keep
their existing behavior. Easel's proposed Agent task uses the digest of its
project-local proposal for this binding. The proposal and optional evidence do
not grant authority, and Easel Agent is not yet a resolvable capability or an
enabled executor. This binding has not been validated in this session.

## media-use

| Field | Value |
|---|---|
| id | `media-use` |
| source | `hyperframes@0.10.84`, commit `4dd2af4ff563dc07decdb00600a71f67bc340331` |
| canonical path | `src/contentops/media/media_use_adapter.py` |
| scope | accounts `*`, pipeline `M5`, stage `media_use` |
| runtime | approved baseline `runtime/media-use-runtime-baseline.json`, lock env `CONTENTOPS_MEDIA_USE_RUNTIME_LOCK` |
| verification | `VERIFIED`, offline local-only, integration acceptance |
| evidence | `reports/audits/contentops-pr71-media-use-final-audit-2026-10-31.md` |

The registration reuses the merged adapter, runtime baseline, lock verifier and
M5 `media_use` stage. It adds no second manifest and changes no accepted
media-use behaviour. The handoff is declared only:

```
Skill Discovery -> Skill Resolution -> Permission Gate -> Existing Adapter -> M5
```

The former `scripts/m5_production.py` (deleted in #587, ADR-031) did not import the
router; legacy M5 ran with no router installed. The unified HyperFrames v2
producer (`src/contentops/workflow/video_production.py`) does not import the
router either.

## Content-production skills (not declared)

Five skills are installed in the shared store for the X•超玩1024 workflow:

- `x-superplay-copy-orchestrator`
- `x-superplay-source-research`
- `x-superplay-capture-plan`
- `x-superplay-broll-production`
- `x-superplay-design-direction`

They are **not declared capabilities**, and the router does not treat them as
runnable. Their bodies reference the account-aware content-router layer, which
merged on `main` through PRs #114/#118 and exists in this checkout:

| Referenced code | Exists on this branch / `main`? |
|---|---|
| `scripts/workflow_gate.py` | yes |
| `src/contentops/workflow/{contract,gate}.py` | yes |
| `src/contentops/workflow/validators.py` | yes |
| `src/contentops/workflow/sources.py` | yes |
| `src/contentops/workflow/capture_plan.py` | yes |
| `scripts/recording_plan.py` | yes |
| `scripts/workflow_docs.py` | yes |
| `src/contentops/workflow/{audience,duration}.py` | yes |
| `scripts/design_router.py` | yes |

The five skills stay undeclared because they also name paths this checkout does
not carry, not because the router is unmerged. The authoritative record of those
paths is `runtime/content-skill-status.json`; this section does not duplicate the
list. A declaration may be added only after the skill's recorded references match
the code that exists. Declaring a pointer to missing code would make
`RESOLVABLE` a false statement, which is the failure this registry exists to
prevent. Until then the skills are discovery-visible and resolution-blocked.

The record of what these skills actually reference lives in
`runtime/content-skill-status.json`, and
`python scripts/check_skill_references.py` fails when that record stops
matching this checkout: an unrecorded dangling reference, a recorded reference
that has landed, or a skill marked merged whose code is missing.

Skill store resolution is read-only and ordered: `CONTENTOPS_SKILL_STORE` when
set, then a worktree-local `<worktree>/.agents/skills`, then the host-wide
`~/.agents/skills`. A worktree-local copy wins for the same skill, and the
check never writes to either store. When no store exists (CI), the host scan is
reported as `[SKIP]` and only the repository-record-versus-branch checks run.
`verified_on` / `verified_branch` in the status file name the baseline last
inspected (`2026-12-26` on `main`).

## Track status

| Track | Status | Why |
|---|---|---|
| VIDEO (Easel) | discovery-only until a catalog root exists on the host | no vendor content in the public repository |
| Content production (`x-superplay-*`) | discovered in the shared store, **not declared** | the content router merged on `main` (PRs #114/#118); the five content skills stay undeclared here, and `runtime/content-skill-status.json` records the paths this checkout does not carry |
| GZH | BLOCKED | vendored third-party track, rights unverified, not redistributed |
| X | INTEGRATED (MANUAL_ONLY) | X_EDITORIAL handoff exists on `main` (#127); no X API or automated publishing |
| XHS | BLOCKED | migration is unmerged and under rights review; no catalog root |

## Boundary

`--doctor` reports structure, licences, permission declarations and unsafe
paths. It does not clear rights, does not grant permission and does not
authorize execution. Issue #57 stays open until execution authorization is a
separate, reviewed decision.

## Host-invoked operational Skills (not registry capabilities)

Some repository Skills are invoked by a Coding Agent through a host Skill
loader where one is registered, or by reading the Skill file when the host does
not register repository Skills (Claude Code, Codex, OpenCode), not through this adapter registry.
`x-organic-growth-operator` and `x-high-engagement-copywriter` are the X
interaction pair: the Operator owns the seven-dimension screening and
`REPLY_DRAFT` / `OBSERVE` / `SKIP` decision, and the Copywriter drafts the
selected reply. They are deliberately absent from
`runtime/skill-registry.json`: registering them would conflate host Skill
discovery with an adapter capability resolution and imply an execution path that
does not exist. Their trigger contract is declared in
[AGENTS.md](../AGENTS.md) and in each `SKILL.md`; a supplied URL does not
authorize fetching X, and no X action is executed.
