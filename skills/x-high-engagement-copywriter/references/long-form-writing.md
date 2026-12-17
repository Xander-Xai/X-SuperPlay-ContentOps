# Long-form writing: a Longer Post, a Thread or an X Article

> For X content that is longer than one short post. The short-post gate
> (280 weighted characters, at most 3 parts) is unchanged and still belongs to
> [`x_post.py`](../../../src/contentops/publish/x_post.py). This page covers the
> other forms and the record that has to exist before one of them is packaged.

Last reviewed: 2026-12-12

## 1. Pick the form before writing

| Form | Shape | Title | Cover | Media | Use when |
|---|---|---|---|---|---|
| Short Post | one body, ≤280 weighted chars | no | no | one card | one point, one observation |
| Thread | 2–3 related short posts | no | no | per-post card | a sequence where each step is its own claim |
| Longer Post | one long body | no | no | attachments | one developed judgement that still reads as a post |
| X Article | title + subtitle + ordered sections | yes | yes | placed *inside* the body | a structured guide, teardown or comparison a reader will return to |

Choosing after the draft is written is how a Thread becomes a bad Article. Decide
first; the record's `format` field then decides which structural rules apply.

The catalog in code is the authority for the numbers:
`python scripts/x_longform.py <project> --formats` prints each form's record
schema, part count, budget and confirmation status.

**The long-form budgets are local operating ceilings, not platform rules.** No
limit on this page has been confirmed in a signed-in X editor from this
repository, so every long-form profile reports `platform_confirmation:
NOT_CONFIRMED`. The composer or the Articles editor is the authority on the real
limit; a draft that assumes a number we cannot prove gets rejected at paste time.

## 2. A research asset is not an article

Keep them separate files, always.

| Research asset holds | The published piece holds |
|---|---|
| every fact, with its source and date | one reader question |
| the full investigation and dead ends | one judgement the whole piece defends |
| counter-evidence and applicability limits | the evidence a reader needs, edited |
| the calculation, with units | a clear reading rhythm |
| what is still unverified | an action the reader can take |

The failure this prevents: converting a research report directly into a post.
The tell is a piece that answers every question except the one a reader arrived
with. If the body has no `core_judgment`, the record is refused.

## 3. Six structures

Use one, not a blend. These are reference shapes, not templates to fill.

| Type | Shape |
|---|---|
| News deep-dive | event → what changed → impact → judgement → limits |
| Technical tutorial | problem → principle → steps → verification → common errors |
| Product review | need → test conditions → result → shortcomings → recommendation |
| Business analysis | phenomenon → data → mechanism → opportunity → risk |
| Retrospective | goal → actions → outcome → what failed → lesson |
| Evergreen guide | reader need → framework → cases → action checklist |

## 4. Body shape that the record enforces

A long form must answer five fields before it can be packaged:

- `hook` — why read this at all;
- `core_judgment` — the one claim the piece defends;
- `counter_evidence` — what would make it wrong, stated honestly;
- `action` — what the reader does differently;
- `sources_note` — where the data came from and when it was checked.

An Article adds ordered `sections`, each with a heading, prose, and the claim ids
it relies on. A section with a heading and no prose is a table of contents, not
an article, and is refused.

## 5. Facts freeze, then the prose is written against that freeze

Prices, benchmarks, financials and technical comparisons must all come from one
frozen source: a claim ledger (`contentops.claim-ledger/v1`) recorded in the
record's `facts` block with its digest.

```json
"facts": {
  "ledger_ref": "facts/claims.json",
  "locked_sha256": "<sha256 of that file>",
  "frozen_at": "2026-12-12",
  "checked_at": "2026-12-12",
  "claims": ["C1", "C2"]
}
```

The digest is the mechanism, not a formality. If the ledger is edited after the
draft is written, the record becomes `FACTS_STALE` and every affected paragraph
and chart must be re-checked against the new version. A silent re-score of old
prose against new numbers is exactly the failure the digest prevents.

Every number used in the text or in a picture is listed in `numbers`, and each
entry must name:

- `claim_id` — the ledger claim it rests on;
- `unit` — the unit, exactly (`USD per 1M output tokens`, not "cheap");
- `basis` — where the number comes from;
- `theoretical` — `true` for a derived estimate, `false` for an observed charge.

A number that appears in neither the body nor a named picture is refused, because
a bound number nobody shows is a note, not a claim.

### The checking habits this encodes

- "reaches about 3× the previous generation" and "a 3× increase" are different
  claims; state which one the source supports.
- plan allowance and API price are different billing mechanisms; never mix them
  in one figure.
- a per-5-hour estimate belongs to a named plan, not to "users".
- a price ratio is a ratio of unit prices for the same output volume — say so.
- a cost under assumed token counts is a theoretical calculation; label it.
- a routing saving is a projection until a real workload was measured.
- an official benchmark is the vendor's measurement, not yours.
- an old model version, a wrong model name and a current price never share a
  chart.

## 6. Originality boundary (same as a short post)

