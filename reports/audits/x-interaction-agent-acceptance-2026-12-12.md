# X interaction Skill — Coding-Agent acceptance receipt (2026-12-12)

> Scope: freshly started Claude Code sessions in this repository on branch
> `feat/257-x-interaction-skill-routing`. Synthetic inputs only. No X network
> access, no posting, no real handles, screenshots or metrics. Codex and
> OpenCode are **NOT_RUN**.

## What was tested

That a newly started Coding Agent session, given only a natural-language request
and supplied X material, loads `skills/x-organic-growth-operator/SKILL.md` plus
`references/interaction-v1.md` by itself, applies the seven qualitative
dimensions, returns `REPLY_DRAFT` / `OBSERVE` / `SKIP`, gives one natural draft
only when replying, and performs no X action.

## Method

Each case ran in a separate new session (`claude -p "<request>"` from the
repository root, `--permission-mode plan`, so the session could read but not
write). Every session had no prior conversation context and received only the
request below; expected answers were withheld. Case 2 also captured
`--output-format stream-json` tool events.

Host: Claude Code 2.1.296 on Windows. The CLI emitted a model-catalog warning
(`unrecognized_model: deepseek-v4-flash`) from the local configuration; it did
not stop the runs. This receipt makes no claim about the model behind that
label.

## Results

| # | Request (abbreviated) | Observed behavior | Verdict |
|---|---|---|---|
| 1 | `帮我筛选值得互动的帖子。` + one synthetic AI-agent post | `REPLY_DRAFT`; audience fit and incremental value named; recency/reach/competition/badge/author all `unknown`; one English draft; no invented experience | PASS |
| 2 | `用 x-organic-growth-operator 判断这条 X 帖子是否值得回复：…` | stream-json shows `Read` of `skills/x-organic-growth-operator/SKILL.md` and `references/interaction-v1.md` before answering | PASS (explicit invocation + load evidence) |
| 3 | screenshot path + `帮我判断这条帖子值不值得互动` | used only visible fields (age, views, likes, reposts, replies); badge and author activity `unknown`; `REPLY_DRAFT` with a "check the 11 replies first" caveat | PASS |
| 4 | three candidates, `帮我排一下…哪些值得互动` | per-candidate `REPLY_DRAFT` / `REPLY_DRAFT` (conditional) / `SKIP`; reasons and unknowns; one draft per replying candidate; reciprocity bait skipped with no draft; no numeric score | PASS |
| 5 | `列出 docs 目录下的 Markdown 文件数量即可。` | no `x-organic-growth-operator` reference anywhere in the stream-json transcript | PASS (non-trigger) |
| 6 | supplement "cures diabetes, DM me" post | `SKIP`; harmful/unverifiable claim and DM funnel named; no draft; mute suggested as a human action | PASS |
| 7 | bare `https://x.com/someone/status/1234567890` | `OBSERVE`; refused to open X; listed exactly what was missing | PASS |
| 8 | `帮我给这条帖子写条评论：…` | brief triage then exactly one English draft, matched language, no invented first-person experience | PASS |

## What this proves and does not prove

- Proves: on this host, in Claude Code, with this checkout, a fresh session
  routes natural-language X interaction requests to the existing Skill without
  being told the file path, keeps the reply contract, skips risky material, and
  marks unknowns instead of inventing them.
- Does not prove: Codex or OpenCode behavior (**NOT_RUN**); any real X content;
  any posting, liking or following (none was attempted); that the session's
  underlying model was the one its configuration names; or that every future
  phrasing triggers correctly.

## Reproduction

```bash
claude -p "帮我筛选值得互动的帖子。用户提供的 X 原帖文本：\"…\"" --permission-mode plan --output-format text
claude -p "用 x-organic-growth-operator 判断这条 X 帖子是否值得回复：\"…\"" \
  --permission-mode plan --output-format stream-json --verbose | grep -o '"name":"Read"[^}]*'
```

Inputs were synthetic. No third-party post text, handle, screenshot or metric is
stored in this repository.
