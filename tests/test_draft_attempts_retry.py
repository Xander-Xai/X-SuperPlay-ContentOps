"""Retries are explicit, one-shot and append-only after no-draft verification."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.platforms import draft_attempts  # noqa: E402


def _article(root: Path) -> Path:
    path = root / "article.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("A reviewed draft.", encoding="utf-8")
    return path


def test_retry_requires_human_no_draft_check_and_is_consumed_once(tmp_path: Path) -> None:
    state = tmp_path / "attempts"
    article = _article(tmp_path)
    sent: list[int] = []

    def send() -> dict:
        sent.append(1)
        if len(sent) == 1:
            # The first attempt's outcome is UNKNOWN: only such an attempt may
            # be reopened by an explicit no-draft human authorization.
            return {"returncode": 124, "stdout": ""}
        return {"returncode": 0, "stdout": "ok"}

    locator = lambda result: (
        f"https://example.com/draft/{len(sent)}" if result.get("returncode") == 0 else None)
    draft_attempts.submit_draft_once(
        platform="zhihu", account="x-superplay-1024", article=article,
        title="Reviewed", cover=None, send=send, locator=locator, state_root=state)
    key = next(p.name for p in state.iterdir() if p.is_dir())
    marker = state / key

    try:
        draft_attempts.authorize_retry(marker, reviewer="Owner", reason="Checked drafts", confirmed_no_draft=False)
    except ValueError as exc:
        assert "confirm" in str(exc)
    else:
        raise AssertionError("retry without no-draft confirmation must fail")

    receipt = draft_attempts.authorize_retry(
        marker, reviewer="Owner", reason="Verified account draft list is empty", confirmed_no_draft=True)
    assert receipt["attempt_sha256"] == key
    assert draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article,
        title="Reviewed", state_root=state) is None

    draft_attempts.submit_draft_once(
        platform="zhihu", account="x-superplay-1024", article=article,
        title="Reviewed", cover=None, send=send, locator=locator, state_root=state)
    assert len(sent) == 2
    assert (marker / "retry-authorization.json").is_file()
    retry_dir = marker / "retries" / receipt["retry_id"]
    assert draft_attempts._fs_path(retry_dir / "confirmed.json").is_file()
    assert draft_attempts.existing_attempt_outcome(
        platform="zhihu", account="x-superplay-1024", article=article,
        title="Reviewed", state_root=state) is not None
    assert len(list(marker.iterdir())) >= 3  # old attempt and its retry remain auditable


def test_supersede_cli_writes_audited_authorization(tmp_path: Path) -> None:
    script = ROOT / "scripts" / "draft_attempts.py"
    spec = importlib.util.spec_from_file_location("draft_attempts_cli", script)
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)

    state = tmp_path / "attempts"
    state.mkdir()
    key = "a" * 64
    (state / key).mkdir()
    cli.ATTEMPT_ROOT = state
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cli.main(["supersede", "--attempt", key, "--reviewer", "Owner",
                       "--reason", "Verified absent in platform drafts", "--confirm-no-draft"])
    payload = json.loads(out.getvalue())
    assert rc == 0 and payload["ok"]
    assert payload["receipt"]["confirmed_no_draft"] is True
