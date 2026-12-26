# Quality Standard

[English](QUALITY-STANDARD.md) | [简体中文](QUALITY-STANDARD.zh-CN.md)

> Last verified: 2026-12-26. Video QC checks the exact display ratio from coded dimensions, sample aspect ratio and rotation. Missing dimensions or conflicting rotation metadata fail the check.
> Last verified: 2026-12-25. A canonical PASS now identifies the selected file bytes. A decodable file and a matching display ratio are technical checks, not an editorial, listening, or platform acceptance.
> Last verified: 2026-12-13 — no new score item; a failed or unknown paid request can no longer be silently re-created, and success is recorded only with a durable artifact (native T2A) or an intact task reference (H3).
> Last verified: 2026-12-12 (integration branch) — added no new quality score item; three hard gate behaviours were tightened: a human-rejected derived asset is `REJECTED` before the derived short-circuit, media type is verified from the file (image sniff / ffprobe) so a mislabeled file cannot pass, and each evidence beat writes its own receipt.
> Last verified: 2026-12-11 (P0 security branch) — added no new quality criterion; duplicate-billing prevention (P0-07) and approved-only Bundle consumption (V7) are hard production gates, not score items.
> Last verified: 2026-12-09 — #215 accepted: Future Intelligence per-video 30–300 s with a measured 300 s hard ceiling.
> Last reviewed: 2026-11-17 against `scripts/qc_video.py`, `scripts/qc_visual.py`
> and the media QC canonicalization in `src/contentops/media/`.

> Video, content, fact, visual, and audio quality gates.

## Technical (automated)

| Check | Requirement |
|---|---|
| File exists | final.mp4 present, > 100KB |
| ffprobe parses | valid container |
| Resolution | 1080×1920 default; 1920×1080 for an explicitly declared native Bilibili landscape cut |
| Aspect ratio | actual 9:16 or the explicitly selected native 16:9 target; an arbitrary crop or blurred carrier is not native |
| Duration | 30–120 seconds by default; Future Intelligence 30–300 seconds (hard ceiling) |
| Video codec | H.264 |
| Audio codec | AAC |
| Audio present | non-silent (volumedetect) |
| Subtitles | burned in or subtitle stream |

