"""Engine-neutral video transaction lock, identity and rollback primitives.

One local video writer and recoverable protection of the previous edition,
shared by the unified HyperFrames v2 producer and any legacy caller. This is not
a new publishing or billing ledger. The existing project work dir, canonical
final and review/QC receipts remain the authorities. A small ignored journal
preserves their previous bytes until the entire producer succeeds. The module
name is historical; nothing here depends on Easel.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterable

from contentops.easel.path_safety import is_linklike
from contentops.easel.offline_task import (
    OfflineTaskError, _acquire_project_lock, _release_project_lock,
)

STATE_DIR = Path("work/video-transactions")
ID = re.compile(r"^[0-9a-f]{32}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
#: Visual-QC shot contact sheets live beside the receipts under a stable prefix;
#: snapshots of them are journal keys, so only this exact shape is accepted.
SHOT_CONTACT = re.compile(r"^receipts/shot-contact-[A-Za-z0-9_.-]+\.png$")
_ACTIVE: ContextVar[dict | None] = ContextVar("video_transaction", default=None)


class VideoTransactionError(RuntimeError):
    pass


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _safe(project: Path, relative: str | Path, *, directory: bool = False) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or not rel.parts or ".." in rel.parts:
        raise VideoTransactionError("VIDEO_TRANSACTION_UNSAFE_PATH")
    current = project
    for part in rel.parts:
        current = current / part
        if is_linklike(current):
            raise VideoTransactionError("VIDEO_TRANSACTION_UNSAFE_PATH")
    if current.exists() and (not current.is_dir() if directory else not current.is_file()):
        raise VideoTransactionError("VIDEO_TRANSACTION_UNSAFE_PATH")
    return current


def _dir(project: Path, relative: Path) -> Path:
    path = _safe(project, relative, directory=True)
    path.mkdir(parents=True, exist_ok=True)
    if _safe(project, relative, directory=True) != path:
        raise VideoTransactionError("VIDEO_TRANSACTION_UNSAFE_PATH")
    return path


def _atomic_json(path: Path, data: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, prefix=".txn-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    raise VideoTransactionError("VIDEO_TRANSACTION_JOURNAL_UNREADABLE")


def _copy(source: Path, destination: Path, expected: str) -> None:
    if is_linklike(source) or not source.is_file():
        raise VideoTransactionError("VIDEO_TRANSACTION_SNAPSHOT_MISSING")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".txn-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            with source.open("rb") as reader:
                shutil.copyfileobj(reader, stream, length=1024 * 1024)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        if _sha(temporary) != expected or _sha(source) != expected:
            raise VideoTransactionError("VIDEO_TRANSACTION_SOURCE_CHANGED")
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def _safe_slug(value: str) -> str:
    if (not isinstance(value, str) or not value or value in {".", ".."}
            or any(c in value for c in ("/", "\\", ":", "\0"))):
        raise VideoTransactionError("VIDEO_TRANSACTION_INVALID_TARGET")
    return value


def _protected_v1(slugs: Iterable[str]) -> list[str]:
    paths = {"receipts/produce-video.json", "receipts/human-review.json",
             "receipts/compose.json", "receipts/m5-run.json",
             "receipts/compose-v2.json", "receipts/compose-v2-preview.json",
             "receipts/render-v2-cli.json",
             "receipts/visual-gate.json", "receipts/visual-qc.json",
             "receipts/visual-contact-sheet.png",
             "receipts/visual-shot-contact-sheet.png",
             "receipts/qc-report.json", "receipts/qc-report.md"}
    for raw in slugs:
        slug = _safe_slug(raw)
        paths.update((f"final/{slug}.mp4", f"receipts/qc-report-{slug}.json",
                      f"receipts/qc-report-{slug}.md",
                      # Native HyperFrames captions proof sidecar (SP-2): bound
                      # to the promoted bytes and rolled back with the film.
                      f"final/{slug}.mp4.captions-track.json"))
    return sorted(paths)


def _protected(slugs: Iterable[str]) -> list[str]:
    # These are derived current-version sources for the signed delivery context.
    # Restore them with the previous film, not a half-produced new soundtrack or
    # subtitle lane. The external reviewed-input file is never overwritten.
    return sorted(set(_protected_v1(slugs)) | {
        "assets/voice/narration.wav", "receipts/narration.json", "receipts/asr-backcheck.json",
        "assets/captions/default.srt", "assets/captions/zh.srt", "assets/captions/en.srt",
        "receipts/subtitles.json",
        # The unified v2 producer writes the measured storyboard and the asset
        # manifest inside the transaction; both must roll back with the film.
        # ``script/storyboard.json`` stays protected for legacy M5/V1 writers;
        # the v2 storyboard lives under work/ so the reviewed script/ tree is
        # never edited after copy approval (#585).
        "script/storyboard.json", "sources/assets.json",
        "work/v2-storyboard.json",
    })


def _protected_variants(slugs: Iterable[str]) -> list[set[str]]:
    """Accepted protected-key sets for journal validation (SP-8/SP-10).

    Newer protected keys (visual shot-contact sheet, native captions proof
    sidecar, shot-contact snapshots, v2 work storyboard) were added after T3.
    A journal written by older code records the older key set and must still
    recover instead of being rejected as unreadable; the accepted variants
    cover the current set, the v1 set and those sets without each group of
    keys added in later rounds.
    """
    names = sorted(set(_safe_slug(str(slug)) for slug in slugs))
    current = set(_protected(names))
    v1 = set(_protected_v1(names))
    added = {"receipts/visual-shot-contact-sheet.png"}
    added.update(f"final/{name}.mp4.captions-track.json" for name in names)
    later = {"work/v2-storyboard.json"}
    variants: list[set[str]] = []
    for base in (current, v1):
        for removed in (set(), added, later, added | later):
            variant = base - removed
            if variant not in variants:
                variants.append(variant)
    return variants


def _journal_files_valid(slugs: Iterable[str], files: dict) -> bool:
    """Journal keys must be known protected paths or shot-contact snapshots."""
    keys = set(files)
    try:
        variants = _protected_variants(slugs)
    except VideoTransactionError:
        return False
    allowed = set().union(*variants)
    allowed.update(key for key in keys if SHOT_CONTACT.fullmatch(key))
    if not keys <= allowed:
        return False
    return any(keys >= variant for variant in variants)


def _snapshot_paths(project: Path, names: list[str]) -> list[str]:
    """Protected paths plus the shot-contact sheets present under the lock."""
    paths = set(_protected(names))
    receipts = project / "receipts"
    if receipts.is_dir():
        for path in receipts.glob("shot-contact-*.png"):
            relative = path.relative_to(project).as_posix()
            if SHOT_CONTACT.fullmatch(relative):
                paths.add(relative)
    return sorted(paths)


def _current(project: Path) -> tuple[Path, dict] | None:
    pointer = _safe(project, STATE_DIR / "active.json")
    if not pointer.is_file():
        return None
    token = _read(pointer).get("attempt")
    if not isinstance(token, str) or not ID.fullmatch(token):
        raise VideoTransactionError("VIDEO_TRANSACTION_JOURNAL_UNREADABLE")
    slot = _safe(project, STATE_DIR / token, directory=True)
    journal = _read(_safe(project, STATE_DIR / token / "journal.json"))
    if (journal.get("attempt") != token or journal.get("state") not in
            {"RUNNING", "COMMITTED", "ROLLED_BACK"}
            or not isinstance(journal.get("slugs"), list)
            or not isinstance(journal.get("files"), dict)
            or not _journal_files_valid(journal["slugs"], journal["files"])):
        raise VideoTransactionError("VIDEO_TRANSACTION_JOURNAL_UNREADABLE")
    if any(value is not None and
           (not isinstance(value, str) or not DIGEST.fullmatch(value))
           for value in journal["files"].values()):
        raise VideoTransactionError("VIDEO_TRANSACTION_JOURNAL_UNREADABLE")
    return slot, journal


def _finish(project: Path, slot: Path, journal: dict, state: str) -> None:
    updated = {**journal, "state": state}
    _atomic_json(_safe(project, slot.relative_to(project) / "journal.json"), updated)


def _rollback(project: Path, slot: Path, journal: dict) -> None:
    """Idempotent: archive changed candidate bytes before restoring old bytes."""
    # Validate every prior snapshot first. Do not guess if a backup is gone.
    previous = slot.relative_to(project) / "previous"
    for relative, expected in journal["files"].items():
        if expected is not None:
            backup = _safe(project, previous / relative)
            if not backup.is_file() or _sha(backup) != expected:
                raise VideoTransactionError("VIDEO_TRANSACTION_RECOVERY_SNAPSHOT_INVALID")
    for relative, expected in journal["files"].items():
        target = _safe(project, relative)
        now = _sha(target) if target.is_file() else None
        if now == expected:
            continue
        # When there is no prior production receipt, keep an explicitly
        # blocked/failed non-rendered attempt visible in the existing CLI and
        # status views. Never retain RUNNING or a claim of a successful output.
        if relative == "receipts/produce-video.json" and expected is None and now is not None:
            try:
                failed = _read(target)
            except VideoTransactionError:
                failed = {}
            if (failed.get("state") in {"BLOCKED", "FAILED"}
                    and failed.get("rendered") is False
                    and failed.get("production_ready") is False
                    and failed.get("published") is not True):
                continue
        if now is not None:
            # Preserve even failed/new candidate bytes instead of deleting them.
            # The archive directory is a short (16 hex) label: the full digest
            # stays verified against the archived bytes below, and a shorter
            # component keeps Windows path lengths clear of WinError 206 (#585).
            archived = _safe(project, slot.relative_to(project) / "failed" / now[:16] / relative)
            if archived.is_file() and _sha(archived) != now:
                raise VideoTransactionError("VIDEO_TRANSACTION_RECOVERY_ARCHIVE_INVALID")
            if expected is None:
                archived.parent.mkdir(parents=True, exist_ok=True)
                if archived.exists():
                    # A prior interrupted recovery had already saved identical bytes.
                    archived = archived.with_name(archived.name + "-" + uuid.uuid4().hex)
                os.replace(target, archived)
            elif not archived.is_file():
                _copy(target, archived, now)
        if expected is not None:
            _copy(_safe(project, previous / relative), target, expected)
    # Shot-contact sheets created by this attempt are not in the snapshot.
    # Archive them with the failed candidate bytes so a rolled-back run leaves
    # no unbound visual-QC sheet beside the restored edition.
    receipts_dir = project / "receipts"
    if receipts_dir.is_dir():
        for path in sorted(receipts_dir.glob("shot-contact-*.png")):
            try:
                relative = path.relative_to(project).as_posix()
            except ValueError:
                continue
            if not SHOT_CONTACT.fullmatch(relative) or relative in journal["files"]:
                continue
            target = _safe(project, relative)
            if not target.is_file():
                continue
            now = _sha(target)
            archived = _safe(project, slot.relative_to(project) / "failed" / now[:16] / relative)
            archived.parent.mkdir(parents=True, exist_ok=True)
            if archived.exists():
                archived = archived.with_name(archived.name + "-" + uuid.uuid4().hex)
            os.replace(target, archived)
    _finish(project, slot, journal, "ROLLED_BACK")


@contextmanager
def _lock(project: Path, *, create: bool):
    # A pure first-use plan does not create a state dir or file. The caller
    # rechecks whether a writer appeared before returning the advisory result.
    path = _safe(project, STATE_DIR / "owner.lock")
    if not create and not path.exists():
        if _current(project) is not None:
            raise VideoTransactionError("VIDEO_TRANSACTION_LOCK_MISSING")
        yield
        if path.exists():
            raise VideoTransactionError("VIDEO_PROJECT_STATE_CHANGED_REPLAN")
        return
    _dir(project, STATE_DIR)
    try:
        fd = _acquire_project_lock(path)
    except (OSError, OfflineTaskError):
        raise VideoTransactionError("VIDEO_PROJECT_BUSY: another video operation owns this project") from None
    try:
        yield
    finally:
        _release_project_lock(fd)


@contextmanager
def production(project: Path, *, slugs: Iterable[str]):
    """Serialize video writers using one real project root (engine-neutral)."""
    project = Path(project).resolve(strict=True)
    names = sorted(set(_safe_slug(str(slug)) for slug in slugs))
    nested = _ACTIVE.get()
    if nested is not None:
        if (nested["pid"] != os.getpid() or nested["project"] != project
                or not set(names) <= set(nested["slugs"])):
            raise VideoTransactionError("VIDEO_TRANSACTION_NESTED_TARGET_MISMATCH")
        yield nested
        return
    with _lock(project, create=True):
        prior = _current(project)
        if prior and prior[1]["state"] == "RUNNING":
            _rollback(project, *prior)
        token = uuid.uuid4().hex
        relative_slot = STATE_DIR / token
        slot = _dir(project, relative_slot)
        files = {}
        for relative in _snapshot_paths(project, names):
            actual = _safe(project, relative)
            expected = _sha(actual) if actual.is_file() else None
            files[relative] = expected
            if expected is not None:
                _copy(actual, _safe(project, relative_slot / "previous" / relative), expected)
        journal = {"attempt": token, "slugs": names, "files": files, "state": "RUNNING"}
        _atomic_json(_safe(project, relative_slot / "journal.json"), journal)
        _atomic_json(_safe(project, STATE_DIR / "active.json"), {"attempt": token})
        handle = {"project": project, "slugs": names, "attempt": token,
                  "pid": os.getpid(), "failed": False}
        context = _ACTIVE.set(handle)
        try:
            yield handle
        except BaseException as exc:
            try:
                _rollback(project, slot, journal)
            except BaseException as rb_exc:
                # A rollback failure (e.g. Windows WinError 206 on a long
                # archive path) must never mask the original business error or
                # mark the attempt as committed (#585).
                raise VideoTransactionError(
                    f"{type(exc).__name__}: {exc} "
                    f"[rollback also failed: {type(rb_exc).__name__}: {rb_exc}]"
                ) from exc
            raise
        else:
            if handle["failed"]:
                _rollback(project, slot, journal)
            else:
                _finish(project, slot, journal, "COMMITTED")
        finally:
            _ACTIVE.reset(context)


@contextmanager
def packaging(project: Path, *, write: bool):
    """Read/pack against the same lock; never advance a half-written receipt."""
    project = Path(project).resolve(strict=True)
    with _lock(project, create=write):
        prior = _current(project)
        if prior is not None and prior[1]["state"] == "RUNNING":
            raise VideoTransactionError("VIDEO_PRODUCTION_RECOVERY_REQUIRED: rerun the producer before packaging")
        yield


@contextmanager
def motion_import(project: Path):
    """A local clip import shares the real project lock, including M5's own process."""
    project = Path(project).resolve(strict=True)
    prior = _ACTIVE.get()
    if prior is not None:
        if prior["project"] != project or prior["pid"] != os.getpid():
            raise VideoTransactionError("VIDEO_TRANSACTION_NESTED_TARGET_MISMATCH")
        yield
    else:
        with packaging(project, write=True):
            yield


