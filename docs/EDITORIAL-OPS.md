# Editorial operations V1

> Last verified: 2026-12-09 (prospective score review and feedback handoff from #240; native draft, peer patterns, cost lanes, series cadence and lifecycle from #241).
> 最后验证：2026-12-09（#240 的前瞻评分复盘与反馈交接；#241 的原生编辑草稿、同行手法、成本范围、系列节奏与生命周期）。

Refs #216. Local advisory planning only.

## Upstream research, 2026-11-26

- [TrendRadar](https://github.com/sansan0/TrendRadar): already pinned at v6.11.0 in runtime/trendradar.lock.json and read by the existing hotspot adapter. Reuse; no second crawler.
- [RSSHub](https://github.com/DIYgod/RSSHub): candidate feeds; verify route rights and availability before live use.
- [Fider](https://github.com/getfider/fider): feedback capture/prioritization pattern.
- [Postiz](https://github.com/gitroomhq/postiz-app) and [PLANKA](https://github.com/plankanban/planka): calendar and queue patterns, no automatic posting.
- [GrowthBook](https://github.com/growthbook/growthbook): experiment design; existing learning tools remain metric authorities.
- [Umami](https://github.com/umami-software/umami): optional owned-site attribution only, not social platform analytics.
- [Streamlit](https://github.com/streamlit/streamlit): candidate UI after real usage.

No external source code copied or live integration verified.

## Run

1. `python scripts/editorial_ops.py init` creates three CSVs in ignored .local/editorial-ops (or --data-dir outside checkout), without overwriting.
2. Fill signals.csv: source URL, topic slug, kind (hotspot/search/comment/issue/job/buyer_request/review/rss), time with timezone and sanitized observation. Use the scoped hotspot import below or enter other observed signals; hotspot is not buyer evidence.
3. Fill peers.csv: observed public case URL, platform, format, hook, lesson and time. Both metric fields blank if unknown. Do not copy peer content.
4. Fill topics.csv: existing account slug/platform allowlist, native format, audience, distinct angle, series slug, hook, CTA, ISO planned date, estimated minutes, risk low/standard/high, reviewer, six manual 0..10 scores. Reviewer is planning attribution, not approval.
5. `python scripts/editorial_ops.py plan` writes editorial-plan.json locally. It contains evidence references, ranked candidate variants, calendar and series counts. Weights are uncalibrated hypotheses, not predicted views. Repeated source URL within a topic counts once; distinct URLs do not prove independent demand. No evidence yields NEEDS_EVIDENCE.
6. Founder manually selects a topic and uses existing content_route.py, signed research, copy and production gates. Publish manually, register real URL using existing tools; use existing learning scripts for actual metrics.

Cost lanes: L1 <=15 min low risk, L2 <=60 min low/standard, L3 otherwise. Planning only; never relaxes safety, copyright or approval gates.

## Scope

Tests: `python tests/test_editorial_ops.py` (synthetic only). Implements manual demand/peer ledgers, scoring, cost lanes, native plans, calendar/series summaries. Does not implement unattended feed collection, multi-user UI, randomized experiments, automated business transfer, DNA overrides, actual publication or real-account acceptance. Follow #216 and #199/#210. Keep raw data local; do not enter private identities or confidential observations.

## Existing router integration and read-only workspace

Export candidates using the existing account-scoped command (write UTF-8 JSON into a local-only directory):

`python scripts/content_route.py candidates --account x-superplay-english --json`

Save that JSON array to .local/editorial-ops/candidates.json, then:

```text
python scripts/editorial_ops.py import-hotspots --input .local/editorial-ops/candidates.json --topic agent --account x-superplay-english
python scripts/editorial_ops.py plan
python scripts/editorial_ops.py dashboard
python scripts/editorial_ops.py handoff --candidate <id> --reviewer Founder --confirm
```

The importer re-derives the existing account-scoped candidate ID using the same hotspot_route.candidate_id_for helper (the original payload does not carry account_id); it rejects wrong-account, rejected or malformed entries, deduplicates by topic/URL, and records only hotspot observations. It does not fetch anything or treat an import as verified buyer demand. Inspect editorial-workspace.html locally (read-only; no server, scripts or network). The handoff writes a JSON argv list for a human to review and execute through the existing topic route. It cannot approve research, generate media or publish. Re-run plan after editing data.

## Variant experiments and local OPC signal

`python scripts/editorial_feedback.py init` creates experiment-links.csv: link actual published content_id + post_url to the existing Strategy experiment_id, exactly one variable (hook/title/cover/cta/duration/visual_style/posting_time), arm a or b. Existing platform-learning snapshots are the sole native metrics source; variant labels never replace discovery source.

```text
python scripts/editorial_feedback.py review --experiment exp --variable hook --platform bilibili --account x-superplay-future-intelligence --format video --topic agent
python scripts/editorial_feedback.py lead --content-id CID --post-url https://example.org/post/1 --category agent --evidence-ref local-1 --reviewer Founder --consent --confirm
```

Use actual IDs and URLs, not these examples. The review reuses same-cohort metric checks, five complete samples per arm, and outputs descriptive observations only. It does not change DNA. The lead command checks an existing published index entry and requires explicit consent/confirmation; it exports a local anonymous reference for OPC review, not a payment or verified buyer demand. Manual transfer only. Native X learning remains unchanged. Tests: python tests/test_editorial_feedback.py.

## RSSHub / FreshRSS standard feed intake

Research: [RSSHub](https://github.com/DIYgod/RSSHub) and [FreshRSS](https://github.com/FreshRSS/FreshRSS) expose standard feed formats; FreshRSS also supports OPML subscription management. Reuse their feed output, not their crawler code. This adapter supports UTF-8 RSS 2.0, Atom and JSON Feed. A local export is the default no-network path; direct HTTPS fetch is explicit, one endpoint, no redirects/auth, bounded payload and timeout. Use only operator-approved public feeds; URLs with queries are deliberately refused to avoid leaking feed tokens. No provider instance or route has been live-verified.

```text
python scripts/editorial_feeds.py --input .local/editorial-ops/feed.xml --source-id rsshub-ai --topic agent
python scripts/editorial_feeds.py --url https://example.org/feed --source-id public-ai --topic agent --confirm
```

The second URL is a placeholder; replace with a real authorized public feed. Only title + public URL are admitted as RSS observations. No full article, buyer-demand classification or claim verification. Deduplicates per topic/URL, emits a local hashed intake receipt and writes the existing signals.csv. No new metric store or publishing action. Test: python tests/test_editorial_feeds.py.

## Peer benchmark and outlier research

Reference: [yt-competitor-outlier-pipeline](https://github.com/svx2027/yt-competitor-outlier-pipeline) uses format-aware peer outlier detection; [youtube-strategy-toolkit](https://github.com/LuxKim/youtube-strategy-toolkit) separates public competitor information and authorized owner analytics. Here we keep the existing peers.csv as the metric source, add context only, and do not collect private or bulk platform data.

```text
python scripts/editorial_peers.py init
python scripts/editorial_peers.py review
```

peer-context.csv links case_id to peer_alias, actual published_at, native metric definition, T+24H/T+72H/T+7D window and organic_paid. Existing peers.csv retains observed_at, source URL, metric_name and metric_value. Same platform/peer/format/metric/definition/window only. Unknown or non-organic excluded; duplicate publications rejected; at least five other posts required for leave-one-out median; ratio >=2 is an uncalibrated research lead, not causal evidence. Outputs peer-review.json; no automatic copying, source research approval or publication. Synthetic tests: python tests/test_editorial_peers.py.

## Explicit native-plan routing

The existing handoff JSON now carries platform, medium, audience, hook, CTA, series and cost lane as editorial notes, not as permission to alter the account DNA. After review, execute the existing topic router through:

```text
python scripts/editorial_ops.py route --candidate <id> --reviewer Founder --confirm
```

This recomputes the current plan, uses the existing process_utils and content_route.py start --mode topic --json (no fetch-evidence flag), records the actual run ID/state, and refuses duplicate attempts. If execution is ambiguous, reconcile the route-<id>.json receipt and existing RouterStore before retrying. No production/approval/publishing permission, no automatic cross-platform rendering. The router may reject an off-profile topic. Synthetic runner tests only; no actual user-account routing claimed.

## Editable local workbench and series review

References: [Edit Flow](https://github.com/Automattic/Edit-Flow), [PLANKA](https://github.com/plankanban/planka), [Postiz](https://github.com/gitroomhq/postiz-app), [Social Dash](https://github.com/cadenburleson/social-dash), and [social-media-skills](https://github.com/social-media-skills/skills). Borrow workflow and reporting patterns only; no new server dependency or auto-posting. Start `python scripts/editorial_workspace.py`, then visit `http://127.0.0.1:8765/` on the same machine. Edit existing candidates' date, minutes, risk, hook, CTA and reviewer; input revision protects stale forms, existing planner validates edits, routed candidates are locked. Single operator only: do not edit CSVs or run other writing commands while editing. Browser writes are loopback-only with Host, Origin and per-process token checks. No remote access, no approval or publication controls. Stop with Ctrl+C. If a process dies with a workspace-edit.lock, reconcile local writes before removing that lock.

Run `python scripts/editorial_series.py init`; fill series-links.csv with content_id, post_url, existing experiment_id and series slug for actual published works. Run `python scripts/editorial_series.py review --experiment exp --platform bilibili --account x-superplay-future-intelligence --format video --topic agent` with the actual cohort and definition. It reuses native platform-learning observations rather than copying metrics. At least five valid rate observations per group, two eligible groups, same account/platform/format/topic/window/definition and experiment. Equal top medians yield no research priority. Review founder effort and confounders. No causal conclusion, no auto-routing or duplicate content; new episodes require new evidence. Tests: `python tests/test_editorial_workspace_series.py` (synthetic fixtures only).

## OPC receiving receipt

The receiving-side implementation is proposed in [OPC-Blueprint PR #212](https://github.com/Xander-Xai/X-SuperPlay-OPC-Blueprint/pull/212). Transfer exact original lead JSON bytes manually through authorized local storage, run OPC `scripts/contentops_review_intake.py`, then return its receipt JSON. ContentOps `python scripts/editorial_feedback.py ack --receipt .local/editorial-ops/returned.json --reviewer Founder --confirm` verifies exact source SHA256 and review-only scope; duplicate receipt is idempotent, altered source or conflicting receipt fails closed. Source URLs must be canonical public HTTPS with no query, credentials or fragments. A matched local receipt is not independently authenticated remote identity, actual contact, paid demand, payment or founder approval. No actual data transferred in this PR. Synthetic tests only.

## Authorized X public observations

Reference: [official X API samples](https://github.com/xdevplatform/samples) and [X lookup docs](https://github.com/xdevplatform/docs/blob/main/x-api/posts/lookup/quickstart.mdx). The new `editorial_x_observe.py` uses fixed `api.x.com/2/tweets` read-only lookup, at most 20 explicitly selected IDs, no pagination or retries, no write scopes or post actions. Set `CONTENTOPS_X_BEARER_TOKEN` in the local environment only if you have authorized API access and accept the provider's quota/cost terms. Run `python scripts/editorial_x_observe.py --post-id 123 --topic agent --confirm` with actual IDs. Or use `--input .local/editorial-ops/x-api-export.json --observed-at <original ISO timestamp>` (no network). Missing metrics stay null, public counts cannot distinguish paid/organic, raw post text is not stored. Reports remain local `x-peer-*.json`, separate from the organic peer baseline. No live credential or actual API observation verified here. Tests: `python tests/test_editorial_x_observe.py`.

## Bounded account-expression experiments

Reference: [GrowthBook](https://github.com/growthbook/growthbook) and [OpenFeature](https://github.com/open-feature/spec) for scoped experiment design and separation of configuration evaluation from changes. `editorial_experiments.py plan` preregisters one video expression variable (`hook`, `title`, `cta`), two distinct arms, hypothesis, existing account/platform/topic, metric definition and maximum 28-day UTC period; binds the registered DNA bytes. It does not authorize any content or alter DNA. X retains its dedicated language-specific workflow, not this video pilot. Rendering, duration, visual style, cadence, rights and account permissions are excluded. Example (choose actual future dates): `python scripts/editorial_experiments.py plan --experiment exp --account x-superplay-future-intelligence --platform bilibili --topic agent --variable hook --a Question --b Result --hypothesis framing --start 2026-12-01 --end 2026-12-14 --reviewer Founder --confirm`. Record actual publications in the existing index and experiment-links.csv. `python scripts/editorial_experiments.py review --experiment exp --reviewer Founder --confirm` requires every assignment to be in the declared account/platform/topic/period, rejects DNA drift and reuses native comparison, at least five valid samples per arm. It emits an observation, never automatically modifies Strategy/DNA or authorizes production. Named local confirmation is self-attested, not Founder PR approval. Synthetic tests: `python tests/test_editorial_experiments.py`.

## Public source integration smoke

The optional `.github/workflows/editorial-public-feed-smoke.yml` runs separate GitHub release Atom and RSSHub GitHub trending HTTP integration checks on hosted Ubuntu, using the existing adapter and temporary runner-only storage. It is not a required offline CI check and must not be made one merely because the public service is usually available. No secrets, authenticated account calls, uploads, raw feed content in logs or publication. Each endpoint must return at least one admitted item to pass; network/HTTP/empty/parser failures are explicit per-source failures, not simulated success. A GitHub Atom PASS is not an RSSHub instance PASS. Run results are the only live validation evidence. A personal self-hosted RSSHub instance still requires operator-local acceptance.

### Live integration observation (2026-11-26, China time)

On head a5af1b3, [hosted public-feed smoke](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/actions/runs/45720227082) admitted 10 real GitHub release Atom observations (0 skipped), input SHA256 `948d5019ee74077d21665c97828d5b390a8ab29d110182d16dadbdcc384dabd7`. RSSHub shared instance refused the trending request (HTTP 403). This is an external-access blocker, not a parser pass. Use an authorized own instance with HTTPS or its local export; do not evade access controls. The adapter now explicitly reports authorization and rate-limit failures, with no automatic retry. No raw feed content was committed and no buyer evidence or publication was claimed.

## Video performance diagnostics (Refs #216)

Research: [YouTube API samples](https://github.com/youtube/api-samples) for native analytics fields, [Social Dash](https://github.com/cadenburleson/social-dash) for local performance views, and [social-media-skills analytics](https://github.com/social-media-skills/skills/blob/main/skills/analytics-and-reporting/SKILL.md) for connecting observations to the next editorial hypothesis. No upstream code, dependency or account integration added.

Use the existing platform-learning CSVs (including authorized imports when available):
```text
python scripts/editorial_diagnostics.py --platform bilibili --account x-superplay-future-intelligence --format video --topic agent --experiment exp --definition native_v1 --window T+24H
```
Replace the scope with real identifiers. Reports go to stdout; redirect only to ignored local storage. Same platform/account/format/topic/experiment/metric definition/age window, organic native observations only. Duplicate identities or snapshots excluded; absent values stay null. Native CTR and retention units are not assumed or mixed. Report shows coverage, leave-one-out peer medians (at least five other valid observations per metric), saves per thousand views and qualified signals per measured Founder hour. The lowest comparable relative metric suggests one variable to inspect, not a causal finding or permission to modify DNA. Input digest covers both existing CSVs. This does not collect new data, approve, render, publish, or prove growth. Run `python tests/test_editorial_diagnostics.py` for synthetic contract tests.

## Daily capacity and draft editorial review (Refs #216)

Research: [Fider](https://github.com/getfider/fider) for separating feedback signals from product decisions, [social-media-skills](https://github.com/social-media-skills/skills/blob/main/skills/content-calendar/SKILL.md) for sustainable queues and [SOCIAL:OS](https://github.com/shyftai/SOCIALOS) for editorial workflow patterns. No external code or dependencies.

```text
python scripts/editorial_daily.py plan --day 2026-11-26 --minutes 90
python scripts/editorial_daily.py rubric --candidate <actual-plan-id> --draft draft.md
python scripts/editorial_daily.py review --candidate <actual-plan-id> --draft draft.md --record review.json --confirm
```

Use the same editorial data directory as editorial_ops (global --data-dir before subcommand). Plan preserves the existing advisory ranking, fits eligible due unrouted items into an explicit minutes budget, and reports reasons for every deferral. It distinguishes observed demand-type URLs and reported buyer-request URLs from hotlists; these are not verified customers or independent demand. It does not route automatically or promise actual hours. Actual effort is reviewed in editorial_diagnostics.

Copy a UTF-8 draft.md into that local data directory, redirect rubric stdout to review.json there, and have the human fill reviewer and every check's result (SATISFIED/REVISE) and concrete note. Re-run review with explicit confirmation. The record binds draft bytes and the current candidate; changes make it stale. This is a draft editorial review, not a rendered-media inspection, copy approval, claim/evidence check, or publish gate. No auto-scoring. Test: python tests/test_editorial_daily.py.

## Selected public issue demand observations (Refs #216)

Research: [Octokit search endpoint](https://github.com/octokit/plugin-rest-endpoint-methods.js/blob/main/docs/search/issuesAndPullRequests.md), [GitHub search documentation](https://docs.github.com/en/rest/search/search), [pain-miner](https://github.com/Lan-Suny/pain-miner) and [Fider](https://github.com/getfider/fider). Borrow bounded search and explicit feedback selection, not scraping or source code.

```text
python scripts/editorial_issue_signals.py search --repo owner/repository --keyword recovery --confirm
python scripts/editorial_issue_signals.py ingest --preview issues.json --issue 123 --topic agent --observation "Reported request for tool recovery" --confirm
```
Replace example scope and issue with real values. Run search only against an operator-selected public repository; one unauthenticated GitHub REST search with title phrase, public issue qualifier, max 20, no retries, no redirects. An optional --input accepts a local REST search JSON export (not independently verified). Search emits a local preview with issue numbers, links and titles, not bodies or identities; inspect before saving to ignored local issues.json. Ingest requires an explicit selected issue and a human-authored sanitized observation; it writes kind=issue into the existing signals.csv, deduplicates topic/URL and never promotes it to buyer evidence. The source digest is the preview's reported source hash, not proof of remote authenticity. No live API acceptance is claimed; synthetic test: python tests/test_editorial_issue_signals.py.

## Authorized video metric intake (candidate)

`video_metric_intake.py` imports the documented Douyin video-data response and the existing Bilibili account-delivery receipt into the **existing** local `platform-learning/metric-snapshots.csv`. No network, login, or credential handling. Reference: [Douyin video.data](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/search-video/video-data/), [official SDK](https://github.com/bytedance/douyin-openapi-sdk-go), [Bilibili official demo](https://github.com/bilibili-openplatform/demo). The historical Douyin document is a response-contract reference; confirm current application permission before collecting. Use `python scripts/video_metric_intake.py --platform douyin --account x-superplay-1024 --content-id <local-id> --video-id <native-id> --observed-at <original-ISO-time> --input .local/authorized-export.json --confirm`. Existing published index entry and canonical URL are required; original time must land in a defined window. Bilibili transport smoke is refused. Unsupported/missing counts remain blank (downloads are not saves); cumulative counters are always unknown paid/organic, excluded from organic learning. Input SHA is retained, raw title/opaque item ID is not written. Same observation replays, conflicting observations fail; single local writer only. No genuine platform response or authorization tested. No new registry status or publication claim.

## Video data coverage before growth analysis (Refs #216)

Research: [PostHog primary and secondary metrics](https://posthog.com/docs/experiments/creating-an-experiment), [GrowthBook experiment skills](https://github.com/growthbook/skills/blob/main/skills/experiments/SKILL.md), [YouTube Analytics](https://github.com/gomcpgo/youtube_analytics). Borrow explicit metric coverage and source discipline; no new runtime dependency.

`python scripts/video_metric_coverage.py --platform douyin --account x-superplay-1024 --topic agent --experiment exp --definition douyin_api_counts_v1 --window T+24H`

Use actual scope and local metrics directory. Output is a read-only audit of publication/snapshot matching, missing metrics, organic-eligible metric availability, duplicate/age/source refusal. Imported cumulative observations remain OBSERVATION_ONLY even when view counts exist. For organic diagnostics collect a separate native organic report with its own definition; do not mutate unknown imported traffic into organic. This report does not infer causality or authorize publication. Tests extend test_video_metric_intake.py.

## Preregistered experiment guardrails (Refs #216)

Research: [GrowthBook experiment design](https://github.com/growthbook/skills/blob/main/skills/experiments/SKILL.md), [PostHog primary and secondary metrics](https://posthog.com/docs/experiments/creating-an-experiment). Borrow preregistered guardrails; creator posts are observational, not randomized product A/B tests.

Optional plan flags: `--min-primary-ratio 0.8 --min-quality-per-hour-ratio 0.9` (illustrative, select actual thresholds before start). Arm a is control; b is candidate. Compare median primary and qualified signals per measured Founder hour; each selected guardrail needs five valid observations per arm and a positive baseline. Missing, zero baseline or insufficient effort observations do not pass. The descriptive observed priority is preserved; a B follow-up is held unless configured guardrails pass. No configuration means no B promotion recommendation. No thresholds are inferred during review; no DNA change or publishing. Existing experimental plan files without guardrails still review as NOT_CONFIGURED. Synthetic regression in test_editorial_experiments.py.


## Audience feedback inbox (Refs #224)

Research: [Fider](https://github.com/getfider/fider) for feedback prioritization, [Zammad](https://github.com/zammad/zammad) for categorized inbox triage. Patterns only; no external code, dependency, network, CRM or automatic replies. Single operator: do not run simultaneous writers or workspace editor while writing CSV. Enter only sanitized notes and public canonical HTTPS URLs without query/fragment. Confirmation is operator attestation, not proof of buyers or independent demand.

```text
python scripts/editorial_inbox.py init
python scripts/editorial_inbox.py add --account x-superplay-english --platform x --topic agent --category pain --source-url https://example.org/public/1 --observed-at 2026-11-26T09:00:00+08:00 --observation "Reported tool recovery problem" --reviewer Founder --confirm
python scripts/editorial_inbox.py report
python scripts/editorial_inbox.py promote --feedback-id <actual-id> --reviewer Founder --confirm
python scripts/editorial_ops.py plan
```

Replace example with actual observation. Question/pain/request/criticism may be promoted after human confirmation; praise/other observation-only. Group by account/platform/topic and count URLs, not people. Promotion writes kind=comment to existing signals.csv and deduplicates by topic/URL. No buyer inference, research approval, production or publication. JSON receipts to stdout; redirect only to local storage. Tests: python tests/test_editorial_inbox.py (synthetic; actual operator acceptance pending).

## Public learning/building outcome intake (additive, advisory)

A learning insight, reproducible experiment, project milestone or resolved failure can be a user-selected topic. This is an intake convention, not another router, schema, production lane, or new publishing permission. Do not scan repositories or publish from an agent task completion. Accept only operator-authorized public-safe evidence (source/version or immutable public commit/path, observation, claim boundary, personal vs AI contribution, audience question and proposed medium). Never copy private repository links, raw interview/customer data, secrets, internal records, or unapproved derivatives into this public repository or platform payloads. Unknown rights/evidence => keep internal / NEEDS_EVIDENCE.

1. Default to text/graphic if a static explanation works; recommend VIDEO only for valuable evidence that benefits from motion/demo or an explicit operator choice. Existing account DNA, native platform allowlist, editorial scores and cost lanes remain authoritative. Check existing topics/bundles/receipts first; reuse the same Source Artifact and Bundle where applicable, not a duplicate project. No new scoring engine.
2. Once the operator selects a topic, use the existing topic route (example argv only, not a run): `python scripts/content_route.py start --account x-superplay-1024 --mode topic --topic "<operator-selected topic>"`. Select an actual registered account/profile; do not infer publish permission or enable an unsupported platform. For planned editorial candidates use the existing handoff/route procedure above. Do not invent ContentIntent or add another route_mode.
3. Follow [PRECOPY-RESEARCH.md](PRECOPY-RESEARCH.md): use router's actual intent, verify authoritative evidence and claim boundaries, named human signs the exact research fingerprint BEFORE formal copy. Follow [RUNBOOK.md](RUNBOOK.md) §4.1 and §5.1–5.2 for existing `make_content.py check` / guarded production and Bundle handoff (`VIDEO` / `GRAPHIC_TEXT`); existing X manual route for X text/image. If the runtime, rights, review or account is blocked, report BLOCKED/NOT_RUN, no shortcut, no external drafts, paid/network work or rendering authorization from this convention.
4. Actual human-reviewed artifact and publication URL/receipt remain separate. Use existing audience feedback inbox and platform-learning, not new ledgers. Authorized sanitized correction/learning signals go to the source owner; consented demand signals use existing lead/ack flow. Do not treat views as buyer demand or a draft as publication. Keep actual records local under existing policy.

This intake is documentation-only until a real authorized topic traverses the existing gates. A candidate recommendation or PR/CI is not a produced video, published post, independent learning assessment or production acceptance.
If the operator arrives with a learning/building sharing prompt, resolve its selected topic, sanitized evidence/limits, human vs AI contribution, proposed format and account, and explicitly permitted scope. If still choosing, return candidate(s) and ask for selection/scope (or skip); do not run the router on an unselected prompt. If selected and scope confirmed, continue the existing USER_TOPIC and pre-copy research path; stop for the named human research signature before formal copy. A request for sharing or a copied prompt does not itself authorize network/paid operations or publication. If the source agent has not supplied a full instruction, refer it to its authorized source-side sharing protocol; do not reconstruct private material or assume access. No new schema or gate bypass.

## Native editorial draft pilot (Refs #216/#211)

Research: [cross-platform-repurposing](https://github.com/social-media-skills/skills/blob/main/skills/cross-platform-repurposing/SKILL.md), [agentreacher repurpose](https://github.com/agentreacher/skills/blob/main/skills/repurpose/SKILL.md). Borrow platform-specific framing and common evidence, not code. Keep #219 exact-copy production boundary unchanged.

```text
python scripts/native_editorial_draft.py plan --project projects/<graphic> --platform zhihu
python scripts/native_editorial_draft.py review --project projects/<graphic> --platform zhihu --draft .local/editorial-ops/native.json --confirm
```

Plan requires a current verified shared graphic package and source review; outputs editable JSON for six existing offline targets. Each canonical claim has its original text, revision, evidence digests and a separate draft field. The profiles guide title/structure/closing; a human or Coding Agent can rewrite the title, reorder claim blocks and revise draft text. Retain every canonical claim once, no free-standing factual block. Named human reviewer fills notes for title and each claim, checks factual equivalence, caveats, tone and platform fit. Review recomputes source/package lineage, refuses stale/changed evidence and existing platform hard-limit blockers; emits a shaped preview only, never replaces approved shared copy or approves production. Human attestation is not semantic entailment; no automatic publishing, rendering or full production integration. Local data stays ignored. Regression tests added to existing test_shared_copy.py.

## Peer creative pattern research (Refs #216)

Research: [youtube-data-skills](https://github.com/nikhilbhansali/youtube-data-skills), [youtube-research-skills](https://github.com/TubeLabHQ/youtube-research-skills), [outlier-lab](https://github.com/spiritpaper/outlier-lab). Borrow hook/title/cover/narrative analysis linked to measured peer results, not third-party content or scraper code.

Run `python scripts/editorial_peer_patterns.py init`, fill peer-patterns.csv against existing peers.csv case IDs, then run `python scripts/editorial_peer_patterns.py review`. Use --data-dir consistently. Record categorical hook_type, title_promise, cover_type, narrative (see DIMENSIONS in script), observed evidence location (e.g. timestamp), original application and human reviewer. Unknown is explicitly supported; never invent unavailable observations. Reuses the existing same-peer, format, metric, age and organic baseline; adds topic separation, at least five annotated cases per pattern and five known alternatives before a descriptive median comparison. Missing or unknown stays excluded, not zero. Outputs local peer-pattern-review.json with case URLs and suggested original applications; no causality, automatic copying, publication or access to private analytics. Existing test_editorial_peers.py regression extended.

## Opt-in production cost lanes (Refs #216)

Research: [batch-content-plan](https://github.com/social-media-skills/skills/blob/main/skills/batch-content-plan/SKILL.md) and [content-calendar](https://github.com/social-media-skills/skills/blob/main/skills/content-calendar/SKILL.md) for time-bounded production planning. The existing planner estimates minutes; the stable producer now optionally checks scope before materializing inputs or running a producer.

```text
python scripts/make_content.py check --project projects/<project> --lane L2
python scripts/make_content.py run --project projects/<project> --mode STRICT --lane L2 --dry-run
```

After the usual signed research, copy review and explicit production intent, L1 accepts the existing GRAPHIC_TEXT path only (X keeps its separate pipeline); L2 permits video/graphic but no extra provider-generated assets or H3 bookends; L3 retains the existing gates including separate provider/billing and quota authorization. L1/L2 do not automatically replace media or downgrade the voice. A configured subscription narration may still use quota under existing gates. Omitted --lane preserves existing behavior. No measured time cap, billing guarantee, automatic selection from the editorial queue or publication. All existing checks remain mandatory; optional lane is recorded in the run receipt. Regression: test_production_gates.py.

## Integrated daily workbench

`python scripts/editorial_workspace.py --day 2026-11-26 --minutes 90` displays the existing daily capacity calculation, selected candidate anchors, demand URL counts and deferral reasons above the existing editable queue. Budget and day are explicit; refresh recomputes, no automatic routing. Existing loopback, Host/Origin, token and CSP protections remain. The panel is read-only and uses the existing editorial_daily implementation. Regression: test_editorial_workspace_series.py.

## Series planning cadence (Refs #216)

Research: [Content Workflow Toolkit](https://github.com/mickdarling/content-workflow-toolkit), [content-calendar](https://github.com/social-media-skills/skills/blob/main/skills/content-calendar/SKILL.md), [Edit Flow](https://github.com/Automattic/Edit-Flow). Reuse the existing editorial queue and series labels rather than a second CMS.

```text
python scripts/editorial_series.py schedule --series agent-series --account x-superplay-future-intelligence --platform bilibili --format video --start 2026-11-26 --end 2026-12-09 --weekly-target 2
```

Explicit account/platform/format, one to twelve seven-day windows, creator-defined cadence. Reports weekly planned counts, planning gaps, eligible unrouted items, route-receipt existence, current topic-source URL overlap and estimated minutes. Current topic URLs are not historical episode evidence, so repeated URLs are review prompts, not proof of duplicate content. Route receipt existence never means published. Does not create or schedule posts. Existing series review remains the separate outcome analysis. Synthetic regression in test_editorial_workspace_series.py.

## Reviewed native copy manual export (Refs #216/#211)

After `plan` and `review`, a human who has actually read the exact shaped preview and checked every claim against the source/evidence can record local attestation via `native_editorial_draft.py approve --project ... --platform zhihu --draft .local/native.json --reviewer Founder --opinion "..." --confirm` (save stdout to .local/native-approval.json). Then use `native_editorial_draft.py export --project ... --platform zhihu --draft .local/native.json --approval .local/native-approval.json --output-dir .local/native-export --confirm`. The human must author the opinion; it is local attestation, not automated semantic entailment. Export recomputes draft/preview/source lineage, rechecks image bytes and rights, runs platform content audit and refuses drift. Writes immutable native body (.html/.md/.txt) and JSON manifest; HTML body is escaped, Markdown raw HTML refused. Source blockers and pending AIGC disclosure/media/platform review remain; no external drafts, rendering, production authorization or publication. Exact-copy adapter remains unchanged. No generated receipt is real platform acceptance.

## Local lifecycle view (Refs #216)

Research: [Prefect task states](https://github.com/PrefectHQ/prefect/blob/main/docs/v3/concepts/states.mdx), [Edit Flow](https://github.com/Automattic/Edit-Flow), [editorial-workflow](https://github.com/bradtraversy/editorial-workflow). Reuse existing stages and metrics; no new server or automatic transition.

Run `python scripts/editorial_lifecycle.py init` and fill ignored lifecycle-links.csv with one existing candidate_id, optional project_slug, optional content_id/post_url and explicit metric definition. Use an explicit operator-checked link; no inference from similar titles. One publication/project per candidate in this pilot. Then `python scripts/editorial_lifecycle.py status` or start `python scripts/editorial_workspace.py --metrics-dir .local/platform-learning`. Optional --projects-dir points to the actual project directory. Reports distinct route receipt state, existing production workflow stage and in-memory stale checks, local publication index scope, and T+24H/T+72H/T+7D capture status. No stage mutations, media certification, publication or metric inference. X remains its own pipeline; omit project link for X text. Synthetic regression in test_editorial_workspace_series.py.

## Prospective editorial score review (Refs #226)

Research: [SciPy rank correlation](https://github.com/scipy/scipy/blob/main/scipy/stats/_correlation.py) and [Evidently](https://github.com/evidentlyai/evidently) ranking/data-quality evaluation patterns. [scikit-learn calibration](https://github.com/scikit-learn/scikit-learn/blob/main/doc/modules/calibration.rst) is for predicted probabilities; editorial scores are ordinal advisory scores, not probabilities. Use tie-aware Spearman on frozen scores and selected native outcomes, no copied upstream code or new dependency.

Before publishing, freeze the existing eligible VIDEO candidate with its current score, components, weights, candidate digest and local timestamp. After actual manual publication and native index registration, explicitly link its content ID/URL. Use one operator; do not run simultaneous writers. One candidate to one publication, never backdate records; local digests detect accidental changes, not malicious edits or independent proof of time.

```text
python scripts/editorial_score_review.py freeze --candidate-id <actual-id> --reviewer Founder --confirm
python scripts/editorial_score_review.py link --candidate-id <actual-id> --content-id <actual-content-id> --post-url <actual-public-URL> --reviewer Founder --confirm
python scripts/editorial_score_review.py review --platform bilibili --account x-superplay-future-intelligence --topic agent --experiment exp --window T+24H --definition native_v1 --metric impressions
```

Use actual scope/IDs, not placeholders. Existing platform-learning CSVs and editorial diagnostics remain authoritative; no parallel metric store. Six metrics available: impressions, ctr, avg_watch_time, completion_or_retention, saves_per_1000_views, qualified_signals_per_hour. Same platform/account/video/topic/experiment/definition/age window and organic native data only. Ten complete pairs minimum (pilot threshold, not significance); constant ranks yield NO_VARIATION. Missing/unknown-paid/unlinked samples are excluded and reported, never imputed. Published-only selection bias remains. No weight or DNA updates, topic approval, publish or growth claims. Tests: python tests/test_editorial_score_review.py (synthetic).

### Feedback publication and OPC review (Refs #224 #226)

Link a sanitized feedback observation to a real reported publication in the existing platform-learning index. The owner attests that the feedback relates to that publication; matching account/platform/topic and chronological order alone cannot prove causation. A duplicate or changed index or feedback record blocks handoff. Only selected pain/request feedback may be exported for OPC review, with explicit consent and confirmation. The existing editorial_feedback.lead function writes the same anonymous handoff receipt as before; no private message, comment text, identity, or source URL is exported.

```text
python scripts/editorial_inbox.py bind-publication --feedback-id <id> --content-id <id> --post-url <actual-public-URL> --reviewer Founder --confirm
python scripts/editorial_inbox.py lead --feedback-id <id> --reviewer Founder --consent --confirm
```

Use the same local data and metrics directories as the existing editorial/learning tools. X feedback can bind only if its real publication is in the existing cross-platform content index; no API or new metrics store. No automatic outreach or inferred paid demand.

## X unified daily invocation

**V2 decision contract:** [X 热点发现 V2 Spec](X-HOTSPOT-DISCOVERY-V2-SPEC.md)
is the owner-authorized target for X only. It supersedes the older candidate
selection policy below where they conflict (open discovery before relevance,
event-based recency, domain-fair ranking, major omission check). Existing CLI
examples below use the #249 runtime with partial open intake, not proven V2 runtime. Until H02–H10
are evidenced, use the spec's ADVISORY_ONLY fallback in chat/agents; never
claim live X trends, CLI execution or full coverage without evidence. Reuse
existing storage, receipts, editorial and manual gates.

The single bilingual X account keeps its X schema and MANUAL_ONLY gate.
It shares the existing Content Router's discovery, source registry and
storage. X selection ends at TOPIC_SELECTED and hands off to the existing
X post gate, not the video/article producer.

| Natural-language request | First action | Output |
|---|---|---|
| 我要发X / 给我一条X帖子 (no selected topic) | Load Strategy and X DNA; discover multiple domains and source classes | Shortlist with dates, source links, reason, limitations; recommend one or skip |
| 今天有什么热点 / 新闻热点 | Current public news and hotlists; verify event date and primary source | Timely relevant candidates; no fabricated news |
| 指定话题 / 用户素材 | Preserve topic, verify sources and owner material | Research/outline/editing feedback; native X gate |
| 帮我回复 / pasted post with reply request | Interaction V1 + Growth Operator + Copywriter | One natural same-language reply or OBSERVE/SKIP |
| 今天运营X / 复盘 | Existing Strategy budget and private metrics | Advisory plan or observed review; absent data unknown |

Topic domains (AI/technology, society/current affairs, business/finance,
work/growth, entertainment/culture, life/relationships) are declared in
`config/accounts/x-superplay-english.json#discovery.topic_domains`.
They are not writing modes (workflow_artifact, source_analysis,
general_interest), A/B/C interaction-source labels, or mandatory quotas.
Source classes: actual news/hotlists, authorized manual X discussions,
owner experience/projects, evergreen audience questions. Expression:
news, independent view, analysis, humor, tutorial, reflection, discussion.
Format: text, rights-cleared image; video stays on its separate gate.

Repository-local discovery:
```text
python scripts/content_route.py start --account x-superplay-english --mode hotspot --plan-only --json
python scripts/content_route.py start --account x-superplay-english --mode hotspot --freshness-hours 72 --json
python scripts/content_route.py candidates --account x-superplay-english --run <actual-run-id> --json
python scripts/content_route.py select --account x-superplay-english --run <actual-run-id> --candidate <actual-candidate-id> --by Founder --json
```
Plan-only is not collection. Collection reports source failures and actual
observed domains; the best available candidate per domain precedes remaining
candidates without changing scores. Missing domains are not filled by
fabrication. TrendRadar requires the actual local DB; manual X observations
are not an X trend API. Check event date and primary source; hot-list rank
is not proof. Avoid stale cache or repeated topics; check existing private
URL ledger if accessible, otherwise say unknown. Carry actual source URL,
run/candidate ID and owner choice into research and existing private
`x_post.py --new <PRIVATE_ROOT>/x-growth-en --id <actual-id> --topic <chosen-topic>`
record. Explicit X topics use that native gate; never force a generic video
or article brief. Selection is not approval. Research, originality,
rights and human-review gates are unchanged. For rewards-mainline without
substantial owner input, return research/questions/editing checklist only;
general_writing stays separate. Reuse existing private metrics, no new
scraper, ledger, quota, auto-send or production permission.

In ChatGPT/Coding Agent without local execution, use available authorized
tools with explicit coverage limitations; never pretend to have run CLI or
read private ledgers. Offline regressions are not proof of live discovery,
independent Agent invocation, account growth, or publication.
