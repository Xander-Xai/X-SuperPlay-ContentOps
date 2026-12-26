"""Gitignore policy for source evidence — a regression test on the exception itself.

Six screenshots were exempted from the blanket media ignore so a published video's
evidence could be verified from the repository. That is the right exception and also
the easiest one to widen by accident: move the negations above ``*.png`` and every
image in the repository becomes trackable, and nothing about that looks wrong in a
diff.

So the *narrowness* is what gets tested, not just the presence of the allowlist:

- the six exact paths are trackable;
- everything else stays ignored — other screenshots in the same directory, generated
  and processed assets, finals, and an arbitrary PNG anywhere;
- no broad negation exists anywhere in the file.

``git check-ignore --no-index`` is used rather than plain ``check-ignore`` because the
four older ``01``–``04`` screenshots are already tracked, and the index — not
``.gitignore`` — governs those. Asking ``--no-index`` tests the rules themselves, so
this suite would still catch a widened rule if those four files were ever untracked.
"""

from __future__ import annotations

import re
import struct
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from process_utils import hidden_run  # noqa: E402

GITIGNORE = ROOT / ".gitignore"
SHOTS = "projects/easel-review/sources/screenshots"

#: The six paths the Founder approved. Exactly these, nothing more.
ALLOWLIST: List[str] = [
    f"{SHOTS}/10-easel-doctor.png",
    f"{SHOTS}/11-easel-ping.png",
    f"{SHOTS}/12-easel-version-evidence.png",
    f"{SHOTS}/13-easel-skill-layers.png",
    f"{SHOTS}/14-easel-skills-dir.png",
    f"{SHOTS}/15-easel-doctor-fails.png",
]

#: Must stay ignored. Build artefacts are reproducible; evidence is not, which is the
#: whole reason the exception exists.
MUST_STAY_IGNORED: List[str] = [
    f"{SHOTS}/01-easel-hero.png",
    f"{SHOTS}/02-easel-features.png",
    f"{SHOTS}/03-easel-architecture.png",
    f"{SHOTS}/04-easel-skills.png",
    f"{SHOTS}/99-arbitrary-new-screenshot.png",
    "projects/easel-review/sources/screenshots/screenshot.png",
    "projects/demo/assets/generated/frame.png",
    "projects/demo/assets/processed/shot-replace.png",
    "projects/demo/final/thumbnail.png",
    "projects/demo/work/shot_00.png",
    "docs/diagram.png",
    "random.png",
]

#: The single caption the experiment owns and tracks. Its bytes are copied from the
#: historical caption, which stays ignored on purpose.
SRT_ALLOWLIST: List[str] = [
    "projects/easel-enhanced-golden/evidence/captions/easel.srt",
]

#: M5 media-use sample inputs (audit D-4). Operator-owned, exact paths, added after
#: the six evidence screenshots above and kept in their own list so the screenshot
#: allowlist stays exactly six. ``tests/test_m5_media_traceability.py`` checks their
#: bytes against their receipts; this file only guards the ignore rules.
M5_FIXTURES: List[str] = [
    "projects/m5-media-use/assets/support.png",
    "projects/m5-media-use/assets/bed.mp3",
]

#: Must stay ignored. The historical caption in particular: rewriting the past is not
#: how a baseline becomes reproducible, so the experiment copied the bytes instead.
MUST_STAY_IGNORED_SRT: List[str] = [
    "projects/easel-review/assets/captions/easel.srt",
    "projects/easel-review/assets/captions/default.srt",
    "projects/demo/assets/captions/foo.srt",
    "projects/demo/evidence/captions/bar.srt",
    "random.srt",
    "docs/subtitles.srt",
]

#: Negation patterns that would widen the exception beyond the intended files.
BROAD_NEGATIONS = (
    "!*.png", "!*.jpg", "!*.jpeg", "!*.gif", "!*.webp", "!*.srt",
    "!projects/*/sources/",
    "!projects/*/sources/**",
    "!projects/easel-review/sources/screenshots/",
    "!projects/*/sources/screenshots/",
    "!projects/*/assets/captions/",
    "!projects/*/evidence/",
    "!projects/*/evidence/**",
)

TESTS: List = []