@contextmanager
def quality(project: Path, target: str):
    """Select one local MP4 and a QC output scope under the producer lock.

    The existing ContextVar is set only by the in-process production scope;
    neither CLI flags nor environment variables can impersonate a child stage.
    Historic unreviewed projects keep their existing receipt filenames. For a
    formal project, standalone regrading is useful evidence but cannot replace
    the producer's signed-edition QC, visual sheets or review.
    """
    project = Path(project).resolve(strict=True)
    if target:
        if target in {"easel", "fallback"}:
            target += ".mp4"
        else:
            _safe_slug(target)
            if not target.lower().endswith(".mp4") or len(target) <= 4:
                raise VideoTransactionError("QC_TARGET_INVALID: use an engine name or MP4 basename")

    def select(*, managed: bool):
        chosen = target
        if not chosen:
            names = (project.name + ".mp4", "easel.mp4", "final.mp4")
            chosen = next((name for name in names
                           if _safe(project, Path("final") / name).is_file()), names[-1])
        video = _safe(project, Path("final") / chosen)
        name = _safe_slug(Path(chosen).stem)
        if managed:
            current = _ACTIVE.get()
            if (current["pid"] != os.getpid() or current["project"] != project
                    or name not in current["slugs"]):
                raise VideoTransactionError("VIDEO_TRANSACTION_NESTED_TARGET_MISMATCH")
        protected = not managed and any(
            _safe(project, relative).is_file() for relative in
            ("receipts/produce-video.json", "receipts/human-review.json")
        )
        destination = (STATE_DIR / "quality" / uuid.uuid4().hex if protected
                       else Path("receipts"))
        receipts = _dir(project, destination)
        for relative in (f"qc-report-{name}.json", f"qc-report-{name}.md",
                         "visual-qc.json", "visual-contact-sheet.png",
                         "visual-shot-contact-sheet.png"):
            _safe(project, destination / relative)
        # Existing files could be junctions or links even in a safe directory.
        for path in receipts.glob("shot-contact-*.png"):
            _safe(project, path.relative_to(project))
        return video, receipts, protected

    if _ACTIVE.get() is not None:
        yield select(managed=True)
    else:
        with packaging(project, write=True):
            yield select(managed=False)


