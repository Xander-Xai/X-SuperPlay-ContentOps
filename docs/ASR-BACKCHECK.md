# ASR Backcheck

> Last verified: 2026-12-19 (#320 candidate). Synthetic audio and local/fake detector tests only; no live audio transfer or provider call.

The narration backcheck is a detector, not an approval. It compares detector
evidence to the spoken narration, not to the subtitle spelling. It can flag
omitted or repeated words and coverage problems; it does not decide pronunciation
quality, naturalness, pacing, or whether the video is fit to publish.

## Default production boundary

No online detector is authorized by default. The production path neither calls
the external ASR adapter nor starts a MiniMax CLI fallback. Setting environment
credentials or an endpoint is not approval. A missing detector yields
`SKIPPED`, not a passing result. The caller records that manual listening is
needed; an account-bound automated run still stops at the missing-evidence
gate. A legacy unbound project can remain diagnostic only.

The injected transcriber is a detector test/integration seam, not an installed
local production engine or an online enable switch. The offline unit suite
uses synthetic data and fake transport; it does not verify a real provider,
model, voice, quality, cost, or rights.

## Before an online route can be enabled

Use separate trusted grants for sending the audio and consuming service quota
or money. Both need to cover the current actual audio version, intended
processor, purpose, validity window, and an approved cost envelope. A TTS
grant, API key, prior receipt, or configuration flag does not supply either
grant. A transfer with an unknown result must be reconciled rather than
repeated automatically. This candidate does not implement an online grant
issuer, a production local detector, or real platform acceptance.

## Evidence and review

The receipt can record the current logical audio path, digest, detection state
and the requirement for human listening. It never sets production readiness or
publication authorization. Keep actual audio and non-public provider records out
of shared changes.
