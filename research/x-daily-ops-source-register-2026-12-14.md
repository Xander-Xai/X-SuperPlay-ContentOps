---
status: experiment
canonical: false
issue: "#251"
date: 2026-12-14
---

# X daily-ops supplied sources register (2026-12-14)

This file grades the six URLs supplied with the R01–R12 / G01–G04 request. It is non-canonical research and does not create a rule authority. Checked with WebFetch/GitHub read-only APIs on 2026-12-14; no X account action was taken.

| # | Original URL | Retrieved identity / date | Sample and definition | What it supports | Limits | Grade |
|---|---|---|---|---|---|---|
| 1 | https://github.com/xai-org/x-algorithm?utm_source=chatgpt.com | GitHub API verified: `xai-org/x-algorithm`, "Algorithm powering the For You feed on X", Apache-2.0, created 2026-01-19, pushed 2026-12-11, default `main` head `0045f531483f`. README title "X For You Feed Algorithm"; notable updates through 2026-10-26 | Open-source repository contents and README description; not a controlled experiment | Some ranking/retrieval/filtering code for the For You feed is public | A public repository is not proof that this is every component of the current production system. It does not show that replying before posting increases reach or that "pre-warming" exists | Official open-source code (limited facts) |
| 2 | https://business.x.com/en/basics/community-management?utm_source=chatgpt.com | HTTP 403 Forbidden. Title, author, publication/update date and text unavailable | Not verified | Nothing may be attributed to this page from this session | Direct fetch blocked; re-check manually when access is authorised | Official platform page, UNVERIFIED content |
| 3 | https://buffer.com/resources/replying-to-comments-boosts-engagement/?utm_source=chatgpt.com | "Replying to Comments Boosts Engagement by 5-42% on These Major Platforms"; Kirsti Lang, 2025-11-12 | Nearly 2M posts from >220,000 accounts on six platforms; fixed-effects regression comparing an account with itself. X subset ~30,000 posts from 16,000 accounts, only ~2,100 replied posts | Around 8% engagement lift on X for accounts that replied to comments, about 51% of accounts showing positive effects | "only marginally significant (p ≈ 0.097)"; small replied-post subset; different X account tiers have different visibility; the article calls it directional evidence, not definitive. Engagement is not qualified Home Timeline Q, follower growth or revenue | Third-party observational study |
| 4 | https://buffer.com/resources/state-of-social-media-engagement-2026/?utm_source=chatgpt.com | "The State of Social Media Engagement in 2026: 52M+ Posts Analyzed"; Tamilore Oladipo, 2026-03-05 | Over 52M Buffer-user posts across 10 platforms; newest data 2025-12-03. Includes X engagement, format, paid-tier and reply analyses | Buffer-user medians: X ~2.5% in 2025, rise from ~2.0% (2024) to ~2.8% (2025); text 3.56%, images 3.40%, video 2.96%, links 2.25%; reply effect +8% | "with smaller reply samples and X's tiered visibility mechanics, the data doesn't fully rule out noise"; "These medians represent typical performance in Buffer's dataset, rather than universal benchmarks"; cross-platform rates are not directly comparable | Third-party observational report |
| 5 | https://buffer.com/resources/best-time-to-post-on-twitter-x/?utm_source=chatgpt.com | "The Best Time to Post on Twitter/X in 2026: 8.7 Million Posts Analyzed"; Kirsti Lang, 2026-03-13. Page also shows a stale opening line "1 Million Posts Analyzed" | More than 8.7M tweets sent through Buffer; local-time slots | Tuesday 9 a.m. and Wednesday 9–10 a.m. are the strongest observed Buffer-user slots; weekday mid-morning is a reliable observed window | Buffer-user data, not X-official advice or a causal rule; "consider all the recommendations local time"; page's two different sample-size lines cannot both be current | Third-party observational report |
| 6 | https://help.x.com/en/rules-and-policies/authenticity?utm_source=chatgpt.com | HTTP 403 Forbidden. Title, author, publication/update date and text unavailable | Not verified | Nothing may be attributed to this page from this session | Direct fetch blocked. Local notes call coordinated/inauthentic engagement prohibited, but that is a secondary summary, not independently verified current wording | Official policy page, UNVERIFIED content |

## Evidence-grade rules applied

- Official platform rules are not evidence of a growth effect.
- Official operating advice, where accessible, would still be advice rather than an algorithm guarantee.
- Open-source code proves what that code says, not every current online implementation or the effect of a manual reply.
- Third-party observational results are associations in a selected dataset. They cannot establish causation, qualified impressions, follower attribution or revenue.
- Creator experience and unverified anecdotes remain hypotheses.
- This account's A/B sequence decision, 25-minute budget and stop conditions are **this account's human operating decisions**, not platform laws; the numeric authority is the registered account DNA.

No source in this register supports "posting-before-interaction is harmful" or "pre-post interaction is a proven algorithmic warm-up". The separate manual A/B protocol in `docs/X-LOCAL-LEARNING-LOOP.md` §10 is a descriptive account-local question, not an implementation of a platform rule.