def _authored_caption_edition(project: Path) -> dict | None:
    from contentops.workflow.m5_subtitles_stage import current_authored_tracks
    path = _safe(project, "script/script.json")
    script = _read(path) if path.is_file() else {}
    tracks = current_authored_tracks(project, script)
    if tracks is None:
        return None
    return {"clock": "MAIN_PROGRAM_ONLY", "tracks": tracks,
            "subtitle_receipt_sha256": _sha(_safe(project, "receipts/subtitles.json"))}


def final_identity(project: Path, slug: str, compose: dict, avatar: dict | None = None) -> dict:
    """Bind the current final to the exact completed compositor/postprocessor.

    Engine-neutral. Two attempt shapes are accepted:

    - legacy Easel: ``upstream_output_state == "CURRENT_ATTEMPT_FILE"``;
    - unified v2 HyperFrames: ``engine == "hyperframes"``,
      ``composer_state == "CURRENT_ATTEMPT_FILE"``, an explicit
      ``storyboard_path`` and ``composition_inputs_sha256``.

    A v2 attempt never fabricates Easel ``upstream_output_state`` fields. The
    returned identity carries ``engine`` and ``storyboard_path``; older
    identities without those keys still verify through their defaults.
    """
    _safe_slug(slug)
    attempt = compose.get("compose_attempt") or {}
    target = f"project://final/{slug}.mp4"
    path = _safe(project, f"final/{slug}.mp4")
    is_v2 = attempt.get("engine") == "hyperframes"
    common_ok = (attempt.get("promotion") == "PROMOTED"
                 and attempt.get("returncode") == 0
                 and ID.fullmatch(str(attempt.get("run_id", "")))
                 and DIGEST.fullmatch(str(attempt.get("output_sha256", "")))
                 and path.is_file())
    if is_v2:
        engine = "hyperframes"
        storyboard_path = str(attempt.get("storyboard_path") or "script/storyboard.json")
        shape_ok = (attempt.get("composer_state") == "CURRENT_ATTEMPT_FILE"
                    and DIGEST.fullmatch(str(attempt.get("storyboard_sha256", "")))
                    and DIGEST.fullmatch(str(attempt.get("composition_inputs_sha256", ""))))
    else:
        engine = "easel"
        storyboard_path = "script/storyboard.json"
        shape_ok = attempt.get("upstream_output_state") == "CURRENT_ATTEMPT_FILE"
    if not (common_ok and shape_ok):
        raise VideoTransactionError("VIDEO_FINAL_COMPOSE_IDENTITY_REQUIRED")
    base = attempt["output_sha256"]
    try:
        story = _safe(project, storyboard_path)
    except VideoTransactionError:
        raise VideoTransactionError("VIDEO_FINAL_STORYBOARD_CHANGED") from None
    if not story.is_file() or _sha(story) != attempt.get("storyboard_sha256"):
        raise VideoTransactionError("VIDEO_FINAL_STORYBOARD_CHANGED")
    expected = base
    avatar_state = "NOT_REQUESTED"
    details = {}
    if avatar is not None:
        if (avatar.get("state") != "COMPOSED" or avatar.get("base_sha256") != base
                or not DIGEST.fullmatch(str(avatar.get("video_sha256", "")))
                or avatar.get("video") != target):
            raise VideoTransactionError("VIDEO_FINAL_AVATAR_IDENTITY_REQUIRED")
        main_only = avatar.get("main_only")
        if not isinstance(main_only, str) or not main_only.startswith("project://"):
            raise VideoTransactionError("VIDEO_FINAL_AVATAR_IDENTITY_REQUIRED")
        body = _safe(project, main_only[len("project://"):])
        if not body.is_file() or _sha(body) != base:
            raise VideoTransactionError("VIDEO_FINAL_AVATAR_IDENTITY_REQUIRED")
        if any(not DIGEST.fullmatch(str(avatar.get(key, ""))) for key in ("intro_sha256", "outro_sha256")):
            raise VideoTransactionError("VIDEO_FINAL_AVATAR_IDENTITY_REQUIRED")
        expected = avatar["video_sha256"]
        avatar_state = "COMPOSED"
        details = {"main_only": main_only, "intro_sha256": avatar["intro_sha256"],
                   "outro_sha256": avatar["outro_sha256"]}
    if _sha(path) != expected:
        raise VideoTransactionError("VIDEO_FINAL_CHANGED_AFTER_COMPOSITION")
    edition = _authored_caption_edition(project)
    if edition is not None:
        details["authored_caption_edition"] = edition
    identity = {"schema": "contentops.video-final-identity/v1", "engine": engine,
                "compose_attempt": attempt["run_id"],
                "storyboard_path": storyboard_path,
                "storyboard_sha256": attempt["storyboard_sha256"], "base_sha256": base,
                "avatar_state": avatar_state, "target": target, "video_sha256": expected,
                **details}
    if is_v2:
        identity["composition_inputs_sha256"] = attempt["composition_inputs_sha256"]
    return identity


