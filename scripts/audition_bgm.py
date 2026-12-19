#!/usr/bin/env python3
"""Make a project-local, non-production audition from narration and cleared BGM."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from subprocess import TimeoutExpired
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from process_utils import hidden_run  # noqa: E402
from contentops.media import bgm_planner as bgm  # noqa: E402
from contentops.media.audio import AudioMeasurements, measure_audio  # noqa: E402


def _inside(project: Path, name: str) -> Path:
    relative = Path(name)
    if relative.is_absolute():
        raise ValueError("audio paths must be project-relative")
    path = (project / relative).resolve()
    if not path.is_relative_to(project):
        raise ValueError("audition paths must stay inside the project")
    return path


def _measure(path: Path) -> AudioMeasurements:
    return measure_audio(path, local_files_only=True)


def _digest(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def audition(project: Path, voice_path: str, *, account: str, content_type: str,
             mood: str | None = None) -> dict:
    project = project.resolve()
    flags = {"production_ready": False, "publish_authorized": False,
             "network_used": False, "paid_call": False}
    manifest = _inside(project, "sources/assets.json")
    index = bgm.index_local_tracks(project, manifest_path=manifest, measure=_measure,
                                   project_local_only=True)
    selection = bgm.select_track(index, account_slug=account,
                                 content_type=content_type, mood=mood)
    chosen = selection.get("selected")
    if not chosen:
        return {**flags, **bgm.no_bgm_plan(selection["reason"]),
                "next_step": "Use clean narration or register a reviewed local track."}
    voice = _inside(project, voice_path)
    music = _inside(project, chosen["relative_path"])
    if not voice.is_file() or voice.suffix.lower() not in bgm.AUDIO_SUFFIXES or voice == music:
        raise ValueError("supply a separate, existing, local narration file")
    if _digest(music) != chosen["sha256"]:
        raise ValueError("music bytes changed after rights and measurement checks")
    voice_sha = _digest(voice)
    vocal = _measure(voice)
    if vocal.duration_s is None or vocal.true_peak_db is None or vocal.integrated_lufs is None:
        raise ValueError("measure narration duration, LUFS and true peak first")
    track = AudioMeasurements(**{k: chosen[k] for k in
                                 ("duration_s", "integrated_lufs", "true_peak_db", "peak_db")})
    plan = bgm.build_mix_plan(vocal, track, target_duration_s=vocal.duration_s,
                              track_asset_id=chosen["asset_id"])
    if plan["state"] != "PLANNED":
        raise ValueError(plan["reason"])
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is required for a local audition")
    scratch = _inside(project, ".verify-tmp")
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bgm-work-", dir=scratch) as work:
        temp = Path(work) / "mix.wav"
        loop = ["-stream_loop", "-1"] if plan["input"]["stream_loop"] else []
        result = hidden_run([
            ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", str(voice),
            *loop, "-protocol_whitelist", "file", "-i", str(music),
            "-filter_complex", plan["ffmpeg_filter_complex"], "-map", "[mixed]",
            "-t", str(vocal.duration_s), "-c:a", "pcm_s16le", str(temp),
        ], timeout=180)
        if result.returncode != 0:
            raise ValueError("FFmpeg could not render the cleared mix")
        rendered = _measure(temp)
        if (rendered.integrated_lufs is None or rendered.true_peak_db is None
                or rendered.duration_s is None
                or abs(rendered.duration_s - vocal.duration_s) > 0.025
                or rendered.true_peak_db > bgm.DEFAULT_TRUE_PEAK_CEILING_DB):
            raise ValueError("audition failed measured duration, loudness, or true-peak check")
        if _digest(voice) != voice_sha or _digest(music) != chosen["sha256"]:
            raise ValueError("input bytes changed during audition")
        output = Path(tempfile.mkdtemp(prefix="bgm-audition-", dir=scratch))
        temp.replace(output / "mix.wav")
    receipt = {**flags, "state": "AUDITION_READY", "selected_asset": chosen["asset_id"],
               "selection_reason": selection["selection_reason"], "voice_sha256": voice_sha,
               "mix": (output / "mix.wav").relative_to(project).as_posix(),
               "mix_sha256": _digest(output / "mix.wav"), "duration_s": rendered.duration_s,
               "integrated_lufs": rendered.integrated_lufs, "true_peak_dbtp": rendered.true_peak_db,
               "attribution": bgm.attribution_manifest(selection),
               "next_step": "Compare the mix against the clean narration; human listening required."}
    (output / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--voice", required=True, help="project-relative narration path")
    parser.add_argument("--account", required=True, choices=tuple(bgm.ACCOUNT_MOOD_PREFERENCE))
    parser.add_argument("--content-type", choices=tuple(bgm.CONTENT_MOOD_PREFERENCE),
                        default="tech_review")
    parser.add_argument("--mood", choices=bgm.MOODS)
    args = parser.parse_args()
    try:
        result = audition(args.project, args.voice, account=args.account,
                          content_type=args.content_type, mood=args.mood)
    except (OSError, ValueError, TimeoutExpired) as exc:
        print(json.dumps({"state": "BLOCKED", "reason": str(exc),
                          "production_ready": False, "publish_authorized": False},
                         ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