The video-chain candidate (#423) uses one project-level OS lock for
production and both QC entry points. M5 grades the current output in-process
and compares the returned verdict with its freshly written receipt. A
standalone regrade on a project holding production or human-review receipts
writes separate diagnostic evidence under `work/video-transactions/quality/`
and cannot silently replace those receipts. Concurrent runs refuse, and an
interrupted production must recover before either QC CLI can write again.

Contact sheets are built from newly extracted frames and decoded before
replacement, preserving the selected canvas proportions. Individual shot
images are kept per attempt rather than overwriting older review materials.
Missing shot samples or a missing current sheet do not constitute a visual pass.
A fresh diagnostic FAIL is reported as FAIL, not as an old PASS. Actual
narration, audio balance, visual quality and platform display still require the
corresponding real media and human acceptance; synthetic silent diagnostics
do not satisfy those gates.

## Content (automated + human)

- 3-second hook with result/conclusion
- Result-first structure
- No long empty introductions
- Visual change every 3–8 seconds
- Key claims have visual evidence
- Clear conclusion at end

## Factual (automated + human)

- Claims traceable to evidence
- Version numbers correct
- No fabricated test results
- No private info leaked
- No unauthorized material

## Visual (human)

- Subtitles in safe zone
- Font large enough
- Text not overflowing
- Screenshots readable
- No severe blur or stretch
- AI visuals not deformed
- Transitions not excessive
- Visual style consistent

## Audio (human)

- No clipping/popping
- No abnormal silence
- Loudness reasonable
- Narration understandable
- Sentence breaks natural
- Technical terms acceptable
- Background doesn't drown narration

## Test-Only Video Duration Policy

**This governs development, research, smoke and regression video requests only.
It has no authority over production shot duration.** Production shots are
constrained by narrative and the North Star, not by this rule.

Video is the most expensive modality in the MiniMax M Plan Explore subscription:
one 4 s 768P H3 job consumed **7 percentage points of the weekly window**, and
video counts only against that weekly window. A careless 10 s "quick check"
therefore costs more than the shortest legal check.

```yaml
TEST_VIDEO_DURATION_POLICY:
  preferred_seconds: [1, 3]
  effective_duration:
    if provider_min <= 3: shortest supported duration in 1-3s
    else:                 provider_min
  never: send an unsupported 1s / 2s / 3s request just because it is cheaper
  longer_than_minimum_requires:
    - test_objective
    - why_minimum_is_insufficient
    - quota_budget
  production_duration: NOT_CONSTRAINED_BY_THIS_POLICY
```

Verified provider output-duration ranges, re-checked 2026-10-04 against the
current public API schema, the official CLI help and the real M2.0 receipt:

| Model | Range | Kind | Effective test duration |
|---|---|---|---|
| `MiniMax-H3` | 4-15 | integer enum | **4 s** |
| `MiniMax-H3-Max` | 5-15 | integer enum | **5 s** |

Resolution does not change the range (`768P` and `2K` both accept 4-15 for H3).
Reference *input* clips are a separate constraint: 2-15 s each, 15 s total.

Implementation and tests: `src/contentops/media/test_duration_policy.py`, covered
by `tests/test_minimax_speech.py`. No provider request is made in CI.

> "Tests use 4 s" means the **shortest legal test** for this provider. It does
> **not** mean a production video may only be 4 s long.

## Evidence-First Policy

- Real **visible seconds** ≥ 70% of the rendered file (`real_source_duration_ratio`,
  automated in `qc_video.py`; overlapping intervals count once, and diagrams,
  cards, generated visuals and motion renders do not count)
- The legacy shot-count ratio (`real_source_ratio`) is kept as a diagnostic only
- An unknown `source_type` counts as non-real; a missing duration, source or
  rights record is `BLOCKED`, never silently excluded from the denominator
- AI-generated visuals must not be the majority
- Each shot carries `source_type` and `source` provenance

## Human Review (100-point scorecard)

| Dimension | Points |
|---|---|
| Hook | 15 |
| Information density | 15 |
| Evidence quality | 15 |
| Voice naturalness | 15 |
| Visual quality | 15 |
| Pacing | 10 |
| Platform fit | 10 |
| Trustworthiness | 5 |

≥ 80 and no hard fails → PRODUCTION_READY

### Hard Fails

- Obvious factual error
- Voice severely mechanical/unintelligible
- AI video severely deformed
- Screenshots completely unreadable
- Subtitles misaligned
- Sensitive data leaked
- Unauthorized material
- Key claim without evidence


## Generated Image Quality (M3, Issue #20)

A generated image may support a video. It may never evidence one.

| Requirement | Rule | Enforced in |
|---|---|---|
| Container known | PNG, JPEG or WEBP, decided from magic bytes | `image_container.py` |
| Requested vs actual both recorded | `requested_extension` and `detected_container` | `minimax_image.py` |
| Provider bytes preserved | rename only, never transcode | `minimax_image.py` |
| Dimensions valid | `[512, 2048]`, multiples of 8, checked locally | `image_fingerprint.py` |
| Billing proven | subscription, all four paid balances zero, 5h and weekly above zero | `billing_guard.py` |
| Credential bound | gate and child use one key | `credentials.py` |
| Decodable and non-uniform | luminance stddev and span floors | `image_qc.py` |
| Aspect ratio | within tolerance, not exact equality | `image_qc.py` |
| Not evidence | generated assets refused every claim-bearing role | `image_contract.py` |

**Technical QC never approves on taste.** `approved` means technically sound. It
does not mean beautiful, on-brand or publishable. Those are human judgements, and
an automated gate that reports "publishable" teaches the pipeline to trust itself.

**A blank or near-uniform image fails.** A solid fill decodes cleanly and looks
real to every naive check, so it is caught by pixel statistics rather than by the
file being unreadable.

**Critical text is not asked of the model.** A model asked for "a benchmark
chart" invents one, and invented glyphs read as data. Critical text is a
deterministic overlay applied later. `text_contamination_suspected` is an honest
suspicion signal from edge-density measurements, never a verdict.

### Hard Fail: support-only asset used as evidence

Evidence-capable kinds, and only these:

| Kind | |
|---|---|
| `REAL` | a real recording, photograph or capture |
| `SCREENSHOT` | a real screen capture |
| `SCREEN_RECORDING` | a real screen recording |

Support-only kinds:

| Kind | May | May never |
|---|---|---|
| `DIAGRAM` | explain architecture, flow, relationship, concept, sequence | witness a benchmark, test result, analytics metric, customer outcome, UI state, source-code fact or production behaviour |
| `GENERATED_IMAGE` | hook, cover, concept, metaphor, background, transition | carry any claim |
| `GENERATED_VIDEO` | hook, hero, concept, transition, impossible-to-record shot | carry any claim |

A diagram is a legitimate asset. It **explains**; it does not **prove**. When one
illustrates a claim, the real source behind it stays traceable separately through
`claim_refs`.

Registering any of them as `EVIDENCE`, `CLAIM_SOURCE`, `BENCHMARK_PROOF`,
`TEST_RESULT`, `ANALYTICS_PROOF`, `UI_SCREENSHOT`, `CUSTOMER_PROOF` or
`SOURCE_CODE_PROOF` raises `GeneratedAssetEvidenceError`, **even when the caller
passes `evidence_capable=True`**. Generated assets also require
`evidence_capable=False` and a `receipt_ref`.

Generated-ness is **intrinsic provenance**, derived from kind and never
overridable:

| Intrinsic (from `kind`) | | Usage (caller, within limits) | |
|---|---|---|---|
| `generated` | **never overridable** | `evidence_use` | overridable |
| | | `evidence_capable` | **down only** |

```
GENERATEDNESS IS DERIVED FROM KIND AND CANNOT BE OVERRIDDEN
CALLER MAY REDUCE CAPABILITY
CALLER MAY NEVER ESCALATE CAPABILITY
```

`GENERATED_IMAGE` and `GENERATED_VIDEO` are always generated. `REAL`,
`SCREENSHOT`, `SCREEN_RECORDING` and `DIAGRAM` never are. A conflicting
caller-supplied value is **refused, not normalised**, because the conflict means
bad caller logic, a bad migration, or an attempt to bypass provenance.

Capability and provenance are independent. A real capture used decoratively is
legal. Promoting a diagram into proof is not. Labelling a real capture as
model-generated is not either.

This is a domain error at the single point an asset enters the system, not a note
in a document that a prompt can ignore.
## Converged Asset Gate (M4.5, Issue #27)

One vocabulary for every modality, so composition and final QC can ask one
question and get one answer.

| State | Meaning |
|---|---|
| `BLOCKED` | validation or technical QC failed |
| `DEGRADED_FALLBACK` | technically fine; a declared substitute was used |
| `PENDING_HUMAN_REVIEW` | technically fine; awaiting a person |
| `PRODUCTION_READY` | technically fine **and** a person approved it |
| `REJECTED` | a person looked at it and refused it |

### Technical PASS is not approval

These are claims about different things. A file can decode perfectly and still be
a shot nobody would publish; it can also be beautiful and be wrong about its own
dimensions. Collapsing them is how a pipeline comes to believe it cleared its own
work.

Two rules enforce the separation, and both are tested:

- the gate cannot reach `PRODUCTION_READY` without a **recorded** human decision
- the **validator** refuses a receipt claiming `production_ready: true` while
  `human_review` is still `PENDING_FOUNDER_REVIEW`

No automated check synthesises a Founder score, and none infers approval from
quality. Generated image, generated video and diagrams are additionally
`never_evidence_capable`, so they cannot carry a claim even if a reviewer were
asked to.

### Usable is not the same as placed

`usable_assets()` is an **inventory**: it answers "may this asset appear". It may hold
several assets for one placement, because an AudioPolicy transform keeps its source
alongside the derived asset — that is correct, and both stay in the manifest as
provenance.

`active_visual_assets()` is the **timeline**: exactly one asset per placement, each
with a recorded `selection_reason` and the `superseded_asset_ids` it displaced.

Composition reads the timeline. Iterating the inventory is how a single placement
ended up on the timeline twice, playing the pre-transform native audio underneath the
narration REPLACE was meant to guarantee would be the only track. Each active shot's
audio outcome is stated as an `audio_postcondition`, so it is checkable rather than
inferred.

### Generated provenance is not downgradable

A transform changes bytes; it does not change what the content is. A `GENERATED_*`
asset stays `generated: true` whether or not it was derived, and
`MediaAssetEnvelope` refuses to be **constructed** with a generated kind and
`generated=False` — in both directions. `derived_from` is how derivation is recorded.

### A committed artifact contains no machine path

Manifest and receipt paths are logical (`project://`, `repo://`) and resolved at the
point of use. An absolute path is refused, not written: one committed manifest
carried eight `D:\Projects\...` paths, which made its fingerprint specific to one
checkout root.

### Fallback is visible and never self-approving

A declared fallback names what was **requested**, what was **used** and **why**, and
sets `degraded: true`. An unnamed substitute is refused at validation. A fallback
reaches `DEGRADED_FALLBACK`, which is usable in composition but never becomes
production-ready on its own.

### Gate state does not equal registry state

The gate admits or excludes an asset from **composition**. The registry records
**what the asset is**. They must agree — `BUILDING` and `PENDING_HUMAN_REVIEW` in
the registry, but `BLOCKED` at the gate, would mean composition and provenance
disagree about the same file.

#215: Future Intelligence per-video range 30–300s; default planning target 90s, measured over 300s hard FAIL. Other accounts, recording and approval boundaries unchanged. Historical receipts are not rewritten.

### Decoded timeline checks (video delivery)
A selected primary display stream (never an attached cover) must have decoded frame timestamps covering the media's actual head and end. The 0.12 s tolerance is for ordinary frame/export rounding, not a missing tail. A container duration or successful decode alone is not proof. For an explicitly non-muted looping music bed, or an explicit native-shot/voice/effect mix with a full native bed, the staged final must also have timed decoded audio frames through the picture interval. Deliberate silence and short narration without a declared bed do not invoke that audio-span gate. These checks run before the atomic replacement of a previous video, including after subtitle burn, and are repeated from actual selected bytes when packaging. Unknown spans block. The pinned renderer is unchanged; native-bed mixing consumes existing declared rights-cleared sources only. Span checks cannot establish intelligible pronunciation, appropriate music, subtitle readability or aesthetic quality.

**Current-attempt identity.** A complete historical video is not proof of a new render. The Easel adapter allocates a fresh exclusive staging directory for each invocation, refuses exit-zero without a newly created regular file, binds the effective plan and actual used inputs by SHA-256, and checks that both the staged video and input hashes are unchanged at atomic promotion. The existing M5 compose receipt also requires the promoted current file and current storyboard hashes. It does not yet certify the whole concurrent project transaction or independent platform variants.

**Production transaction and final identity.** Formal production, direct M5/ordinary composition and local delivery commands now cooperate on one nonblocking project lock (reuse the existing OS-lock primitive). The local ignored work/video-transactions journal snapshots the previous canonical final, QC/visual artifacts and human/production receipts; failed or interrupted attempts retain their changed artifacts and restore the previous edition before the next writer. A first failed production with no prior receipt keeps the explicitly blocked, non-rendered receipt. Bookends are currently portrait-only: an explicitly horizontal native target blocks before provider work; no silent opt-out. The selected postprocessed output, exact main body and intro/outro digests, technical/visual evidence and pending human-review receipt must agree. Fresh QC requires an actual child result matching the stored report and selected bytes, not exit-zero alone. This proves identity and local recovery, not listening or content quality. External writers and machine power-loss durability are not covered by this cooperative lock.


The current technical report, visual gate, contact sheet, selected postprocessed media and all eight human-review scores are one approval predicate. A named reviewer, a timezone-aware review, total >=80, explicit no hard fail and APPROVED decision/state are required; the pending template is never approved. The exact QC, contact-sheet, current source/Bundle/copy and final video hashes are bound; changes revoke current handoff. Standalone QC is now cooperative and diagnostic grading cannot overwrite canonical evidence. Local package approval is not a public-publishing grant.


### Visual-semantic review (same scorecard, no new metric)
A diagram is judged by whether its motion communicates a true relation, not
the presence of animation. Verify the actual current decoded frame, including
math signs and sub/superscripts; a formula renderer can silently omit a radical
even when its process exits zero. Use repeated native-size/phone-size frames
at teaching beats and transitions. Check the visible source identities, actual
contributions and intermediate states, and how long important text remains
readable. A moving table without a new fact is not quality evidence. Retain
tool warnings and obtain cold review; silent visual treatments remain outside
human voice, bilingual subtitle sync and platform acceptance. The existing
100-point scorecard and publication boundary remain unchanged.

HyperFrames local imported motion: native size, silent real frames, source/claim and shot identity, full decode and measured planned duration are technical prerequisites. The clip is illustrative, not evidence, and still pending human review.


**Draft #423 cue policy.** New Bundle/platform-slot projects require an explicit per-cue pronunciation plan and reviewed bilingual combined captions, or a concrete one-language exception. The strict subtitle path rejects dropped/reordered cues, nonfinite/overlapping/out-of-range intervals, centisecond collapse, actual text wrapping and font shrinking. Exact scoped reading overrides require the current local audio, script, timings, and named time-bound listening evidence; no ASR output or provider key can substitute. Default online ASR is stopped. Offline text/SRT results are not human hearing, acoustic correction, mobile legibility or publish approval.


**Explicit A/B-roll (Draft #423).** The same reviewed semantic cue and visual plan must survive the bridge, asset-role/claim binding, SOURCE/ANIMATE selection, actual decoded source coverage, storyboard and current handoff. Only actual evidence may be a proof shot; unrelated stock stays supplementary. The native silent fixture demonstrates selection/order/timeline only, not auditory quality, native source audio or a published work.

**Recording derivatives (AB05, Draft #423).** A raw intake is retained for
private provenance only. A selected recording must be the actual reviewed
silent physical crop/time/redaction of its immutable source (exact
frame composition measured and verified), with current account and claim,
and a separate named full-clip privacy and rights confirmation. Unregistered
raw aliases, stale review or mismatched frame/timing evidence fail closed.
No automatic publishing or actual creator-approval claim from fixtures.


**Reviewed stock B-roll (AB06, Draft #423).** The actual local silent image/video, official source provenance, current named rights evidence, meaningful supplementary placement and exact native display/time window are bound before admission and again at composition/handoff. Stock cannot support factual proof/demo or replace the primary visual. Reject orphan aliases, wrong media type, stale review, unintended reuse, reordered/shifted cue, and an actual composer duration greater than the reviewed window. Unused pending inventory is not current film input. Silent geometric fixtures and synthetic receipts are program tests, never actual provider rights or creator/publishing quality.

### AB07 — current video only (Draft #423) / 当前正式视频门

Current account video requires the actual authorized local narration from the signed source, current offline detector evidence and the exact final video's named human listening. No ASR output approves voice naturalness or pronunciation. Single decoded non-silent final audio track and full timeline coverage are hard gates; no native A-roll sound is claimed. Actual typed A/B placements must retain the account's `dna_role`; 1024 requires verified reviewed physical recording derivatives for ≥70% of actual picture time, not just screenshot shares. Real visual frame sampling uses the DNA max static hold (1024 10 s / Future Intelligence 14 s), with measured uncertainty. Default ±8 pp role mix departures are recorded for specific human editorial review against current QC, not a forced universal style. These are existing-account quality constraints, not a new numerical aesthetics score. Actual human work, runtime and platform evidence remain pending. See [专项 SPEC](SPEC-VIDEO-AROLL-BROLL.md).
