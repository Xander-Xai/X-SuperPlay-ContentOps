# Project read-through

## Files read

- `scripts/make_content.py` records the production intent, runs the gates and is the single gated entry.
- `scripts/production_gates.py` defines the gate contract (account, copy review, evidence links, asset sufficiency, runtime readiness, pre-copy research).
- `src/contentops/workflow/m5_narration_stage.py` owns narration synthesis; the MiniMax path requires an explicit voice and a subscription credential.
- `src/contentops/media/minimax_speech.py` and `src/contentops/media/billing_guard.py` gate the subscription speech path.
- `projects/e2e-fi-fifo-evidence/sources/replay_fifo.py` and its output `projects/e2e-fi-fifo-evidence/sources/replay.json` are the model and its standard output.
- `docs/RUNBOOK.md` and `docs/CONTENT-LIFECYCLE-STAGES.md` record the two production lines and stable entry commands.

## Findings

- The FIFO numbers on screen are the repository's own logical-time model output: arrival 1 s for both experiments, start 4 s / wait 3 s (service 4 s) and start 6 s / wait 5 s (service 6 s).
- Only one request occupies the processing slot at a time; the other waits in arrival order.
- The model covers queue order only and is not an online measurement.
- The account is EXPLANATORY: diagrams and animation may explain, and generated visuals are never claim evidence.

