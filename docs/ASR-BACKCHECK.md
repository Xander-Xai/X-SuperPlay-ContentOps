# ASR Backcheck

> Last verified: 2026-12-26 (#320 explicit online ASR egress/cost grant + UNKNOWN reconciliation, based on `main` @ `176973ae`). Synthetic audio, fake transports and local tests only; no live audio transfer, credential or provider call.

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

## Explicit online egress and cost authorization

An opt-in online request (`asr_online.opt_in: true` / explicit `online` request) must
present a grant bound to all of:

- `audio_sha256`: exact digest of the current audio bytes
- `processor`: named target external processor
- `purpose`: explicit processing purpose
- `expires_at`: non-expired UTC/ISO-8601 timestamp
- `cost_scope`: explicit ceilings (`max_requests`, `max_audio_bytes`, optional
  `max_cost_units`)

`contentops.media.asr_egress_auth` validates these fields without credentials or
network. A missing, malformed, expired, mismatched (current audio SHA-256, requested
processor or purpose) or exceeded (request/byte/cost ceiling) grant fails closed
before the credential loader is called and before any transport opener runs. The
stage records an `ONLINE_ASR_DENIED` receipt with `network_called: false`,
`credentials_read: false`, `production_ready: false` and `publish_authorized: false`.
A valid bound grant permits exactly one fake-transport call in offline tests and
records the bound authorization summary on the receipt. Without explicit opt-in, a
present grant is ignored and the default offline/manual path is unchanged.

## Outcomes and unknown results

Allowed in a fully offline fake-transport test: synthetic request/response protocol
paths still record `DETECTOR_ONLY` and `can_approve_quality: false`. Denied on the
public path: `ONLINE_ASR_BLOCKED`, with no path, credential, environment or transport
lookup. An indeterminate online outcome (timeout, connection failure or 5xx) is never
retried. The authorized stage records status `UNKNOWN`,
`reconciliation_required: true`, `retry_blocked: true`, `acceptance_blocked: true`
and writes `receipts/asr-reconciliation.json`. A later attempt, even with a valid
grant, is refused before credential or transport until a named human calls
`reconcile_unknown_asr(project, outcome=..., reviewer=...)`. Reconciling clears only
the unknown-result block; the receipt still never sets production readiness or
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
