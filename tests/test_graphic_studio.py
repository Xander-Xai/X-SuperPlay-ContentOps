"""The graphic Studio's read-only status: it names the step, never takes it."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts", ROOT / "tests"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.workflow import graphic_studio  # noqa: E402
from test_bundle_two_formats import _bundle  # noqa: E402


def _write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _project(tmp: str) -> Path:
    project = Path(tmp) / "projects" / "graphic-fixture"
    project.mkdir(parents=True)
    return project


def test_missing_bundle_asks_for_one():
    with tempfile.TemporaryDirectory() as tmp:
        state = graphic_studio.status(project=_project(tmp))
        assert state["next_action"]["action"] == "create_bundle", state["next_action"]
        assert "APPROVED_BUNDLE" in state["next_action"]["missing_inputs"]
        assert state["production_ready"] is False
        assert state["publish_authorized"] is False


def test_draft_bundle_is_never_approved_by_the_studio():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        bundle = _bundle()
        bundle["status"] = "draft"
        _write(project / "bundle.json", bundle)
        state = graphic_studio.status(project=project)
        action = state["next_action"]
        from ops_brief import _graphic_stage
        assert _graphic_stage(project / "receipts")[0] == "APPROVE_BUNDLE"
        assert action["action"] == "approve_bundle", action
        assert action["command"] is None, action
        assert "HUMAN_BUNDLE_APPROVAL" in action["missing_inputs"]
        assert state["steps"]["bundle"]["status"] == "draft"


def test_approved_bundle_moves_to_handoff():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project / "bundle.json", _bundle())
        state = graphic_studio.status(project=project)
        action = state["next_action"]
        assert action["action"] == "bundle_handoff", action
        assert "bundle_handoff.py" in action["command"], action
        assert "--format GRAPHIC_TEXT" in action["command"], action


def test_open_workflow_stage_blocks_pack():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project / "bundle.json", _bundle())
        _write(project / "receipts" / "bundle-handoff-graphic_text.json",
               {"schema": "contentops.bundle-handoff/v1"})
        (project / "graphic-input.json").write_text("{}", encoding="utf-8")
        _write(project / "receipts" / "script-review.json",
               {"schema": "contentops.copy-review/v1", "status": "APPROVED"})
        _write(project / "receipts" / "graphic-package.json",
               {"schema": "contentops.graphic-package/v1"})
        _write(project / "workflow.json", {
            "schema": "contentops.workflow/v1",
            "contract": "contentops.copy-to-graphic/v1",
            "account": "thinker",
            "stages": [{"id": "brief", "status": "approved"},
                       {"id": "draft", "status": "pending"}],
        })
        state = graphic_studio.status(project=project)
        action = state["next_action"]
        assert action["action"] == "workflow_gate", action
        assert "--stage draft" in action["command"], action


def test_pack_is_the_last_engineering_step():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        _write(project / "bundle.json", _bundle())
        _write(project / "receipts" / "bundle-handoff-graphic_text.json",
               {"schema": "contentops.bundle-handoff/v1"})
        (project / "graphic-input.json").write_text("{}", encoding="utf-8")
        _write(project / "receipts" / "script-review.json",
               {"schema": "contentops.copy-review/v1", "status": "APPROVED"})
        _write(project / "receipts" / "graphic-package.json",
               {"schema": "contentops.graphic-package/v1"})
        _write(project / "workflow.json", {
            "schema": "contentops.workflow/v1",
            "account": "thinker",
            "stages": [{"id": "brief", "status": "approved"}],
        })
        state = graphic_studio.status(project=project)
        assert state["next_action"]["action"] == "pack", state["next_action"]
        assert "graphic-package.json" in state["next_action"]["command"]

        _write(project / "receipts" / "shared-graphic" / "x.json",
               {"schema": "contentops.platform-delivery/v1"})
        after = graphic_studio.status(project=project)
        assert after["next_action"]["action"] == "human_delivery_review", \
            after["next_action"]
        from ops_brief import _graphic_stage
        assert _graphic_stage(project / "receipts")[0] == "HUMAN_DELIVERY_REVIEW"
        assert after["steps"]["packs"] == ["x"]


def test_cli_refuses_a_draft_bundle_with_a_named_next_step():
    spec = importlib.util.spec_from_file_location(
        "_graphic_studio_cli_under_test", ROOT / "scripts" / "graphic_studio.py")
    cli = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(cli)

    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        bundle = _bundle()
        bundle["status"] = "draft"
        _write(project / "bundle.json", bundle)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["status", "--project", str(project), "--json"])
        assert code == 1, out.getvalue()
        payload = json.loads(out.getvalue())
        assert payload["next_action"]["action"] == "approve_bundle"



def test_preview_tolerates_windows_newlines_but_not_a_stale_preview():
    with tempfile.TemporaryDirectory() as tmp:
        project = _project(tmp)
        (project / "draft.md").write_bytes(b"Line one.\r\n\r\nLine two.\r\n")
        _write(project / "receipts" / "graphic-package.json", {
            "schema": "contentops.graphic-package/v1",
            "title": "Preview tolerance",
            "draft": {"path": "draft.md"},
        })
        preview = project / "receipts" / "graphic-preview.md"
        preview.write_text(
            "# Preview tolerance\n\nLine one.\n\nLine two.\n\n## Images\n\n- none\n",
            encoding="utf-8",
        )
        assert graphic_studio.status(project=project)["steps"]["preview"] is True
        preview.write_text(
            "# Preview tolerance\n\nReplaced body.\n\n## Images\n\n- none\n",
            encoding="utf-8",
        )
        assert graphic_studio.status(project=project)["steps"]["preview"] is False


TESTS = [value for name, value in sorted(globals().items())
         if name.startswith("test_") and callable(value)]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
            print(f"ok   {test.__name__}")
        except Exception as exc:  # noqa: BLE001 - a runner reports, it does not hide
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
    total = len(TESTS)
    print(f"\n{total - failures}/{total} ok")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