def check_final(project: Path, identity: dict, target: str) -> bool:
    """Test current actual bytes and the storyboard attached to this edition."""
    try:
        if (not isinstance(identity, dict)
                or identity.get("schema") != "contentops.video-final-identity/v1"
                or identity.get("target") != target
                or not isinstance(target, str) or not target.startswith("project://final/")
                or not ID.fullmatch(str(identity.get("compose_attempt", "")))
                or not DIGEST.fullmatch(str(identity.get("base_sha256", "")))
                or not DIGEST.fullmatch(str(identity.get("video_sha256", "")))
                or identity.get("avatar_state") not in {"NOT_REQUESTED", "COMPOSED"}
                or identity.get("engine", "easel") not in {"easel", "hyperframes"}):
            return False
        if identity.get("engine") == "hyperframes" and not DIGEST.fullmatch(
                str(identity.get("composition_inputs_sha256", ""))):
            return False
        storyboard_path = identity.get("storyboard_path", "script/storyboard.json")
        if not isinstance(storyboard_path, str) or not storyboard_path.strip():
            return False
        video = _safe(project, target[len("project://"):])
        storyboard = _safe(project, storyboard_path)
        if identity["avatar_state"] == "COMPOSED":
            reference = identity.get("main_only")
            if (not isinstance(reference, str) or not reference.startswith("project://")
                    or any(not DIGEST.fullmatch(str(identity.get(key, ""))) for key in
                           ("intro_sha256", "outro_sha256"))):
                return False
            base = _safe(project, reference[len("project://"):])
            if not base.is_file() or _sha(base) != identity["base_sha256"]:
                return False
        return (identity.get("authored_caption_edition") == _authored_caption_edition(project)
                and video.is_file() and _sha(video) == identity["video_sha256"]
                and storyboard.is_file()
                and _sha(storyboard) == identity.get("storyboard_sha256")
                and (identity["avatar_state"] == "COMPOSED"
                     or identity["base_sha256"] == identity["video_sha256"]))
    except (OSError, TypeError, ValueError, AttributeError, KeyError, VideoTransactionError):
        return False
