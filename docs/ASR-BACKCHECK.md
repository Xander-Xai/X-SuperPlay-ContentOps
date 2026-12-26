# ASR Backcheck

> Last verified: 2026-12-26. M5 reads PCM WAV duration and sample rate directly from the header before binding narration to the existing ASR evidence.
> Last verified: 2026-12-25, Draft #423 (not main), AB07. Explicit pinned
> local detector adapter and current review gate verified by offline protocol /
> metadata fixtures only. The Dot host has no installed Whisper executable or
> model; no actual audio transcription, voice listening or account publishing ran.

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

## Offline default and explicit local detector

The public SiliconFlow adapter and default unbound diagnostic still refuse all online ASR before credential lookup or audio transfer. A key, approved script, TTS budget or listening review is not permission to send audio. Account-bound formal production may use the **explicitly reviewed local source and detector** below; absent either, it is `LOCAL_ASR_RUNTIME_REQUIRED`, `LOCAL_ASR_SOURCE_RIGHTS_REQUIRED` or another precise fail-closed prerequisite, never a passing skip. Online ASR and automatic generation do not become enabled by installing a detector.

### Selection and one-time local installation (owner action)

- [whisper.cpp v1.9.6 release](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6), exact [source commit](https://github.com/ggml-org/whisper.cpp/commit/96ec4d9823e9d0211944172da35f9f29134af990), [MIT](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/LICENSE); [pinned CLI contract](https://github.com/ggml-org/whisper.cpp/blob/v1.9.6/examples/cli/README.md) accepts a local model/audio path, fixed language, JSON and output stem. This is a maintained CPU-capable option without a new Python inferencing stack. [Multilingual small model](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-small.bin) is 488 MB, MIT, pinned by its published SHA-256 below; not `.en`, not `for-tests-*`. [Whisper's model card](https://github.com/openai/whisper/blob/main/model-card.md) documents hallucinations and language limitations; no actual recognition accuracy or time is established here.
- Do not use the current Easel ASR helper unchanged: the [fixed upstream source](https://github.com/ZJU-REAL/Easel/blob/bb3c8ff0463f36c202454d74171682ba6e470cb1/skills/shared/scripts/asr.py) initiates a proxy/model resolution and its usual path can download missing weights. [Faster Whisper](https://github.com/SYSTRAN/faster-whisper) is a capable backup only when the entire local model/tokenizer/runtime and no-download path are independently verified. No Easel pin changes or new ASR engine.
- Owner installs a reviewed **official** CPU CLI distribution (or builds exact source) on their computer, without credentials; retain only executable and reviewed runtime dependency files in ignored `.runtime/local-asr/bin/`; place exact `ggml-small.bin` in `.runtime/local-asr/`. Reuse installed FFmpeg, no bundled duplicate. Compute file SHA-256 on local machine (e.g. PowerShell `Get-FileHash -Algorithm SHA256`); verify public model hash and trusted build provenance, then have a named operator review and save the ignored runtime manifest. The adapter neither installs/downloads packages nor reads `.env`. No generic executable path or arbitrary arguments.

Example **unsigned template** `.runtime/local-asr/runtime.json`; placeholders do not authorize anything:

```json
{
  "schema": "contentops.local-whisper-runtime/v1",
  "version": "1.9.6",
  "source_revision": "96ec4d9823e9d0211944172da35f9f29134af990",
  "license": "MIT",
  "offline_only": true,
  "reviewed_by": null,
  "reviewed_at": null,
  "bin_sha256": {"whisper-cli.exe": "<actual SHA256; include every reviewed DLL/file in bin>"},
  "model_sha256": "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b",
  "ffmpeg_sha256": "<actual SHA256 of the installed ffmpeg executable>"
}
```

Use `whisper-cli` instead of `.exe` on Linux. Exact inventory and source/model/installer review are necessary. A host restriction on network access can add defense in depth; the adapter itself launches no network command, prompt, translation or downloader and supplies a minimal environment. Actual run verifies CLI version, snapshots the approved exact WAV, normalizes a temporary local copy to 16 kHz mono PCM with the reviewed FFmpeg, rejects invalid/silent/truncated audio or wrong duration, and requires a new nonempty ordered timestamped JSON rather than an exit code. The approved original remains unchanged. Language is explicitly chosen by the owner, currently `zh` or `en`; there is no auto translation or pronunciation substitution.

### Per-episode source authorization (reuse review, not a new ledger)

Select `make_content.py answer --narration existing`. Put the actual authorized source WAV in `assets/voice/reviewed-input.wav` and the existing measured cue receipt at `receipts/reviewed-narration.json` under the private local project; keep both out of Git. Supply actual source `sha256`, `text_sha256`, exact unique `lines` (`line_id`, `start`, `duration`) and the existing `pronunciation_review` when required. The existing read-only `m5_production.py <project> --check-pronunciation --narration-audio <reviewed-input.wav> --narration-receipt <reviewed-narration.json>` can return unsigned `local_asr_review_material` for its exact current bytes. Have the owner complete its source type (owner original/authorized narrator/authorized synthesized narration), `rights_basis`, `language`, `local_analysis: true`, `work_use: true`, named `reviewer` and timezone-aware `reviewed_at`, and put the original fingerprint fields together in `local_asr_authorization`. For a non-owner narrator or authorized synthesized voice, also bind the relevant actual permission/licence evidence with `rights_evidence: project://...` and exact `rights_evidence_sha256`; a label or software licence is not voice permission. The actual file, exact account/cue/text/time/rights hashes and independent local analysis consent are all checked; editing any revokes old evidence. `track_role: DUB_NARRATION` deliberately does **not** claim native A-roll video/audio synchronization, third-party voice rights, or external sharing. No automatic TTS/voice clone or original video sound insertion is enabled by this contract.

The normal `make_content check/run → produce_video → M5 asr_backcheck` uses the same authority. `transcriber=` and process injection are only test seams; mock returns are `TEST_ONLY`, never detector proof for current selection. The detector checks actual source timings and text order; segments spanning cues are deliberately marked ambiguous rather than splitting text by character count. `DETECTED_PROBLEM` records findings and may proceed to review, but neither it nor `NO_PROBLEM_DETECTED` proves pronunciation, actual spoken intent, emotional delivery or final synchronization. Before handoff the owner completes the current `local_audio_review` (listening to actual complete final video, ASR receipt/audio/video hashes, named reviewer, accepted decision and notes). No prior or changed receipt can substitute. In particular different readings of “这一行” need human listening, even when recognized characters agree.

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

The M5 stage writes the existing `receipts/asr-backcheck.json` with
logical audio references; exact audio and expected-text SHA-256, current source, runtime, actual narration receipt, interval and transcript-output identities, cue findings and execution provenance when the local detector really runs; `status: SKIPPED` when unavailable, `role: DETECTOR_ONLY`,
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

ASR consumes no `SourceArtifact` and produces no factual claim. The current local source permission, detector receipt and actual final listening gate are part of current-video selection, not publishing authority. A historical unbound diagnostic may retain no-detector evidence without becoming a new publishable work.
