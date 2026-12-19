# Content forms, image roles and the image-provider gate

> For choosing what shape a piece takes, what its pictures are for, and who makes
> the pictures. Long-form writing itself lives in
> [the copywriter's long-form reference](../../x-high-engagement-copywriter/references/long-form-writing.md).
> This page is the operating map, not a second editorial gate.

Last reviewed: 2026-12-20

## 1. Keep the dimensions apart

These nine things are routinely collapsed into the word "format", and collapsing
them is how a content decision turns into a schema change:

| Dimension | Examples | Not to be confused with |
|---|---|---|
| Market topic | AI tooling, work, culture | the editorial mode |
| Editorial mode | `workflow_artifact`, `source_analysis`, `general_interest` | the native form |
| Content theme | pricing, model selection, a tutorial | the topic's market |
| Native form | Short Post, Thread, Longer Post, Article | media type |
| Media type | single image, multi-image, GIF, video | the form |
| Language | `zh`, `en` | the account (one bilingual account) |
| Discovery source | `HOTSPOT_DISCOVERY`, `USER_TOPIC` | the experiment variable |
| Experiment variable | exactly one per post | everything above |
| Visual production | deterministic render, real capture, generated, licensed | the image role |

A **series** is an organising mechanism, not a native platform format. A **Quote
Post** and a **Reply** are interaction semantics, not media types. Mixing these
is what produces a request like "make it an image post" when the person meant
"answer this with a quote".

## 2. Native forms and operating priority

| Priority | Forms | Why |
|---|---|---|
| P0 keep and improve | Short text post, single-image post, high-value reply, quote post, Longer Post, Article | the forms this account already intends to produce |
| P1 low-cost exploration | Thread, multi-image knowledge card, Poll, GIF, real screen-recording short video, series | cheap to try, useful signal |
| P2 later, on real demand | long video, Spaces, Community | larger production cost, unclear payoff here |
| P3 only with outcome evidence | live video, subscriber-only content | needs a proven audience first |

These are not a daily quota. The cadence in the account DNA stays authoritative
and every number in it is Owner-adjustable.

## 3. One research asset, several honest forms

An approved research asset can be derived into a short post (one finding), a
Longer Post (one developed judgement), an Article (the systematic version), a
Thread (a step-by-step), a data card (one comparison), a Poll (a real question
worth asking), a GIF or short clip (a real usage moment), a quote post (an
independent addition to someone else's thread) and a reply (a real answer to a
real question).

The rule that keeps this from becoming content spam: **each form must deliver
independent value**. Mechanical re-writes of the same sentences into four shapes
are one piece published four times. Not every research asset earns more than one
form, and most earn exactly one.

## 4. Five image roles

| Role | Job | How it is produced |
|---|---|---|
| Cover | subject, reason to open, visual identity | generated or designed visual + deterministic title layout |
| Data | prices, benchmarks, statistics, exact comparison | deterministic HTML/CSS → PNG (charts, tables) |
| Evidence | a real product screen, code output, measured result | real screenshot or screen recording |
| Diagram | mechanism, flow, architecture, relationship | Mermaid / SVG / HTML rendered to PNG |
| Share card | one portable idea worth reposting alone | deterministic layout, optional illustration |

Two rules the record enforces in code:

- a **data** picture may not be a generated image and may not be a screenshot;
- an **evidence** picture may not be a render.

Generated imagery may carry background, subject and illustration. It may not carry
a price table, a benchmark axis, an architecture diagram's node labels, or
anything a reader would read as measured.

Real captures in a published piece must say what they are a capture of. A
generated image must never be passed off as a product screen, a test result or a
benchmark.

## 5. Cover rules

A cover carries, at most:

- one main line;
- one short promise or subtitle;
- one dominant visual subject;
- optionally a date or series marker.

A cover is not a research summary. A price table on the cover is refused by the
record (`COVER_IS_DATA`), and a subtitle that runs past one line is refused as
`COVER_TOO_BUSY` — because at feed size that text is texture, not information.

Example hierarchy (illustration only, not a template):

```
GPT-6.3 Astra
Latest models and what they cost
Membership · API pricing · model choice
```

## 6. Sizes

| Use | Candidate |
|---|---|
| X Article cover | 1500×600 (5:2) |
| Standard horizontal card | 1600×900 (16:9) — the documented repository standard |
| Article inline picture | 1600×900 or 1200×1500 |
| Standalone share card | 1600×900 |
| Vertical video | 1080×1920 |
| Horizontal technical demo | 1920×1080 |

Only 1600×900 is a documented repository rule. The rest are design candidates.
The Articles editor's real crop and mobile safe area have not been confirmed here,
so a record names its own exact canvas and a person checks it in the editor.

## 7. Visual direction and the negative constraints we actually learned

The record's `cover_copy` and each media entry's `negative_constraints` are where
these live. They are content rules, not a global palette:

- avoid large green fields, fluorescent green, green neon gradients and green
  tech panels;
- avoid heavy glow borders and over-complicated "tech card" chrome;
- avoid dense layouts with small type;
- avoid using one tech template for every subject.

A starting palette used on the last real pass — deep navy `#18253A`, warm off-white
`#F7F5F0`, warm orange `#D97732`, slate blue `#647FA5` — is a starting point, not
a brand mandate. Identity comes from type, composition, information hierarchy and
consistency, not from every picture sharing one colour.

Owner-specific preferences belong in the private preference record, not in this
public file. What is safe to state here is the general direction: fewer effects,
more legible hierarchy.

## 8. The image-provider gate

Any task that needs a **generative** picture must pass one door. The coding agent
asks; it never chooses.

Before asking, run the free probe. Declare a native host tool **only** when this
session really exposes one; an installed Skill is not a callable tool, so leaving
`--host-tool` out makes Codex ImageGen report `UNAVAILABLE`, which is the honest
answer:

```bash
python scripts/image_task.py projects/<slug> --task <task-id> --probe
python scripts/image_task.py projects/<slug> --task <task-id> --probe \
    --host-tool codex_imagegen        # only if the host truly exposes it
```

Then ask, in one message, with the real probe result:

> This task needs N generated pictures. The data charts will be deterministic
> HTML → PNG and cost no generation quota. Which channel should this batch use?
>
> **A. Codex native ImageGen** — uses the current ChatGPT subscription.
> Availability here: `<probe result>`. No paid API is called.
> **B. MiniMax** — the existing provider. Availability: `<probe result>`.
> Cost: `UNKNOWN` / stated. Needs this task's approval.
> **C. ChatGPT web, by hand** — you generate, the agent supplies the full prompt
> pack and imports the files back into this task.
> **D. No generative images** — deterministic layout, real captures or licensed
> assets. No generation quota is spent.

`UNKNOWN` is the honest cost when the plan exposes no per-image price. It is
never written as `0` and never converted into a cash estimate.

### Rules the gate enforces in code

- no recorded choice → no generation, whatever the default configuration says;
- an approval names one `task_id` and the content of that task; editing the
  prompts or the picture list cancels the choice;
- a code-implementation approval and an approved copy are not image approvals;
- the provider cannot be switched at retry time without a new answer;
- unavailable provider → refusal plus the choice list, never a fallback to
  MiniMax and never a fallback to a paid `OPENAI_API_KEY` call;
- picture count and round budget are bounded by the recorded answer
  (default two rounds);
- a deterministic data chart does not trigger this gate at all.

### One execution path

There is exactly one way a recorded choice becomes a provider call:

```bash
python scripts/image_task.py projects/<slug> --task <task-id> --execute
```

`scripts/generate_image.py --project <slug> --task <task-id>` is the same path
with a MiniMax-shaped front end; it refuses a bare `--prompt`, because a prompt
is not an owner's answer. `--health` is the only ungated mode and it generates
nothing.

At dispatch the round is written to disk before the provider is constructed, so
a crash cannot quietly refund it. A failure that provably never created a
provider task is the only case that refunds. Two runs of the same task cannot
overlap: an `O_EXCL` lease refuses the second. A timeout or interrupt after
dispatch leaves `UNKNOWN_OUTCOME`, and only a named person can clear it with
`--resolve-unknown --decision ACCEPT_MISSING|CONFIRM_DELIVERED --note ... --authorized-by ...`.
A hard cash budget against a provider whose price is unobservable is refused.
`--acknowledge-unknown-cost` records awareness only, never overrides the cap.
`CONFIRM_DELIVERED` additionally needs the reserved `--image`, the actual
`--file` inside the attempt work area and its `--sha256`; a note cannot count
an absent or unreadable result, and reconciliation does not call a provider
or refund the reserved round.

### Recording the choice

```bash
python scripts/image_task.py projects/<slug> --task <task-id> --select \
    --provider chatgpt_web_manual --images 3 \
    --authorized-by "<person>" --at <ISO-8601> --scope "article 20261212-001"
```

`--authorized-by` is a person's name. An assistant name is refused, because the
answer is the owner's.

One batch approval can cover one article's cover and two inline pictures. It does
not cover a fourth picture, a different provider or an extra round.

## 9. The manual ChatGPT-web path, end to end

1. `--handoff` writes the task: prompt, negative constraints, aspect, exact size,
   references, import directory, status `AWAITING_HUMAN_GENERATION`.
2. The person generates each picture in the ChatGPT web app on their own
   subscription and saves it into the task's import directory.
3. `--import --image <id> --file <path>` attaches the file to **that slot of that
   task**: digest, container, dimensions, technical QC.
4. `--status` shows which slots are still waiting. The coding session keeps its
   context; the task is resumed, not restarted.

The import refuses a file outside the task directory, refuses a second file for a
slot that already has one, refuses identical bytes claiming two slots, and refuses
a non-image. Every imported file stays `generated: true`,
`evidence_capable: false`, `production_ready: false`,
`human_review: PENDING_FOUNDER_REVIEW` — a technical pass is not a visual
approval.

There is no browser automation, no session cookie, no internal endpoint and no
OAuth token reuse anywhere in this path.

## 10. Cost and rework

Track, in the existing private records rather than a new ledger:

- provider and channel (MiniMax / Codex native / manual / deterministic);
- generation attempts, successful generations, final accepted pictures;
- rework count and founder minutes;
- extra cash cost, and separately, known subscription allowance consumed;
- failure and stop reasons.

Two useful ratios, and what they do not mean:

```
effective picture cost = production cost ÷ accepted pictures
effective content cost = production cost ÷ pieces meeting acceptance
```

A subscription monthly fee, an extra cash charge and consumed allowance are
different things. Record them separately and do not invent a precise conversion
between them.

If a generated picture only needs a different title, number or crop, fix it with
deterministic layout instead of spending another generation round.

## 11. A 14-day exploration, if it is run

Replace part of the existing daily work; do not add to it.

- keep the short-post and high-value interaction baseline;
- 2 genuinely useful long pieces;
- 1 multi-image knowledge card set;
- 1 Thread using the existing capability;
- 1 Poll only if there is a real question worth asking;
- 1 GIF or short clip only if real footage exists;
- observe at the existing T+24H, T+72H and T+7D windows.

No quantity is mandatory. A skipped form is a valid observation.

## 12. What to observe per form

| Form | Observable |
|---|---|
| Short post | impressions, qualified replies, profile visits |
| Longer Post | qualified replies, saves/bookmarks if visible, reposts |
| Article | whatever the platform actually exposes, plus saves and discussion |
| Thread | first post and later posts at the same age window |
| Image post | saves, reposts, real media interaction |
| Poll | participants, feedback, follow-up questions |
| GIF / video | native plays and completion-related measures where exposed |
| Spaces | attendees and follow-up |
| every form | founder minutes, cash cost, allowance consumed, failures, rework |

A missing metric stays missing. Ordinary impressions are not qualified
impressions, an account's net follows cannot be attributed to one post, and a Poll
does not prove paid demand. A small sample is an observation, not a causal result.


### Shared image receipt handoff

Select only a provider compatible with the requested canvas. The existing
MiniMax adapter enforces its dimension bounds and multiples of eight without
rounding; technical QC uses the approved request's aspect, not an assumed
portrait crop. Exact 1500×600 or 1600×900 X artwork can use deterministic
rendering or an eligible manual provider instead. A passing fake-provider test
does not prove your installed client or subscription can make those images.

Use the same task/slot binding from the existing image task receipts in X
articles, non-X graphics and VIDEO assets. The local receipts recognize known
byte-identical moved copies; unproven third-party or derivative files still
need their proper provenance and rights. If reservation stops halfway, resume
under the same authorization instead of requesting a new round. An outcome of
unknown status requires an operator's existing-file proof (slot, hash,
dimensions and decode), or an explicit missing result; never blindly retry.


## 13. 2026-12-20 补充证据对现有决策的影响

外部证据登记见 [实践证据补充](creator-practice-research-2026-12-10.md#2026-12-20-补充核查仅补影响现有运营决策的规则与研究)（E12–E16）。本节只把已读到的事实接回现有决策，不改变 §2 优先级、§11 启动约束、单变量或停止条件：

- **账号权益先核对**：X API 媒体限额跟随登录用户的 Premium/verified 身份（E12）；Articles 官方帮助页本次 403、资格未复核（E15）。规划 GIF、视频或 Articles 发布前，以实际账号与编辑器能力为准，不假定权益可用。
- **图片规格**：确定性 1600×900 PNG 保持 5 MB 以内（E12 的 Post 图片上限；Articles 封面/内图规格仍待编辑器实机确认）。
- **形式优先级不变**：观察数据中 X 文字/图片中位互动高于视频与链接帖，但为 Buffer 样本的中位数且非因果（E13）；保持 text-first 与 P0 文字/单图优先，不假定视频带来更高触达，也不据此增设发帖配额。
- **节奏与时段不变**：不设黄金时段、不增加发帖量；时段仍是可选单变量（E14）。回复真实评论保持人工（E13 仅相关性）。
