# ASR Backcheck

> Last verified: 2026-12-31 — #550 T7/T15: local faster-whisper detector runtime recorded (isolated venv `D:/Toolchains/faster-whisper/1.2.1`, `runtime/faster-whisper.lock.json`, `CONTENTOPS_FASTER_WHISPER_PYTHON`). Round 15: the `small` model weights finished downloading (sha256-verified) and the `small` model transcribed two real clips (4.5 s and the 88.8 s Round 14 MiniMax narration). The detector-only boundary is unchanged.
> Last verified: 2026-12-29 (cue-window comparison and ordered token similarity helpers in `asr_backcheck.py`, verified on `main` @ `939b786b`; still detector-only, never an approval). Prior entry: 2026-12-26 (#320 explicit online ASR egress/cost grant + UNKNOWN reconciliation). Synthetic audio, fake transports and local tests only; no live audio transfer, credential or provider call.

The narration backcheck is a detector, not an approval. It compares detector evidence
with the spoken narration, not subtitle spelling. It can flag omitted or repeated words
and coverage problems; it does not decide pronunciation quality, naturalness, pacing,
or whether a video is fit to publish. Machine detection never replaces final human
listening.

## Cue-window comparison helpers (offline diagnostics)

`asr_backcheck.py` also exposes two pure offline helpers (exported in `__all__`, not
called by any network path and never setting `production_ready`):

- `compare_cue_windows(script, timing, segments)` aligns ASR segments (`start_ms`,
  `end_ms`, `text`) to each script line's measured cue window. A segment that extends
  beyond its cue by more than 120 ms yields `AMBIGUOUS_CROSS_CUE` (its text is never
  apportioned by character count across cues). Other statuses are `NO_CUE_TRANSCRIPT`
  (no overlapping segment) and, for segments inside the cue window,
  `TEXT_TIMING_PLAUSIBLE` when both `coverage` (`token_overlap`) and
  `ordered_similarity` reach `0.85`, otherwise `POSSIBLE_CUE_WORD_OR_ORDER_MISMATCH`.
- `ordered_token_similarity(expected, actual)` computes an order-preserving
  `SequenceMatcher` ratio over the same normalised Latin/CJK tokens used by
  `token_overlap` (autojunk disabled, rounded to 4 decimals; `0.0` when expected has
  no tokens), so transposed words score lower than identical ordered text.


## Default production boundary

No online detector is authorized by default. The production path neither calls the
external ASR adapter nor starts a MiniMax CLI fallback. Setting environment
credentials or an endpoint is not approval. The public `asr_siliconflow.transcribe`
entry fails closed with `ONLINE_ASR_BLOCKED` before reading audio, credentials or the
environment, and supplies no network opener. A missing detector yields `SKIPPED`, not
a passing result. The caller records `manual_listening_required: true` and
`network_called: false` for the default path; an account-bound automated run stops at
the missing-evidence gate and `runtime_readiness` reports `ONLINE_ASR_BLOCKED` before
render. A legacy unbound project can remain diagnostic only.

The injected transcriber and the private fake-transport helper are test/integration
seams, not an installed local production engine or an online enable switch. The
offline unit suite uses synthetic data and fake transport; it does not verify a real
provider, model, voice, quality, cost, or rights.

## Explicit online egress and cost authorization

An opt-in online request (`asr_online.opt_in: true` / explicit `online` request,
strict boolean `True` only) must present a grant bound to all of:

- `audio_sha256`: exact digest of the current audio bytes
- `processor`: named target external processor
- `purpose`: explicit processing purpose
- `expires_at`: non-expired UTC/ISO-8601 timestamp with an explicit offset or `Z`
- `cost_scope`: explicit ceilings (`max_requests`, `max_audio_bytes`, optional
  `max_cost_units`)

`contentops.media.asr_egress_auth` validates these fields without credentials or
network. The current audio bytes are read **once**, hashed, and validated against the
grant; those exact verified bytes are placed in the transport request body, and the
receipt records the authorized digest and byte count rather than a separate re-read.
A file swapped after validation therefore cannot change the uploaded payload.
Missing, malformed, expired, naive-timestamp, mismatched (current audio SHA-256,
requested processor or purpose) or exceeded (request/byte/cost ceiling) grants fail
closed before the credential loader is called and before any transport opener runs.
The stage records an `ONLINE_ASR_DENIED` receipt with `network_called: false`,
`credentials_read: false`, `production_ready: false` and `publish_authorized: false`.
Non-numeric usage inputs are denied as authorization errors, not raw exceptions, and
denial receipts remain JSON-safe for datetime expiry values. Without explicit opt-in,
a present grant is ignored and the default offline/manual path is unchanged.

## Persistent cost usage and replay protection

Every authorized transport invocation increments a persisted
`receipts/asr-usage.json` ledger keyed by the grant digest (`requests_used`,
`cost_units_used`, `attempts`). `max_requests` and `max_cost_units` are enforced against
the persisted state, so a `max_requests: 1` grant cannot be replayed on a second call.
A valid bound grant permits exactly one fake-transport call in offline tests and
records the bound authorization summary on the receipt.

## Outcomes and unknown results

Allowed in a fully offline fake-transport test: synthetic request/response protocol
paths still record `DETECTOR_ONLY` and `can_approve_quality: false`. Denied on the
public path: `ONLINE_ASR_BLOCKED`, with no path, credential, environment or transport
lookup. An indeterminate online outcome — timeout, connection failure, HTTP 5xx,
`http.client` exception (`BadStatusLine`, `IncompleteRead`) or any other adapter
`Exception` raised after authorization — is never retried. The authorized stage records
status `UNKNOWN`, `reconciliation_required: true`, `retry_blocked: true`,
`acceptance_blocked: true` and writes `receipts/asr-reconciliation.json`. A later
attempt, even with a valid grant, is refused before credential or transport until a
named human calls `reconcile_unknown_asr(project, outcome=..., reviewer=...)`.

Reconciliation outcome semantics: `DELIVERED` keeps the attempt charged in
`receipts/asr-usage.json`, so a bounded grant cannot be replayed after a delivered
unknown; `NOT_DELIVERED` releases that reserved request/cost because the provider
confirmed no delivery, while keeping the attempt count on record. Reconciling clears
only the unknown-result block; the receipt still never sets production readiness or
publication authorization.

## Human listening separation

Machine ASR evidence and human listening approval are separate. Every receipt keeps
`role: DETECTOR_ONLY`, `can_approve_quality: false`, `production_ready: false`,
`publish_authorized: false` and `human_listening_approved: false`. Missing evidence
stays `SKIPPED` with `manual_listening_required: true`.

## Before an online route can be enabled

Real operation still requires a trusted grant issuer and a real transport adapter
outside this bounded offline change. Real provider execution, real credentials, real
billing and human listening acceptance remain `NOT_RUN`; #320 live operation stays
open.

## Evidence and review

The receipt can record the current logical audio path, digest and bytes, detection
state, manual-listening requirement and the default `network_called: false` marker.
It never sets production readiness or publication authorization. Keep actual audio
and non-public provider records out of shared changes.

## Local detector runtime: isolated faster-whisper (2026-12-31, #550 T7)

`contentops.media.asr_detector` resolves a local detector in this order: the pinned
whisper.cpp runtime (`asr_local`), an isolated faster-whisper interpreter named by
`CONTENTOPS_FASTER_WHISPER_PYTHON`, then a `faster_whisper` / `whisper` package in the
current interpreter. The detector policy (`asr_detector` in the production intent or
`asr.detector` in `project.yaml`: `auto` / `local` / `not-run`) is unchanged: `auto`
records a `NOT_RUN` backcheck receipt with `manual_listening_required: true` when no
detector is installed; policy `local` still refuses without one.

Host runtime (2026-12-31, this machine): faster-whisper 1.2.1 in an isolated venv at
`D:/Toolchains/faster-whisper/1.2.1`, recorded in `runtime/faster-whisper.lock.json`.
`av` is pinned to 17.1.0 because av 19.1.0 no longer accepts the `metadata_errors`
keyword that faster-whisper 1.2.1 passes to `av.open`. Enable it for the session with
`CONTENTOPS_FASTER_WHISPER_PYTHON` = the venv interpreter; a clean checkout without the
variable is unchanged (the probe reports unavailable, never a silent pass). Model weights
(default `CONTENTOPS_LOCAL_ASR_MODEL=small`, `Systran/faster-whisper-small`) download on
first use into the Hugging Face cache (`HF_HOME`), are not committed, and are not
verified by the lock. Measured 2026-12-31: probe `available: true, kind: faster-whisper,
version: 1.2.1`; a real transcription of `projects/easel-review/assets/voice/shot_00.wav`
with the `tiny` model returned Chinese text in 6.1 s on CPU. Round 15 (same day): the
`small` model weights completed (`Systran/faster-whisper-small` model.bin 483,546,902 B,
sha256 `3e305921…`, cached under the Hugging Face cache, not committed) and the `small`
model returned Chinese text in 13.8 s for the same 4.5 s clip and in 76.7 s for the
88.8 s Round 14 MiniMax narration (`projects/e2e-fi-fifo-minimax-r14/assets/voice/narration.wav`),
matching the approved script wording. Detector output remains DETECTOR_ONLY
evidence, never an approval.
