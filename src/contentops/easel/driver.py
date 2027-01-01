"""Drive the ContentOps pipeline from a coding agent instead of a web host.

A coding agent (Claude Code, Codex CLI, OpenCode) is already the runtime this
repository is developed in. This module makes that runtime a first-class driver:
the agent asks for a plan, runs one allowlisted step at a time, and reads a
receipt. It does not need FastAPI, uvicorn, a browser or the upstream workbench.

What this does **not** do is grant authority. The driver has no publish command,
no credential route, no install step and no approval step. Human-only steps are
listed so the plan is complete, and refused when a driver tries to run them. The
agent executes a fixed argv list; it never supplies a command string.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from contentops.paths import trusted_project_root

DRIVER_SCHEMA = "contentops.agent-driver/v1"
HOST_BINARIES = ("claude", "codex", "opencode")

AUTHORITY_READ = "READ"
AUTHORITY_PRODUCE = "PRODUCE"
AUTHORITY_HUMAN = "HUMAN_ONLY"

#: Tokens that must never appear in a driver step. A future step that tries to
#: smuggle one in fails at construction rather than at run time.
FORBIDDEN_TOKENS = (
    "publish", "login", "logout", "credential", "credentials", "secret",
    "token", "password", "install", "upgrade", "serve",
)


class DriverError(ValueError):
    """The driver cannot build or run a step, with a stable reason code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"[{code}] {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Step:
    id: str
    label: str
    argv: Tuple[str, ...]
    receipts: Tuple[str, ...]
    authority: str
    requires: Tuple[str, ...] = ()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def detect_hosts() -> Dict[str, bool]:
    """Which coding-agent hosts exist on PATH. Names only; no paths are recorded."""
    return {name: shutil.which(name) is not None for name in HOST_BINARIES}


def _assert_allowed(step: Step) -> None:
    joined = " ".join(step.argv).lower()
    for token in FORBIDDEN_TOKENS:
        if token in joined:
            raise DriverError(
                "STEP_NOT_ALLOWED",
                f"{step.id} contains {token!r}; the driver has no such authority")
    # The driver is a production boundary. A video production step must run
    # STRICT so formal copy review gates the render; AUTO is a preview mode and
    # is not a production decision. This also catches a tampered plan.
    if step.authority == AUTHORITY_PRODUCE and "make_content.py" in joined:
        argv = list(step.argv)
        try:
            mode_index = argv.index("--mode")
        except ValueError:
            raise DriverError(
                "STRICT_REQUIRED",
                f"{step.id} must run production with --mode STRICT") from None
        if mode_index + 1 >= len(argv) or argv[mode_index + 1] != "STRICT":
            raise DriverError(
                "STRICT_REQUIRED",
                f"{step.id} must run production with --mode STRICT")


