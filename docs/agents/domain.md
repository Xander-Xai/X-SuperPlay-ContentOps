# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`docs/GLOSSARY.md`** (Chinese mirror: `docs/GLOSSARY.zh-CN.md`): canonical terminology for `X-SuperPlay-ContentOps`.
- **`docs/adr/`**: read ADRs that touch the area you're about to work in (especially `ADR-001` Easel runtime, `ADR-005` human approval, `ADR-007` M5 evidence chain, `ADR-015` platform registry, `ADR-021` stable production gates, `ADR-022` Easel v0.3.0).
- **`docs/SPEC-VIDEO-AROLL-BROLL.md`** & **`docs/QUALITY-STANDARD.md`**: active contracts for the VIDEO track.

## File structure

Single-context repo:

```text
/
├── AGENTS.md
├── CLAUDE.md
├── docs/
│   ├── GLOSSARY.md
│   ├── GLOSSARY.zh-CN.md
│   ├── agents/
│   │   ├── issue-tracker.md
│   │   ├── triage-labels.md
│   │   └── domain.md
│   └── adr/
│       └── ADR-*.md
├── scripts/
└── src/contentops/
```

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `docs/GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, flag it explicitly rather than inventing competing terms.

## Flag ADR conflicts

If your output contradicts an existing ADR or `AGENTS.md` red line (frozen Easel v0.3.0, fail-closed gates, no auto-publish, `allow_payg: false`, `production_ready: false` without human review), surface it explicitly rather than silently overriding:

> _Contradicts ADR-XXX (...), stopping for Owner decision because…_
