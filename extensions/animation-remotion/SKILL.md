---
name: contentops-remotion-clips
description: >
  ContentOps clip renderer pointer for pinned Remotion 4.0.551 templates.
  Discovery only. It does not authorize execution, publication, or counting
  a generated clip as a screen recording.
version: 0.1.0
owner: contentops
language: zh-CN
upstream: remotion-dev/remotion@4.0.551
---

# contentops-remotion-clips

This directory holds ContentOps-owned compositions. Remotion source is not
vendored. Official agent skills are installed in the host shared skill store
and are not copied into this repository. Production render still uses the
pinned runtime in `runtime/remotion.lock.json`.

Render through `scripts/animation_render.py`. Easel remains the episode compositor.
