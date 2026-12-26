# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`docs/GLOSSARY.md`** (Chinese mirror: `docs/GLOSSARY.zh-CN.md`): canonical terminology for `X-SuperPlay-ContentOps`.
- **`docs/adr/`**: read ADRs that touch the area you're about to work in (`ADR-001` through `ADR-022`).
- **`docs/SPEC-PLATFORM-DELIVERY-AUTOMATION.md`**: active contract for the seven graphic delivery entries, brief/receipt/account locks, and fail-closed gates.

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. Note that this repository stores its glossary at `docs/GLOSSARY.md` (single-context layout) rather than the repository root, in accordance with `docs/FILE-PLACEMENT-POLICY.md`.

## File structure

Single-context repo:

```
/
├── CLAUDE.md
├── AGENTS.md
├── docs/
│   ├── GLOSSARY.md
│   ├── GLOSSARY.zh-CN.md
│   ├── agents/
│   │   ├── issue-tracker.md
│   │   ├── triage-labels.md
│   │   └── domain.md
│   └── adr/
│       └── ADR-*.md
├── src/contentops/
└── scripts/
```

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `docs/GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in `docs/GLOSSARY.md` yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (update `docs/GLOSSARY.md` and `docs/GLOSSARY.zh-CN.md` together).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-015 (platform placeholders and content bundle), but worth reopening because…_
