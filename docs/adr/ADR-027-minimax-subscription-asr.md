# ADR-027: MiniMax subscription ASR (`asr-1.0`) as the production detector and removal of unconditional account ASR deadlock

Status: **Accepted — Owner directive, 2026-12-31**
Date: 2026-12-31
Issues: [#320](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/320), [#253](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/253)
Refines: ADR-021 (stable production gates preflight semantics only insofar as ASR readiness is concerned), ADR-017 D2 (`driver.py` produce step argv).

## Context

`production_gates` required `account_slug` for account DNA (`account` gate) while `runtime_readiness` unconditionally appended `ONLINE_ASR_BLOCKED` whenever `intent.account_slug` was set (`scripts/production_gates.py:643-649` pre-change). `tests/test_production_gates.py` pinned that failure as a contract. Consequently `make_content run --mode STRICT` failed at gates for every account project, and `driver.py`'s `produce-video` step (pointing to `produce_video.py --mode STRICT`) hit the same wall, pushing agents into `--diagnostic` / `m5_production.py` bypasses.

On 2026-12-31 the Owner directed:
- confirm ASR in our MiniMax subscription and use it directly; prefer subscription capabilities everywhere and **do not use local offline models**;
- the 8-gate preflight does not need staged-gate surgery ("正常来说，应该不会挂") — keep the single preflight and fix the ASR cause.

Live verification on 2026-12-31 (subscription key, Credit Pack balance 0, `billing_preflight.verdict=VERIFIED`): official `mmx` TTS `speech-2.8-turbo` (5.508 s test clip) transcribed by MiniMax **`asr-1.0`** (`verbose_json`, `timestamp_level=word`, header `language: zh`) returned exit 0, verbatim text match and per-character timestamps. Evidence: `research/video-workbench/minimax-asr-live-verification-2026-12-31.json` on branch `research/video-line-workbench`.

## Decision

### D1 — MiniMax `asr-1.0` is the production ASR detector

`src/contentops/media/asr_minimax.py` implements `asr-1.0` over `https://api.minimax.cn/v1/speech_to_text`:
- `language` is sent as an HTTP header; form fields are `model`, `response_format=verbose_json`, `timestamp_level=word`.
- Ungranted public `transcribe()` refuses before file/credential/network access.
- Authorized calls verify the grant (`asr_egress_auth.authorize_bytes` on exact `audio_sha256`, processor, purpose, expiry, `cost_scope`) **before** credential loader or transport opener runs, read audio bytes once, and re-check payload hash; transport and error strings are redacted of the key.
- ASR remains a **detector** (never `production_ready`); local offline whisper models are not part of the production path.

### D2 — Project policy + per-audio derived grants preserve #320

Online audio egress and cost stay explicitly authorized (`#320` unchanged):
- A named human signs a project policy via `scripts/asr_authorize.py --reviewer <name> --expires-at <iso> --confirm` (`receipts/asr-egress-authorization.json`, `asr_policy.py`). Reviewer must not be an agent placeholder; `expires_at` is **always** checked against current UTC time even when callers do not inject `now`.
- At M5 ASR stage, a per-audio grant is derived from the verified policy with the exact current narration `audio_sha256` and bounded `cost_scope`, then validated by `asr_egress_auth` before any transport.
- Determinate MiniMax errors (`CREDENTIAL`, `REQUEST`, `OVERSIZE`, `PROTOCOL`, `EMPTY_TRANSCRIPT`) follow normal non-UNKNOWN denial handling (`retry_blocked` false unless account requires evidence); only genuinely indeterminate outcomes (`UNAVAILABLE`/`UNKNOWN`) write reconciliation records and block blind retries.

### D3 — Gate readiness and driver routing

`runtime_readiness` no longer appends `ONLINE_ASR_BLOCKED` for every `account_slug`. It checks the project MiniMax ASR policy validity/expiry and `MINIMAX_API_KEY` presence offline (no network in preflight); missing/expired policy or key yields `MINIMAX_ASR_AUTHORIZATION_REQUIRED`. `GATES` remains the same 8 names; `make_content check` stays one fail-closed preflight.

`driver.py` `produce-video` now executes fixed argv `python scripts/make_content.py run --project <project> --mode STRICT` instead of `produce_video.py`, routing agents through the governed entry rather than the diagnostic bypass (ADR-017's no-shell-string rule is unchanged).

## Consequences

- Account projects with a valid human-signed ASR policy can pass preflight and run production instead of failing deterministically at `runtime_readiness`.
- `tests/test_production_gates.py`'s single unconditional-block test and the matching error-prefix assertions in `tests/test_m5_motion_integration.py` were updated with explicit Owner approval; `tests/test_m5_asr_boundary.py` is untouched and passes.
- Live full-episode account M5 run after policy grant is tracked separately (`NOT_RUN` until executed with receipt).