def test(fn):
    TESTS.append(fn)
    return fn


def ignored(rel: str) -> bool:
    out = hidden_run(
        ["git", "check-ignore", "-q", "--no-index", "--", rel],
        cwd=str(ROOT), timeout=60,
    )
    return out.returncode == 0


def tracked(rel: str) -> bool:
    out = hidden_run(
        ["git", "ls-files", "--error-unmatch", rel], cwd=str(ROOT), timeout=60
    )
    return out.returncode == 0


@test
def test_the_six_evidence_screenshots_are_trackable():
    for rel in ALLOWLIST:
        assert not ignored(rel), f"{rel} is still ignored by the rules"
        assert tracked(rel), f"{rel} is not tracked; the exception exists but nothing was added"
    print(f"[ok] 1. all {len(ALLOWLIST)} allowlisted evidence files are tracked")


@test
def test_the_allowlisted_files_are_present_with_real_bytes():
    """An exemption for a file that does not exist is a policy with nothing behind it."""
    for rel in ALLOWLIST:
        path = ROOT / rel
        assert path.is_file(), f"{rel} does not exist on disk"
        raw = path.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n", f"{rel} is not a PNG"
        assert len(raw) > 1024, f"{rel} is implausibly small ({len(raw)} bytes)"
        # Dimensions come from the IHDR, so a truncated or mislabelled file is caught
        # without a decoder dependency.
        width, height = struct.unpack(">II", raw[16:24])
        assert (width, height) == (1080, 1920), (
            f"{rel} is {width}x{height}, not the 1080x1920 the baseline storyboard "
            f"composes at. A different size means the bytes are not what was rendered."
        )
    print("[ok] 2. every allowlisted file exists with real 1080x1920 PNG bytes")


@test
def test_every_other_image_stays_ignored():
    """The narrowness of the exception. A widened rule would fail here first."""
    wrong = [rel for rel in MUST_STAY_IGNORED if not ignored(rel)]
    assert not wrong, (
        "these are no longer ignored, so the source-evidence exception has widened "
        f"beyond the six approved files: {wrong}"
    )
    print(f"[ok] 3. all {len(MUST_STAY_IGNORED)} non-approved images stay ignored")


@test
def test_no_broad_negation_rule_is_present():
    """The failure mode that has no visible symptom until someone commits 40 MB.

    Gitignore is last-match-wins, so an ``!*.png`` placed above the ``*.png`` rule
    silently unignores every image in the repository. Asserting the absence of these
    patterns is the only cheap way to catch that.
    """
    text = GITIGNORE.read_text(encoding="utf-8")
    present = [pattern for pattern in BROAD_NEGATIONS
               if re.search(rf"^\s*{re.escape(pattern)}\s*$", text, re.MULTILINE)]
    assert not present, (
        f"broad negation rule(s) present in .gitignore: {present}. The exception must "
        f"name the six exact files, never a directory, glob or extension."
    )
    print("[ok] 4. no broad negation rule exists in .gitignore")


@test
def test_the_global_media_ignore_is_still_intact():
    """The exception must not have been bought by weakening the blanket rule."""
    text = GITIGNORE.read_text(encoding="utf-8")
    for rule in ("*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.mp4", "*.wav"):
        assert re.search(rf"^\s*{re.escape(rule)}\s*$", text, re.MULTILINE), (
            f"the global {rule} ignore is gone. Removing it would make the exception "
            f"unnecessary and would let every build artefact be committed."
        )
    print("[ok] 5. the global media ignore rules are still present")


@test
def test_the_negations_come_after_the_rule_they_negate():
    """Ordering is the whole mechanism, and it is invisible in a file listing."""
    text = GITIGNORE.read_text(encoding="utf-8")
    png_rule = text.index("*.png")
    mp3_rule = text.index("*.mp3")
    for rel in ALLOWLIST:
        position = text.index(f"!{rel}")
        assert position > png_rule, (
            f"!{rel} appears before the *.png rule. gitignore is last-match-wins, so "
            f"an earlier negation has no effect and the file stays ignored."
        )
    for rel in M5_FIXTURES:
        position = text.index(f"!{rel}")
        rule = mp3_rule if rel.endswith(".mp3") else png_rule
        assert position > rule, (
            f"!{rel} appears before the rule it negates, so it has no effect."
        )
    print("[ok] 6. every negation is positioned after the rule it negates")


