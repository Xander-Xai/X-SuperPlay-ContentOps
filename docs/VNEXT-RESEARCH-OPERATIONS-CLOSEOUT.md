# VNext: shared research review and local operations

> Last verified: 2026-12-18. Candidate engineering only; no live account operation,
> provider call, real deliverable acceptance or release.

## Source and decision authority

This feature is stacked over the local graphics and Zhihu candidates #285/#286.
The observed default branch was `f633d16`, not that stack. Treat software
behavior, CI, actual production, platform readback, and operating results as
separate evidence. Follow the parent Epic #251 and original requirement IDs;
this document does not replace the single SPEC or task ledger.

The Strategy-authoritative 15 business fields and the existing frozen consumer
fixture were compared against the authorized current upstream template without
checking its private bytes into this repository. Repeat the read-only comparison
with an authorized local copy:

```bash
python scripts/bundle_draft.py contract --strategy-template <approved-local-yaml>
```

A local draft remains non-consumable. `bundle_draft.py check` is structural only;
`bundle_draft.py review` reads a project's evidence and renders the decision
material without updating any receipt. The template keeps all 15 business
fields. Only project-local evidence bindings are new, not a second ledger,
provider endpoint, or Strategy data model.

## Prepare and review one project

1. Use the existing draft or independent article command, or import a real
   Strategy Bundle. Complete the existing pre-copy research gate, draft/script,
   selected assets and permissions.
2. Point `00_preresearch/bundle-evidence.json` at the existing
   `contentops.claim-ledger/v1` JSON and reviewed local source bytes. The
   binding schema is `contentops.bundle-evidence-bindings/v1` with
   `claim_ledger` (project-relative path), `sources`, and optional
   `owner_questions`. Each source binds the exact Bundle ref to an existing
   Artifact ID, local path, type, title, capture time with offset, SHA-256,
   a recognized evidence permission, and the stated rights basis.
3. Run `python scripts/bundle_draft.py review --project <project>` and read every
   fact, matching source excerpt or locator, and stated right. A recognized
   rights label is not itself independent rights proof. The owner decides
   whether the written justification and the evidence establish the required
   right. The renderer treats external text as evidence, never as instructions.
4. Use the same named copy-review command, after the operator decides. For a
   project-local standalone article retain `--approve-graphic-bundle`; for an
   imported Bundle or the video form use `--approve-bundle --format <VIDEO-or-GRAPHIC_TEXT>
   --account <strategy-account-key>`, optionally `--bundle <path>`. This
   requires `--reviewer`, a written `--opinion`, and `--confirm`.
   It binds exact Bundle, content inputs, reviewed research/evidence and
   selected local asset bytes. It is not authentication of a remote identity
   or authorization to publish.
5. `bundle_handoff.py --out-project` writes the formal receipt only if current
   approval agrees. A `--plan-only` graphic record is stored separately and can
   bootstrap shared-copy preparation, but cannot produce or dispatch. The
   validated graphic package, video stage and shared-copy consumer recheck the
   fingerprint. A legacy video with no Bundle configured is unaffected. Legacy
   handoffs that did configure a Bundle may be read as historical evidence but
   must be newly reviewed before reusing them for production.

## Native X local work

Both previously reviewed graphic formats and the native long-form candidates
stay usable without a video project or any X API call. Point the X daily status
or existing editorial workspace at the same private Editorial Ops directory:
only the current X account's eligible rows contribute to selection. After a
real sourced candidate is scored by a person:

```bash
python scripts/x_daily.py select --editorial-dir <local-dir> --candidate <id> --selected-by <name> --confirm
python scripts/x_daily.py resume --editorial-dir <local-dir> --candidate <id>
```

The existing route receipt binds source URLs, the candidate and the
ContentIntent. A changed plan or account profile requires its own human
decision; it will not silently update or promote a draft. Existing native
short/Thread, long-form and interaction rules are authoritative. Selected
experience fixes retain stable identity and bind experience evidence to its
mechanism revision, without adding a new ledger or transporting private cases.

## Acceptance update

| Scope / original IDs | Candidate engineering | Actual evidence still needed |
| --- | --- | --- |
| RES-02/03/07–11, V6/V7 | Reviewed claim/source rights view, named fingerprint, formal consumption, current Strategy shape; positive and refusal fixtures | First owner's completed review on real source, footage and final content; independent publication permission remains separate |
| RES-12 | Exclusive draft creation and atomic receipt writes | Broader historic input migration and last-mile recovery are not expanded |
| ARCH-02, UX-02/03, X-02/05/07/09/14 | Two-line candidate stack, sourced native selection/resume in existing journal, native long-form, shared X status and one action, compatible learning evidence | Real X short/long/reply, fresh authorized observations, sampled host natural-language flow, owner status URL and same-age metrics |
| GFX, DEL | Previously integrated six offline files and native X reference, current evidence gate; native Zhihu local packages remain | Five real forms and a lawful non-X offline handover; each platform and human review evidence. Xiaohongshu scope discrepancy is preserved, not silently expanded |
| VID, ASSET | Shared copy still reuses common evidence and distinct approvals in offline fixtures | Actual project runtime and authorized data, full research-based film, two kinds of effects, incremental render/failure recovery, same-condition Easel comparison, real precise cross-media invalidation |
| OPS-06/08/09, ENG-11/12 | Existing editorial app passes its local data to X status. No new service or database; Workbench attribution retained | Full shared graphic/video/operations dashboard, seven elapsed days of owner-led real operation and before/after quality, effort and cost |

P0 billing and Easel pin are unchanged. Do not automate publication, comments,
payment, or account actions; do not broaden platform scope to fill an acceptance cell.
