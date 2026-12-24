# ASR Backcheck

> Last verified: 2026-12-25, Draft #423 (not main). Reuses the offline-default
> protection of unmerged #332; only injected test transcripts and protocol
> transports have been exercised in this candidate. Real ASR, voice listening
> and account publishing have not run.

> A detector, never a judge. It can report a problem; it can never approve a video.

## What it does

`scripts/m5_production.py::stage_asr_backcheck` transcribes the narration track and
compares the transcript against the **spoken** script with a multiset coverage
measure (`src/contentops/media/asr_backcheck.py`). It exists to catch failures that
are objectively wrong — dropped words, repeated words, mangled numbers, flattened
proper nouns, split technical vocabulary.

It deliberately does not judge naturalness, emotion, pacing or publishability. A
transcript that reads perfectly can accompany audio nobody wants to publish; that
stays human review.

The comparison target is the narration text, never the on-screen subtitle text.
The pronunciation lexicon rewrites how a token is spoken, so a subtitle-shaped
expectation would report a false problem on a correct reading.

## Offline default and authorization

The public SiliconFlow adapter and the default M5 stage refuse online
transcription before credential lookup, reading any external endpoint or sending
audio. A key in the environment, an approved script, a TTS budget and human
listening are **not** independent permission to transfer the creator's audio
or incur ASR charges. The gate returns `SKIPPED`, `network_called: false`,
`manual_listening_required: true`. It does not manufacture a transcript.
Account-bound production is `ONLINE_ASR_BLOCKED` before any new media/provider
work. A historical unbound diagnostic can retain its skip evidence without
claiming a publishable result.

A future actual local detector or per-purpose, processor, exact-audio and
cost-authorized service needs independent acceptance. `transcriber=` on an
in-process test is an injection seam, not a user CLI permission. The preserved
protocol helper is exercised only by a fake opener. No live request or retry is
authorized by this change. The following historic model and request notes
describe previous research only; no current capability, price or eligibility
is implied.

## Historic model comparison

`XingChenAGI/XingChenASR-V3.2`, on the free tier. The reasoning, and what is still
unproven:

| Candidate | Verdict | Why |
|---|---|---|
| `XingChenAGI/XingChenASR-V3.2` | **selected** | free; no speaker labels; best mixed-language technical-term recall of the free set |
| `XingChenAGI/XingChenASR-V3.2-Ultra` | rejected | same accuracy on short mixed-language audio at roughly 6x the latency; its dialect/long-meeting strengths do not apply to single-speaker TTS narration |
| `XingChenAGI/XingChenASR-Diarize-V3.0` | rejected | speaker labels enter the transcript and manufacture phantom coverage gaps |
| `XingChenAGI/XingChenGSR-V1.0` | rejected | thinnest published documentation and community evidence of the set |
| `FunAudioLLM/CosyVoice2-0.5B` | rejected | text-to-speech, not recognition |
| `FunAudioLLM/SenseVoiceSmall` | rejected as primary | fuses English terms (`GitHub` → `gitthub`), which is the exact failure mode this detector reports |
| `Qwen/Qwen3-ASR-1.7B` | comparison baseline only | most accurate in third-party short-audio testing, but metered (~CNY 0.79/hour) and would add a billing gate to a detector |

Evidence level: the ranking above rests on one third-party short-utterance
comparison, not on this repository's own measurements. The following are therefore
**unproven** and must not be described as verified until a real run says so:

1. whether `/v1/audio/transcriptions` accepts the `XingChen*` model ids — the
   vendor's endpoint documentation enumerates only `SenseVoiceSmall` and
   `TeleSpeechASR`, while the free-tier pricing page lists the `XingChen*` family;
2. behaviour on a full two-to-three minute narration rather than a 7-second clip;
3. rate limiting on the free tier.

## Historic protocol (not enabled)

`POST /v1/audio/transcriptions`, `multipart/form-data`, fields `file` and `model`,
`Authorization: Bearer <key>`. Upload ceiling 50 MB and 1 hour, enforced locally
before the request so an oversized input fails loudly instead of as a server 413.

The 200 body guarantees only `text`. Timestamps, segments and language are treated
as optional: present and well-formed they are recorded as capabilities; absent the
request still succeeds and the receipt says `timestamps: false`. A missing optional
field is never a failure and never a pass.

## Outcomes and what each one gates

| Status | Meaning | Account-bound project |
|---|---|---|
| `NO_PROBLEM_DETECTED` | transcript covers the script | proceeds to review; nothing approved |
| `DETECTED_PROBLEM` | the audio may say something else | proceeds to review **with the finding recorded** — interpreting a misread word is a human judgement |
| `SKIPPED` | no evidence was obtained | **blocked before compose** |

`SKIPPED` blocks because "no evidence" and "no problem found" must never look the
same in a receipt. A project with no `account_slug` records the skip and continues;
that path exists for historical samples, not as a way around the gate.

## Receipt

The default M5 stage writes the existing `receipts/asr-backcheck.json` with
logical audio references; exact audio and expected-text SHA-256, when an
explicit local recording is inspected; `status: SKIPPED`, `role: DETECTOR_ONLY`,
`can_approve_quality: false`, `network_called: false`,
`manual_listening_required: true`, `production_ready: false`,
`publish_authorized: false`. No coverage number is invented. Account-bound
projects cannot proceed through the automated review gate on a skip.
A pure injected transcript can test detector semantics, never a real listening
result.

The separate cue-level pronunciation plan and exact named listening receipt
document pronunciation intention and actual reviewer evidence respectively; ASR
character equality cannot prove that “这一行” was spoken háng instead of xíng.

## Boundaries

ASR is not wired into the rights gate, the publisher or the evidence layer. It
consumes no `SourceArtifact` and produces no claim. Removing it entirely would
reduce the amount of evidence available for review; it would not change what may
be published.