@test
def test_the_allowlist_has_no_duplicates_or_stray_entries():
    lines = [
        line.strip() for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("!") and line.strip().endswith(".png")
    ]
    assert len(lines) == len(set(lines)), f"duplicate png negations: {lines}"
    stray = sorted(set(lines) - {f"!{rel}" for rel in ALLOWLIST + M5_FIXTURES})
    assert not stray, (
        f"unexpected png negation(s) beyond the approved files: {stray}. Any new "
        f"entry needs the same sensitive-data review and Founder decision."
    )
    print("[ok] 7. the png allowlist is exactly the approved entries, no duplicates")


@test
def test_the_canonical_caption_is_trackable():
    """The experiment owns a tracked copy of the caption the lock pins.

    Without it the lock pinned ``easel-review/assets/captions/easel.srt``, which Git
    ignores — so the baseline reported itself reproducible while referencing bytes no
    other machine could obtain.
    """
    for rel in SRT_ALLOWLIST:
        assert not ignored(rel), f"{rel} is still ignored by the rules"
        assert tracked(rel), f"{rel} is not tracked"
        path = ROOT / rel
        assert path.is_file(), f"{rel} does not exist on disk"
    print(f"[ok] 8. the canonical experiment caption is tracked")


@test
def test_every_other_srt_stays_ignored():
    """Including the historical captions.

    The historical ``easel.srt`` is byte-identical to the tracked copy and could
    trivially have been allowlisted instead. It was not, because the point is that the
    experiment holds its own copy and the past stays untouched.
    """
    wrong = [rel for rel in MUST_STAY_IGNORED_SRT if not ignored(rel)]
    assert not wrong, (
        f"these .srt files are no longer ignored, so the caption exception has widened "
        f"beyond the single intended path: {wrong}"
    )
    print(f"[ok] 9. all {len(MUST_STAY_IGNORED_SRT)} non-approved .srt files stay ignored")


@test
def test_the_global_srt_ignore_is_still_present():
    text = GITIGNORE.read_text(encoding="utf-8")
    assert re.search(r"^\s*\*\.srt\s*$", text, re.MULTILINE), (
        "the global *.srt ignore is gone. Removing it would make the caption exception "
        "unnecessary and would let every subtitle file be committed."
    )
    print("[ok] 10. the global *.srt ignore rule is still present")


@test
def test_the_srt_allowlist_is_exactly_one_intended_path():
    lines = [
        line.strip() for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith("!") and line.strip().endswith(".srt")
    ]
    assert len(lines) == len(set(lines)), f"duplicate srt negations: {lines}"
    stray = sorted(set(lines) - {f"!{rel}" for rel in SRT_ALLOWLIST})
    assert not stray, (
        f"unexpected .srt negation(s) beyond the single intended file: {stray}. Any new "
        f"entry needs the same sensitive-data review and Founder decision."
    )
    print("[ok] 11. the srt allowlist is exactly one intended path")


@test
def test_the_srt_negation_comes_after_the_rule_it_negates():
    text = GITIGNORE.read_text(encoding="utf-8")
    srt_rule = text.index("*.srt")
    for rel in SRT_ALLOWLIST:
        position = text.index(f"!{rel}")
        assert position > srt_rule, (
            f"!{rel} appears before the *.srt rule, so gitignore last-match-wins "
            f"leaves the file ignored."
        )
    print("[ok] 12. the srt negation is positioned after the rule it negates")


@test
def test_the_locked_caption_is_byte_identical_to_the_historical_one():
    """The copy must be the same bytes, not merely a similar caption.

    A retyped or re-timed caption would produce a plausible-looking lock describing
    subtitles nobody rendered, which is the failure this whole stage exists to close.
    """
    import hashlib

    historical = ROOT / "projects/easel-review/assets/captions/easel.srt"
    canonical = ROOT / SRT_ALLOWLIST[0]
    if not historical.is_file():
        # A clean checkout does not carry the ignored historical file. The tracked
        # copy is authoritative there, so there is nothing to compare against and
        # nothing to fail.
        print("[skip] 13. caption byte-identity (historical source absent on this host)")
        return
    assert canonical.read_bytes() == historical.read_bytes(), (
        "the tracked canonical caption is not byte-identical to the historical one"
    )
    assert hashlib.sha256(canonical.read_bytes()).hexdigest() == \
        hashlib.sha256(historical.read_bytes()).hexdigest()
    print("[ok] 13. the canonical caption is byte-identical to the historical caption")


