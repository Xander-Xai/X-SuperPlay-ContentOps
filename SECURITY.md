# Security Policy

[English](SECURITY.md) | [简体中文](SECURITY.zh-CN.md)

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| main    | :white_check_mark: |

## Reporting a Vulnerability

**Do NOT open a public Issue for security vulnerabilities.**

For security vulnerabilities, contact: (owner-only repository — use GitHub Private Vulnerability Reporting if available, or contact the repository owner directly)

Or email: (owner email — to be added by founder)

## What to Report

Report immediately:
- API keys, tokens, or credentials committed to the repository
- Private repository content exposed in public files
- Cookie or session leakage
- Arbitrary command execution via unvalidated input
- Path traversal vulnerabilities
- Provider secret exposure
- Host absolute paths or local browser profiles committed to the repository

## Local Runtime Security Model

This repository runs locally and treats every provider, browser and third-party
media boundary as deny-by-default. New code must preserve the model below.

### Credential isolation

- Real credentials live only in gitignored local files: `.env` for provider keys
  and the single canonical `.private/wechat.env` for the two WeChat
  official-account slots (`WECHAT_1_*` for future-intelligence, `WECHAT_2_*`
  for 1024). A Git-tracked `.env` is refused by the repository loader.
- `.env.example` contains variable names and empty placeholders only, never a
  real value. Credentials are resolved once per invocation and bound to the
  billing gate and provider transport that use them.
- Scripts, receipts and diagnostics must not print credential values; they
  report shapes, statuses and redactions, not secrets. Never paste a matched
  value into an issue, test fixture, commit message or report.

### Browser profile isolation

- Each editorial account owns its own persistent Chromium profile and bridge
  token cache under the gitignored `.runtime/` directory: the `-1024` profiles
  belong to the 1024 account, while the legacy directories stay bound to
  future-intelligence. One account's profile is never a fallback for the other.
- Before an automated draft is sent, the logged-in account identity is read from
  the browser and compared with the expected account. A mismatch fails closed
  (`ACCOUNT_IDENTITY_MISMATCH`) without sending. This check guards against
  session drift; it is not proof of account ownership.
- Direct non-X platform delivery refuses before reading files or credentials
  unless the current formal draft authority is present. Browser state, cookies
  and profile directories are never committed.

### Paid-call fail-closed lease

- Every billable provider request takes one durable, non-expiring cross-process
  reservation in a machine-wide, account-scoped state directory
  (`CONTENTOPS_BILLING_STATE_DIR`, otherwise the platform default) under an OS
  advisory lock. The states are RESERVED, RUNNING, SUCCEEDED,
  DEFINITELY_NOT_SUBMITTED and AMBIGUOUS.
- A provider create requires a RUNNING lease. An unknown transport outcome is
  recorded as AMBIGUOUS and blocks a retry for the same request identity until a
  named human reconciles it. Subscription billing gates and `allow_payg: false`
  remain in force; one attempt, no automatic retry; quota is reported as an
  observed delta, never converted into a price.
- The lock coordinates one machine and one OS user only. It is not a
  distributed lock; do not copy state between machines or delete a state file to
  unblock a request.

### Third-party media rights red lines

- Generated and provider-produced media is never evidence
  (`generated=true`, `evidence_capable=false`) and cannot back a factual claim.
- Stock material (Pexels/Pixabay) is default-off and B-roll only, with
  context/transition roles, never factual evidence. Setting an API key does not
  authorize network access or a download: every call needs an explicit
  authorization, and its rights record starts at `PENDING_HUMAN_REVIEW` with an
  empty reviewer. The Rights Gate refuses it until a named human clears it.
- Local BGM audio and `contentops.media-rights-review/v1` sidecars stay
  host-local and gitignored. M5 copies a track only when a rights record binds
  the current `audio_sha256`; missing files or unbound rights fail closed.
- media-use defaults closed: no network, no paid provider, no cross-project
  reuse, no automatic licence approval and no automatic publication. Outputs
  stay `production_ready: false` and `publish_authorized: false` until a human
  writes the review receipt.

### Static scan coverage and its boundary

- `scripts/check_repo_secrets.py` is an offline, read-only scan of git-tracked
  text files. It reports only file path, line number and rule name; it never
  echoes a matched value and never validates a real credential. It looks for
  synthetic credential shapes (provider key prefixes, private-key blocks,
  credential-bearing URLs, hardcoded appsecret assignments) and host absolute
  paths (Windows user/project-root paths, POSIX home paths).
- Tracked receipts under `projects/*/receipts/` and
  `research/providers/receipts/` are governed separately by
  `scripts/check_receipt_secrets.py`, which compares values against a trusted
  base and refuses new or changed sensitive values. Existing documented
  examples, historical audit records and synthetic test fixtures are recorded
  in a reviewed allowlist pinned to exact path, rule and line; any new match, or
  a match shifted to another line, fails closed.
- Coverage is deliberately bounded: untracked and gitignored host files
  (`.env`, `.private/`, `.runtime/`, browser profiles, local media), binaries,
  encoded or unknown secret formats, and credentials already present in git
  history are outside this static scan. CI and repository-policy results are a
  governance signal for one revision, not security closure.
- Issue #314's coverage gap remains open and is still triaged by the repository
  security maintainer (`ready-for-human`). Restricted evidence is recorded in
  the existing private security case or role-restricted alert interface as
  described in `docs/RUNBOOK.md`; public reports carry only aggregate
  dispositions, never a case ID, location, value or raw output.

## What NOT to Report

- "The code could be more efficient" — open a regular issue
- Feature requests — open a regular issue
- Questions about the project — open a discussion

## When Reporting

Include:
1. Description of the vulnerability
2. Steps to reproduce
3. Potential impact
4. Any suggested fixes (optional)

## Disclosure

We follow a responsible disclosure model. Please give us reasonable time to fix vulnerabilities before public disclosure.
