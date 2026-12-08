"""Unified plugin contract for video scene engines (`BaseSceneEngine`).

All video scene generators (`HyperFramesEngine`, `ManimEngine`, future engines)
implement `BaseSceneEngine` consuming `BeatSpec` + account-merged `design_tokens`
and returning standardized `RenderedClip` artifacts measured by ffprobe.
"""

from __future__ import annotations

import json
import os
import shutil
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from contentops.media.engine_router import EngineRouter

ROOT = Path(__file__).resolve().parents[3]


class EngineRenderError(RuntimeError):
    """Base error raised when a scene engine fails or rejects invalid inputs."""


class EngineUnavailableError(EngineRenderError):
    """Raised when an active engine runtime (e.g. Manim venv) is unavailable.

    Callers MUST surface this error explicitly and MUST NOT silently fall back
    to another engine.
    """


@dataclass(frozen=True)
class BeatSpec:
    """Engine-agnostic input specification for rendering a single beat/scene."""

    beat_id: str
    start_ms: int
    end_ms: int
    duration_ms: int
    beat_type: str
    payload: Dict[str, Any] = field(default_factory=dict)
    trigger_keyword: Optional[str] = None
    transition: str = "hard_cut"
    transition_duration_s: float = 0.0
    chapter_boundary: bool = False

    def __post_init__(self) -> None:
        if self.duration_ms <= 0:
            raise EngineRenderError(f"BeatSpec {self.beat_id!r}: duration_ms must be positive ({self.duration_ms})")
        if self.end_ms < self.start_ms:
            raise EngineRenderError(f"BeatSpec {self.beat_id!r}: end_ms ({self.end_ms}) < start_ms ({self.start_ms})")


@dataclass(frozen=True)
class RenderedClip:
    """Standardized scene output returned by every `BaseSceneEngine`."""

    beat_id: str
    engine_id: str
    clip_path: Path
    target_duration_ms: int
    actual_duration_ms: int
    drift_ms: int
    width: int = 1080
    height: int = 1920
    fps: int = 30
    metadata: Dict[str, Any] = field(default_factory=dict)


def _hidden_run(cmd: List[str], *, cwd: Path = ROOT, env: Optional[Dict[str, str]] = None, timeout: int = 300):
    import sys

    scripts_dir = str(ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from process_utils import hidden_run

    return hidden_run(cmd, cwd=str(cwd), env=env, timeout=timeout)


def probe_video_stream(video_path: Path) -> Tuple[int, int, int, float]:
    """Return `(duration_ms, width, height, fps)` via ffprobe."""
    if not video_path.is_file():
        raise EngineRenderError(f"rendered clip missing: {video_path}")
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate:format=duration",
        "-of", "json", str(video_path),
    ]
    proc = _hidden_run(cmd, timeout=60)
    if proc.returncode != 0:
        raise EngineRenderError(f"ffprobe failed for {video_path}: {(proc.stderr or '')[:300]}")
    try:
        info = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        raise EngineRenderError(f"ffprobe returned invalid JSON for {video_path}: {exc}") from None
    streams = info.get("streams") or []
    stream0 = streams[0] if streams else {}
    width = int(stream0.get("width") or 0)
    height = int(stream0.get("height") or 0)
    rate_raw = str(stream0.get("r_frame_rate") or "30/1")
    fps = 30.0
    if "/" in rate_raw:
        num, den = rate_raw.split("/", 1)
        if float(den or 1) > 0:
            fps = float(num or 30) / float(den or 1)
    elif rate_raw:
        fps = float(rate_raw)
    dur_s = float((info.get("format") or {}).get("duration") or 0.0)
    return int(round(dur_s * 1000.0)), width, height, round(fps, 3)


