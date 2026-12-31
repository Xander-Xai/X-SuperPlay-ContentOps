# Quality Standard

> Last verified: 2027-01-01 — #550 Round 1: motion engine selection is decoupled from account DNA (`engine_registry.py`, `shot_engine.py`, `scripts/engine_render.py`, unified receipts); the rest of this page is unchanged. (Issue #550 machine-benchmark absorption: `scripts/qc_video.py::color_metadata_check` flags full-range `pc`/`yuvj420p` as `WARN` and records BT.709 VUI triad completeness as `PASS`/`INFO`; PR #501 Manim hardening retained; human review and publication gates unchanged). (2027-01-01 re-check: later commits f57c54cf and de163f00 only removed residual retired Easel v0.2.1 paths, synced their tests, and recorded the Piper lock measurement; no facts on this page changed.)
> Last verified: 2026-12-28 (PR #491 preview receipt and avatar opt-out boundary hardening; quality standards unchanged).
> Last verified: 2026-12-27 — The convergence Draft records readability estimates on the same measured default caption lane as the authored sidecar authority. Default SRT hash and estimates are checked again on read; old bilingual receipts require regeneration. Long or dense captions trigger review advice rather than word deletion or fake single-row physical acceptance. Full authored Chinese/English tracks, summary role, reviewed final identity and differing intro/outro clock remain separate. Known preview-origin bytes may only enter distribution after a current named rights review; even then the proof gate refuses to substitute that origin for a real observation. These are offline contract and read-back checks, not listening, mobile platform acceptance or publishing approval.

[English](QUALITY-STANDARD.md) | [简体中文](QUALITY-STANDARD.zh-CN.md)

> Last verified: 2026-12-28 (synced past Remotion 4.0.551 pin #480; quality gates unchanged).
> Last verified: 2026-12-27. A canonical PASS now identifies the selected file bytes. A decodable file and a matching display ratio are technical checks, not an editorial, listening, or platform acceptance.
> Last verified: 2026-12-27 — synced with protected `main` @ `118ab6a2`: the fixed v0.3 native-tail mix verifies decoded native coverage exactly before ducking and tolerates at most one sidechain-compressor frame at ffmpeg EOF without padding; a short native bed still fails closed (#377/#438).
> Last verified: 2026-12-27 (Draft PR #377 stacked on #376, Refs #294). The fixed v0.3 adapter mixes declared narration, music and effects locally on top of the rendered native bed; only the sidechain key is padded and a short native bed fails closed.
> Last verified: 2026-12-27 (Issue #319/#442) — no quality bar lowered; compose/M5/packaging writes are transaction-locked and recover to the prior canonical video/receipts; failed post-processing blocks review promotion and successful replacement invalidates old byte-bound QC/review. Offline tests only.
> Last verified: 2026-12-27 (Issue #256 AC2–AC4 runtime safety, based on `main` @ `84d788a5`). No scoring change; M5 now fails closed in preflight before compose when required visual-QC runtimes (`qc_visual.py`, a versioned Huashu installation with `film_gate.py`) or the Easel runtime are missing. Synthetic fixtures only.
> Last verified: 2026-12-27 (main sync for PR #443: `main` @ `d631ab4e` includes #441 ASR egress/cost authorization and #442 compose lock/recovery alongside the #424 graphic visual-evidence re-cut). Offline only; live platform delivery remains `NOT_RUN`.
> Last verified: 2026-12-26 (Draft PR #376, Refs #294). Looped music is a declaration-specific technical gate, not a requirement that every video have audio.
> Last verified: 2026-12-26 (fix/306-qc-artifact-binding-governed, based on protected main @ 2f5d5987; Issue #306). Technical QC receipts bind the measured video SHA-256; unchanged bytes stay current, same-path replacement or legacy path-only receipts are stale, mutable input or a failed QC process cannot promote an old PASS, and fresh QC on current bytes restores validity. Human review and publication gates remain closed; assembler atomicity is separate (#319).
> Last verified: 2026-12-26 (#311 offline candidate). A forced shot receipt records current rendered bytes; cache reuse or an exit without fresh output does not count, and this is not human or engine-runtime acceptance.
> Last verified: 2026-12-26 — no new score item; MiniMax image QC now expects the requested canvas aspect instead of a fixed 9:16 (so landscape covers are not rejected), and the Windows `mmx.cmd` launcher is bypassed in favour of the Node entry script so prompts are not truncated by cmd.exe.
> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). No new scoring item: an unavailable narration detector is not evidence, and no detector can replace final human listening or approve a video.
> Last verified: 2026-12-26 (#294 Draft #375, based on `main` @ `224c2066`). Formal and asset video QC share one decoded picture-timeline check: the final frame must cover both ends of the displayed video span within 0.12 s, ignoring attached cover artwork; unverifiable timing fails closed, and formal QC writes its JSON report as UTF-8 on legacy consoles.
> Last verified: 2026-12-19 — a current technical QC result binds the measured video SHA-256. A same-name replacement or a legacy receipt without bytes requires a fresh check; this is not human approval.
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
| Resolution | 1080×1920 |
| Aspect ratio | 9:16 |
| Duration | 30–120 seconds by default; Future Intelligence 30–300 seconds (hard ceiling) |
| Video codec | H.264 |
| Audio codec | AAC |
| Audio present | non-silent (volumedetect) |
| Subtitles | burned in or subtitle stream |

### Picture coverage at the start and end
Formal video QC and asset QC share one hard check: read decoded presentation timestamps and the final frame's actual duration from the same display stream, exclude cover artwork and compare the resulting bounds with the media span. More than 0.12 seconds of missing picture at either end fails. This tolerance covers small export rounding/encoder padding, not missing scenes. Variable frame rate and actual timed holds may pass the coverage gate; freeze, subtitles, narrational clarity, design and author review remain separate. Without the final-frame duration only its PTS is proven; unverifiable timing cannot pass.

### Audio coverage for declared looping BGM
This check applies only when the current composition explicitly declares non-muted background music. The fixed Easel composer intends a loop to cover the timeline; compare the intermediate file's picture and actual audio stream boundaries, not container duration. Missing audio, unverifiable bounds, or more than 0.12 seconds of missing head/tail block before burning captions or replacing the previous final. No-BGM, narration-only and intentionally silent output require no such coverage. A passing span cannot verify the presence, loudness, style or human acceptance of the selected music.

The fixed v0.3 adapter separates native ducking and mixing only for explicitly timed shots with native sound, narration and non-muted music or a sound effect. Easel still renders the picture and native bed. The local adapter checks the ducked source sample count, mixes the declared tracks at their existing gains and cue times, then rechecks the final stream span before installing it atomically (including after subtitle burn). No padding is applied to the final mixed output. For effects-only mixes see the neutral `audio_mix.timeline` receipt; it does not imply music. Existing no-track/voice-only routes are unchanged. This guard does not change narration-to-shot alignment, verify audible content, or approve publication.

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

This revision keeps the frame aspect ratio during QC, requires current early/mid/late shot samples, and reports estimated caption reading pressure. SRT prefers one sufficiently large line but preserves necessary wraps. No sampling or timing result approves aesthetics, listening, native platform presentation or publication.