@test
def test_the_m5_sample_fixtures_are_trackable_and_stay_narrow():
    """D-4: the M5 sample needs its image and BGM in a clone, and nothing else."""
    for rel in M5_FIXTURES:
        assert not ignored(rel), f"{rel} is still ignored by the rules"
        assert tracked(rel), f"{rel} is not tracked; the exception exists but nothing was added"
        assert (ROOT / rel).is_file(), f"{rel} does not exist on disk"
    still_ignored = [
        "projects/m5-media-use/assets/other.png",
        "projects/m5-media-use/assets/bed-2.mp3",
        "projects/m5-media-use/assets/voice/narration.wav",
        "projects/m5-media-use/.media/audio/sfx/sfx_001.mp3",
        "projects/m5-media-use/final/m5-media-use.mp4",
    ]
    wrong = [rel for rel in still_ignored if not ignored(rel)]
    assert not wrong, (
        f"these must stay ignored, not become fixtures: {wrong}. Only the two exact "
        f"owned inputs are exceptions; renders, narration and third-party audio are not."
    )
    print(f"[ok] 14. the M5 sample tracks exactly {len(M5_FIXTURES)} owned inputs")


# --- local agent / render state (Issue #98) --------------------------------

#: Representative paths observed in the operator's working tree on 2026-11-01.
#: None of them is source, evidence or a receipt: they are a running tool's memory
#: on disk, and the SQLite sidecars are only coherent with the database beside them.
LOCAL_STATE = [
    "projects/x-superplay-1024/.openclaw/state/state/openclaw.sqlite",
    "projects/x-superplay-1024/.openclaw/state/state/openclaw.sqlite-wal",
    "projects/x-superplay-1024/.openclaw/state/state/openclaw.sqlite-shm",
    "projects/x-superplay-1024/.openclaw/state/state/openclaw-quarantine.sqlite",
    "projects/x-superplay-1024/.openclaw/state/prompt-captions.md",
    "projects/easel-fi-audio-first/motion/arch-flow/.hyperframes/video-state.json",
    "projects/easel-fi-audio-first/motion/arch-flow/.hyperframes/history-id",
    "projects/easel-fi-audio-first/motion/arch-flow/.hyperframes/artifacts/checks/a.json",
]

#: Hand-made creative source that sits next to that state. It must stay visible:
#: ignoring it would make `git status` green by hiding real work.
NOT_STATE = (
    "projects/gzh-thinktank/active/THK-20260825-002-mcp-tool-governance-v2"
    "/imgs/diagram-sources/cover-overlay.svg"
)


@test
def test_local_agent_and_render_state_are_ignored():
    leaked = [rel for rel in LOCAL_STATE if not ignored(rel)]
    assert not leaked, (
        f"agent session and render state must never be committable: {leaked}. "
        f"A single `git add -A` would otherwise publish SQLite session databases "
        f"into a public repository."
    )
    print(f"[ok] 15. all {len(LOCAL_STATE)} local agent/render state files are ignored")


@test
def test_creative_source_beside_the_state_stays_visible():
    assert not ignored(NOT_STATE), (
        f"{NOT_STATE} is hand-made source, not run state; the agent-state rules must "
        f"not sweep it up to make `git status` look clean"
    )
    print("[ok] 16. cover-overlay.svg is untouched by the agent-state rules")


@test
def test_the_policy_predicate_refuses_agent_state_and_allows_source():
    from check_repo_policy import is_local_agent_state

    allowed_through = [rel for rel in LOCAL_STATE if not is_local_agent_state(rel)]
    assert not allowed_through, (
        f"the policy predicate must refuse every local-state path, because "
        f"`.gitignore` cannot stop `git add -f`: {allowed_through}"
    )
    assert not is_local_agent_state(NOT_STATE), f"{NOT_STATE} is source, not run state"
    for ordinary in (
        "scripts/check_repo_policy.py",
        "src/contentops/publish/x_post.py",
        "projects/m5-media-use/project.yaml",
    ):
        assert not is_local_agent_state(ordinary), f"{ordinary} is not run state"
    print("[ok] 17. the policy predicate refuses agent state and allows source")


