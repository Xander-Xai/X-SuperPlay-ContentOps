"""Read-only status for the existing graphic chains, never a producer.

The same current source/rights, named review, workflow and native projection
used by the producers govern this view. Historical files are not current
delivery authority. The daily/native path is delegated to its existing plan
and review gates, rather than creating another Bundle or a second producer.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from contentops.workflow import shared_copy

STUDIO_SCHEMA = "contentops.graphic-studio/v1"
HANDOFF = Path("receipts") / "bundle-handoff-graphic_text.json"
REVIEW = Path("receipts") / "script-review.json"
PACKAGE = Path("receipts") / "graphic-package.json"
PREVIEW = Path("receipts") / "graphic-preview.md"
PACKS = Path("receipts") / "shared-graphic"
GRAPHIC_INPUT = Path("graphic-input.json")

READ_ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError)


def _root(repo_root: Optional[Path] = None) -> Path:
    return Path(repo_root).resolve() if repo_root is not None else Path(__file__).resolve().parents[3]


def _canonical_file(base: Path, relative: Path) -> Path:
    """Read the named project artifact, not an alias to another one."""
    path = base / relative
    if path.resolve() != path or path.is_symlink():
        raise ValueError("studio artifact is not a real local file")
    return path


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return shared_copy.document(path)
    except READ_ERRORS:
        return None


def _action(action: str, why: str, command: Optional[str] = None,
            missing: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"action": action, "why": why, "command": command,
            "missing_inputs": list(missing or [])}


def _ref(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def _quoted(root: Path, path: Path) -> Optional[str]:
    # A suggested shell command must not interpolate arbitrary executable
    # characters. The paths remain visible only to the local operator.
    value = _ref(root, path)
    if re.search(r'["`$%\r\n]', value):
        return None
    return '"' + value + '"'


def _project_command(root, project, script, tail=""):
    value = _quoted(root, project)
    return f"python scripts/{script} --project {value}{tail}" if value else None


def _present(path: Path) -> bool:
    return path.exists() or path.is_symlink()


def _formal_graphic(project: Path) -> bool:
    from contentops.workflow import GRAPHIC_CONTRACT_ID
    if any(_present(project / p) for p in (HANDOFF, GRAPHIC_INPUT)):
        return True
    try:
        workflow = _read_json(_canonical_file(project, Path("workflow.json"))) or {}
    except READ_ERRORS:
        return False
    return workflow.get("contract") == GRAPHIC_CONTRACT_ID


def has_graphic_intent(project: Path) -> bool:
    """Only discover graphic intent; never confer validity or choose a post."""
    from contentops.platforms import graphic_specs
    project = Path(project).resolve()
    if (_formal_graphic(project) or
            any(_present(project / p) for p in (PACKAGE, PREVIEW, Path("weibo-post.json"),
                                                 Path("posts"), Path("longform")))):
        return True
    brief = project / "brief.json"
    if not _present(brief):
        return False
    try:
        raw = _read_json(_canonical_file(project, Path("brief.json"))) or {}
        pid = raw.get("platform")
        selected = isinstance(pid, str) and pid in graphic_specs.platform_ids()
    except READ_ERRORS:
        selected = False
    return selected or _present(project / "article.md")


def _standalone_x_status(root: Path, project: Path):
    """X workspaces may contain many posts. Do not infer today's selected ID."""
    from contentops.publish.x_account import account_for, Refusal
    try:
        for rel in ("posts", "longform"):
            directory = _canonical_file(project, Path(rel))
            if _present(directory) and not directory.is_dir():
                raise ValueError("invalid X content directory")
        _canonical_file(project, Path("project.yaml"))
        account = account_for(project, root=root)
        slug = account.get("slug")
        if not isinstance(slug, str) or not slug:
            raise ValueError("missing X account")
    except (Refusal, *READ_ERRORS):
        return "<account>", {"platform": "x", "status": "BLOCKED"}, _action(
            "repair_native_brief", "the X workspace needs a valid declared account and canonical local content directories",
            missing=["CURRENT_X_PROJECT"])
    return slug, {"platform": "x", "status": "NEEDS_CONTENT_SELECTION",
                  "blockers": ["CURRENT_X_CONTENT_ID"]}, _action(
        "native_select_content", "select the intended X content ID and format before using x_deliver.py for a local preview; do not create another Bundle, resend a draft or assume publication",
        missing=["CURRENT_X_CONTENT_ID"])


