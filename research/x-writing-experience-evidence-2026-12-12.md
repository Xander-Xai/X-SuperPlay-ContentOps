---
status: experiment
canonical: false
issue: "#262"
date: 2026-12-12
---

# Evidence base for the X writing-experience loop

> Scope: four primary sources that inform how the eight-dimension extraction and
> the private experience ledger treat wording, emotion, spread and brand/creator
> outcome. This is research context, not a platform rule, not a measured result
> on this account, and not permission for any automated X action.

## How to read this note

Each source below records what was studied, what the evidence can support, what
it cannot, and the one concrete design decision it informs in
[the learning reference](../skills/x-high-engagement-copywriter/references/learning-dimensions.md).
Nothing here upgrades a stored experience above `hypothesis` or
`external_observed` unless this account's own published post and same-age data
support it.

## 1. Tan, Lee & Pang (2014) — wording, with author and topic controlled

- **Citation:** Chenhao Tan, Lillian Lee, Bo Pang. "The effect of wording on
  message propagation: Topic- and author-controlled natural experiments on
  Twitter." *Proceedings of ACL 2014*, pp. 175–185.
  DOI [10.3115/v1/P14-1017](https://doi.org/10.3115/v1/P14-1017).
  PDF: <https://aclanthology.org/P14-1017.pdf>.
- **What was studied:** pairs of tweets by the *same author* containing the
  *same URL* but different wording. The question was which version attracted
  more retweets. Humans answered better than chance but far from perfectly; the
  authors' computational method beat both an average human and a strong
  baseline trained on uncontrolled data.
- **What it supports:** wording alone can move propagation even when author and
  topic are held fixed. It is a real, measurable lever, not pure randomness.
- **Limits:** English Twitter data from the early 2010s; retweet count as the
  outcome; natural pairs, not a clean randomized assignment of every confound;
  a pairing does not guarantee identical timing or identical audience; the
  effect is probabilistic and its size varies by case.
- **Design decision:** store a mechanism as a hypothesis about wording, never as
  a "viral rule". The ledger's dedupe by `mechanism_key` and its one-variable
  experiment mirror Tan et al.'s control logic: compare own posts that differ in
  wording on the same topic rather than across unrelated topics.

## 2. Berger & Milkman (2012) — emotion, arousal and sharing

- **Citation:** Jonah Berger, Katherine L. Milkman. "What Makes Online Content
  Viral?" *Journal of Marketing Research* 49(2), 192–205.
  DOI [10.1509/jmr.10.0353](https://doi.org/10.1509/jmr.10.0353).
- **What was studied:** all *New York Times* articles over a three-month window,
  using the most-emailed list as the sharing outcome, controlling for how
  surprising, interesting or practically useful content was and for placement.
  Laboratory experiments tested the causal role of arousal.
- **What it supports:** positive content spread slightly more than negative
  content, but valence alone is insufficient. High-arousal emotions — awe on the
  positive side, anger or anxiety on the negative side — travelled more;
  low-arousal sadness travelled less.
- **Limits:** one newspaper over one period; "most-emailed" is a proxy, not a
  per-reader share count; the field data are observational; the lab experiments
  measured intentions to share, not actual sharing; effect sizes are
  context-bound and should not be transferred as fixed numbers.
- **Design decision:** D02 (hook) and D06 (psychology and spread) must distinguish
  *high-arousal* from *low-arousal* emotion, not just "positive vs negative".
  A mechanism may not claim causality from co-occurrence with high engagement.

## 3. Robertson et al. (2023) — randomized headline experiments

- **Citation:** Claire E. Robertson, Nicolas Pröllochs, Kaoru Schwarzenegger,
  Philip Pärnamets, Jay J. Van Bavel, Stefan Feuerriegel. "Negativity drives
  online news consumption." *Nature Human Behaviour* 7, 812–822 (2023).
  DOI [10.1038/s41562-023-01538-4](https://doi.org/10.1038/s41562-023-01538-4).
- **What was studied:** randomized controlled trials from the Upworthy Research
  Archive. The dataset holds N = 22,743 experiments (12,448 after filtering),
  roughly 105,000 headline variants, about 5.7 million clicks and more than 370
  million impressions.
- **What it supports:** for a headline of average length, each additional
  dictionary-classified negative word was associated with a ~2.3% relative
  increase in click-through rate, and each additional positive word with a
  ~1% relative decrease, after adjustment for length and other controls.
- **Limits:** Upworthy news headlines from 2013–2015, with click-through rate as
  the outcome; not X, not organic creator reach, and not brand or relationship
  value. The estimate is a fitted feature association, not a randomized
  single-word substitution. The effect is small per word. Discrete-emotion
  results were mixed, and dictionary labels do not establish felt emotion.
- **Design decision:** never turn "negative words get clicks" into writing advice
  for this account. A high-engagement harmful or manipulative case is recorded
  only as an `anti_pattern`. Click-through is not the same outcome as the
  account's relationship, trust or rewards-mainline goals.

## 4. Akpinar & Berger (2017) — spread is not brand value

- **Citation:** Ezgi Akpinar, Jonah Berger. "Valuable Virality." *Journal of
  Marketing Research* 54(2), 318–330.
  DOI [10.1509/jmr.13.0350](https://doi.org/10.1509/jmr.13.0350).
- **What was studied:** share data from hundreds of real online ads plus
  controlled laboratory experiments. It separates *sharing* from *brand-related
  outcomes* such as brand evaluation and purchase.
- **What it supports:** emotional appeals were more likely to be shared, while
  informative appeals improved brand evaluation and purchase because the brand
  was integral to the content. Emotional *brand-integral* ads could raise sharing
  while also helping brand outcomes. Sharing and value are distinct goals.
- **Limits:** advertising context, not organic X posts; brand outcomes are not
  the same as creator trust, follower quality or rewards eligibility; the study
  combines ad data and lab experiments and does not establish a universal rule.
- **Design decision:** keep *reach/engagement* separate from *audience quality,
  relationship and creator outcome* in D08 and in the evidence stage. A high
  view count alone never promotes an experience to `self_supported` and never
  proves value. This is the empirical basis for the ledger's rule that one
  published post is eligibility to keep testing, not proof.

## X official sources

Direct retrieval of X Help / policy pages was blocked in earlier sessions and was
not attempted here. Treat any statement about current X rules, ranking, rewards
eligibility or API behavior as **UNVERIFIED** unless a person checks the current
page. No X page, post, profile or metric was fetched for this note.

## What this evidence does not justify

- No claim that any single mechanism "makes a post go viral", and no fixed
  multiplier or threshold.
- No claim that third-party engagement data proves a mechanism works for this
  account.
- No transfer of news-headline click-through effects to X creator outcomes.
- No replacement of the account's Strategy SOP, Account DNA, originality gate or
  human review.