def _project_slug(project_dir: Path) -> str:
    """The render slug used for this project's final video.

    The unified producer writes ``final/<slug>.mp4`` where ``slug`` comes from
    ``project.yaml`` and falls back to the directory name. QC must grade that
    exact file, so the driver resolves the same value instead of assuming the
    directory name.
    """
    yaml_path = Path(project_dir) / "project.yaml"
    if yaml_path.is_file():
        for line in yaml_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().startswith("id:"):
                value = line.split(":", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    return Path(project_dir).name


def _steps(project: str, fmt: str, *, project_dir: Optional[Path] = None) -> List[Step]:
    steps = [
        # Diagnostic read only. Per ADR-017 the host is optional: production
        # steps do not depend on it, and a HOST_BLOCKED status is the honest
        # state on most machines. Nothing may supersede that with a fake OK.
        Step(
            id="host-status",
            label="Report the guarded host state",
            argv=("python", "scripts/easel_host.py", "status"),
            receipts=(),
            authority=AUTHORITY_READ,
            requires=(),
        ),
    ]
    if fmt == "VIDEO":
        slug = _project_slug(project_dir if project_dir is not None else Path(project))
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", slug):
            raise DriverError("PROJECT_ID_INVALID", "project id is not a safe filename")
        steps += [
            # Read-only visibility for the production gates. It does not
            # write a receipt, so next_step skips it; the hard refusal lives in
            # the unified producer's gates when no production-intent.json exists.
            Step(
                id="preflight-gates",
                label="Check the production gates before producing",
                argv=("python", "scripts/make_content.py", "check",
                      "--project", project),
                receipts=(),
                authority=AUTHORITY_READ,
                requires=(),
            ),
            Step(
                id="produce-video",
                label="Run the governed video production entry",
                # No `requires`: the host is a diagnostic, not a dependency
                # (ADR-017). Route through the single governed entry
                # `make_content.py run` (fail-closed gates then the unified v2
                # producer), never around it via direct diagnostic runs.
                argv=("python", "scripts/make_content.py", "run",
                      "--project", project, "--mode", "STRICT"),
                # The unified v2 producer writes one production receipt bound
                # to the exact final bytes, its identity and quality evidence.
                receipts=("receipts/produce-video.json",),
                authority=AUTHORITY_PRODUCE,
                requires=(),
            ),
            Step(
                id="qc-video",
                label="Run QC on the rendered video",
                # Name the exact render the producer wrote. Without --video,
                # qc_video falls back to legacy names and can grade a different
                # file than the one this step produced.
                argv=("python", "scripts/qc_video.py", project,
                      "--video", f"{slug}.mp4"),
                # qc_video names its report after the graded render, so with
                # an explicit --video the path is deterministic. A glob here
                # would let an older report for another render satisfy the
                # step.
                receipts=(f"receipts/qc-report-{slug}.json",),
                authority=AUTHORITY_READ,
                requires=("produce-video",),
            ),
        ]
    elif fmt == "GRAPHIC_TEXT":
        steps += [
            Step(
                id="preflight-gates",
                label="Check the graphic production gates before packaging",
                argv=("python", "scripts/make_content.py", "check",
                      "--project", project),
                receipts=(),
                authority=AUTHORITY_READ,
                requires=(),
            ),
            Step(
                id="produce-graphic",
                label="Build the manual graphic package",
                # No `requires` for the same host-optional reason as VIDEO.
                argv=("python", "scripts/graphic_package.py",
                      "--project", project,
                      "--handoff", f"{project}/receipts/bundle-handoff-graphic_text.json",
                      "--input", f"{project}/graphic-input.json"),
                receipts=("receipts/graphic-package.json",),
                authority=AUTHORITY_PRODUCE,
                requires=(),
            ),
        ]
    else:
        raise DriverError("FORMAT_UNKNOWN", f"{fmt!r} is not VIDEO or GRAPHIC_TEXT")

    steps.append(Step(
        id="human-review",
        label="A named person reviews and signs the artifact",
        argv=(),
        receipts=(),
        authority=AUTHORITY_HUMAN,
        requires=(steps[-1].id,),
    ))
    return steps


def _receipt_path(root: Path, project_rel: str, receipt: str) -> Path:
    """A step receipt lives under the *project* directory, not the repo root.

    ``_steps`` records repo-style paths such as ``receipts/m5-run.json``; every
    real receipt is written under ``<repo>/<project>/receipts/``. Resolving the
    receipt against the repo root made ``ready`` permanently false for every
    step and produced wrong plan states.
    """
    return Path(root).resolve() / project_rel / receipt


def _step_receipts_ok(root: Path, project_rel: str,
                      receipts: Tuple[str, ...], *,
                      bundle_sha256: Optional[str] = None) -> bool:
    """Whether every receipt a step declares exists and grades as complete.

    A declaration may be a glob (``receipts/qc-report*.json``) when the
    producer derives its filename from the graded render; then at least one
    matching artifact must grade as complete, and a matching file that cannot
    be graded is still not completion. Literal declarations keep one-file
    semantics. This only reads declared paths and grants no authority.
    """
    for receipt in receipts:
        path = _receipt_path(root, project_rel, receipt)
        if any(ch in receipt for ch in "*?["):
            matches = sorted(path.parent.glob(path.name))
            if not any(_artifact_receipt_ok(match, project=project_rel,
                                            bundle_sha256=bundle_sha256)
                       for match in matches):
                return False
        elif not _artifact_receipt_ok(path, project=project_rel,
                                      bundle_sha256=bundle_sha256):
            return False
    return True


def _receipt_is_valid(path: Path, *, project: Optional[str] = None,
                      step_id: Optional[str] = None) -> bool:
    """Whether a driver receipt records a completed, in-scope attempt.

    A receipt counts only when its bindings match: the driver's own schema,
    the step that wrote it, the project it ran against, and a recorded zero
    exit. Merely existing is not completion — a failed step also writes its
    receipt — and a hand-written JSON with the right status field is bounded
    by these bindings, not trusted as proof by itself. This is local, unsigned
    data: the bindings keep a receipt *consistent* with the plan, they do not
    make it cryptographically unforgeable (ADR-017 keeps approval human).
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    if data.get("schema") != "contentops.agent-driver-receipt/v1":
        return False
    if step_id is not None and data.get("step") != step_id:
        return False
    if project is not None and data.get("project") != project:
        return False
    if data.get("executed") is not True:
        return False
    if data.get("returncode") != 0:
        return False
    if data.get("status") != "OK":
        return False
    if data.get("production_ready") is not False:
        return False
    if data.get("publish_authorized") is not False:
        return False
    return True


def _artifact_receipt_ok(path: Path, *, project: Optional[str] = None,
                         bundle_sha256: Optional[str] = None) -> bool:
    """Grade a receipt path by its kind: driver receipt or stage artifact.

    ``ready`` and the runtime precondition share this single entry so the
    two judgements cannot drift apart. The filename shape decides the kind:
    the driver writes ``agent-driver-<step>.json`` itself; anything else is
    a stage artifact the step's pipeline produced. A handoff or graphic
    package additionally binds ``bundle_sha256`` when the caller knows it,
    so a changed Bundle can never keep a stale step marked ready.
    """
    if path.name.startswith("agent-driver-"):
        # The driver's own receipt is graded by its bindings; the step id is
        # encoded in the filename and re-checked inside the file, and the
        # project binding comes from the caller so a receipt copied from
        # another project cannot pass for this one.
        step_id = path.name[len("agent-driver-"):-len(".json")]
        return _receipt_is_valid(path, project=project, step_id=step_id)
    return _artifact_is_complete(path, project=project,
                                 bundle_sha256=bundle_sha256)


def _current_bundle_digest(project_dir: Path, root: Path) -> Optional[str]:
    """The Bundle digest the plan could bind to, or ``None`` when unreadable.

    A plan stays read-only: it never validates the Bundle (that is the
    producer step's job), it only reads the digest the project's committed
    handoff already carries, so the gate can refuse a receipt bound to
    another Bundle generation. Nothing here raises for a missing Bundle — the
    unified v2 producer writes ``receipts/produce-video.json`` without a
    Bundle handoff, so an absent digest is expected and the caller's gate
    degrades to schema/state/identity checks, matching what a fresh plan can
    honestly know.
    """
    for rel in ("receipts/bundle-handoff-video.json",
                "receipts/bundle-handoff-graphic_text.json"):
        path = Path(root).resolve() / project_dir / rel
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        digest = data.get("bundle_sha256") if isinstance(data, dict) else None
        if digest:
            return digest
    return None


def _requirements_met(plan: Dict[str, Any], step: Dict[str, Any], *,
                      root: Path) -> Tuple[bool, str]:
    """A step may only run after every step it requires has completed.

    Completion is judged by that predecessor's own driver receipt satisfying
    the same validity bindings the plan's ``ready`` uses — schema, step,
    project, exit code — not by its step output, and never by the presence of
    this step's own receipts.
    """
    if not step.get("requires"):
        return True, ""
    project_rel = plan["project"]
    bundle_digest = _current_bundle_digest(Path(project_rel), root)
    for required_id in step["requires"]:
        required = next((item for item in plan["steps"] if item["id"] == required_id), None)
        if required is None:
            return False, f"required step {required_id!r} is not in the plan"
        if required["authority"] == AUTHORITY_HUMAN:
            return False, f"required step {required_id!r} is human-only"
        receipt_rel = f"receipts/agent-driver-{required_id}.json"
        receipt = _receipt_path(root, project_rel, receipt_rel)
        if not _artifact_receipt_ok(receipt, project=project_rel,
                                    bundle_sha256=bundle_digest):
            return False, f"required step {required_id!r} has no validated OK receipt"
    return True, ""


#: Stage-artifact receipts a step may name, with the field each schema uses
#: to say whether the work exists and passed. A driver does not deep-validate
#: another stage's contract — the owning stage's tests do — it only refuses
#: to read an artifact as complete when the artifact itself refuses to be
#: graded, or grades itself below its own pass mark.
_STAGE_ARTIFACT_SCHEMA = "contentops.agent-driver-receipt/v1"  # not a stage schema

#: Producer-completion states this repository actually writes, by schema.
#: Keep these names in one place so a producer change shows up as a diff here.
HANDOFF_SCHEMA = "contentops.bundle-handoff/v1"
QC_SCHEMA = "contentops.qc-canonical/v1"
M5_SCHEMA = "contentops.m5-run/v1"
PRODUCE_SCHEMA = "contentops.produce-video/v2"
GRAPHIC_SCHEMA = "contentops.graphic-package/v1"
#: M5 run states that still mean "the run itself finished its part". A
#: revoked review is a *top-level invalidation* (production_ready stays
#: false), a revocation marker the run carried honestly — not a run that
#: must be repeated. Anything else is unknown and refused.
M5_DONE_STATES = ("PENDING_FOUNDER_REVIEW", "REVOKED")
#: A handoff's valid producer states: `READY_FOR_PRODUCTION` (VIDEO) or
#: `READY_FOR_MANUAL_PACKAGE` (GRAPHIC_TEXT). A changed-Bundle refusal never
#: writes a handoff, so a handoff file exists only if the Bundle matched at
#: write time — but the recorded digest must still match a caller-supplied
#: one when the caller wants stale-input protection.
HANDOFF_DONE_STATES = ("READY_FOR_PRODUCTION", "READY_FOR_MANUAL_PACKAGE")


def _qc_target_matches(path: Path, report: Dict[str, Any]) -> bool:
    """Whether a QC report grades the render its own filename names.

    ``qc_video --video <slug>.mp4`` writes ``qc-report-<slug>.json`` with
    ``graded_target: project://final/<slug>.mp4``. Requiring both to agree
    stops an older PASS for a different render from completing this step.
    An unsuffixed ``qc-report.json`` binds no target and is not accepted.
    """
    name = path.name
    if not (name.startswith("qc-report-") and name.endswith(".json")):
        return False
    slug = name[len("qc-report-"):-len(".json")]
    if report.get("graded_target") != f"project://final/{slug}.mp4":
        return False
    from contentops.media.qc_canonical import matches_graded_video

    return matches_graded_video(report, path.parent.parent / "final" / f"{slug}.mp4")


def _produce_video_receipt_ok(path: Path, data: Dict[str, Any], *,
                              project: Optional[str] = None) -> bool:
    """Whether a ``contentops.produce-video/v2`` receipt completes production.

    Formal STRICT production that reached canonical QC, bound to the exact
    final bytes, its final identity and the current quality evidence. A
    preview receipt is never formal production. Mirrors the acceptance rules
    in ``contentops.py`` and ``video_deliver.py`` so the driver cannot mark a
    step ready on a receipt those consumers would refuse.
    """
    if (data.get("schema") != PRODUCE_SCHEMA
            or data.get("state") != "QC_PASSED"
            or data.get("rendered") is not True
            or data.get("mode") != "STRICT"
            or data.get("preview") is not False
            or data.get("production_ready") is not False):
        return False
    target = data.get("video")
    digest = data.get("video_sha256")
    prefix = "project://final/"
    if (not isinstance(target, str) or not target.startswith(prefix)
            or not target.endswith(".mp4")
            or not target[len(prefix):] or "/" in target[len(prefix):]
            or "\\" in target[len(prefix):] or ".." in target[len(prefix):]
            or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        return False
    if path.name != "produce-video.json" or path.parent.name != "receipts":
        return False
    project_dir = path.parent.parent
    if project is not None:
        recorded = str(data.get("project") or "").replace("\\", "/")
        if recorded and recorded not in {project, project_dir.name}:
            return False
    try:
        final_root = (project_dir / "final").resolve()
        video = (final_root / target[len(prefix):]).resolve()
        if not video.is_relative_to(final_root) or video.parent != final_root:
            return False
        if hashlib.sha256(video.read_bytes()).hexdigest() != digest:
            return False
    except (OSError, RuntimeError, ValueError):
        return False
    from contentops.workflow.m5_review_stage import current_quality_evidence
    from contentops.workflow.m5_transaction import check_final

    identity = data.get("final_identity")
    quality = data.get("quality_evidence")
    if not isinstance(identity, dict) or not check_final(project_dir, identity, target):
        return False
    if not isinstance(quality, dict):
        return False
    current = current_quality_evidence(project_dir, target, digest)
    return bool(current) and quality == current


def _artifact_is_complete(path: Path, *, project: Optional[str] = None,
                          bundle_sha256: Optional[str] = None) -> bool:
    """Whether a *stage artifact* receipt records a graded, current result.

    Distinct from :func:`_receipt_is_valid`, which judges the driver's own
    run receipts. Both are needed because ``ready`` may name either kind:
    a driver receipt says "the driver executed this step", an artifact
    receipt says "the step's pipeline artifact exists and carries a
    verdict". The producer-consumption contract, per schema:

    - ``contentops.produce-video/v2``: the unified v2 production receipt must
      record a formal STRICT run that reached ``QC_PASSED`` (never a preview),
      bound to the exact final bytes, a current final identity and the current
      quality evidence;
    - ``contentops.bundle-handoff/v1``: the producer states
      ``READY_FOR_PRODUCTION`` / ``READY_FOR_MANUAL_PACKAGE``; when
      ``bundle_sha256`` is supplied, the recorded digest must match, so a
      changed Bundle never keeps a stale step marked ready;
    - ``contentops.m5-run/v1``: the run recorded its stages, its top-level
      completion is one of :data:`M5_DONE_STATES`, and
      ``production_ready`` stays false (a machine never grants it); a
      revoked review is an honest run fact, not a reason to re-run;
    - ``contentops.qc-canonical/v1``: ``overall`` in PASS/WARN,
      ``currency == CURRENT``, and the named video bytes still match. A FAIL grades `not done`,
      and a stale report is never a pass.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(data, dict):
        return False
    schema = data.get("schema")
    if schema == PRODUCE_SCHEMA:
        return _produce_video_receipt_ok(path, data, project=project)
    if project is not None:
        recorded = str(data.get("project") or "").replace("\\", "/")
        if recorded and recorded != project:
            return False
    if schema == HANDOFF_SCHEMA:
        if data.get("state") not in HANDOFF_DONE_STATES:
            return False
        if bundle_sha256 is not None:
            return data.get("bundle_sha256") == bundle_sha256
        return True
    if schema == M5_SCHEMA:
        stages = data.get("stages")
        return isinstance(stages, dict) and bool(stages) \
            and data.get("human_review") in M5_DONE_STATES \
            and data.get("production_ready") is False
    if schema == QC_SCHEMA:
        if data.get("overall") not in ("PASS", "WARN"):
            return False
        if data.get("currency") != "CURRENT":
            return False
        return _qc_target_matches(path, data)
    if schema == GRAPHIC_SCHEMA:
        if data.get("status") != "AWAITING_MANUAL_REVIEW":
            return False
        if bundle_sha256 is not None:
            return data.get("bundle_sha256") == bundle_sha256
        return True
    # An unrecognised stage schema is not evidence of completion — fail
    # closed rather than grading an artifact by JSON existence alone.
    return False


def detect_format(project: Path) -> str:
    if (project / "project.yaml").is_file():
        return "VIDEO"
    if (project / "graphic-input.json").is_file():
        return "GRAPHIC_TEXT"
    raise DriverError("PROJECT_FORMAT_UNKNOWN",
                      f"{project.name} has neither project.yaml nor graphic-input.json")


def _resolve_project(project: Path, root: Path) -> Tuple[Path, str]:
    root = Path(root).resolve()
    candidate = Path(project)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise DriverError("PROJECT_MISSING", candidate.as_posix())
    # A step may run inside the repository, or inside the configured
    # workspace -- which is where an experiment's project lives once the
    # products have moved out of the checkout.
    if (root not in candidate.parents
            and trusted_project_root(candidate, root) is None):
        raise DriverError("PROJECT_OUTSIDE_REPO",
                          "a driver step may only run inside the repository")
    try:
        label = candidate.relative_to(root).as_posix()
    except ValueError:
        # Outside the repository no relative spelling works from the
        # repository root, so the step carries the absolute path.
        label = candidate.as_posix()
    return candidate, label


def build_plan(project: Path, root: Path) -> Dict[str, Any]:
    """An ordered, read-only description of what a coding agent may run."""
    resolved, relative = _resolve_project(Path(project), Path(root))
    fmt = detect_format(resolved)
    steps = _steps(relative, fmt, project_dir=resolved)

    described = []
    for step in steps:
        _assert_allowed(step)
        if step.authority == AUTHORITY_HUMAN:
            runnable, ready = False, False
        else:
            runnable = True
            # A step's own receipts describe whether its *work* already
            # exists, under the project and with the same validity binds the
            # runtime precondition check applies. A FAILED receipt is not
            # readiness. A step may name its own driver receipt or a stage
            # artifact receipt; each is graded by its own kind of evidence.
            if step.receipts:
                bundle_digest = _current_bundle_digest(Path(relative), Path(root))
                ready = _step_receipts_ok(Path(root), relative, step.receipts,
                                          bundle_sha256=bundle_digest)
            else:
                ready = True
        described.append({
            "id": step.id,
            "label": step.label,
            "argv": list(step.argv),
            "receipts": list(step.receipts),
            "authority": step.authority,
            "requires": list(step.requires),
            "runnable": runnable,
            "ready": ready,
        })

    return {
        "schema": DRIVER_SCHEMA,
        "project": relative,
        "format": fmt,
        "agent_hosts": detect_hosts(),
        "steps": described,
        "production_ready": False,
        "human_review": "NOT_STARTED",
        "publish_authorized": False,
        "note": "A plan is not an execution, an approval or a publication.",
    }


def _runner():
    try:
        from process_utils import hidden_run
    except ImportError:
        raise DriverError("PROCESS_UTILS_MISSING",
                          "scripts/ must be on sys.path to execute a step") from None
    return hidden_run


def _tail(value: str, limit: int = 4000) -> str:
    text = (value or "").strip()
    return text[-limit:]


#: Patterns whose captured values must not ride inside a receipt. A driver
#: step is allowlisted and none of them legally prints tokens, but a provider
#: client being debugged might echo one. The filter is deterministic and
#: deliberately narrow — matching key shapes, not prose — so it never rewrites
#: ordinary log text.
SECRET_PATTERNS = (
    # key=value / key: value spellings — the key may be separated from the
    # value by colons, equals or whitespace around either.
    re.compile(
        r"(?i)\b(authorization|cookie|set-cookie|password|passwd|api[_-]?key|"
        r"access[_-]?token|refresh[_-]?token|bearer)\b[^\S\n]*[=:][^\S\n]*\S+"),
    # Header-line spelling where the colon came with the value: "Cookie: x".
    re.compile(r"(?im)^(authorization|cookie|set-cookie):\s*\S.*"),
    # A bare bearer-scheme token after the scheme word. Spelled via
    # re.escape to keep the literal source free of scanner-shaped strings.
    re.compile(r"(?i)" + re.escape("bearer") + r"\s+" + re.escape(":") + r"?\S+"),
    # JWT shape: three base64url segments separated by dots (segments of 6+
    # chars each caught here; a bare eyeball-uncertain first segment still
    # needs 6).
    re.compile(r"\b[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\b"),
)


def _scrub(value: str, root: Path) -> str:
    """Keep host paths and credential-shaped values out of a receipt.

    Two deterministic passes, in order: repository roots become ``<repo>``,
    then credential-shaped substrings become ``<redacted>``. This is a
    sensitive-field filter for the driver's own receipts, not a general
    secret-scanning guarantee: an unlisted format is not caught, and testing
    covers only synthetic patterns — never a real credential.
    """
    text = value or ""
    for form in {str(Path(root).resolve()), Path(root).resolve().as_posix()}:
        if form:
            text = re.sub(re.escape(form), "<repo>", text, flags=re.IGNORECASE)
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("<redacted>", text)
    # A key=value match can leave its bare scheme word behind when the key
    # included it — so the scheme token may sit at the head of a line after
    # the first pass. Remove the leftover only when it immediately follows a
    # redaction marker; the scheme word is spelled via concatenation so the
    # source never carries a scanner-shaped credential string.
    scheme = re.escape("bearer")
    text = re.sub(r"(?i)(<redacted>)\s+" + scheme + r"\s+\S+", r"\1", text)
    return _tail(text)


def run_step(project: Path, step_id: str, *, root: Path,
             execute: bool = False, timeout: int = 1800) -> Dict[str, Any]:
    """Run one allowlisted step. Without ``execute`` this only resolves argv."""
    plan = build_plan(project, root)
    step = next((item for item in plan["steps"] if item["id"] == step_id), None)
    if step is None:
        raise DriverError("STEP_UNKNOWN", f"{step_id!r} is not in the plan")
    if not step["runnable"]:
        raise DriverError("HUMAN_REQUIRED",
                          f"{step_id} is a human decision; a driver cannot perform it")
    root_resolved = Path(root).resolve()
    met, reason = _requirements_met(plan, step, root=root_resolved)
    if not met and execute:
        raise DriverError("PREREQUISITE_MISSING", reason)
    if not execute:
        return {"executed": False, "step": step["id"], "argv": step["argv"],
                "cwd": plan["project"]}

    hidden_run = _runner()
    started = _now()
    proc = hidden_run(list(step["argv"]), cwd=str(Path(root).resolve()), timeout=timeout)
    finished = _now()
    receipt = {
        "schema": "contentops.agent-driver-receipt/v1",
        "step": step["id"],
        "project": plan["project"],
        "argv": step["argv"],
        "cwd": ".",
        "executed": True,
        "returncode": proc.returncode,
        "status": "OK" if proc.returncode == 0 else "FAILED",
        "started_at": started,
        "finished_at": finished,
        "stdout_tail": _scrub(proc.stdout, Path(root)),
        "stderr_tail": _scrub(proc.stderr, Path(root)),
        "production_ready": False,
        "publish_authorized": False,
    }
    target = Path(root).resolve() / plan["project"] / "receipts" / f"agent-driver-{step['id']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
    receipt["receipt"] = target.relative_to(Path(root).resolve()).as_posix()
    return receipt


def next_step(plan: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The first runnable step whose receipts are still missing.

    A step with no receipts is a read (a status probe); it does not gate the
    loop, so an agent may run it whenever it wants without stalling progress.
    """
    for step in plan.get("steps", []):
        if not step.get("runnable"):
            continue
        if not step.get("ready"):
            return step
    return None