def _native_status(root: Path, project: Path):
    """Return a native/daily status when one is explicitly present.

    Inspect only containing manifests and their canonical plans, not raw
    operations stores. A duplicate/ambiguous manifest never selects a target.
    """
    from contentops.platforms import graphic_brief, graphic_specs

    manifests = []
    if project.is_relative_to(root):
        for parent in project.parents:
            if parent == root:
                break
            candidate = parent / "daily-manifest.json"
            if candidate.exists() or candidate.is_symlink():
                manifests.append(candidate)
    if manifests:
        import graphic_daily as daily

        try:
            manifest_path = manifests[0]
            daily.private_path(root, _ref(root, manifest_path))
            manifest = shared_copy.document(_canonical_file(manifest_path.parent, Path(manifest_path.name)))
            rows = daily.validate(root, manifest)
            daily.validate_batch_layout(root, manifest_path, rows)
            matching = [r for r in rows if not r.get("skip_reason") and r.get("project") and
                        daily.private_path(root, r["project"]) == project]
            if not matching:
                skipped = [r for r in rows if r.get("skip_reason") and r.get("project") == _ref(root, project)]
                if len(skipped) == 1:
                    return skipped[0]["account"], {"platform": skipped[0]["platform"], "status": "SKIPPED"}, _action(
                        "native_skipped", "the current owner manifest skips this target")
            if len(matching) != 1:
                raise ValueError("target is not uniquely bound to the closest manifest")
            # A second containing manifest naming the same target means two
            # research/approval authorities. Do not choose one silently.
            for outer in manifests[1:]:
                daily.private_path(root, _ref(root, outer))
                other = shared_copy.document(_canonical_file(outer.parent, Path(outer.name)))
                other_rows = daily.validate(root, other)
                daily.validate_batch_layout(root, outer, other_rows)
                if any(not r.get("skip_reason") and r.get("project") and daily.private_path(root, r["project"]) == project
                       for r in other_rows):
                    raise ValueError("two manifests bind the same target")
            selected = matching[0]
            account, pid = selected["account"], selected["platform"]
            result = daily.plan(root, manifest)
            row = next(r for r in result["targets"] if r["platform"] == pid and r["account"] == account)
        except READ_ERRORS:
            return "<account>", {"status": "BLOCKED"}, _action(
                "repair_native_manifest", "the current target has an invalid or ambiguous daily manifest",
                missing=["CURRENT_DAILY_TARGET"])
        ref = _quoted(root, manifest_path)
        command = f"python scripts/graphic_daily.py plan --manifest {ref}" if ref else None
        native = {"platform": pid, "status": row["status"],
                  "blockers": [str(x).split(":", 1)[0] for x in row["blockers"]]}
        # The operations layer already distinguishes actual delivery/readback,
        # current version review and unknown attempts. Read only the selected
        # target's receipt and reuse that classifier; do not build a duplicate
        # state machine or open metrics/account stores here.
        import graphic_operations as operations
        try:
            evidence = operations.publication_evidence(root, row, datetime.now(timezone.utc))
            recorded = "PUBLISHED_RECEIPT_RECORDED" if evidence else "AWAITING_PUBLICATION_RECORD"
            workflow = operations.target_workflow(
                root, row, recorded, {}, evidence.get("post_url") if evidence else None,
                research_project=manifest["editorial"][account]["research_project"])
        except Exception:  # the existing evidence readers can raise typed gate errors
            return account, native, _action(
                "native_reconcile", "the selected target's current receipt is unreadable or ambiguous; reconcile before any retry",
                command, ["CURRENT_NATIVE_RECEIPTS"])
        stage = workflow["stage"]
        native["operations_stage"] = stage
        native["blockers"] = [str(x).split(":", 1)[0] for x in workflow.get("reasons") or []]
        if stage == "SKIPPED":
            return account, native, _action("native_skipped", "the current owner manifest skips this target")
        if stage in {"RECONCILE_DELIVERY", "RECONCILE_PUBLICATION"}:
            return account, native, _action(
                "native_reconcile", "a prior delivery/publication needs reconciliation; do not resend",
                command, native["blockers"] or ["CURRENT_NATIVE_RECEIPTS"])
        if evidence:
            # These are locally recorded owner/adapter facts, not a fresh web
            # verification. The metrics entry owns actual observation windows.
            native["publication"] = "RECEIPT_RECORDED"
            return account, native, _action(
                "native_operations_review", "a publication receipt already exists; inspect current metrics or publication reconciliation, never create another draft",
                command)
        if stage == "AWAITING_COPY_REVIEW":
            return account, native, _action(
                "native_review", "the manifest plan is not a current named copy/research approval",
                command, native["blockers"] or ["CURRENT_NATIVE_REVIEW"])
        if stage in {"BLOCKED", "AWAITING_TARGET", "AWAITING_CONTENT_ID"}:
            return account, native, _action(
                "native_plan", "resolve the current daily target's plan/review before local preparation",
                command, native["blockers"] or ["CURRENT_DAILY_REVIEW"])
        if stage == "CONFIRM_HANDOFF_VERSION" or workflow.get("handoff_source") == "BATCH_REVIEW":
            # A batch copy approval alone is not a named target-handoff review.
            return account, native, _action(
                "native_handoff_review", "inspect the actual target native artifact and its current handoff version with the owner",
                command, ["HUMAN_TARGET_HANDOFF_REVIEW"])
        if stage in {"AWAITING_PLATFORM_HANDOFF", "AWAITING_MANUAL_PUBLICATION"}:
            return account, native, _action(
                "native_owner_review", "the local target handoff status requires owner/editor verification; no external or public action is authorized",
                command)
        # A ready plan is permission to inspect local preparation only, not to
        # retry any unknown external result or grant platform authorization.
        return account, native, _action(
            "native_local_prepare", "current target plan and upstream review verified; inspect local preparation, never resend blindly",
            command)

    # Daily target selection is explicit. Outside that manifest a formal
    # graphic handoff/contract owns the selected target; a leftover native
    # brief or X directory cannot redirect its approval chain.
    if _formal_graphic(project):
        return None
    brief_path = project / "brief.json"
    legacy_weibo = project / "weibo-post.json"
    if not (_present(brief_path) or _present(legacy_weibo)):
        if any(_present(project / p) for p in ("posts", "longform")):
            return _standalone_x_status(root, project)
        return None
    try:
        raw = (shared_copy.document(_canonical_file(project, Path("brief.json")))
               if brief_path.exists() or brief_path.is_symlink() else {})
        pid = raw.get("platform") or ("weibo" if legacy_weibo.exists() else None)
        if pid not in graphic_specs.platform_ids():
            raise ValueError("native platform must be selected explicitly")
        if legacy_weibo.exists() and pid != "weibo":
            raise ValueError("conflicting native brief")
        if pid == "x":
            return _standalone_x_status(root, project)
        if legacy_weibo.exists() or legacy_weibo.is_symlink():
            _canonical_file(project, Path("weibo-post.json"))
        brief = graphic_brief.load_delivery_brief(project, pid)
        checked = graphic_brief.validate_delivery_brief(brief, pid, project_dir=project, root=root)
        upstream = graphic_brief.upstream_review_state(project, brief, require=True, root=root)
        # Use the same native target shape/cover/media check as the daily plan.
        import graphic_daily as daily
        shape = daily.target_shape(project, {"platform": pid}, brief, root=root)
        blockers = [*checked.blockers, *upstream.get("blockers", []), *shape["blockers"]]
        account = checked.account_slug or "<account>"
        native = {"platform": pid, "status": "BLOCKED" if blockers else "PREPARATION_REVIEW",
                  "upstream_review": "CURRENT" if upstream.get("ok") else "BLOCKED",
                  "blockers": list(dict.fromkeys(str(x).split(":", 1)[0] for x in blockers))}
        if blockers:
            return account, native, _action("native_review", "native target needs current copy/research, shape and rights review",
                                           missing=native["blockers"])
        return account, native, _action(
            "native_local_prepare", "inspect this selected native target using its existing writer; no external or public action is authorized")
    except READ_ERRORS:
        return "<account>", {"status": "BLOCKED"}, _action(
            "repair_native_brief", "the native target brief or actual source is ambiguous, missing or unreadable",
            missing=["CURRENT_NATIVE_BRIEF"])