def _write_silence_wav(path: Path, duration_ms: int, sample_rate: int = 32000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(round((max(200, duration_ms) / 1000.0) * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * frames)


def _merge_design_tokens(
    account_slug: str,
    design_tokens: Mapping[str, Any],
    *,
    theme: Optional[str] = None,
) -> Dict[str, Any]:
    req_theme = str(theme or "").strip() or None
    themes_map = design_tokens.get("themes") or {}
    if req_theme and req_theme in themes_map:
        t_cfg = themes_map[req_theme]
        t_pal = dict(t_cfg.get("palette") or {})
        if "background" in t_pal and "base" not in t_pal:
            t_pal["base"] = t_pal["background"]
        safe = dict(((design_tokens.get("safe_zones") or {}).get("douyin")) or design_tokens.get("safe_zone") or {})
        return {
            "theme": req_theme,
            "palette": t_pal,
            "surface_style": dict(t_cfg.get("surface_style") or {}),
            "safe_zone": safe,
            "typography": dict(design_tokens.get("typography") or {}),
        }
    pal = dict(design_tokens.get("palette") or {})
    overrides = dict((((design_tokens.get("account_overrides") or {}).get(account_slug)) or {}).get("palette") or {})
    merged_pal = {**pal, **overrides}
    # Normalize "background" -> "base" expected by HyperFrames templates
    if "background" in merged_pal and "base" not in merged_pal:
        merged_pal["base"] = merged_pal["background"]
    safe = dict(((design_tokens.get("safe_zones") or {}).get("douyin")) or design_tokens.get("safe_zone") or {})
    return {
        "theme": None,
        "palette": merged_pal,
        "surface_style": {},
        "safe_zone": safe,
        "typography": dict(design_tokens.get("typography") or {}),
    }


MAX_MANIM_STATIC_SUB_BEAT_MS = 4000
TARGET_MANIM_SUB_BEAT_STEP_MS = 3000
VALID_SUB_BEAT_ACTIONS = frozenset({"reveal", "highlight", "focus", "expand_node", "trace"})


def build_manim_sub_beats(
    duration_ms: int,
    payload: Mapping[str, Any],
    *,
    max_interval_ms: int = TARGET_MANIM_SUB_BEAT_STEP_MS,
) -> List[Dict[str, Any]]:
    """Plan time-anchored `sub_beats` spaced every 2.5-3.5s for any Manim beat > 4.0s."""
    dur = int(duration_ms)
    if dur <= MAX_MANIM_STATIC_SUB_BEAT_MS:
        return []
    step_ms = max(2500, min(3500, int(max_interval_ms)))
    items: List[str] = []
    for key in ("events", "focus_terms", "formula_steps", "steps", "nodes", "points", "variables", "tokens", "series"):
        raw = payload.get(key)
        if isinstance(raw, list) and raw:
            for idx, entry in enumerate(raw):
                if isinstance(entry, dict):
                    lbl = str(
                        entry.get("expr")
                        or entry.get("label")
                        or entry.get("title")
                        or entry.get("symbol")
                        or entry.get("text")
                        or entry.get("node")
                        or entry.get("callout")
                        or f"step-{idx + 1}"
                    )
                else:
                    lbl = str(entry)
                items.append(lbl[:32])
            break
    if not items:
        headline = str(payload.get("headline") or payload.get("title") or "关键步骤")[:24]
        items = [f"{headline} · 拆解", f"{headline} · 聚焦", f"{headline} · 收敛"]

    # Place anchors every 2.5-3.5s across [0, dur] so no visual gap exceeds 4.0s.
    anchors: List[int] = [0]
    n_segments = max(2, (dur + step_ms - 1) // step_ms)
    actual_step = dur / float(n_segments)
    for idx in range(1, n_segments):
        anchors.append(int(round(idx * actual_step)))

    actions = ("reveal", "expand_node", "highlight", "focus", "trace")
    sub_beats: List[Dict[str, Any]] = []
    for idx, at_ms in enumerate(anchors):
        target_idx = idx % len(items)
        action = actions[0] if idx == 0 else actions[1 + ((idx - 1) % (len(actions) - 1))]
        sub_beats.append({
            "id": f"sb-{idx + 1}",
            "at_ms": int(at_ms),
            "action": action,
            "target_index": target_idx,
            "label": items[target_idx],
        })
    return sub_beats


def validate_manim_sub_beats(
    duration_ms: int,
    sub_beats: Any,
    *,
    max_gap_ms: int = MAX_MANIM_STATIC_SUB_BEAT_MS,
) -> List[Dict[str, Any]]:
    """Enforce that any Manim beat > 4.0s declares time-anchored sub_beats with no > 4.0s gap."""
    dur = int(duration_ms)
    if not sub_beats:
        if dur > MAX_MANIM_STATIC_SUB_BEAT_MS:
            raise EngineRenderError(
                f"Manim beat duration {dur}ms > {MAX_MANIM_STATIC_SUB_BEAT_MS}ms requires "
                "time-anchored `sub_beats` every 2.5-3.5s"
            )
        return []
    if not isinstance(sub_beats, list):
        raise EngineRenderError("Manim `sub_beats` must be a list of timed step objects")

    normalized: List[Dict[str, Any]] = []
    for idx, item in enumerate(sub_beats):
        if not isinstance(item, Mapping):
            raise EngineRenderError(f"Manim sub_beats[{idx}] must be an object")
        raw_at = item.get("at_ms")
        if raw_at is None:
            raw_at = item.get("offset_ms", item.get("start_ms"))
        if raw_at is None:
            raise EngineRenderError(f"Manim sub_beats[{idx}] missing `at_ms` time anchor")
        at_ms = int(raw_at)
        if at_ms < 0 or at_ms > dur:
            raise EngineRenderError(
                f"Manim sub_beats[{idx}] at_ms={at_ms} outside beat [0, {dur}]"
            )
        action = str(item.get("action") or "highlight").strip().lower()
        if action not in VALID_SUB_BEAT_ACTIONS:
            raise EngineRenderError(
                f"Manim sub_beats[{idx}] unsupported action {action!r}; allowed {sorted(VALID_SUB_BEAT_ACTIONS)}"
            )
        normalized.append({
            "id": str(item.get("id") or f"sb-{idx + 1}"),
            "at_ms": at_ms,
            "action": action,
            "target_index": int(item.get("target_index", idx)),
            "label": str(item.get("label") or ""),
        })

    normalized.sort(key=lambda r: r["at_ms"])
    if dur > MAX_MANIM_STATIC_SUB_BEAT_MS:
        if len(normalized) < 2:
            raise EngineRenderError(
                f"Manim beat duration {dur}ms > {MAX_MANIM_STATIC_SUB_BEAT_MS}ms requires >= 2 `sub_beats`"
            )
        points = [0, *(row["at_ms"] for row in normalized), dur]
        for prev_t, next_t in zip(points, points[1:]):
            if next_t - prev_t > max_gap_ms:
                raise EngineRenderError(
                    f"Manim sub_beats gap {prev_t}ms..{next_t}ms ({next_t - prev_t}ms) exceeds {max_gap_ms}ms limit"
                )
    return normalized


class BaseSceneEngine(ABC):
    """Abstract contract for every video scene rendering backend."""

    engine_id: str = ""

    @abstractmethod
    def probe(self) -> Dict[str, Any]:
        """Return readiness details dict with at least ``available: bool``."""

    @abstractmethod
    def render_beat(
        self,
        beat: BeatSpec,
        design_tokens: Mapping[str, Any],
        *,
        work_dir: Path,
        out_path: Path,
        context: Optional[Mapping[str, Any]] = None,
    ) -> RenderedClip:
        """Render ``beat`` into ``out_path`` and return measured ``RenderedClip``."""


class HyperFramesEngine(BaseSceneEngine):
    """Concrete ``BaseSceneEngine`` adapter backed by ``scripts/render_hyperframes.py``."""

    engine_id = "hyperframes"

    def probe(self) -> Dict[str, Any]:
        npx_bin = shutil.which("npx")
        tpl_ok = (ROOT / "templates" / "video" / "tech-demo-pip" / "index.html").is_file()
        if not npx_bin:
            return {"available": False, "engine_id": self.engine_id, "reason": "npx not found on PATH"}
        if not tpl_ok:
            return {"available": False, "engine_id": self.engine_id, "reason": "locked template tech-demo-pip missing"}
        return {"available": True, "engine_id": self.engine_id, "npx": npx_bin}

    def render_beat(
        self,
        beat: BeatSpec,
        design_tokens: Mapping[str, Any],
        *,
        work_dir: Path,
        out_path: Path,
        context: Optional[Mapping[str, Any]] = None,
    ) -> RenderedClip:
        import sys

        ctx = dict(context or {})
        skip_render = bool(ctx.get("skip_render", False))
        if not skip_render:
            status = self.probe()
            if not status["available"]:
                raise EngineUnavailableError(status["reason"])

        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import render_hyperframes as rh  # noqa: E402

        account_slug = str(ctx.get("account_slug") or "x-superplay-1024")
        project_dir = Path(ctx["project"]).resolve() if ctx.get("project") else None
        template = str(ctx.get("template") or "tech-demo-pip")
        theme = str(ctx.get("theme") or "").strip() or None
        asset_base_dir = Path(ctx["asset_base_dir"]) if ctx.get("asset_base_dir") else ROOT
        merged_tokens = _merge_design_tokens(account_slug, design_tokens, theme=theme)

        custom_scene_ref = str(ctx.get("custom_scene") or beat.payload.get("custom_scene") or "").strip()
        bespoke_scene: Optional[Dict[str, Any]] = None
        if custom_scene_ref:
            if project_dir is None:
                raise EngineRenderError("HyperFrames bespoke custom_scene requires context['project']")
            from contentops.media.engine_router import EngineRouteError

            try:
                bespoke_scene = EngineRouter(root=ROOT).resolve_bespoke_scene(
                    project_dir,
                    custom_scene_ref,
                    account_or_dna=account_slug,
                    beat_type=str(ctx.get("capability_slot") or beat.beat_type or "") or None,
                    explicit_engine="hyperframes",
                )
            except EngineRouteError as exc:
                raise EngineRenderError(str(exc)) from None

        work_dir.mkdir(parents=True, exist_ok=True)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        # Keep generated silence WAV outside work_dir since hydrate_composition resets work_dir.
        # Avoid leading '.' so static HTTP servers during hyperframes check/render never return 404.
        audio_path = work_dir.parent / f"_{beat.beat_id}-silence.wav"
        _write_silence_wav(audio_path, beat.duration_ms)

        raw_wt = ctx.get("word_timestamps_doc")
        sliced_words: List[Dict[str, Any]] = []
        if isinstance(raw_wt, Mapping) and raw_wt.get("words"):
            for item in raw_wt["words"]:
                ws = int(item.get("start_ms", 0))
                we = int(item.get("end_ms", ws))
                if we <= beat.start_ms or ws >= beat.end_ms:
                    continue
                sliced_words.append({
                    "word": str(item.get("word") or ""),
                    "start_ms": max(0, ws - beat.start_ms),
                    "end_ms": min(beat.duration_ms, max(1, we - beat.start_ms)),
                })
        if not sliced_words:
            sliced_words = [
                {
                    "word": str(beat.trigger_keyword or beat.payload.get("headline") or beat.beat_id)[:12],
                    "start_ms": 0,
                    "end_ms": min(beat.duration_ms, 800),
                }
            ]
        wt_doc = {
            "schema": "contentops.word-timestamps/v1",
            "duration_ms": beat.duration_ms,
            "words": sliced_words,
        }

        payload_copy = dict(beat.payload)
        pack_id = str(ctx.get("template_pack") or payload_copy.get("template_pack") or "").strip()
        active_pack_id: Optional[str] = None
        if pack_id:
            from contentops.media.motion_pack import (
                MotionPackError,
                load_motion_pack,
                pack_supports_beat_type,
            )

            packs_root = Path(ctx["packs_root"]) if ctx.get("packs_root") else None
            try:
                _, pack_manifest = load_motion_pack(pack_id, packs_root=packs_root)
            except MotionPackError as exc:
                raise EngineRenderError(str(exc)) from None
            cap_slot = str(ctx.get("capability_slot") or beat.beat_type)
            has_hero_content = bool(
                payload_copy.get("media_path")
                or payload_copy.get("strike_value")
                or payload_copy.get("counter_to") is not None
                or payload_copy.get("hero_value") is not None
                or payload_copy.get("points")
                or payload_copy.get("left_points")
                or payload_copy.get("right_points")
            )
            if not has_hero_content and (
                pack_supports_beat_type(pack_manifest, beat.beat_type)
                or pack_supports_beat_type(pack_manifest, cap_slot)
            ):
                template = "motion-pack"
                active_pack_id = pack_id
                payload_copy["template_pack"] = pack_id
        beat_pips = list(payload_copy.pop("pips", None) or ctx.get("pips") or [])
        beat_index = int(ctx.get("beat_index") or 1)
        total_beats = int(ctx.get("total_beats") or 1)
        plan_spec = {
            "header": dict(ctx.get("header") or {"kicker": account_slug, "episode_tag": ""}),
            "caption_highlights": list(ctx.get("caption_highlights") or []),
            "beats": [
                {
                    "id": beat.beat_id,
                    "beat_index": beat_index,
                    "total_beats": total_beats,
                    "beat_type": beat.beat_type,
                    "start_ms": 0,
                    "trigger_keyword": None,
                    "transition": beat.transition,
                    "transition_duration_s": beat.transition_duration_s,
                    **({"template_pack": active_pack_id} if active_pack_id else {}),
                    "slots": payload_copy,
                }
            ],
            "pips": beat_pips,
        }
        if theme:
            plan_spec["theme"] = theme
        if ctx.get("captions") is not None:
            plan_spec["captions"] = list(ctx["captions"])

        timeline = rh.build_timeline(
            account_slug=account_slug,
            template=template,
            word_timestamps_doc=dict(wt_doc),
            plan_spec=plan_spec,
            audio_path=audio_path,
            template_pack=active_pack_id,
            packs_root=(Path(ctx["packs_root"]) if ctx.get("packs_root") else None),
            theme=theme,
            asset_base_dir=asset_base_dir,
            beat_index_offset=beat_index - 1,
            total_episode_beats=total_beats,
        )
        if ctx.get("embed_captions") is False:
            timeline["meta"]["hide_captions"] = True
        timeline["meta"]["word_timestamps"] = list(wt_doc["words"])
        if bespoke_scene is not None:
            timeline["meta"]["custom_scene"] = bespoke_scene["registry_key"]
            timeline["meta"]["custom_scene_dir"] = str(bespoke_scene["scene_dir"])
            timeline["meta"]["bespoke_rel_entry"] = bespoke_scene["rel_entry"]
        if ctx.get("episode_duration_ms"):
            ep_dur = max(1.0, float(ctx["episode_duration_ms"]))
            timeline["meta"]["progress_start"] = round(max(0.0, min(1.0, beat.start_ms / ep_dur)), 4)
            timeline["meta"]["progress_end"] = round(max(0.0, min(1.0, beat.end_ms / ep_dur)), 4)
        # Apply design_tokens overrides strictly without bypassing safe zones
        if not theme and merged_tokens["palette"]:
            for k in ("base", "surface", "ink", "muted", "accent", "problem"):
                if merged_tokens["palette"].get(k):
                    timeline["meta"]["palette"][k] = merged_tokens["palette"][k]
        if merged_tokens["safe_zone"]:
            timeline["meta"]["safe_zone"] = {
                **dict(timeline["meta"].get("safe_zone") or {}),
                **merged_tokens["safe_zone"],
            }
        # Enforce exact Beat duration on single-clip timeline
        timeline["meta"]["duration_ms"] = beat.duration_ms
        timeline["beats"][0]["start_ms"] = 0
        timeline["beats"][0]["end_ms"] = beat.duration_ms

        quality = str(ctx.get("quality") or "high")
        if skip_render:
            rh.validate_timeline(timeline, base_dir=asset_base_dir, enforce_pacing=False)
            rh.hydrate_composition(timeline, work_dir=work_dir, asset_base_dir=asset_base_dir)
            return RenderedClip(
                beat_id=beat.beat_id,
                engine_id=self.engine_id,
                clip_path=out_path,
                target_duration_ms=beat.duration_ms,
                actual_duration_ms=beat.duration_ms,
                drift_ms=0,
                metadata={
                    "dry_run": True,
                    "template": bespoke_scene["registry_key"] if bespoke_scene else template,
                    "beat_type": beat.beat_type,
                    **({"custom_scene": bespoke_scene["registry_key"]} if bespoke_scene else {}),
                    **({"theme": theme} if theme else {}),
                    **({"template_pack": active_pack_id} if active_pack_id else {}),
                },
            )

        receipt = rh.render_from_timeline(
            timeline,
            work_dir=work_dir,
            out_mp4=out_path,
            asset_base_dir=asset_base_dir,
            quality=quality,
            skip_render=False,
        )
        actual_ms, width, height, fps = probe_video_stream(out_path)
        return RenderedClip(
            beat_id=beat.beat_id,
            engine_id=self.engine_id,
            clip_path=out_path,
            target_duration_ms=beat.duration_ms,
            actual_duration_ms=actual_ms,
            drift_ms=actual_ms - beat.duration_ms,
            width=width or 1080,
            height=height or 1920,
            fps=int(round(fps or 30)),
            metadata={
                "receipt": receipt,
                "template": bespoke_scene["registry_key"] if bespoke_scene else template,
                "beat_type": beat.beat_type,
                **({"custom_scene": bespoke_scene["registry_key"]} if bespoke_scene else {}),
                **({"theme": theme} if theme else {}),
                **({"template_pack": active_pack_id} if active_pack_id else {}),
            },
        )

    def render_episode(
        self,
        beats: Sequence[BeatSpec],
        design_tokens: Mapping[str, Any],
        *,
        work_dir: Path,
        out_path: Path,
        context: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Render an entire multi-beat HyperFrames episode as one continuous timeline composition."""
        import sys

        if not beats:
            raise EngineRenderError("render_episode requires at least one BeatSpec")

        ctx = dict(context or {})
        skip_render = bool(ctx.get("skip_render", False))
        if not skip_render:
            status = self.probe()
            if not status["available"]:
                raise EngineUnavailableError(status["reason"])

        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import render_hyperframes as rh  # noqa: E402

        account_slug = str(ctx.get("account_slug") or "x-superplay-1024")
        project_dir = Path(ctx["project"]).resolve() if ctx.get("project") else None
        template = str(ctx.get("template") or "tech-demo-pip")
        theme = str(ctx.get("theme") or "").strip() or None
        asset_base_dir = Path(ctx["asset_base_dir"]) if ctx.get("asset_base_dir") else ROOT
        merged_tokens = _merge_design_tokens(account_slug, design_tokens, theme=theme)

        custom_scene_ref = str(ctx.get("custom_scene") or beat.payload.get("custom_scene") or "").strip()
        bespoke_scene: Optional[Dict[str, Any]] = None
        if custom_scene_ref:
            if project_dir is None:
                raise EngineRenderError("HyperFrames bespoke custom_scene requires context['project']")
            from contentops.media.engine_router import EngineRouteError

            try:
                bespoke_scene = EngineRouter(root=ROOT).resolve_bespoke_scene(
                    project_dir,
                    custom_scene_ref,
                    account_or_dna=account_slug,
                    beat_type=str(ctx.get("capability_slot") or beat.beat_type or "") or None,
                    explicit_engine="hyperframes",
                )
            except EngineRouteError as exc:
                raise EngineRenderError(str(exc)) from None

        work_dir.mkdir(parents=True, exist_ok=True)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        total_duration_ms = max(int(b.end_ms) for b in beats)
        raw_audio = ctx.get("audio_path")
        audio_path = Path(raw_audio) if raw_audio else None
        if audio_path is None or not audio_path.is_file():
            audio_path = work_dir.parent / "_episode-silence.wav"
            _write_silence_wav(audio_path, total_duration_ms)

        raw_wt = ctx.get("word_timestamps_doc")
        if isinstance(raw_wt, Mapping) and raw_wt.get("words"):
            wt_doc = {
                "schema": "contentops.word-timestamps/v1",
                "duration_ms": int(raw_wt.get("duration_ms") or total_duration_ms),
                "words": list(raw_wt["words"]),
            }
        else:
            wt_doc = {
                "schema": "contentops.word-timestamps/v1",
                "duration_ms": total_duration_ms,
                "words": [
                    {
                        "word": str(b.trigger_keyword or b.payload.get("headline") or b.beat_id)[:12],
                        "start_ms": int(b.start_ms),
                        "end_ms": int(b.end_ms),
                    }
                    for b in beats
                ],
            }

        plan_beats: List[Dict[str, Any]] = []
        plan_pips: List[Dict[str, Any]] = []
        total_beats = len(beats)
        packs_root = Path(ctx["packs_root"]) if ctx.get("packs_root") else None

        for idx, b in enumerate(beats):
            payload_copy = dict(b.payload)
            beat_pips = list(payload_copy.pop("pips", None) or [])
            for pip in beat_pips:
                p_copy = dict(pip)
                plan_pips.append(p_copy)
            pack_id = str(ctx.get("template_pack") or payload_copy.get("template_pack") or "").strip()
            active_pack_id: Optional[str] = None
            if pack_id:
                from contentops.media.motion_pack import (
                    MotionPackError,
                    load_motion_pack,
                    pack_supports_beat_type,
                )

                try:
                    _, pack_manifest = load_motion_pack(pack_id, packs_root=packs_root)
                except MotionPackError as exc:
                    raise EngineRenderError(str(exc)) from None
                has_hero_content = bool(
                    payload_copy.get("media_path")
                    or payload_copy.get("strike_value")
                    or payload_copy.get("counter_to") is not None
                    or payload_copy.get("hero_value") is not None
                    or payload_copy.get("points")
                    or payload_copy.get("left_points")
                    or payload_copy.get("right_points")
                )
                if not has_hero_content and pack_supports_beat_type(pack_manifest, b.beat_type):
                    active_pack_id = pack_id
                    payload_copy["template_pack"] = pack_id
            plan_beats.append({
                "id": b.beat_id,
                "beat_index": idx + 1,
                "total_beats": total_beats,
                "beat_type": b.beat_type,
                "start_ms": int(b.start_ms),
                "end_ms": int(b.end_ms),
                "trigger_keyword": None,
                "transition": b.transition,
                "transition_duration_s": b.transition_duration_s,
                **({"template_pack": active_pack_id} if active_pack_id else {}),
                "slots": payload_copy,
            })

        for pip in (ctx.get("pips") or []):
            plan_pips.append(dict(pip))

        plan_spec: Dict[str, Any] = {
            "header": dict(ctx.get("header") or {"kicker": account_slug, "episode_tag": ""}),
            "caption_highlights": list(ctx.get("caption_highlights") or []),
            "beats": plan_beats,
            "pips": plan_pips,
        }
        if theme:
            plan_spec["theme"] = theme
        if ctx.get("captions") is not None:
            plan_spec["captions"] = list(ctx["captions"])

        timeline = rh.build_timeline(
            account_slug=account_slug,
            template=template,
            word_timestamps_doc=wt_doc,
            plan_spec=plan_spec,
            audio_path=audio_path,
            packs_root=packs_root,
            theme=theme,
            asset_base_dir=asset_base_dir,
            total_episode_beats=total_beats,
        )
        if ctx.get("embed_captions") is False:
            timeline["meta"]["hide_captions"] = True
        timeline["meta"]["word_timestamps"] = list(wt_doc["words"])
        if bespoke_scene is not None:
            timeline["meta"]["custom_scene"] = bespoke_scene["registry_key"]
            timeline["meta"]["custom_scene_dir"] = str(bespoke_scene["scene_dir"])
            timeline["meta"]["bespoke_rel_entry"] = bespoke_scene["rel_entry"]
        if not theme and merged_tokens["palette"]:
            for k in ("base", "surface", "ink", "muted", "accent", "problem"):
                if merged_tokens["palette"].get(k):
                    timeline["meta"]["palette"][k] = merged_tokens["palette"][k]
        if merged_tokens["safe_zone"]:
            timeline["meta"]["safe_zone"] = {
                **dict(timeline["meta"].get("safe_zone") or {}),
                **merged_tokens["safe_zone"],
            }
        # Lock exact Beat intervals from narration lines
        timeline["meta"]["duration_ms"] = total_duration_ms
        for t_beat, spec_beat in zip(timeline["beats"], beats):
            t_beat["start_ms"] = int(spec_beat.start_ms)
            t_beat["end_ms"] = int(spec_beat.end_ms)

        quality = str(ctx.get("quality") or "high")
        if skip_render:
            rh.validate_timeline(timeline, base_dir=asset_base_dir, enforce_pacing=False)
            rh.hydrate_composition(timeline, work_dir=work_dir, asset_base_dir=asset_base_dir)
            return {
                "dry_run": True,
                "master_video": out_path,
                "template": template,
                "theme": theme,
                "duration_ms": total_duration_ms,
                "beats_count": total_beats,
            }

        receipt = rh.render_from_timeline(
            timeline,
            work_dir=work_dir,
            out_mp4=out_path,
            asset_base_dir=asset_base_dir,
            quality=quality,
            skip_render=False,
        )
        actual_ms, width, height, fps = probe_video_stream(out_path)
        return {
            "dry_run": False,
            "master_video": out_path,
            "template": template,
            "theme": theme,
            "duration_ms": actual_ms,
            "target_duration_ms": total_duration_ms,
            "drift_ms": actual_ms - total_duration_ms,
            "width": width or 1080,
            "height": height or 1920,
            "fps": int(round(fps or 30)),
            "receipt": receipt,
        }


class ManimEngine(BaseSceneEngine):
    """Concrete ``BaseSceneEngine`` adapter wrapping ``scripts/manim_render.py``.

    Supports ``formula_derivation``, ``algorithm_diagram``, ``math_graph``,
    ``math_formula_reveal``, and ``attention_matrix_flow``. Fails fast with
    ``EngineUnavailableError`` if the isolated Manim runtime is missing; NEVER
    silently degrades.
    """

    engine_id = "manim"

    def probe(self) -> Dict[str, Any]:
        from contentops.media.engine_router import _resolve_manim_python

        router = EngineRouter()
        probe_cfg = dict((router.get_engine("manim").get("probe") or {}))
        cand_py, source = _resolve_manim_python(ROOT, probe_cfg)
        if cand_py is None or not cand_py.is_file():
            return {
                "available": False,
                "engine_id": self.engine_id,
                "python": None,
                "source": source,
                "reason": f"configured Python for manim not found ({source})",
            }
        proc = _hidden_run(
            [str(cand_py), "-c", "import manim, manimpango, cairo; print(manim.__version__)"],
            timeout=30,
        )
        if proc.returncode != 0:
            reason = (proc.stderr or proc.stdout or "No module named manim").strip()
            return {
                "available": False,
                "engine_id": self.engine_id,
                "python": str(cand_py),
                "source": source,
                "reason": reason[:300],
            }
        lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
        return {
            "available": True,
            "engine_id": self.engine_id,
            "python": str(cand_py),
            "source": source,
            "version": lines[-1] if lines else "unknown",
        }

    def render_beat(
        self,
        beat: BeatSpec,
        design_tokens: Mapping[str, Any],
        *,
        work_dir: Path,
        out_path: Path,
        context: Optional[Mapping[str, Any]] = None,
    ) -> RenderedClip:
        ctx = dict(context or {})
        skip_render = bool(ctx.get("skip_render", False))
        if not skip_render:
            status = self.probe()
            if not status.get("available"):
                raise EngineUnavailableError(
                    f"ManimEngine unavailable ({status.get('reason')}); "
                    "explicitly failing without silent fallback"
                )
        project = Path(ctx.get("project") or work_dir).resolve()
        account_id = str(ctx.get("account_slug") or "x-superplay-future-intelligence")
        theme = str(ctx.get("theme") or "").strip() or None
        merged_tokens = _merge_design_tokens(account_id, design_tokens, theme=theme)

        custom_scene_ref = str(ctx.get("custom_scene") or beat.payload.get("custom_scene") or "").strip()
        scene_class_override = str(ctx.get("scene_class") or beat.payload.get("scene_class") or "").strip()
        bespoke_scene: Optional[Dict[str, Any]] = None
        if custom_scene_ref:
            from contentops.media.engine_router import EngineRouteError

            try:
                bespoke_scene = EngineRouter(root=ROOT).resolve_bespoke_scene(
                    project,
                    custom_scene_ref,
                    account_or_dna=account_id,
                    beat_type=str(ctx.get("capability_slot") or beat.beat_type or "") or None,
                    explicit_engine="manim",
                )
            except EngineRouteError as exc:
                raise EngineRenderError(str(exc)) from None

        raw_wt = ctx.get("word_timestamps_doc")
        sliced_words: List[Dict[str, Any]] = []
        if isinstance(raw_wt, Mapping) and raw_wt.get("words"):
            for item in raw_wt["words"]:
                ws = int(item.get("start_ms", 0))
                we = int(item.get("end_ms", ws))
                if we <= beat.start_ms or ws >= beat.end_ms:
                    continue
                sliced_words.append({
                    "word": str(item.get("word") or ""),
                    "start_ms": max(0, ws - beat.start_ms),
                    "end_ms": min(beat.duration_ms, max(1, we - beat.start_ms)),
                })

        raw_slot = str(ctx.get("capability_slot") or beat.beat_type or "formula_derivation").strip().lower()
        slot_aliases = {
            "formula_derivation": "formula_derivation",
            "formula_focus": "formula_derivation",
            "cycle_graph": "cycle_graph",
            "algorithm_diagram": "algorithm_diagram",
            "math_graph": "math_graph",
            "math_formula_reveal": "math_formula_reveal",
            "attention_matrix_flow": "attention_matrix_flow",
            "bespoke_manim": "bespoke_manim",
        }
        template = slot_aliases.get(raw_slot, raw_slot)

        explicit_spec = ctx.get("spec_path")
        spec_path = Path(explicit_spec or (work_dir / f"{beat.beat_id}.manim.json"))
        if not spec_path.is_absolute():
            spec_path = (project / spec_path).resolve()
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        if explicit_spec and spec_path.is_file():
            existing_spec = json.loads(spec_path.read_text(encoding="utf-8"))
            existing_payload = dict(existing_spec.get("payload") or existing_spec.get("props") or {})
            raw_subs = existing_payload.get("sub_beats") or beat.payload.get("sub_beats")
            validated_subs = (
                validate_manim_sub_beats(beat.duration_ms, raw_subs)
                if (raw_subs or not bespoke_scene)
                else []
            )
        else:
            raw_subs = beat.payload.get("sub_beats")
            validated_subs = (
                validate_manim_sub_beats(beat.duration_ms, raw_subs)
                if (raw_subs or not bespoke_scene)
                else []
            )
            payload_copy = dict(beat.payload)
            if validated_subs:
                payload_copy["sub_beats"] = validated_subs
            if sliced_words and not payload_copy.get("word_timestamps"):
                payload_copy["word_timestamps"] = sliced_words
            if bespoke_scene:
                payload_copy["custom_scene"] = bespoke_scene["registry_key"]
                if scene_class_override or bespoke_scene.get("default_scene_class"):
                    payload_copy["scene_class"] = scene_class_override or bespoke_scene["default_scene_class"]
            payload_copy.setdefault("tag", str(payload_copy.get("tag") or template.upper()))
            payload_copy.setdefault("kicker", account_id)
            spec_payload = {
                "beat_id": beat.beat_id,
                "template": template,
                "beat_type": template,
                "duration_ms": beat.duration_ms,
                "duration_s": round(beat.duration_ms / 1000.0, 3),
                **({"custom_scene": bespoke_scene["registry_key"]} if bespoke_scene else {}),
                **({"scene_class": payload_copy["scene_class"]} if bespoke_scene and payload_copy.get("scene_class") else {}),
                **({"word_timestamps": sliced_words} if sliced_words else {}),
                "payload": payload_copy,
                "design_tokens": merged_tokens,
            }
            spec_path.write_text(json.dumps(spec_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        if skip_render:
            return RenderedClip(
                beat_id=beat.beat_id,
                engine_id=self.engine_id,
                clip_path=out_path,
                target_duration_ms=beat.duration_ms,
                actual_duration_ms=beat.duration_ms,
                drift_ms=0,
                metadata={"dry_run": True, "template": template, "beat_type": beat.beat_type},
            )

        import sys

        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from process_utils import python_executable  # noqa: E402

        asset_id = str(ctx.get("asset_id") or f"manim-{beat.beat_id}")
        purpose = str(ctx.get("purpose") or "production")
        cmd = [
            python_executable(), str(ROOT / "scripts" / "manim_render.py"),
            str(project),
            "--render",
            "--spec", str(spec_path),
            "--placement-id", beat.beat_id,
            "--asset-id", asset_id,
            "--account", account_id,
            "--duration-ms", str(beat.duration_ms),
            "--purpose", purpose,
            "--json",
        ]
        proc = _hidden_run(cmd, timeout=900)
        if proc.returncode != 0:
            raise EngineRenderError(f"manim_render.py failed for {beat.beat_id}: {(proc.stderr or proc.stdout or '')[:400]}")
        try:
            receipt = json.loads(proc.stdout or "{}")
        except ValueError:
            receipt = {}
        clip_raw = ((receipt.get("execution") or {}).get("output")) or str(out_path)
        if str(clip_raw).startswith("project://"):
            rendered_path = project / str(clip_raw).removeprefix("project://")
        else:
            rendered_path = Path(clip_raw)
            if not rendered_path.is_absolute():
                rendered_path = project / rendered_path
        if rendered_path.is_file() and rendered_path.resolve() != out_path.resolve():
            out_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(rendered_path, out_path)
        actual_ms, width, height, fps = probe_video_stream(out_path)
        drift_ms = actual_ms - beat.duration_ms
        if abs(drift_ms) > 35:
            raise EngineRenderError(
                f"ManimEngine duration drift {drift_ms}ms exceeds 1 frame (target={beat.duration_ms}ms, actual={actual_ms}ms)"
            )
        return RenderedClip(
            beat_id=beat.beat_id,
            engine_id=self.engine_id,
            clip_path=out_path,
            target_duration_ms=beat.duration_ms,
            actual_duration_ms=actual_ms,
            drift_ms=drift_ms,
            width=width or 1080,
            height=height or 1920,
            fps=int(round(fps or 30)),
            metadata={
                "receipt": receipt,
                "beat_type": template,
                "template": bespoke_scene["registry_key"] if bespoke_scene else template,
                **({"custom_scene": bespoke_scene["registry_key"]} if bespoke_scene else {}),
            },
        )


_SCENE_ENGINES: Dict[str, type[BaseSceneEngine]] = {
    "hyperframes": HyperFramesEngine,
    "manim": ManimEngine,
}


def get_scene_engine(engine_id: str) -> BaseSceneEngine:
    """Instantiate the concrete `BaseSceneEngine` for an active `engine_id`."""
    key = str(engine_id or "").strip()
    if key in _SCENE_ENGINES:
        return _SCENE_ENGINES[key]()
    router = EngineRouter()
    entry = router.get_engine(key)
    if entry.get("status") == "deprecated":
        raise EngineRenderError(
            f"engine {key!r} is deprecated (superseded by {entry.get('superseded_by')!r})"
        )
    raise EngineRenderError(f"no BaseSceneEngine adapter registered for {key!r}")
