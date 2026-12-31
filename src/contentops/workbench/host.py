"""The Workbench Project Host: validated commands shared by CLI, web and agents.

Inspired by OpenDirector's shared Project Host: the CLI, the loopback web
workbench and a coding agent all call the *same* functions in this module, and
every write command returns an **operation receipt**
(``contentops.operation-receipt/v1``) recording the command, its input digest,
the result, timestamps and a hash chain over operations.

Commands
--------
Read-only (never write):
    ``list_projects`` · ``project_status`` · ``plan`` (dry-run, plan-first) ·
    ``review`` · ``validate`` · ``ledger``
Write (each writes an operation receipt + a ledger event):
    ``run_stage`` · ``advance`` · ``approve`` · ``reject``

Gates and authority
-------------------
* ``run_stage`` executes only allowlisted driver steps; prerequisites come from
  ``contentops.easel.driver`` (STRICT mode, forbidden tokens, human-only steps).
  A stage with an unmet gate is **refused**, never degraded: ``produce-video``
  needs ``receipts/production-intent.json`` and a passing
  ``make_content.py check``; ``qc-video`` needs the current final video.
* ``human-review`` is human-only. ``approve`` / ``reject`` refuse any actor
  whose kind is not ``human`` (the default is ``agent``), and additionally
  require ``confirm=True``, a named reviewer and current quality evidence. An
  agent calling the Host can therefore never sign a review, and a refusal is
  itself recorded as an operation receipt.
* Nothing here publishes. ``production_ready`` is only ever true when a named
  human signed ``receipts/human-review.json``; ``publish_authorized`` is always
  false.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from contentops.easel import driver
from contentops.ledger import (
    GENESIS,
    LedgerError,
    append_event,
    archive_bytes,
    build_ledger,
    now_iso,
    payload_sha256,
    project_format,
    project_label,
    read_events,
    refresh_ledger,
    verify_ledger,
)
from contentops.paths import trusted_project_root

HOST_SCHEMA = "contentops.workbench-host/v1"
PLAN_SCHEMA = "contentops.workbench-plan/v1"
STATUS_SCHEMA = "contentops.workbench-status/v1"
REVIEW_SCHEMA = "contentops.workbench-review/v1"
VALIDATE_SCHEMA = "contentops.workbench-validate/v1"
OPERATION_SCHEMA = "contentops.operation-receipt/v1"
OPERATIONS_REL = Path("ledger") / "operations"

ACTOR_AGENT = "agent"
ACTOR_HUMAN = "human"
ACTOR_WORKBENCH = "workbench"

#: Stage ids a Host command may run. ``human-review`` is listed for the plan
#: but is never runnable by an agent or a command.
HUMAN_STAGE = "human-review"

#: Write-command status values.
STATUS_OK = "OK"
STATUS_FAILED = "FAILED"
STATUS_REFUSED = "REFUSED"


class HostError(RuntimeError):
    """A Host command refused with a stable reason code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


def _now() -> str:
    return now_iso()


def _actor(kind: str, name: str) -> Dict[str, str]:
    return {"kind": kind, "name": name or kind}


def _actor_label(actor: Dict[str, str]) -> str:
    return f"{actor.get('kind', 'unknown')}:{actor.get('name', 'unknown')}"


def _tail(value: str, limit: int = 800) -> str:
    text = (value or "").strip()
    return text[-limit:]


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _file_sha256(path: Path) -> Optional[str]:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def _run_command(argv: List[str], *, cwd: Path, timeout: int):
    """Run one gate command through the repository's hidden-window helper."""
    try:
        from process_utils import hidden_run
    except ImportError:
        raise HostError("PROCESS_UTILS_MISSING",
                        "scripts/ must be on sys.path to run a stage") from None
    return hidden_run(list(argv), cwd=str(cwd), timeout=timeout)


