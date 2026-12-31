# 48h Feedback Intake and Feedback Template

> Last verified: 2026-12-31 — T9 of #550: offline 48h metrics intake → ANALYSIS → LEARNING_FEEDBACK.
> Status: reference — 2026-12-31.

Offline loop for post-publish 48-hour video metrics on Douyin and Bilibili:
3-second retention, completion rate, average play duration and comment keywords.
There is no network, login, OAuth, scraping, paid call or automatic publishing.

## Operator attestation, not platform proof

The operator reads the numbers in the platform creator centre (a manual export or
a screenshot) and transcribes them into one JSON file. That is an **operator
attestation**, not platform proof of account ownership, organic delivery or
publication. Every output marks `data_origin: LOCAL_USER_SUPPLIED_UNVERIFIED`,
`production_authorized: false` and `publish_authorized: false`.

Do not paste credentials, cookies, session tokens or account passwords into an
input file or `note`. The tool uses no network and needs none.

## Convention

- One JSON file per video and 48h window.
- `organic` must be literally `true`. The operator attests that the traffic was
  organic; paid, mixed or unknown traffic is refused, never silently treated as
  organic.
- `source` names the offline transcription kind
  (`creator_center_manual_export`, `creator_center_screenshot_transcription`,
  `creator_center_manual_reading` or `operator_manual_transcription`).
- The observation must fall in the 48h window: 36–60 hours after publication
  (`T+48H` in `platform_learning_loop.WINDOW_HOURS`).
- The video must already exist once in the account's local `content-index.csv`
  as a published `video` entry with the same `content_id`, platform, account,
  `published_at` and canonical URL.
- Replay-safe: importing the identical file again returns `REPLAYED` and writes
  nothing new. A different row for the same video/window is refused for manual
  reconciliation rather than overwritten.
- Never auto-publish. The tool only writes ignored local files.

## Input JSON (`contentops.video-feedback-48h-input/v1`)