def _package_command(root, project, input_path):
    q = [_quoted(root, p) for p in (project, project / HANDOFF, input_path)]
    if any(value is None for value in q):
        return None
    return f"python scripts/graphic_package.py --project {q[0]} --handoff {q[1]} --input {q[2]}"


def _current_preview(root, project, package):
    """The preview must contain the current title/body; never use it as a gate."""
    from contentops.graphic.package import _inside
    try:
        source, _ = _inside(project, package["draft"]["path"], "draft", root)
        text = re.sub(r"\r+\n", "\n", source.read_text(encoding="utf-8")).replace("\r", "\n")
        preview = shared_copy.read(_canonical_file(project, PREVIEW)).decode("utf-8")
        preview = re.sub(r"\r+\n", "\n", preview).replace("\r", "\n")
        return preview.startswith(f"# {package['title']}\n\n{text.strip()}\n\n## Images\n")
    except READ_ERRORS:
        return False


def _workflow_matches_package(root, project, workflow, package):
    """Existing workflow artifacts must actually describe this package.

    A sequence of still-current approvals over the *previous* projection is
    not approval of a changed mother, cover, target, or image inventory.
    """
    from contentops.workflow import artifact_path
    from contentops.graphic.package import _inside
    rows = {stage["id"]: artifact_path(project, workflow, stage["id"])
            for stage in workflow["stages"]}
    for path in rows.values():
        if path.resolve() != path or not path.is_file():
            return False
    brief, outline, images, layout, quality, delivery = (
        shared_copy.document(rows[key]) for key in ("brief", "outline", "images", "layout", "quality", "delivery"))
    source, _ = _inside(project, package["draft"]["path"], "draft", root)
    body = source.read_text(encoding="utf-8")
    if (any(brief.get(key) != package.get(key) for key in ("bundle_id", "bundle_sha256", "title", "platform"))
            or outline.get("source_draft_sha256") != package["draft"]["sha256"]
            or rows["draft"].read_text(encoding="utf-8") != body
            or images.get("images") != package["images"]
            or images.get("image_plan") != ("WITH_IMAGES" if package["images"] else "TEXT_ONLY")
            or layout.get("image_order") != [row["asset_id"] for row in package["images"]]
            or layout.get("preview") != PREVIEW.as_posix()
            or quality.get("overall") != "PASS"
            or quality.get("blockers") != package["blockers"]
            or quality.get("blocker_permissions") != package["blocker_permissions"]
            or delivery.get("package") != PACKAGE.as_posix()
            or delivery.get("preview") != PREVIEW.as_posix()
            or delivery.get("status") != package["status"]
            or delivery.get("publish_authorized") is not False or delivery.get("production_ready") is not False):
        return False
    checks = quality.get("checks")
    required = {"draft_nonempty", "image_plan_declared", "target_cover_selected",
                "image_alt_present", "image_rights_present"}
    return (isinstance(checks, list) and all(isinstance(row, dict) and row.get("ok") is True for row in checks)
            and required.issubset({row.get("id") for row in checks}))