class ProjectHost:
    """Validated commands over one repository root. Stateless; safe to share."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.root = (Path(root).resolve() if root is not None
                     else Path(__file__).resolve().parents[3])

    # ------------------------------------------------------------ helpers --
    def _resolve_project(self, project: "str | Path") -> Tuple[Path, str]:
        candidate = Path(project)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        candidate = candidate.resolve()
        if not candidate.is_dir():
            raise HostError("PROJECT_MISSING", f"{project} is not a directory")
        if (self.root not in candidate.parents
                and trusted_project_root(candidate, self.root) is None):
            raise HostError("PROJECT_OUTSIDE_REPO",
                            "a Host command may only run inside the repository")
        try:
            label = candidate.relative_to(self.root).as_posix()
        except ValueError:
            label = candidate.as_posix()
        return candidate, label

    def _driver_plan(self, project: Path) -> Dict[str, Any]:
        try:
            return driver.build_plan(project, self.root)
        except driver.DriverError as exc:
            raise HostError(exc.code, exc.detail) from None

    def _gates(self, project: Path) -> Dict[str, Any]:
        """Read-only gate snapshot: what the official entry needs before it runs."""
        intent_path = project / "receipts" / "production-intent.json"
        copy_path = project / "receipts" / "script-review.json"
        intent = _read_json(intent_path) if intent_path.is_file() else None
        copy_review = _read_json(copy_path) if copy_path.is_file() else None
        return {
            "production_intent": {
                "present": intent is not None,
                "receipt": "receipts/production-intent.json",
                "detail": ("signed production intent present" if intent is not None
                           else "run make_content.py answer ... to record the six gate decisions"),
            },
            "copy_review": {
                "present": copy_review is not None,
                "receipt": "receipts/script-review.json",
                "state": (copy_review or {}).get("status") if copy_review else None,
            },
        }

    def _stage_blockers(self, project: Path, label: str,
                        step: Dict[str, Any]) -> List[Dict[str, str]]:
        """Gate preconditions for one step, checked before anything executes."""
        stage = step["id"]
        blockers: List[Dict[str, str]] = []
        if stage == "produce-video":
            if not (project / "receipts" / "production-intent.json").is_file():
                blockers.append({
                    "code": "PRODUCTION_INTENT_MISSING",
                    "detail": ("receipts/production-intent.json is missing; record the "
                               "gate decisions with make_content.py answer first"),
                })
                return blockers
            try:
                from process_utils import python_executable
            except ImportError:
                raise HostError("PROCESS_UTILS_MISSING",
                                "scripts/ must be on sys.path to run a gate") from None
            proc = _run_command(
                [python_executable(), "scripts/make_content.py", "check",
                 "--project", label],
                cwd=self.root, timeout=600)
            if proc.returncode != 0:
                blockers.append({
                    "code": "GATES_BLOCKED",
                    "detail": ("make_content.py check refused this project (exit "
                               f"{proc.returncode}): {_tail(proc.stdout or proc.stderr)}"),
                })
        elif stage == "qc-video":
            slug = driver._project_slug(project)
            if not (project / "final" / f"{slug}.mp4").is_file():
                blockers.append({
                    "code": "FINAL_VIDEO_MISSING",
                    "detail": f"final/{slug}.mp4 does not exist; produce the video first",
                })
        elif stage == "produce-graphic":
            if not (project / "graphic-input.json").is_file():
                blockers.append({
                    "code": "GRAPHIC_INPUT_MISSING",
                    "detail": "graphic-input.json does not exist",
                })
        return blockers

    def _waiting_on(self, plan: Dict[str, Any], review: Dict[str, Any]) -> str:
        if review.get("approved"):
            return "APPROVED"
        upcoming = driver.next_step(plan)
        if upcoming is not None:
            return upcoming["id"]
        if review.get("state") == "PENDING_FOUNDER_REVIEW":
            return HUMAN_STAGE
        return "none"

    # ------------------------------------------------------------ operation --
    def _write_operation(self, project: Path, *, command: str, stage: Optional[str],
                         actor: Dict[str, str], inputs: Dict[str, Any],
                         status: str, result: Dict[str, Any],
                         started_at: str, finished_at: str,
                         returncode: Optional[int] = None,
                         error: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Write the operation receipt and append its ledger event."""
        label = project_label(project, self.root)
        try:
            events = read_events(project)
        except LedgerError:
            events = []
        previous = GENESIS
        for event in reversed(events):
            if event.get("kind") == "operation":
                previous = str((event.get("data") or {}).get("receipt_sha256") or GENESIS)
                break
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        op_id = f"op-{stamp}-{secrets.token_hex(3)}"
        rel = (OPERATIONS_REL / f"{op_id}.json").as_posix()
        receipt: Dict[str, Any] = {
            "schema": OPERATION_SCHEMA,
            "operation_id": op_id,
            "command": command,
            "stage": stage,
            "project": label,
            "actor": actor,
            "input_digest": payload_sha256(inputs),
            "inputs": inputs,
            "status": status,
            "returncode": returncode,
            "error": error,
            "result": result,
            "started_at": started_at,
            "finished_at": finished_at,
            "previous_operation_sha256": previous,
            "receipt": rel,
            "production_ready": False,
            "publish_authorized": False,
            "note": ("An operation receipt records one validated Host command; "
                     "it is not an approval or a publication."),
        }
        receipt["receipt_sha256"] = payload_sha256(receipt)
        target = project / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2,
                                     sort_keys=True) + "\n", encoding="utf-8")
        append_event(
            project, kind="operation", actor=_actor_label(actor), command=command,
            summary=f"{command}{' ' + stage if stage else ''} -> {status}",
            data={"operation_id": op_id, "receipt": rel,
                  "receipt_sha256": receipt["receipt_sha256"], "status": status,
                  "stage": stage,
                  "error": (error or {}).get("code") if error else None})
        try:
            refresh_ledger(project, root=self.root, actor=_actor_label(actor),
                           command=f"operation {command}")
        except LedgerError:
            # A ledger that cannot be snapshotted must not hide the operation
            # receipt that was already written and chained.
            pass
        return receipt

    def _refuse(self, project: Path, *, command: str, stage: Optional[str],
                actor: Dict[str, str], inputs: Dict[str, Any], code: str,
                detail: str, started_at: str, started_clock: float) -> Dict[str, Any]:
        receipt = self._write_operation(
            project, command=command, stage=stage, actor=actor, inputs=inputs,
            status=STATUS_REFUSED, result={"refused": True},
            started_at=started_at, finished_at=_now(),
            error={"code": code, "detail": detail})
        return {
            "schema": HOST_SCHEMA, "ok": False, "command": command,
            "stage": stage, "status": STATUS_REFUSED,
            "error": {"code": code, "detail": detail},
            "operation_receipt": receipt,
            "production_ready": False, "publish_authorized": False,
        }

    # ------------------------------------------------------------ read-only --
    def list_projects(self) -> Dict[str, Any]:
        """Every project directory with a project.yaml or graphic-input.json."""
        entries: List[Dict[str, Any]] = []
        seen = set()
        candidates: List[Path] = []
        projects_dir = self.root / "projects"
        if projects_dir.is_dir():
            candidates += sorted(p for p in projects_dir.iterdir() if p.is_dir())
            local = projects_dir / "_local"
            if local.is_dir():
                candidates += sorted(p for p in local.iterdir() if p.is_dir())
        for path in candidates:
            if path.name.startswith("."):
                continue
            if project_format(path) == "UNKNOWN":
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                status = self.project_status(path)
            except HostError:
                continue
            entries.append({
                "project": status["project"],
                "slug": status["slug"],
                "format": status["format"],
                "sandbox": status["project"].startswith("projects/_local/"),
                "production": status["production"]["state"],
                "qc": status["qc"]["state"],
                "human_review": status["human_review"]["state"],
                "approved": status["human_review"]["approved"],
                "waiting_on": status["waiting_on"],
                "next_step": (status["next_step"] or {}).get("id"),
                "production_ready": status["production_ready"],
                "has_final_video": status["final_video"]["present"],
            })
        entries.sort(key=lambda item: item["project"])
        return {
            "schema": HOST_SCHEMA,
            "command": "list_projects",
            "count": len(entries),
            "projects": entries,
            "production_ready": False,
            "publish_authorized": False,
            "note": "Read-only inventory. A listed project is not approved or ready.",
        }

    def plan(self, project: "str | Path") -> Dict[str, Any]:
        """Dry-run, plan-first: what would run, in order, and what is blocked."""
        resolved, label = self._resolve_project(project)
        plan = self._driver_plan(resolved)
        review = self.review(resolved)
        blockers: Dict[str, List[Dict[str, str]]] = {}
        for step in plan["steps"]:
            if step["runnable"]:
                found = self._stage_blockers(resolved, label, step)
                if found:
                    blockers[step["id"]] = found
        upcoming = driver.next_step(plan)
        return {
            "schema": PLAN_SCHEMA,
            "command": "plan",
            "project": label,
            "slug": resolved.name,
            "format": plan["format"],
            "steps": plan["steps"],
            "next_step": ({**upcoming, "blockers": blockers.get(upcoming["id"], [])}
                          if upcoming else None),
            "blockers": blockers,
            "waiting_on": self._waiting_on(plan, review),
            "gates": self._gates(resolved),
            "dry_run": True,
            "executed": False,
            "production_ready": False,
            "publish_authorized": False,
            "note": "A plan is not an execution, an approval or a publication.",
        }

    def project_status(self, project: "str | Path") -> Dict[str, Any]:
        """Stages, gates, pending approval, receipts and next step (read-only)."""
        resolved, label = self._resolve_project(project)
        ledger = build_ledger(resolved, root=self.root)
        plan = self._driver_plan(resolved)
        review = self.review(resolved)
        upcoming = driver.next_step(plan)
        slug = driver._project_slug(resolved)
        final_video = resolved / "final" / f"{slug}.mp4"
        next_step = None
        if upcoming is not None:
            next_step = {
                "id": upcoming["id"], "label": upcoming["label"],
                "argv": upcoming["argv"], "authority": upcoming["authority"],
                "blockers": self._stage_blockers(resolved, label, upcoming),
            }
        return {
            "schema": STATUS_SCHEMA,
            "command": "project_status",
            "project": label,
            "slug": resolved.name,
            "format": plan["format"],
            "stages": ledger["stages"],
            "production": ledger["stages"]["production"],
            "qc": ledger["stages"]["qc"],
            "visual_qc": ledger["stages"]["visual_qc"],
            "human_review": {**ledger["human_review"], **{
                "approved": review["approved"], "reason": review["reason"]}},
            "review": review,
            "gates": self._gates(resolved),
            "final_video": {"present": final_video.is_file(),
                            "target": f"project://final/{slug}.mp4",
                            "sha256": _file_sha256(final_video)},
            "next_step": next_step,
            "waiting_on": self._waiting_on(plan, review),
            "receipts": [
                {"source": item["source"], "kind": item["kind"],
                 "stage": item["stage"], "state": item["state"], "ok": item["ok"]}
                for item in ledger["receipts"]],
            "ledger": {"events": ledger["events"],
                       "head_sha256": ledger["head_sha256"],
                       "decisions": len(ledger["decisions"])},
            "cost": ledger["cost"],
            "production_ready": ledger["production_ready"],
            "publish_authorized": False,
            "note": ("Read-only status. Only a named human review signature moves "
                     "production_ready; publish_authorized is always false."),
        }

    def review(self, project: "str | Path") -> Dict[str, Any]:
        """What a human is being asked to sign, and whether it is current."""
        from contentops.workflow.m5_review_stage import (
            current_human_review, current_quality_evidence)

        resolved, label = self._resolve_project(project)
        path = resolved / "receipts" / "human-review.json"
        doc = _read_json(path)
        slug = driver._project_slug(resolved)
        target = f"project://final/{slug}.mp4"
        video = resolved / "final" / f"{slug}.mp4"
        if doc is not None:
            recorded_target = doc.get("video_target")
            if (isinstance(recorded_target, str)
                    and recorded_target.startswith("project://final/")
                    and recorded_target.endswith(".mp4")
                    and "/" not in recorded_target[len("project://final/"):-len(".mp4")]):
                target = recorded_target
                video = resolved / target[len("project://"):]
        if doc is None:
            return {
                "schema": REVIEW_SCHEMA, "project": label, "state": "MISSING",
                "decision": None, "reviewer": None, "reviewed_at": None,
                "scores": None, "video_target": target, "video_sha256": None,
                "video_current": False, "quality_evidence_current": False,
                "approved": False, "reason": "VIDEO_REVIEW_REQUIRED",
                "can_sign": False,
                "blockers": [{"code": "REVIEW_RECEIPT_MISSING",
                              "detail": "receipts/human-review.json does not exist; "
                                        "run production to create the pending review"}],
                "production_ready": False, "publish_authorized": False,
            }
        digest = _file_sha256(video)
        video_current = (digest is not None
                         and doc.get("video_sha256") == digest
                         and doc.get("video_target") == target)
        proof = current_quality_evidence(resolved, target, digest) if digest else None
        quality_current = proof is not None and doc.get("quality_evidence") == proof
        predicate = (current_human_review(resolved, self.root, video=video)
                     if video.is_file() else {"approved": False,
                                              "reason": "NO_FINAL_VIDEO"})
        blockers: List[Dict[str, str]] = []
        if doc.get("state") != "PENDING_FOUNDER_REVIEW" or doc.get("decision"):
            blockers.append({"code": "REVIEW_NOT_PENDING",
                             "detail": f"review is {doc.get('state')!r} "
                                       f"(decision {doc.get('decision')!r})"})
        if not video.is_file():
            blockers.append({"code": "NO_FINAL_VIDEO",
                             "detail": f"{target} does not exist"})
        elif not video_current:
            blockers.append({"code": "REVIEW_STALE",
                             "detail": "the recorded video bytes are not the current final video"})
        if video.is_file() and not quality_current:
            blockers.append({"code": "QUALITY_EVIDENCE_STALE",
                             "detail": "current QC / visual-gate / contact-sheet evidence "
                                       "does not match the review receipt"})
        can_sign = not blockers
        return {
            "schema": REVIEW_SCHEMA,
            "project": label,
            "state": doc.get("state"),
            "decision": doc.get("decision"),
            "reviewer": doc.get("reviewer"),
            "reviewed_at": doc.get("reviewed_at"),
            "scores": doc.get("scores"),
            "note": doc.get("note"),
            "video_target": target,
            "video_sha256": doc.get("video_sha256"),
            "video_current": bool(video_current),
            "quality_evidence_current": bool(quality_current),
            "auto_qc_result": doc.get("auto_qc_result"),
            "auto_qc_fails": doc.get("auto_qc_fails") or [],
            "auto_qc_warns": doc.get("auto_qc_warns") or [],
            "approved": bool(predicate.get("approved")),
            "reason": predicate.get("reason"),
            "can_sign": can_sign,
            "blockers": blockers,
            "signing": ("human-only: scripts/workbench.py approve|reject --reviewer "
                        "<name> --confirm, or the loopback web workbench"),
            "production_ready": bool(predicate.get("approved")),
            "publish_authorized": False,
        }

    def ledger(self, project: "str | Path") -> Dict[str, Any]:
        resolved, _ = self._resolve_project(project)
        return build_ledger(resolved, root=self.root)

    def compliance(self, project: "str | Path") -> Dict[str, Any]:
        """Read-only pre-publication compliance gate report (T8)."""
        from contentops.compliance import gate as compliance_gate

        resolved, label = self._resolve_project(project)
        report = dict(compliance_gate.evaluate(resolved, root=self.root))
        report["project"] = label
        report["scoped"] = compliance_gate.compliance_scope(resolved)
        return report

    def materials(self, project: "str | Path") -> Dict[str, Any]:
        """Read-only preview of the generated material-needs plan (T7)."""
        from contentops.workflow import material_needs

        resolved, label = self._resolve_project(project)
        path = resolved / material_needs.MATERIAL_NEEDS_REL
        existing = None
        if path.is_file():
            existing = _read_json(path)
        try:
            generated = material_needs.generate(resolved)
            error = None
        except (ValueError, OSError) as exc:
            generated = None
            error = str(exc)
        return {
            "schema": "contentops.workbench-materials/v1",
            "project": label,
            "dry_run": True,
            "plan_present": existing is not None,
            "plan_valid": bool(existing is not None
                               and not material_needs.validate_plan(existing)),
            "generated": generated,
            "error": error,
            "production_ready": False,
        }

    def evidence_rights(self, project: "str | Path") -> Dict[str, Any]:
        """Read-only evidence/rights ledger summary (T7)."""
        from contentops.evidence.rights_ledger import build_evidence_rights

        resolved, label = self._resolve_project(project)
        report = dict(build_evidence_rights(resolved, root=self.root))
        report["project"] = label
        return report

    def validate(self, project: "str | Path") -> Dict[str, Any]:
        """Check the event chain, ledger head, archive coverage and receipts."""
        from contentops.ledger.receipts import verify_envelope

        resolved, label = self._resolve_project(project)
        problems: List[str] = []
        ledger_check = verify_ledger(resolved, root=self.root)
        problems.extend(ledger_check["problems"])
        unregistered: List[str] = []
        checked_receipts = 0
        live = build_ledger(resolved, root=self.root)
        for item in live["receipts"]:
            checked_receipts += 1
            source = item["source"]
            path = resolved / source
            if item.get("kind") == "unreadable":
                problems.append(f"{source}: unreadable JSON ({item.get('error')})")
                continue
            if item.get("kind") == "unregistered":
                unregistered.append(source)
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                problems.append(f"{source}: cannot re-read ({exc})")
                continue
            for problem in verify_envelope(item, payload):
                problems.append(f"{source}: {problem}")
        checked_operations = 0
        ops_dir = resolved / OPERATIONS_REL
        if ops_dir.is_dir():
            recorded: Dict[Any, Any] = {}
            try:
                for event in read_events(resolved):
                    if event.get("kind") == "operation":
                        data = event.get("data") or {}
                        recorded[data.get("receipt")] = data.get("receipt_sha256")
            except LedgerError as exc:
                problems.append(f"events unreadable: {exc.code}")
            for path in sorted(ops_dir.glob("*.json")):
                checked_operations += 1
                rel = path.relative_to(resolved).as_posix()
                try:
                    receipt = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    problems.append(f"{rel}: unreadable ({exc})")
                    continue
                if not isinstance(receipt, dict):
                    problems.append(f"{rel}: not an object")
                    continue
                if receipt.get("schema") != OPERATION_SCHEMA:
                    problems.append(f"{rel}: schema is not {OPERATION_SCHEMA}")
                expected = payload_sha256(
                    {k: v for k, v in receipt.items() if k != "receipt_sha256"})
                if receipt.get("receipt_sha256") != expected:
                    problems.append(f"{rel}: receipt_sha256 mismatch")
                if rel not in recorded:
                    problems.append(f"{rel}: no operation event references this receipt")
                elif recorded[rel] != receipt.get("receipt_sha256"):
                    problems.append(f"{rel}: event digest does not match the receipt")
        return {
            "schema": VALIDATE_SCHEMA,
            "ok": not problems,
            "project": label,
            "problems": problems,
            "unregistered": unregistered,
            "checked": {"receipts": checked_receipts,
                        "operations": checked_operations,
                        "events": ledger_check["events"]["count"]},
            "ledger": ledger_check["ledger"],
            "production_ready": live["production_ready"],
            "publish_authorized": False,
        }

    # ------------------------------------------------------------ write --
    def run_stage(self, project: "str | Path", stage: str, *,
                  actor_kind: str = ACTOR_AGENT, actor_name: str = "claude-code",
                  execute: bool = True, timeout: int = 1800,
                  _command: str = "run_stage") -> Dict[str, Any]:
        """Run one allowlisted stage, gated; a failed gate refuses the stage."""
        resolved, label = self._resolve_project(project)
        actor = _actor(actor_kind, actor_name)
        inputs = {"project": label, "stage": stage, "execute": bool(execute)}
        started_at = _now()
        started_clock = time.monotonic()
        plan = self._driver_plan(resolved)
        step = next((item for item in plan["steps"] if item["id"] == stage), None)
        if step is None:
            return self._refuse(resolved, command=_command, stage=stage, actor=actor,
                                inputs=inputs, code="STAGE_UNKNOWN",
                                detail=f"{stage!r} is not in the plan",
                                started_at=started_at, started_clock=started_clock)
        if not step["runnable"]:
            return self._refuse(
                resolved, command=_command, stage=stage, actor=actor, inputs=inputs,
                code="HUMAN_SIGNATURE_REQUIRED",
                detail=(f"{stage} is a human decision; an agent or command may not "
                        "sign it"),
                started_at=started_at, started_clock=started_clock)
        blockers = self._stage_blockers(resolved, label, step)
        if blockers:
            return self._refuse(
                resolved, command=_command, stage=stage, actor=actor, inputs=inputs,
                code=blockers[0]["code"], detail=blockers[0]["detail"],
                started_at=started_at, started_clock=started_clock)
        if not execute:
            return {
                "schema": HOST_SCHEMA, "ok": True, "command": _command,
                "stage": stage, "status": "DRY_RUN", "executed": False,
                "argv": step["argv"], "dry_run": True,
                "production_ready": False, "publish_authorized": False,
                "note": "Dry run only: nothing executed, no receipt written.",
            }
        try:
            receipt = driver.run_step(resolved, stage, root=self.root,
                                      execute=True, timeout=timeout)
        except driver.DriverError as exc:
            return self._refuse(
                resolved, command=_command, stage=stage, actor=actor, inputs=inputs,
                code=exc.code, detail=exc.detail,
                started_at=started_at, started_clock=started_clock)
        ok = receipt.get("status") == "OK"
        result = {
            "driver_receipt": receipt.get("receipt"),
            "returncode": receipt.get("returncode"),
            "driver_status": receipt.get("status"),
            "argv": receipt.get("argv"),
        }
        operation = self._write_operation(
            resolved, command=_command, stage=stage, actor=actor, inputs=inputs,
            status=STATUS_OK if ok else STATUS_FAILED, result=result,
            started_at=started_at, finished_at=_now(),
            returncode=receipt.get("returncode"),
            error=None if ok else {"code": "STAGE_FAILED",
                                   "detail": f"stage exited {receipt.get('returncode')}"})
        return {
            "schema": HOST_SCHEMA, "ok": ok, "command": _command, "stage": stage,
            "status": STATUS_OK if ok else STATUS_FAILED, "executed": True,
            "returncode": receipt.get("returncode"),
            "driver_receipt": receipt.get("receipt"),
            "operation_receipt": operation,
            "waiting_on": self._waiting_on(self._driver_plan(resolved),
                                           self.review(resolved)),
            "production_ready": False, "publish_authorized": False,
        }

    def advance(self, project: "str | Path", *, actor_kind: str = ACTOR_AGENT,
                actor_name: str = "claude-code", execute: bool = True,
                timeout: int = 1800) -> Dict[str, Any]:
        """Run the next pending stage from the plan, or report nothing to run."""
        resolved, label = self._resolve_project(project)
        actor = _actor(actor_kind, actor_name)
        plan = self._driver_plan(resolved)
        upcoming = driver.next_step(plan)
        if upcoming is None:
            review = self.review(resolved)
            waiting = self._waiting_on(plan, review)
            started_at = _now()
            operation = self._write_operation(
                resolved, command="advance", stage=None, actor=actor,
                inputs={"project": label, "execute": bool(execute)},
                status=STATUS_OK,
                result={"advanced": False, "reason": "NO_PENDING_STAGE",
                        "waiting_on": waiting},
                started_at=started_at, finished_at=_now())
            return {
                "schema": HOST_SCHEMA, "ok": True, "command": "advance",
                "stage": None, "status": STATUS_OK, "advanced": False,
                "executed": False, "waiting_on": waiting,
                "operation_receipt": operation,
                "production_ready": False, "publish_authorized": False,
            }
        result = self.run_stage(resolved, upcoming["id"], actor_kind=actor_kind,
                                actor_name=actor_name, execute=execute,
                                timeout=timeout, _command="advance")
        result["advanced"] = bool(result.get("executed"))
        return result

    def approve(self, project: "str | Path", *, reviewer: str,
                scores: Optional[Dict[str, Any]] = None, note: str = "",
                confirm: bool = False, actor_kind: str = ACTOR_AGENT,
                actor_name: str = "", at: Optional[str] = None) -> Dict[str, Any]:
        """Sign a human APPROVE on the pending review (human-only)."""
        return self._sign(project, decision="APPROVE", reviewer=reviewer,
                          scores=scores, note=note, reason="", confirm=confirm,
                          actor_kind=actor_kind, actor_name=actor_name, at=at)

    def reject(self, project: "str | Path", *, reviewer: str, reason: str,
               scores: Optional[Dict[str, Any]] = None, note: str = "",
               confirm: bool = False, actor_kind: str = ACTOR_AGENT,
               actor_name: str = "", at: Optional[str] = None) -> Dict[str, Any]:
        """Sign a human REJECT on the pending review (human-only)."""
        return self._sign(project, decision="REJECT", reviewer=reviewer,
                          scores=scores, note=note, reason=reason,
                          confirm=confirm, actor_kind=actor_kind,
                          actor_name=actor_name, at=at)

    def _sign(self, project: "str | Path", *, decision: str, reviewer: str,
              scores: Optional[Dict[str, Any]], note: str, reason: str,
              confirm: bool, actor_kind: str, actor_name: str,
              at: Optional[str]) -> Dict[str, Any]:
        from contentops.workflow.m5_review_stage import current_quality_evidence

        resolved, label = self._resolve_project(project)
        command = "approve" if decision == "APPROVE" else "reject"
        actor = _actor(actor_kind, actor_name or reviewer or actor_kind)
        inputs = {"project": label, "decision": decision,
                  "reviewer": reviewer if actor_kind == ACTOR_HUMAN else None,
                  "scores": scores or {}, "note": note, "reason": reason}
        started_at = _now()
        started_clock = time.monotonic()

        def refuse(code: str, detail: str) -> Dict[str, Any]:
            return self._refuse(resolved, command=command, stage=HUMAN_STAGE,
                                actor=actor, inputs=inputs, code=code, detail=detail,
                                started_at=started_at, started_clock=started_clock)

        # 1. Authority first: an agent (or any non-human actor) never signs.
        if actor_kind != ACTOR_HUMAN or not str(actor_name or reviewer or "").strip():
            return refuse("HUMAN_SIGNATURE_REQUIRED",
                          "approve/reject is a named human signature; actor_kind must be "
                          "'human' with a reviewer name. Agents cannot approve.")
        if not confirm:
            return refuse("CONFIRMATION_REQUIRED",
                          "pass confirm=True (CLI --confirm, web checkbox) to sign")
        name = str(actor_name or reviewer).strip()
        if not name:
            return refuse("REVIEWER_REQUIRED", "a named reviewer is required")
        path = resolved / "receipts" / "human-review.json"
        doc = _read_json(path)
        if doc is None:
            return refuse("REVIEW_NOT_PENDING",
                          "receipts/human-review.json does not exist; run production first")
        if doc.get("state") != "PENDING_FOUNDER_REVIEW" or doc.get("decision"):
            return refuse("REVIEW_NOT_PENDING",
                          f"review is {doc.get('state')!r} with decision "
                          f"{doc.get('decision')!r}; only a pending review can be signed")
        slug = driver._project_slug(resolved)
        target = doc.get("video_target") or f"project://final/{slug}.mp4"
        if not (isinstance(target, str) and target.startswith("project://final/")
                and target.endswith(".mp4")
                and "/" not in target[len("project://final/"):-len(".mp4")]):
            return refuse("REVIEW_STALE", "review video_target is not a safe final target")
        video = resolved / target[len("project://"):]
        digest = _file_sha256(video) if video.is_file() else None
        if digest is None or doc.get("video_sha256") != digest:
            return refuse("REVIEW_STALE",
                          "the review receipt is not bound to the current final video bytes")
        proof = current_quality_evidence(resolved, target, digest)
        if proof is None or doc.get("quality_evidence") != proof:
            return refuse("QUALITY_EVIDENCE_STALE",
                          "current QC / visual-gate / contact-sheet evidence does not "
                          "match the review receipt; re-run QC and the review stage")
        if decision == "APPROVE":
            if not isinstance(scores, dict) or not scores:
                return refuse("SCORES_REQUIRED",
                              "an APPROVE signature needs at least one score "
                              "(--score hook=4 ...)")
        elif not str(reason or "").strip():
            return refuse("REASON_REQUIRED", "a REJECT signature needs a written reason")
        old_bytes = path.read_bytes()
        old_sha = hashlib.sha256(old_bytes).hexdigest()
        archive_bytes(resolved, name="human-review.json", data=old_bytes)
        signed_at = at or _now()
        updated = dict(doc)
        updated.update({
            "decision": decision,
            "state": "APPROVED" if decision == "APPROVE" else "REJECTED",
            "reviewer": name,
            "reviewed_at": signed_at,
            "scores": scores if scores else None,
            "note": note,
            "production_ready": decision == "APPROVE",
            "signed_via": "workbench-host/v1",
            "signature": {
                "actor_kind": ACTOR_HUMAN,
                "reviewer": name,
                "signed_at": signed_at,
                "previous_review_sha256": old_sha,
            },
        })
        if decision == "REJECT":
            updated["rejection_reason"] = reason
        payload = json.dumps(updated, ensure_ascii=False, indent=2) + "\n"
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
        new_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        append_event(
            resolved, kind="decision", actor=f"human:{name}", command=command,
            summary=f"{decision} {target} by {name}",
            data={"decision": decision, "reviewer": name, "reviewed_at": signed_at,
                  "video_target": target, "video_sha256": digest,
                  "review_sha256": new_sha, "previous_review_sha256": old_sha,
                  "scores": scores or {}, "note": note, "reason": reason or None})
        operation = self._write_operation(
            resolved, command=command, stage=HUMAN_STAGE, actor=actor, inputs=inputs,
            status=STATUS_OK,
            result={"decision": decision, "state": updated["state"],
                    "reviewer": name, "reviewed_at": signed_at,
                    "review_sha256": new_sha,
                    "previous_review_sha256": old_sha,
                    "video_target": target, "video_sha256": digest},
            started_at=started_at, finished_at=_now())
        return {
            "schema": HOST_SCHEMA, "ok": True, "command": command,
            "stage": HUMAN_STAGE, "status": STATUS_OK, "decision": decision,
            "state": updated["state"], "reviewer": name, "reviewed_at": signed_at,
            "review_sha256": new_sha, "operation_receipt": operation,
            "production_ready": decision == "APPROVE",
            "publish_authorized": False,
            "note": ("Human signature recorded. production_ready reflects the signed "
                     "review; publication is still not authorized by this Host."),
        }


# ---------------------------------------------------------------- module API --
def list_projects(root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).list_projects()


def project_status(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).project_status(project)


def plan(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).plan(project)


def validate(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).validate(project)


def review(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).review(project)


def ledger(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).ledger(project)


def compliance(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).compliance(project)


def materials(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).materials(project)


def evidence_rights(project: "str | Path", root: Optional[Path] = None) -> Dict[str, Any]:
    return ProjectHost(root).evidence_rights(project)


def run_stage(project: "str | Path", stage: str, root: Optional[Path] = None,
              **kwargs: Any) -> Dict[str, Any]:
    return ProjectHost(root).run_stage(project, stage, **kwargs)


def advance(project: "str | Path", root: Optional[Path] = None,
            **kwargs: Any) -> Dict[str, Any]:
    return ProjectHost(root).advance(project, **kwargs)


def approve(project: "str | Path", root: Optional[Path] = None,
            **kwargs: Any) -> Dict[str, Any]:
    return ProjectHost(root).approve(project, **kwargs)


def reject(project: "str | Path", root: Optional[Path] = None,
           **kwargs: Any) -> Dict[str, Any]:
    return ProjectHost(root).reject(project, **kwargs)