Placeholder example only (replace every value with the operator's own reading):

```json
{
  "schema": "contentops.video-feedback-48h-input/v1",
  "platform": "douyin",
  "account": "x-superplay-1024",
  "content_id": "example-video-001",
  "post_url": "https://www.douyin.com/video/0000000000000000000",
  "published_at": "2026-12-01T10:00:00+08:00",
  "observed_at": "2026-12-03T10:00:00+08:00",
  "duration_s": 45,
  "metrics": {
    "retention_3s_pct": 62.5,
    "completion_rate_pct": 31.2,
    "avg_play_s": 18.4,
    "plays": 1200,
    "likes": 30,
    "comments": 4
  },
  "comment_keywords": ["opening hook", "pacing"],
  "organic": true,
  "source": "creator_center_manual_export",
  "note": "placeholder example only"
}
```

| Field | Rule |
|---|---|
| `schema` | exactly `contentops.video-feedback-48h-input/v1` |
| `platform` | `douyin` or `bilibili` |
| `account` | registered account slug that allows the platform |
| `content_id` | lowercase slug matching the publication index |
| `post_url` | canonical HTTPS video URL, no query, fragment, port or trailing slash |
| `published_at`, `observed_at` | timezone-aware ISO timestamps; age 36–60 hours |
| `duration_s` | positive number of seconds |
| `metrics.retention_3s_pct` | number in 0..100 |
| `metrics.completion_rate_pct` | number in 0..100 |
| `metrics.avg_play_s` | number in 0..`duration_s` |
| `metrics.plays` / `likes` / `comments` | optional non-negative integers (booleans refused) |
| `comment_keywords` | list of strings; trimmed, truncated to 40 chars, deduped, capped at 50 |
| `organic` | must be literally `true` |
| `source` | offline transcription kind listed above |
| `note` | optional string, at most 500 characters |

Canonical video URL rule:

- Douyin: `https://www.douyin.com/video/<digits, 1..24>`
- Bilibili: `https://www.bilibili.com/video/BV<10 alphanumerics>`

## Commands

```bash
python scripts/video_feedback_48h.py import --input feedback.json
python scripts/video_feedback_48h.py analyze --platform douyin --account x-superplay-1024
python scripts/video_feedback_48h.py analyze --platform douyin --account x-superplay-1024 --content-id example-video-001
python scripts/video_feedback_48h.py template
```

`--data-dir` defaults to `.local/platform-learning` (the same local directory
used by `scripts/platform_learning_loop.py`). Exit code 0 means the command ran;
exit code 2 means refused/blocked with a JSON reason on stderr. Add `--json` to
make the machine-readable output explicit; JSON is the default for every
subcommand.

## Storage (ignored `.local` only)

```text
.local/platform-learning/
  metric-snapshots.csv
  feedback-48h/records.jsonl
  learning/feedback-48h/latest.json
  learning/feedback-48h/history/<report_id>.json
  learning/feedback-48h/<report_id>.template.json
  learning/feedback-48h/<report_id>.template.md
  learning/feedback-48h/latest.template.json
  learning/feedback-48h/latest.template.md
```

- `metric-snapshots.csv` gains one row with `window=T+48H`,
  `metric_definition_version=creator_center_48h_v1`, `metric_source=native_manual`,
  `data_access=available`, `organic_paid=organic`, `avg_watch_time=avg_play_s`,
  `completion_or_retention=completion_rate_pct`, `views_or_reads=plays` (when
  given), `likes`, `comments`, and a short attestation note with the input
  SHA-256. Nothing in it is written inside the repository outside `.local/`.
- `feedback-48h/records.jsonl` stores one canonical JSON object per line with
  the 48h-only fields: `retention_3s_pct`, `avg_play_s`, `duration_s`,
  `comment_keywords`, `source`, `organic`, `input_sha256`, `imported_at` and
  identity fields.
- Raw metrics are local user-supplied data and are gitignored; never `git add -f`
  them or commit an input with real account numbers.

## Same-length band analysis

`analyze` compares each video only with 48h records for the same platform,
account, window, metric definition and **duration band**:

| Band | Duration (seconds) |
|---|---|
| `le_30s` | 0 < d ≤ 30 |
| `31_60s` | 30 < d ≤ 60 |
| `61_120s` | 60 < d ≤ 120 |
| `121_300s` | 120 < d ≤ 300 |
| `gt_300s` | d > 300 |

The minimum comparable sample per band is 5 (`MIN_BAND_SAMPLE`, matching the
existing `platform_learning_loop` threshold). With at least 5 records in the
band the cohort status is `DESCRIPTIVE_ONLY`: the report gives cohort medians
(3-second retention, completion rate, average play ratio, top comment keywords)
and each video's deltas against its band median. With fewer records the status
is `INSUFFICIENT_DATA` and deltas stay `null`. Different duration bands are
never compared with each other.

The analysis is descriptive only. It has no absolute numeric threshold and no
pass/fail verdict; it never proposes a topic, starts production or publishes.

## Fill-in feedback form (`contentops.learning-feedback-48h/v1`)

`template` reads the latest ANALYSIS report and writes a JSON and Markdown
fill-in form. The form is not an automatic decision:

- `observations` — copied numbers from ANALYSIS only: per-video metrics, band,
  cohort size, band medians and status; no interpretation.
- `interpretation_hypothesis` — blank prompt for the reviewer's hypothesis.
- `next_single_variable` — blank prompt for exactly one variable to test next.
- `guardrails` — fixed list: no absolute thresholds, no claim without evidence,
  no auto-publish, human review required.
- `decision` — blank choice among `CONTINUE`, `ADJUST`, `PAUSE`, `INCONCLUSIVE`
  plus blank `reviewer`, `date` and `rationale` fields.
- `human_review: REQUIRED`, `production_authorized: false`,
  `publish_authorized: false`, `network_used: false`.

A named human reviewer fills the interpretation, the single next variable and
the decision; a template with a blank decision is not a decision.

## Related

- [PLATFORM-LOCAL-LEARNING-LOOP.md](PLATFORM-LOCAL-LEARNING-LOOP.md)
- [METRICS-REVIEW.md](METRICS-REVIEW.md)
- [CONTENT-LIFECYCLE-STAGES.md](CONTENT-LIFECYCLE-STAGES.md)
