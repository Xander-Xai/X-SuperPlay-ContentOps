"""M5 Easel composition handoff (Issue #140 slice)."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, Optional


NEW_ATTEMPT = re.compile(r"^[0-9a-f]{32}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stage_compose(
    project: Path,
    slug: str,
    *,
    compose: Callable[[], Dict[str, Any]],
    logical_path: Callable[[Any], Optional[str]],
    write_json: Callable[[Path, Dict[str, Any]], None],
    blocked_error: type[Exception],
) -> Dict[str, Any]:
    """Run the selected compose adapter and write its canonical M5 receipt.

    The main chain composes with FFmpeg; an explicit ``compose.engine: easel``
    project keeps the existing pinned Easel adapter and receipt shape.
    """
    previous_video = project / "final" / f"{slug}.mp4"
    preserved_previous = project / "final" / f"{slug}-before-avatar-refresh.mp4"
    if previous_video.is_file() and not preserved_previous.exists():
        shutil.copy2(previous_video, preserved_previous)
    result = compose()
    # A mere OK or an existing final path is not production evidence. The
    # ordinary adapter must hand M5 the exact promoted attempt and its bytes.
    if result.get("status") == "OK":
        from contentops.easel.path_safety import is_linklike
        attempt = result.get("compose_attempt")
        storyboard = project / "script" / "storyboard.json"
        try:
            valid = (isinstance(attempt, dict)
                     and NEW_ATTEMPT.fullmatch(str(attempt.get("run_id", "")))
                     and attempt.get("returncode") == 0
                     and attempt.get("upstream_output_state") == "CURRENT_ATTEMPT_FILE"
                     and attempt.get("promotion") == "PROMOTED"
                     and all(SHA256.fullmatch(str(attempt.get(key, ""))) for key in (
                         "storyboard_sha256", "render_plan_sha256", "upstream_video_sha256",
                         "output_sha256"))
                     and not is_linklike(previous_video)
                     and previous_video.is_file()
                     and not is_linklike(storyboard) and storyboard.is_file()
                     and _sha256(storyboard) == attempt["storyboard_sha256"]
                     and logical_path(result.get("video")) == logical_path(previous_video)
                     and _sha256(previous_video) == attempt["output_sha256"])
        except (OSError, TypeError, ValueError):
            valid = False
        if not valid:
            result = {**result, "status": "BLOCKED",
                      "reason": "M5_COMPOSE_ATTEMPT_IDENTITY_REQUIRED"}
    if result.get("composer") == "ffmpeg":
        # Main chain: engine_render-style FFmpeg compositor (Issue #550 T2).
        # The same attempt identity was verified above; the receipt records the
        # real composer instead of claiming an Easel run that never happened.
        receipt = {
            "status": result.get("status"),
            "composer": "ffmpeg",
            "engine": result.get("engine") or "ffmpeg",
            "video": logical_path(result.get("video")),
            "subtitles_burned": result.get("subtitles_burned"),
            "subtitles_track": result.get("subtitles_track"),
            "subtitle_burn_evidence": result.get("subtitle_burn_evidence"),
            "reason": result.get("reason"),
            "bgm_timeline": result.get("bgm_timeline"),
            **({"audio_mix": result["audio_mix"]}
               if result.get("audio_mix") is not None else {}),
            **({key: result.get(key) for key in ("compose_attempt",)
                if result.get(key) is not None}),
        }
        receipt = {key: value for key, value in receipt.items() if value is not None}
        write_json(project / "receipts" / "compose.json", receipt)
        if result.get("status") != "OK":
            raise blocked_error(f"compose: {result.get('reason')}")
        return receipt
    # Resolve engine identity from the registry only when the adapter omitted it.
    engine_block = result.get("easel") or {}
    if not engine_block:
        try:
            from contentops.easel import pins as easel_pins

            engine = easel_pins.active()
            engine_block = {"engine_id": engine.engine_id, "tag": engine.tag,
                            "commit": engine.commit, "tree_sha256": engine.tree_sha256,
                            "layout": engine.layout}
        except Exception:  # noqa: BLE001 - a receipt must not invent an engine
            engine_block = {}
    stamp = engine_block.get("tag") or "unrecorded"
    upstream_path = Path(result.get(
        "upstream", "skills/openclaw/auto-short-video/scripts/assemble.py"
    )).as_posix()
    upstream_suffix = (upstream_path.split("/skills/", 1)[-1]
                       if "/skills/" in upstream_path else
                       upstream_path.removeprefix("skills/"))
    receipt = {
        "status": result.get("status"),
        "video": logical_path(result.get("video")),
        "subtitles_burned": result.get("subtitles_burned"),
        "subtitle_burn_evidence": result.get("subtitle_burn_evidence"),
        "upstream": f"easel@{stamp}:skills/{upstream_suffix}",
        "easel": engine_block or None,
        "reason": result.get("reason"),
        "bgm_timeline": result.get("bgm_timeline"),
        **({"audio_mix": result["audio_mix"]} if result.get("audio_mix") is not None else {}),
        **({key: result.get(key) for key in ("compose_attempt",)
            if result.get(key) is not None}),
    }
    receipt = {key: value for key, value in receipt.items() if value is not None}
    write_json(project / "receipts" / "compose.json", receipt)
    if result.get("status") != "OK":
        raise blocked_error(f"compose: {result.get('reason')}")
    return receipt