The rewards mainline needs the owner's substantial input: a draft, notes, an
outline or a voice transcript. With that input, an assistant may research,
fact-check, suggest structure, analyse data and give editing feedback. Without
it, return a research brief and the specific questions the owner has to answer —
not a complete publishable main post.

Ordinary non-reward writing may produce a full draft, but the record must say
`originality.purpose=general_writing` and can never claim reward eligibility. A
human review score, a manual click and a real status URL are each a different
claim, and none of them is proof the owner wrote the piece.

## 7. Pictures belong to the piece, not beside it

Use the five image roles in
[content forms and image production](../../x-organic-growth-operator/references/content-forms-and-image-production.md):
cover, data, evidence, diagram, share card. The rules the record enforces:

- a **data** picture must be a reproducible raster of the locked ledger, never a screenshot and
  never a generated image;
- an **evidence** picture must be a real capture, never a render;
- a picture in a **cover** role may not carry a value list or a price table;
- one media entry is one delivered file — four requested pictures are four files,
  not one triptych.

## 8. What "done" means

A record is `READY` when every check passes. It is still not published. Read the
piece and its pictures together before pasting:

- [ ] the title states the subject, not the conclusion only
- [ ] the first paragraph gives a reason to keep reading
- [ ] every number in the text appears in the frozen facts
- [ ] every number in a picture appears in the same facts, with its unit
- [ ] the cover is a title and one promise, not a summary table
- [ ] every picture is the file that was reviewed (digest matches)
- [ ] ALT describes what the picture shows, without a URL
- [ ] counter-evidence is present and specific
- [ ] the action is something a reader can do this week
- [ ] no stale model version or superseded price survived an edit

## 9. Commands

```bash
# what the formats are, and what is confirmed about them
python scripts/x_longform.py projects/<slug> --formats

# the signed pre-copy research this delivery inherits
python scripts/preresearch.py init   --project <slug>
python scripts/preresearch.py check  --project <slug>
python scripts/preresearch.py approve --project <slug> \
    --reviewer <person> --opinion "<what you read>" --confirm

# scaffold, fill, grade, package
python scripts/x_longform.py projects/<slug> --new --id 20261212-001 \
    --format article --language en --mode source_analysis \
    --original-input notes/topic.md --declared-by <person>
python scripts/x_longform.py projects/<slug> --id 20261212-001 --check
python scripts/x_longform.py projects/<slug> --id 20261212-001 --package

# after a person posts it
python scripts/x_longform.py projects/<slug> --id 20261212-001 \
    --mark-published --url https://x.com/<handle>/status/<id>
```

`--check` prints two verdicts. The record verdict (`READY`, `MEDIA_MISSING`,
`DRAFT`, `BLOCKED`) grades the record itself. The **delivery** verdict
(`AWAITING_MANUAL_PUBLISH`, `AWAITING_RESEARCH`, `AWAITING_REVIEW`,
`AWAITING_MEDIA`, `BLOCKED`) is what a package must pass, and it is the one that
inherits the rest of the repository:

- signed pre-copy research (`00_preresearch/` + `receipts/precopy-research.json`)
  with a topic that matches this record — a stale or unrelated approval blocks;
- `facts.artifacts` present, and the ledger's quotes verified against those real
  source files, so a hand-written ledger with invented quotes cannot pass;
- the review's `copy_sha256` equal to the current digest of the prose and the
  picture set — edit a sentence or swap a picture and the review is no longer
  current.

`--package` writes `receipts/x-longform-package-<id>.json` with
`status: AWAITING_MANUAL_PUBLISH`, `production_ready: false` and
`publish_authorized: false`. `--mark-published` checks the URL's handle against
the account and enters a row in the private `templates/posts.csv` the metric
windows read; with no declared handle the row is
`reported_published_url_pending`, never `published`. There is no command here
that posts.

## 10. What this cannot tell you

- whether X will accept the length, the cover crop or the media count — only the
  editor can;
- whether the writing is good — the theses and review checks catch an unscored or
  unsupported piece, not a dull one;
- whether a picture is attractive — technical QC measures decodability and blank
  frames, not design;
- whether the piece performed — that needs a real URL and observed metrics at a
  recorded age.


### Local handoff from the reviewed record

The normal X queue lists pending Articles/Longer Posts and the next human gate.
Resume an unambiguous matching draft through the existing entry. An already
reported URL is not platform verification; use the sourced observation flow
when reporting actual timestamps or analytics, and leave unknown metrics blank.

The guarded package command writes a private JSON receipt plus a portable ZIP
containing only openable copy, reviewed media and the ALT/placement manifest.
The ZIP is a handoff, not an upload. Preserve spelling and source links in the
reviewed text. Do not publish, approve, or import from outside the authorized task.

Before joint review, freeze each source SHA and bind each quantitative line to
the actual source quote and its unit, denominator, currency and scope. For
data images, render from the frozen ledger with `x-frozen-facts-table/v1`
(`render_data_chart`) and retain the render input/value binding; the gate
replays pixels. An explicit byte-pinned, project-relative licensed font permits
non-ASCII rows. An earlier hand-built chart is a design reference, not a
proof of render: re-render it and repeat human review before delivery.