def _pack_step(root, project, package, target, is_shared):
    """Find the selected target's actual current offline artifact only."""
    from contentops.platforms import graphic_specs, multichannel as mc
    import graphic_offline

    if target not in graphic_specs.platform_ids():
        return [], _action("repair_package", "the package has no supported selected platform",
                           missing=["GRAPHIC_PACKAGE_PLATFORM"])
    if is_shared:
        if target not in graphic_offline.SUPPORTED:
            return [], _action("native_editorial_review", "shared-copy export cannot target X; use the existing native editorial route")
        try:
            packs_dir = _canonical_file(project, PACKS)
            for batch in sorted(packs_dir.glob("*")):
                if not re.fullmatch(r"[0-9a-f]{24}", batch.name) or not batch.is_dir() or batch.is_symlink():
                    continue
                try:
                    graphic_offline.verify(root, project, batch.name, [target])
                except READ_ERRORS:
                    continue
                return [target], _action("human_delivery_review",
                                         "open the selected, verified offline draft; no platform delivery or publication is authorized")
        except READ_ERRORS:
            return [], _action("repair_package", "the offline receipts directory is invalid",
                               missing=["CURRENT_OFFLINE_RECEIPTS"])
        return [], _action("pack", "build the selected target's offline author-review draft",
                           _project_command(root, project, "graphic_offline.py", f" --platform {target}"))
    # Ordinary local previews use the existing multichannel packer's exact
    # deterministic draft and receipt. No historical alias or stale file passes.
    try:
        adapter = mc.MultiChannelAdapter(target, expected_bundle_sha256=package["bundle_sha256"], repo_root=root)
        draft = adapter.pack({**package, "_package_root": str(project)}, {"account_slug": package["account"]})
        check = adapter.validate(draft)
        expected_receipt = adapter.prepare_handoff(draft)
        if not check.ok or any(str(x).startswith(("BODY_OVER_HARD", "BODY_REWRITTEN", "TITLE_OVER_HARD", "COVER_REQUIRED"))
                               for x in draft.blockers):
            return [], _action("repair_package", "the current native projection has a blocking shape/cover error",
                               missing=["CURRENT_NATIVE_PROJECTION"])
        package_file = _canonical_file(project, PACKAGE)
        key = sha256(package_file.read_bytes()).hexdigest()
        out_dir = _canonical_file(project, Path("receipts") / "studio-preview" / key)
        if (_read_json(_canonical_file(out_dir, Path(f"{target}.draft.json"))) == draft.as_dict()
                and _read_json(_canonical_file(out_dir, Path(f"{target}.receipt.json"))) == expected_receipt):
            return [target], _action("human_delivery_review",
                                     "open the matching local preview; real platform delivery remains separately gated")
        qp, qo = _quoted(root, package_file), _quoted(root, out_dir)
        command = (f"python scripts/platform_delivery.py pack --package {qp} --platforms {target} --out {qo}"
                   if qp and qo else None)
        return [], _action("pack", "build the selected target's local preview (never dispatch)", command)
    except READ_ERRORS:
        return [], _action("repair_package", "the selected target's local projection or receipt is invalid",
                           missing=["CURRENT_NATIVE_PROJECTION"])


