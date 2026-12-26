# ASR Backcheck

> Last verified: 2026-12-26 (#320 offline ASR boundary, based on `main` @ `2f5d5987`). Synthetic audio, fake transports and local tests only; no live audio transfer or provider call.

The narration backcheck is a detector, not an approval. It compares detector evidence
with the spoken narration, not subtitle spelling. It can flag omitted or repeated words
and coverage problems; it does not decide pronunciation quality, naturalness, pacing,
or whether a video is fit to publish. Machine detection never replaces final human
listening.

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

## Outcomes and unknown results

Allowed in a fully offline fake-transport test: synthetic request/response protocol
paths still record `DETECTOR_ONLY` and `can_approve_quality: false`. Denied on the
public path: `ONLINE_ASR_BLOCKED`, with no path, credential, environment or transport
lookup. Unknown outcome: a fake transport timeout/connection error or 5xx is not
retried; it returns `UNAVAILABLE` asking for reconciliation before another attempt.
Receipts record `SKIPPED` when evidence is absent.

## Before an online route can be enabled

Use separate trusted grants for sending the audio and consuming service quota or
money. Both must bind the current actual audio bytes/version, designated processor,
purpose, validity window and approved cost scope. A TTS grant, API key, prior
receipt, or configuration flag does not supply either grant. A transfer with an
unknown result must be reconciled rather than repeated automatically.

Not implemented in this bounded change: real approval (a trusted online grant issuer
binding those fields), real unknown-result reconciliation, a production local
detector, or live provider/platform acceptance. Online operation remains disabled;
#320 stays open.

## Evidence and review

The receipt can record the current logical audio path, digest and bytes, detection
state, manual-listening requirement and the default `network_called: false` marker.
It never sets production readiness or publication authorization. Keep actual audio
and non-public provider records out of shared changes.
