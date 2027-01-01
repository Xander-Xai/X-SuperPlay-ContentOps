# ADR-026: HyperFrames + Remotion as the single video render line; Easel retired from rendering

Status: **Accepted — Owner directive, 2026-12-31**
Date: 2026-12-31
Issues: [#464](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/464), [#550](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/550), [#251](https://github.com/Xander-Xai/X-SuperPlay-ContentOps/issues/251)
Supersedes / refines: ADR-023 Draft (`ADR-023-compositor-policy.md`, evaluation-only gate), `docs/MOTION-WORKFLOW-SPEC.md` §1 sole-compositor clause, and Easel-as-episode-compositor clauses in ADR-007 / ADR-016 only insofar as episode rendering is concerned.

## Context

The repository accumulated multiple video render entries: Easel `assemble.py` (full-episode slot concat), Remotion (2–8 s silent scene clips), Huashu variants, Manim, Motion Canvas, and an import-only HyperFrames pin at `0.8.222` alongside `0.8.33` and `0.10.46` references. Host skills (`hyperframes`, `remotion-render`, `huashu-art-motion`) teach coding agents to run bare `npx ... render` or `ffmpeg concat` commands outside ContentOps rights/claim/QC/receipt boundaries. Different agents picked different engines, found none of them a complete chain, and produced slideshow cuts (`image_motion=static`, one placement per sentence) or bypassed `make_content`.

On 2026-12-31 the Owner explicitly directed:
- the main video line is **HyperFrames and Remotion**;
- **Easel is removed from rendering and kept only as the workbench** (see ADR-028), not a video engine;
- HyperFrames **0.8 series pins are retired and unified on 0.10** (pinned `0.10.84`);
- redundant engines/paths are to be removed rather than piled up, and coding-agent choice of ad-hoc engines must stop;
- selectively absorb capabilities/recipes of other tools, never add parallel render runtimes.

## Decision

### D1 — One master timeline and one episode renderer

**HyperFrames `0.10.84`** is the **sole episode timeline and final episode compositor**.
- One pinned local package installation (`extensions/hyperframes-composer` with committed `package-lock.json`, `runtime/hyperframes.lock.json`, single version source `src/contentops/media/hyperframes_runtime.py`), never bare `npx`.
- Render execution goes through the controlled adapter (`src/contentops/media/hyperframes_render.py`) with `--strict`, `--no-best-effort`, atomic candidate promotion, ffprobe facts and a SHA-256-bound receipt that always keeps `production_ready: false` and `publish_authorized: false`.
- The adapter resolves an installed local Chrome via `HYPERFRAMES_BROWSER_PATH` (no browser auto-download at render time) and sets `HYPERFRAMES_RENDER_LOCK=off` with bounded timeouts so lock or download waits cannot hang production silently.

### D2 — Remotion is a component/template source, not a second renderer in the master line

Remotion React templates (`extensions/animation-remotion`) supply the visual component language (TitleCard, AnnotationCard, flow/recording-mark patterns). They are **translated natively** to HyperFrames HTML + GSAP sub-compositions/overlays following the official `remotion-to-hyperframes` contract (`spring`/`interpolate` → deterministic timeline offsets, percentage width bars → fixed-size blocks scaled via `scaleX`, `box-sizing: border-box` once, banned `useState`/wall-clock hooks excluded).

- `remotion render` / `@remotion/cli` is **not** invoked on the master render path.
- Remotion license remains the two-tier Remotion License (Free for individuals / organizations up to 3 employees to create videos commercially; no reselling a Remotion derivative). `@remotion/player` is **not MIT** and is not required for web preview (browser-native HTML5 `<video>` suffices).

### D3 — Third-party tools and engines: absorb recipes, never parallel renderers

- **Framer Motion (`motion`)**: **not** imported into render compositions. Official Remotion docs state there is no Framer Motion integration and all animations must be driven by `useCurrentFrame()`; Framer Motion `animate` uses wall-clock timing without external seek. Only spring parameter tables and variant/stagger choreography are absorbed (mapped to GSAP offsets/easing).
- **Motion Canvas / Manim / Huashu / OpenMotion / OpenMontage**: absorb motion vocabulary, beat/gap structure, check algorithm ideas (duplicate-slot detection, cut perceptibility, static-hold limits) as self-written scene-plan data or Python QC logic. No parallel render subprocess (`render.py`, `manim render`, Motion Canvas editor bridge) on the master chain.
- **Subtitles**: one caption owner — the **HyperFrames captions track** (`data-track-kind="captions"`, HTML + GSAP) fed by MiniMax `asr-1.0` word timestamps (see ADR-027). No second ASS/SRT burn pass and no `@remotion/captions` React runtime.

### D4 — Upstream pin and freeze boundary

`runtime/easel-pins.json` and frozen upstream source bytes are **not** edited by this ADR. Easel `assemble.py` is retired from ContentOps production routing (adapter call sites and redundant render scripts are removed in the contract cleanup slice once v2 end-to-end verification passes, with tests and `config/ci/test-suites.json` updated in the same PR). `#464` is answered by this ADR: master compositor = HyperFrames `0.10.84`, Remotion = template source, Easel = workbench only. New `engine_registry`/`compositor.py` parallel-compositor registries are still not introduced.

## Consequences

- Coding agents get one deterministic target (HyperFrames master composition) instead of five interchangeable renderers; partial renders (`--start`/`--end`) serve animatic previews from the same composition.
- Two-phase checks (`hyperframes check` + technical/visual QC on promoted bytes) and hash-bound receipts remain mandatory; a render PASS never sets `production_ready`.
- Existing v1 Easel-based modules are retired in staged PRs rather than deleted unilaterally in a single red-CI commit; deletion tickets must remove corresponding tests/suite entries together so `run_ci_tests.py --verify-coverage` stays green.