def status(repo_root: Optional[Path] = None, project: Optional[Path] = None) -> Dict[str, Any]:
    """Re-evaluate gates in memory and return exactly one next action."""
    from contentops.content_kernel import GRAPHIC_TEXT
    from contentops.content_kernel.bundle import validate_bundle
    from contentops.graphic.package import build_package, target_needs_cover
    from contentops.workflow import (GRAPHIC_CONTRACT_ID, current_stage, load_workflow, reconcile,
                                    copy_review, creator_grill, preresearch)
    from contentops.platforms import graphic_brief

    root = _root(repo_root)
    project_path = Path(project).resolve() if project else root / "projects"
    steps = {"bundle": None, "handoff": False, "graphic_input": False, "copy_review": None,
             "package": False, "preview": False, "workflow": [], "packs": [], "native": None}
    account = "<account>"

    def finish(action):
        return {"schema": STUDIO_SCHEMA, "project": project_path.name, "account": account,
                "steps": steps, "next_action": action, "production_ready": False,
                "publish_authorized": False,
                "note": "read-only: this view never approves content, calls a provider, publishes or writes a receipt"}

    native = _native_status(root, project_path)
    if native is not None:
        account, steps["native"], action = native
        return finish(action)
    try:
        bundle_path = _canonical_file(project_path, Path("bundle.json"))
        handoff_path = _canonical_file(project_path, HANDOFF)
        bundle = _read_json(bundle_path)
        handoff = None
        if handoff_path.exists():
            handoff, bundle = shared_copy.handoff_for(root, project_path, GRAPHIC_TEXT)
            account = handoff["account"]
            steps["handoff"] = True
    except READ_ERRORS:
        return finish(_action("repair_handoff", "the handoff is not bound to a current, valid, approved source Bundle",
                              missing=["CURRENT_BUNDLE_HANDOFF"]))
    if bundle:
        steps["bundle"] = {"bundle_id": bundle.get("bundle_id"), "status": bundle.get("status")}
    if not bundle:
        if _formal_graphic(project_path) or any(_present(project_path / p) for p in (PACKAGE, PREVIEW)):
            return finish(_action("repair_handoff", "existing graphic artifacts have no bound current source Bundle; recover the source binding rather than create another",
                                  missing=["CURRENT_BUNDLE_HANDOFF"]))
        return finish(_action("create_bundle", "no readable source Bundle or native target exists",
                              missing=["SOURCE_BUNDLE"]))
    if bundle.get("status") != "approved":
        return finish(_action("approve_bundle", "only a human may approve the source Bundle",
                              missing=["HUMAN_BUNDLE_APPROVAL"]))
    if validate_bundle(bundle):
        return finish(_action("repair_bundle", "the source Bundle violates its existing contract",
                              missing=["VALID_BUNDLE"]))
    if handoff is None:
        return finish(_action("bundle_handoff", "bind the approved Bundle to a selected account and graphic platform with bundle_handoff.py",
                              missing=["ACCOUNT_AND_PLATFORM_SELECTION"]))
    try:
        is_shared = _canonical_file(project_path, shared_copy.GRAPHIC_RECORD).exists()
        input_path = _canonical_file(project_path, GRAPHIC_INPUT)
        # Historical exact-copy exports accept an explicit input.json. A
        # standalone named copy review instead binds graphic-input.json; an
        # arbitrary alternate JSON must never inherit that review.
        if is_shared and not input_path.exists():
            input_path = _canonical_file(project_path, Path("input.json"))
        raw_input = _read_json(input_path)
        steps["graphic_input"] = raw_input is not None
        package_path = _canonical_file(project_path, PACKAGE)
        package = _read_json(package_path)
        if not steps["graphic_input"]:
            return finish(_action("prepare_input", "prepare an explicit graphic input with selected target and content/assets",
                                  missing=["GRAPHIC_INPUT"]))
        if is_shared:
            # Reuse the exact existing shared-source named review rather than
            # require a duplicate whole-video review for the graphic sibling.
            binding = shared_copy.document(_canonical_file(project_path, shared_copy.GRAPHIC_RECORD))
            source = shared_copy.inside(root, binding["source_project"])
            lineage = shared_copy.verify_graphic(
                root, project_path, handoff=handoff, title=raw_input["title"],
                draft=shared_copy.inside(project_path, raw_input["draft"]))
            if not lineage or (graphic_brief.requires_creator_grill(source, root=root)
                               and not creator_grill.check_creator_grill(source, research_project=source).get("ok")):
                raise ValueError("shared source/grill is no longer current")
            steps["copy_review"] = "SHARED_SOURCE_APPROVED"
        if not is_shared or _canonical_file(project_path, REVIEW).exists():
            review = copy_review.status(project_path)
            steps["copy_review"] = review.get("state")
            if not review.get("ok"):
                return finish(_action("copy_review", "current named copy review is missing or stale",
                                      (f"python scripts/copy_review.py {_quoted(root, project_path)} --check"
                                       if _quoted(root, project_path) else None),
                                      ["HUMAN_COPY_APPROVAL"]))
        if not is_shared and graphic_brief.requires_creator_grill(project_path, root=root):
            research = preresearch.check(project_path)
            grill = creator_grill.check_creator_grill(project_path, research_project=project_path)
            if not research.get("ok") or not grill.get("ok"):
                return finish(_action("copy_review", "current pre-copy research or creator grill approval is missing",
                                      missing=["CURRENT_RESEARCH_AND_CREATOR_GRILL"]))
        expected = build_package(project_path, handoff_path, input_path, root, root, bundle_root=root)
        command = _package_command(root, project_path, input_path)
        if package is None or package != expected:
            return finish(_action("repair_package" if package_path.exists() else "package",
                                  "rebuild a local package from the current source, rights and selected target",
                                  command, ["CURRENT_GRAPHIC_PACKAGE"] if package_path.exists() else []))
        steps["package"] = True
        steps["preview"] = _current_preview(root, project_path, package)
        target = package["platform"]["platform_id"]
        if target_needs_cover(target) and package.get("cover_asset_id") is None:
            return finish(_action("cover_required", "this selected target requires a reviewed cover; the local mother can remain text-only",
                                  missing=["COVER_REQUIRED"]))
        if not steps["preview"]:
            return finish(_action("repair_package", "the local preview is missing or does not contain the current source text",
                                  command, ["CURRENT_LOCAL_PREVIEW"]))
    except READ_ERRORS:
        return finish(_action("repair_package", "current source approval, selected input, evidence, rights or package is invalid",
                              missing=["CURRENT_GRAPHIC_INPUT_AND_REVIEW"]))
    try:
        workflow = load_workflow(_canonical_file(project_path, Path("workflow.json")))
        if workflow["contract"] != GRAPHIC_CONTRACT_ID or workflow.get("account") != account or workflow.get("slug") != project_path.name:
            raise ValueError("workflow identity mismatch")
        reconcile(project_path, workflow)  # memory only, preserve existing receipts
        steps["workflow"] = [{"id": row["id"], "status": "stale" if row.get("stale") else row["status"],
                              "stale": bool(row.get("stale"))}
                             for row in workflow["stages"]]
        pending = current_stage(workflow)
    except READ_ERRORS:
        return finish(_action("repair_workflow", "the current named workflow is invalid or missing",
                              missing=["CURRENT_GRAPHIC_WORKFLOW"]))
    if pending:
        path = _quoted(root, project_path)
        return finish(_action("workflow_gate", "the selected workflow has an unapproved or stale stage",
                              f"python scripts/workflow_gate.py check --project {path} --stage {pending}" if path else None,
                              ["CURRENT_STAGE_APPROVAL"]))
    try:
        current_projection = _workflow_matches_package(root, project_path, workflow, package)
    except READ_ERRORS:
        current_projection = False
    if not current_projection:
        steps["workflow_projection"] = "STALE_OR_INCOMPLETE"
        return finish(_action("repair_workflow", "the previously approved workflow artifacts do not describe the current package",
                              _package_command(root, project_path, input_path), ["CURRENT_WORKFLOW_PROJECTION"]))
    steps["workflow_projection"] = "CURRENT"
    steps["packs"], action = _pack_step(root, project_path, package, target, is_shared)
    return finish(action)
