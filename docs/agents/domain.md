# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Layout

Single-context repo. The domain docs already exist and are not at the repo root:

- **`docs/GLOSSARY.md`** — the canonical glossary (English codebase vocabulary). Use its terms in issue titles, hypotheses and test names.
- **`docs/adr/`** — architecture decision records (`ADR-001` … `ADR-022`). Read the ones touching the area you are about to work in.
- **`docs/CURRENT-STATE.md`** — what actually runs today, and what is `NOT_RUN`.
- **`docs/DEVELOPMENT-STANDARD.md`** and **`AGENTS.md`** — how code must be written, verified and committed in this repo.
- **`docs/DOC-SYNC.md`** — which docs must be updated in the same change as which code.

## Before exploring, read these

- `docs/GLOSSARY.md`
- the relevant `docs/adr/*.md`
- `docs/CURRENT-STATE.md` and the relevant `docs/SPEC-*.md` / `docs/PRD-*.md`

If a file doesn't exist, **proceed silently**. Don't flag its absence; don't suggest creating it upfront. `/domain-modeling` creates new ADRs lazily when a decision actually gets resolved.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `docs/GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Repo-specific doc rules

- Tier-1 docs are bilingual: editing an English Tier-1 doc requires the matching `.zh-CN.md` mirror in the same change (see `docs/DOC-SYNC.md` and `scripts/check_i18n.py`).
- Every tracked doc in `config/docs/doc-freshness.json` carries `> Last verified: YYYY-MM-DD`; bump it only after re-reading the diff.
- Never write an unmeasured number as fact. Use `NOT_RUN` or "示例/假设" (example / assumption).
- New ADRs go in `docs/adr/` as `ADR-<next number>-<slug>.md`, continuing the existing numbering.

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (m5 evidence production chain), but worth reopening because…_
