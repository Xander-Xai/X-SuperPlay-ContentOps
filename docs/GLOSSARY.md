# Glossary

> High-frequency terminology for X-SuperPlay-ContentOps. One canonical definition per term.

[English](GLOSSARY.md) | [简体中文](GLOSSARY.zh-CN.md)

| Term | Definition |
|---|---|
| ContentOps | X-SuperPlay executable ContentOps runtime — turns real business artifacts into traceable, gate-passing deliverables across the VIDEO, GRAPHIC_TEXT and X tracks and their platforms |
| Easel Runtime | UPSTREAM RUNTIME / SKILL ENGINE — the pinned Easel release that provides TTS, video assembly, and provider capabilities |
| Upstream | The Easel repository (ZJU-REAL/Easel) that ContentOps tracks and adapts from |
| Pinned Release | A specific stable Easel version locked in `runtime/easel.lock.json` — the production runtime |
| Capability Spike | A verification phase that tests whether a subscription or plan can actually perform an operation before implementation |
| Receipt | Machine-generated evidence file proving a specific action was taken (e.g., render, QC, test) |
| Golden Sample | A reference project with known-good output used for regression testing |
| Human Review | The final gate before publication — a human must approve the output |
| Production Ready | Status indicating output has passed all automated gates and is awaiting human review |
| Subscription Key | MiniMax credential tied to a subscription plan (not PAYG) |
| PAYG | Pay-As-You-Go API billing — explicitly disabled in ContentOps (`allow_payg: false`) |
| SourceArtifact | A structured input from a real business source (repo, experiment, research) |
| ContentRun | A single execution of the video production pipeline for a project |
| Adapter | A pattern that wraps upstream Easel behavior without modifying upstream code |
| dev_check | The unified developer gate: `python scripts/dev_check.py` — runs repo policy, subprocess policy, skill references, docs, i18n, tests, whitespace |
| Branch layer | A body of work that exists on one branch only. Named in the docs so a feature on a draft branch is never described as available |
| Integration branch | The branch that carries the merged stack. While `main` is behind it, `main` is not the truth about what runs |
| Content-router slice | One reviewable slice (S1–S4) of the account-aware content router, merged separately with its own tests |
| Skill reference integrity | The rule that an installed skill may only name code this branch has. Enforced by `scripts/check_skill_references.py` against `runtime/content-skill-status.json` |
| RECORD_STALE | The check's failure code for a recorded skill reference that now exists: the layer landed and the record was not updated |
| Declared capability | An entry in `runtime/skill-registry.json` pointing at code on the integration branch. A declaration never grants execution |
| Content-skill status record | `runtime/content-skill-status.json` — the list of paths the installed content skills name that this branch does not have |
| Pre-copy Research | The mandatory fail-closed research gate before any copy: a signed `contentops.precopy-research/v1` package carrying the bound ContentIntent, project reading, outline, evidence list and boundary, with `receipts/precopy-research.json`; editing any artifact after signing reports `STALE` |
| Creator Grill | The mandatory creator-POV interview gate between Pre-copy Research and drafting: the creator's own stance, experience, tradeoffs and voice are recorded verbatim in `00_preresearch/creator-grill.md` and signed, and AI may ask questions but never invent answers |
| Graphic Delivery Brief | The `contentops.graphic-delivery-brief/v1` root `brief.json` that binds a graphic delivery project to one platform and account, its title, summary, body, cover and image references, with `publish_authorized` absent or false |
| Draft Attempts | The persistent draft-attempt ledger that reserves a platform write before submission; an `UNKNOWN` outcome blocks a new attempt for the same platform and account across runs (`reconciliation_required`) until a named human reconciles or supersedes it |
| Dual Draft View | The read-only `contentops.dual-draft-view/v1` local operations view (OSS-04) that reconciles draft attempts, readbacks and manual publish backfills per platform and account, labelling each row with its `data_source` while never retrying, calling the network or writing files |
| Unified Platform Matrix | The read-only `contentops.unified-platform-matrix/v1` view that combines the registry, the seven graphic platforms and the six video platforms into 14 rows plus excluded platforms, flagging unregistered channels, immediate-publish risks and unverified claims without changing any status |
| Content Breakdown | The offline three-tier `contentops.content-breakdown/v1` contract (OSS-06) that extracts spoken transcript and on-screen text in strict priority — provided subtitles, then local ASR, then explicitly authorized OCR — and keeps `model_interpretation` advisory |
| Diagnostic Bundle | The read-only `contentops.diagnostic-bundle/v1` redacted snapshot (OSS-05) of health, gate, receipt and step-observation summaries that drops unknown keys, redacts secrets and host paths, writes no files, and reports missing cost or latency as `unknown` |
| Paid Lease | The durable `PaidRequestLease` reservation claimed before every billable MiniMax call; it survives a crash and is inspected or reconciled only through `scripts/paid_lease.py`, which never calls a provider, publishes or spends |
| Manual Publish Only | The `MANUAL_ONLY` publish mode: the package is handed to a person, and the real URL is recorded only after that person publishes it; there is no API posting or automatic metric collection |
| NOT_RUN | Honest status for an acceptance step that was not actually executed; code presence or a passing offline test never substitutes for a real run |
| m5_* retained primitive | The eight shared helper modules retained under `src/contentops/workflow/` — `m5_pronunciation`, `m5_qc_stage`, `m5_review_stage`, `m5_source_stages`, `m5_storyboard_stage`, `m5_subtitles_stage`, `m5_transaction`, `m5_visual_qc_stage` — plus `src/contentops/script/m5_bridge.py`: engine-neutral transaction, QC, review, subtitle and storyboard helpers whose historical `m5_` file names are kept for import stability after ADR-031 deleted the M5 producer; they are not the retired M5 pipeline |
