# 06: Independent Two-Axis Code Review and Final Gate Closeout

**What to build:** Run an independent, fresh-context two-axis `code-review` (Standards + Spec) across `git diff 14410bc0...HEAD`, resolve any verified findings, verify all hypothesis measurements in `spec.md`, run the full local developer gate (`python scripts/dev_check.py`) plus the standardized offline E2E graphic suite, and deliver an honest acceptance summary.

**Blocked by:** 02, 03, 04, 05

**Status:** ready-for-agent

- [ ] Two fresh-context parallel review subagents run: Standards axis (repo rules + Fowler smell baseline) and Spec axis (`.scratch/graphic-workflow-e2e-and-perf/spec.md`), reported separately without merging axes
- [ ] Any hard standard violation or missing/broken spec requirement is fixed and re-verified
- [ ] All tickets `01`–`05` have `Status: done` and matching commits referencing ticket numbers; `spec.md` hypothesis ledger records measured values or honest `NOT_RUN` / `NOT_MEASURED`
- [ ] `python tests/test_graphic_e2e_offline.py` passes
- [ ] `python scripts/dev_check.py` passes (all repo policy, subprocess policy, skill references, docs, i18n, `test_basic.py`, whitespace)
- [ ] `git status --porcelain` is clean (zero invisible uncommitted changes or untracked non-gitignored files)