@test
def test_no_agent_state_is_tracked_right_now():
    from check_repo_policy import check_no_tracked_agent_state

    failures = check_no_tracked_agent_state()
    assert failures == [], (
        "no agent session or render state may be tracked; a force-add has slipped in: "
        + "; ".join(failures)
    )
    print("[ok] 18. no agent session or render state is currently tracked")


# --- local BGM library audio and rights sidecars (Issue #437) ---------------

BGM_AUDIO_SUFFIXES = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg")
BGM_LOCAL_OUTPUTS = [
    *[f"assert/bgm/the-king{suffix}" for suffix in BGM_AUDIO_SUFFIXES],
    "assert/bgm/the-king.rights.json",
    *[f"projects/demo/assets/bgm/the-king{suffix}" for suffix in BGM_AUDIO_SUFFIXES],
    "projects/demo/assets/bgm/the-king.rights.json",
]


@test
def test_supported_bgm_audio_and_rights_sidecars_stay_ignored():
    """Every supported audio suffix and its rights sidecar is local-only.

    The operator library (``assert/bgm/``) and the per-project import copy
    (``projects/<slug>/assets/bgm/``) both hold downloaded audio and approval
    sidecars. Neither may become committable through a missing suffix rule, a
    directory gap or a broad negation.
    """
    leaked = [rel for rel in BGM_LOCAL_OUTPUTS if not ignored(rel)]
    assert not leaked, (
        "BGM library audio or rights sidecars would be committable: "
        f"{leaked}. Both owned library and project-local output must stay ignored."
    )
    text = GITIGNORE.read_text(encoding="utf-8")
    for suffix in BGM_AUDIO_SUFFIXES:
        assert re.search(rf"^\s*\*{re.escape(suffix)}\s*$", text, re.MULTILINE), (
            f"global audio ignore *{suffix} is missing for BGM library files"
        )
    assert re.search(r"^\s*projects/\*/assets/bgm/\s*$", text, re.MULTILINE), (
        "projects/*/assets/bgm/ must be ignored as a whole so rights sidecars "
        "and every audio suffix in the import copy stay out of Git"
    )
    print(f"[ok] 19. all {len(BGM_LOCAL_OUTPUTS)} BGM library audio/sidecar paths stay ignored")


@test
def test_the_policy_predicate_refuses_tracked_bgm_local_assets():
    from check_repo_policy import check_no_tracked_bgm_local_assets, is_bgm_local_asset

    allowed_through = [rel for rel in BGM_LOCAL_OUTPUTS if not is_bgm_local_asset(rel)]
    assert not allowed_through, (
        "the policy predicate must refuse every local BGM audio/rights path, "
        f"because `.gitignore` cannot stop `git add -f`: {allowed_through}"
    )
    for ordinary in (
        "projects/m5-media-use/assets/bed.mp3",
        "projects/m5-media-use/assets/bed.rights.json",
        "config/media/bgm-library.json",
        "src/contentops/media/bgm_library.py",
    ):
        assert not is_bgm_local_asset(ordinary), (
            f"{ordinary} is tracked metadata/sample input, not a local BGM library output"
        )
    failures = check_no_tracked_bgm_local_assets()
    assert failures == [], (
        "no local BGM library audio or rights sidecar may be tracked: "
        + "; ".join(failures)
    )
    print("[ok] 20. the policy predicate refuses tracked local BGM audio and sidecars")


def main() -> int:
    failures = []
    for fn in TESTS:
        try:
            fn()
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print(f"[FAIL] {fn.__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, repr(exc)))
            print(f"[ERR ] {fn.__name__}: {exc!r}")
    print()
    if failures:
        print(f"{len(failures)} of {len(TESTS)} test(s) failed")
        return 1
    print(f"All {len(TESTS)} source-evidence gitignore policy tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())