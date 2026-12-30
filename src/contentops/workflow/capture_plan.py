"""Capture plan: what the operator must record for each beat, and why.

The 1024 account is built mostly from real screen evidence, but "record the
screen" is not an instruction -- it is the absence of one. A beat that shows a
command needs a terminal surface, a beat that shows a result needs a browser
surface, and a beat that explains a mechanism has nothing to record at all.
When that decision is left to the person holding the recorder, the footage
arrives at the wrong aspect, with the cursor parked over the evidence, or as a
still frame of a screen that was never actually operated.

This module turns each beat into an explicit capture contract: surface, what
must be visible, how the 9:16 crop is taken, whether the cursor is shown, and
whether anything personal has to be redacted. The plan is advisory in tone but
mechanical in shape -- it never acquires media and never claims a capture
happened.

What is not claimed
-------------------
Passing this check does not prove the footage was recorded, is legible, or
supports the claim. It proves the recording brief exists, names a surface, and
does not contradict the account's recording policy. Whether the take is usable
stays a human decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Dict, Iterable, List, Optional

SCHEMA = "contentops.capture-plan/v1"

RECORDING_POLICIES = ("ALLOWED_CROPPED", "FORBIDDEN")

EVIDENCE_NEEDS = ("direct_observation", "explanation", "none")

#: Surfaces that produce footage. A policy of FORBIDDEN forbids every one.
RECORDING_SURFACES = ("browser", "terminal", "task_screen")

OBSERVATION_SURFACES = RECORDING_SURFACES + ("document",)
SURFACES = OBSERVATION_SURFACES + ("whiteboard", "owned_demo", "card")

#: The price of admission for a direct observation: you must be able to say
#: what the viewer will see, not just where they will look.
MIN_MUST_SHOW = 2

MODES: Dict[str, Dict[str, Any]] = {
    "browser_evidence": {
        "surface": "browser",
        "capture": "record a real browser window; keep the URL bar, keep the result",
        "source_aspect": "16:9",
        "crop": "focus crop to 9:16 around the region the sentence names",
        "evidence_level": "direct_observation",
        "cursor": "visible",
        "must_show": ["地址栏或页面标题", "关键操作后的结果", "版本号或 URL"],
    },
    "terminal_evidence": {
        "surface": "terminal",
        "capture": "record a terminal session; the command and its output are both in frame",
        "source_aspect": "16:9",
        "crop": "focus crop to 9:16 on the command block, not the whole desktop",
        "evidence_level": "direct_observation",
        "cursor": "hidden",
        "must_show": ["执行的命令", "输出或报错", "版本号"],
    },
    "task_screen": {
        "surface": "task_screen",
        "capture": "record the task surface in use; input, action and outcome in one take",
        "source_aspect": "16:9",
        "crop": "focus crop to 9:16 on the working region",
        "evidence_level": "direct_observation",
        "cursor": "visible",
        "must_show": ["输入条件", "关键动作", "结果"],
    },
    "document_excerpt": {
        "surface": "document",
        "capture": "prepare a still excerpt of the registered source document",
        "source_aspect": "source",
        "crop": "keep the source label, inputs and related output on screen",
        "evidence_level": "direct_observation",
        "cursor": "hidden",
        "must_show": ["来源标识", "输入条件", "原始结果"],
    },
    "whiteboard_excalidraw": {
        "surface": "whiteboard",
        "capture": "draw the mechanism on a whiteboard surface; no screen footage",
        "source_aspect": "9:16",
        "crop": "native portrait, no crop",
        "evidence_level": "explanation",
        "cursor": "hidden",
        "must_show": ["机制名称", "因果箭头", "适用边界"],
    },
    "owned_demo": {
        "surface": "owned_demo",
        "capture": "render the demo surface from the composition, not from a desktop",
        "source_aspect": "9:16",
        "crop": "native portrait, no crop",
        "evidence_level": "explanation",
        "cursor": "hidden",
    },
    "card_only": {
        "surface": "card",
        "capture": "no capture; this beat is a card",
        "source_aspect": "9:16",
        "crop": "native portrait, no crop",
        "evidence_level": "explanation",
        "cursor": "hidden",
    },
}

#: Ordered keyword tables. First match wins, so the order is the precedence.
ROUTE_PATTERNS = (
    ("terminal_evidence",
     ("终端", "命令行", "powershell", "bash", "命令", "报错", "安装", "部署", "pip ", "npm ")),
    ("browser_evidence",
     ("浏览器", "官网", "官方页面", "仓库", "github", "url", "页面", "登录", "dashboard")),
    ("task_screen",
     ("工作台", "任务", "流程", "表格", "文档", "办公", "交付", "客户")),
    ("whiteboard_excalidraw",
     ("架构", "机制", "原理", "推导", "公式", "因果", "链路")),
)

ROUTE_ALIASES = {
    "document": "document_excerpt",
    "terminal": "terminal_evidence",
    "browser": "browser_evidence",
    "product-ui": "browser_evidence",
    "task": "task_screen",
    "whiteboard": "whiteboard_excalidraw",
    "excalidraw": "whiteboard_excalidraw",
    "demo": "owned_demo",
    "concept-motion": "owned_demo",
    "card": "card_only",
}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _number(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def recommend_mode(beat: Dict[str, Any]) -> Dict[str, Any]:
    """Pick one capture mode for a beat and say why.

    An explicit ``route`` wins. Otherwise the spoken text chooses, and the
    reason names the term that decided it, so an operator can disagree with a
    specific word instead of with a black box.
    """
    explicit = ROUTE_ALIASES.get(_text(beat.get("route")).lower())
    if explicit:
        return {"mode": explicit, "reasons": [f"route:{_text(beat.get('route'))}"]}
    haystack = " ".join(
        _text(beat.get(key)).lower()
        for key in ("spoken_text", "viewer_job", "source_strategy", "must_show")
    )
    for mode, terms in ROUTE_PATTERNS:
        hit = next((term for term in terms if term in haystack), "")
        if hit:
            return {"mode": mode, "reasons": [f"text:{hit}"]}
    need = _text(beat.get("evidence_need"))
    if need == "direct_observation":
        return {"mode": "browser_evidence", "reasons": ["evidence-need:direct_observation"]}
    return {"mode": "card_only", "reasons": ["no-capture-term"]}


def _default_must_show(mode: str, beat: Dict[str, Any]) -> List[str]:
    declared = beat.get("must_show")
    if isinstance(declared, list):
        return [_text(item) for item in declared if _text(item)]
    return list(MODES[mode].get("must_show", ()))


def build_capture(beat: Dict[str, Any], policy: str) -> Dict[str, Any]:
    """Fill one beat's capture contract from its own text and the policy."""
    recommendation = recommend_mode(beat)
    mode = recommendation["mode"]
    if policy == "FORBIDDEN" and MODES[mode]["surface"] in RECORDING_SURFACES:
        mode = "card_only"
        recommendation["reasons"].append("recording-policy:FORBIDDEN")
    contract = MODES[mode]
    must_show = _default_must_show(mode, beat)
    return {
        "mode": mode,
        "surface": contract["surface"],
        "capture": contract["capture"],
        "source_aspect": contract["source_aspect"],
        "crop": contract["crop"],
        "evidence_level": contract["evidence_level"],
        "cursor": contract["cursor"],
        "must_show": must_show,
        "redaction": "required" if beat.get("redaction_required") is True else "none",
        "reasons": recommendation["reasons"],
    }


def plan(beats: Iterable[Dict[str, Any]], *, account: str,
         recording_policy: str) -> Dict[str, Any]:
    """Turn a beat list into a capture plan document."""
    planned = []
    for beat in beats:
        item = dict(beat)
        item["capture"] = build_capture(beat, recording_policy)
        planned.append(item)
    return {
        "schema": SCHEMA,
        "account": account,
        "recording_policy": recording_policy,
        "beats": planned,
    }


def _validate_beat(index: int, beat: Any, policy: str) -> List[str]:
    errors: List[str] = []
    label = f"beats[{index}]"
    if not isinstance(beat, dict):
        return [f"{label} must be an object"]
    beat_id = _text(beat.get("beat_id"))
    if not beat_id:
        errors.append(f"{label}.beat_id must be a non-empty string")
        label = f"beats[{index}]"
    else:
        label = f"beats[{index}] ({beat_id})"
    need = _text(beat.get("evidence_need"))
    if need not in EVIDENCE_NEEDS:
        errors.append(f"{label}.evidence_need must be one of {EVIDENCE_NEEDS}")
    start, end = _number(beat.get("start_ms")), _number(beat.get("end_ms"))
    if start is None or end is None:
        errors.append(f"{label} must declare integer start_ms and end_ms")
    elif start < 0 or end <= start:
        errors.append(f"{label} window is not a positive range: {start}-{end}ms")
    if not isinstance(beat.get("redaction_required"), bool):
        errors.append(f"{label}.redaction_required must be an explicit boolean")
    must_show = beat.get("must_show")
    if must_show is not None:
        if not isinstance(must_show, list) or not all(isinstance(i, str) and i.strip()
                                                      for i in must_show):
            errors.append(f"{label}.must_show must be a list of non-empty strings")
        elif len({item.strip() for item in must_show}) != len(must_show):
            errors.append(f"{label}.must_show repeats an entry")

    capture = beat.get("capture")
    if not isinstance(capture, dict):
        errors.append(f"{label}.capture is missing; run the planner or write one")
        return errors
    surface = _text(capture.get("surface"))
    if surface not in SURFACES:
        errors.append(f"{label}.capture.surface must be one of {SURFACES}")
        return errors
    if policy == "FORBIDDEN" and surface in RECORDING_SURFACES:
        errors.append(f"{label} captures {surface} on an account that forbids recording")
    if need == "direct_observation":
        if surface not in OBSERVATION_SURFACES:
            errors.append(f"{label} needs a direct observation but its surface is "
                          f"{surface!r}; a card cannot show an operation")
        if surface == "document" and not _text(beat.get("asset_id")):
            errors.append(f"{label} must identify its planned source document by asset_id")
        shown = capture.get("must_show")
        if not isinstance(shown, list) or len([i for i in shown if isinstance(i, str) and i.strip()]) < MIN_MUST_SHOW:
            errors.append(f"{label} must name at least {MIN_MUST_SHOW} things the "
                          f"viewer will see; a capture with nothing named is a screenshot of a screen")
    if beat.get("redaction_required") is True and capture.get("redaction") != "required":
        errors.append(f"{label} declares redaction but its capture does not require it")
    if surface in ("browser", "terminal") and capture.get("redaction") not in ("required", "none"):
        errors.append(f"{label}.capture.redaction must be 'required' or 'none'")
    return errors


def validate_capture_plan(document: Any) -> List[str]:
    """Return hard failures for a capture plan. Empty means it can brief a capture."""
    if not isinstance(document, dict):
        return ["capture plan must be a JSON object"]
    errors: List[str] = []
    if document.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA!r}")
    if not _text(document.get("account")):
        errors.append("account must be a non-empty string")
    policy = _text(document.get("recording_policy"))
    if policy not in RECORDING_POLICIES:
        errors.append(f"recording_policy must be one of {RECORDING_POLICIES}")

    beats = document.get("beats")
    if not isinstance(beats, list) or not beats:
        errors.append("beats must be a non-empty array")
        return errors

    seen: Dict[str, int] = {}
    previous_end: Optional[int] = None
    for index, beat in enumerate(beats):
        errors.extend(_validate_beat(index, beat, policy))
        if not isinstance(beat, dict):
            continue
        beat_id = _text(beat.get("beat_id"))
        if beat_id:
            if beat_id in seen:
                errors.append(f"duplicate beat_id {beat_id!r}")
            seen[beat_id] = index
        start, end = _number(beat.get("start_ms")), _number(beat.get("end_ms"))
        if start is None or end is None:
            continue
        if previous_end is not None and start < previous_end:
            errors.append(f"beats[{index}] starts at {start}ms, before the previous "
                          f"beat ends at {previous_end}ms")
        previous_end = max(previous_end, end) if previous_end is not None else end
    return errors


# --- Executable terminal capture plan ---------------------------------------
#
# A capture brief (above) says what each beat needs. The executable plan that
# ``scripts/capture_terminal_evidence.py`` accepts is a different document with
# command-level fields. The constants below mirror the validator in that script;
# tests/test_terminal_capture_bridge.py asserts they stay in sync, so the
# builder cannot admit a command the runner would refuse.

EXECUTABLE_PLAN_STATUSES = ("DRAFT", "APPROVED")

EXECUTABLE_PREFLIGHT_FLAGS = (
    "notifications_disabled",
    "audio_disabled",
    "terminal_selected",
    "readable_dpi",
    "no_unrelated_desktop_content",
)

EXECUTABLE_ALLOWED_EXECUTABLES = frozenset({
    "python", "python.exe", "py", "py.exe",
    "git", "git.exe",
    "node", "node.exe",
    "npm", "npm.cmd",
    "ffmpeg", "ffmpeg.exe", "ffprobe", "ffprobe.exe",
    "pwsh", "pwsh.exe", "powershell", "powershell.exe",
})

EXECUTABLE_DENIED_TOKENS = (
    "push", "--force", "reset --hard", "clean -fdx",
    "curl", "wget", "invoke-webrequest", "invoke-restmethod",
    "http://", "https://",
    "gh pr", "gh api", "gh release",
    "docker", "wsl", "ssh", "scp",
    "minimax", "dashscope", "openai",
    ".env", "credentials", "auth.json", "browser",
    "rm -rf", "rmdir", "del /", "format ", "shutdown", "reg add",
)

EXECUTABLE_ALLOWED_PATH_TOOLS = frozenset({"gh", "git", "node", "npm", "ffmpeg", "ffprobe"})

EXECUTABLE_FORBIDDEN_SHELL_CHARS = ("&", "|", ">", "<", "%", "^", "\n", "\r", "`")

EXECUTABLE_MIN_SECONDS = 5
EXECUTABLE_MAX_SECONDS = 600
EXECUTABLE_MAX_HOLD_AFTER_EXIT = 10

EXECUTABLE_EVIDENCE_CLASSES = ("EXECUTED", "HISTORICAL", "DOCUMENTED")
EXECUTABLE_EXPECTED_RESULTS = ("success", "failure", "either")

#: Capture fields a human may author in a capture spec. ``read_only`` is always
#: enforced true; any other field is rejected so a typo cannot silently vanish.
_CAPTURE_SPEC_FIELDS = frozenset({
    "capture_id", "command_id", "argv", "expected_result", "evidence_class",
    "max_seconds", "cwd", "env_allow", "path_tools", "hold_after_exit_s",
    "read_only", "notes",
})


class CapturePlanBuildError(ValueError):
    """A brief or capture spec cannot form a valid executable capture plan."""

    def __init__(self, errors: Iterable[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _relative_cwd_problem(value: Any) -> str:
    """Return why ``value`` is not a repository-relative cwd, or ``""``."""
    if not isinstance(value, str) or not value.strip():
        return "must be a non-empty string"
    windows = PureWindowsPath(value)
    posix = PurePosixPath(value.replace("\\", "/"))
    if windows.drive or windows.root or posix.is_absolute() or value.startswith(("/", "\\")):
        return f"must stay inside the repository, not an absolute path: {value!r}"
    depth = 0
    for part in posix.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if depth == 0:
                return f"escapes the repository: {value!r}"
            depth -= 1
        else:
            depth += 1
    return ""


def _normalize_terminal_capture(index: int, entry: Any, seen: set,
                                errors: List[str]) -> Optional[Dict[str, Any]]:
    """Validate one human-authored capture entry, naming the failing field."""
    where = f"captures[{index}]"
    if not isinstance(entry, Mapping):
        errors.append(f"{where} must be an object")
        return None
    before = len(errors)
    for key in sorted(set(entry) - _CAPTURE_SPEC_FIELDS):
        errors.append(f"{where}.{key} is not a supported capture field")

    capture_id = entry.get("capture_id")
    if not isinstance(capture_id, str) or not capture_id.strip():
        errors.append(f"{where}.capture_id must be a non-empty string")
    elif capture_id in seen:
        errors.append(f"{where}.capture_id duplicates {capture_id!r}")
    else:
        seen.add(capture_id)

    command_id = entry.get("command_id")
    if not isinstance(command_id, str) or not command_id.strip():
        errors.append(f"{where}.command_id must be a non-empty string")

    if entry.get("read_only", True) is not True:
        errors.append(f"{where}.read_only must be true; capture never mutates state")

    evidence_class = entry.get("evidence_class")
    if evidence_class not in EXECUTABLE_EVIDENCE_CLASSES:
        errors.append(f"{where}.evidence_class must be one of {EXECUTABLE_EVIDENCE_CLASSES}")

    expected_result = entry.get("expected_result")
    if expected_result not in EXECUTABLE_EXPECTED_RESULTS:
        errors.append(f"{where}.expected_result must be one of {EXECUTABLE_EXPECTED_RESULTS}")

    seconds = entry.get("max_seconds")
    if (not isinstance(seconds, int) or isinstance(seconds, bool)
            or not EXECUTABLE_MIN_SECONDS <= seconds <= EXECUTABLE_MAX_SECONDS):
        errors.append(f"{where}.max_seconds must be an integer "
                      f"{EXECUTABLE_MIN_SECONDS}..{EXECUTABLE_MAX_SECONDS}")

    hold = entry.get("hold_after_exit_s", 0)
    if (not isinstance(hold, (int, float)) or isinstance(hold, bool)
            or not 0 <= hold <= EXECUTABLE_MAX_HOLD_AFTER_EXIT):
        errors.append(f"{where}.hold_after_exit_s must be a number "
                      f"0..{EXECUTABLE_MAX_HOLD_AFTER_EXIT}")

    cwd = entry.get("cwd", ".")
    cwd_problem = _relative_cwd_problem(cwd)
    if cwd_problem:
        errors.append(f"{where}.cwd {cwd_problem}")

    argv = entry.get("argv")
    if not isinstance(argv, list) or not argv:
        errors.append(f"{where}.argv must be a non-empty list")
    elif not all(isinstance(item, str) and item for item in argv):
        errors.append(f"{where}.argv items must be non-empty strings")
    else:
        executable = Path(argv[0]).name.lower()
        if executable not in EXECUTABLE_ALLOWED_EXECUTABLES:
            errors.append(f"{where}.argv[0] names {argv[0]!r}, which is not an "
                          f"allowlisted executable")
        lowered_args = [item.lower() for item in argv[1:]]
        if executable.startswith(("python", "py")) and "-c" in lowered_args:
            errors.append(f"{where}.argv runs inline code; a capture must run a "
                          f"repository script whose source can be reviewed")
        if executable.startswith(("powershell", "pwsh")) and any(
                flag in lowered_args for flag in ("-command", "-encodedcommand", "-c")):
            errors.append(f"{where}.argv runs an inline PowerShell payload; capture "
                          f"runs a script path or an argv, not a string program")
        joined = " ".join(argv).lower()
        for token in EXECUTABLE_DENIED_TOKENS:
            if token in joined:
                errors.append(f"{where}.argv contains {token!r}, which is not "
                              f"allowed in a capture")
        for item_index, item in enumerate(argv):
            for char in EXECUTABLE_FORBIDDEN_SHELL_CHARS:
                if char in item:
                    errors.append(f"{where}.argv[{item_index}] contains {char!r}; a "
                                  f"capture runs an argv, not a shell command")

    env_allow = entry.get("env_allow") or []
    if not isinstance(env_allow, list) or not all(isinstance(item, str) for item in env_allow):
        errors.append(f"{where}.env_allow must be a list of strings")
        env_allow = []
    else:
        for name in env_allow:
            for marker in ("KEY", "TOKEN", "SECRET", "PASSWORD", "COOKIE", "AUTH"):
                if marker in name.upper():
                    errors.append(f"{where}.env_allow must not inherit {name!r}; it "
                                  f"looks secret-bearing ({marker})")
                    break

    path_tools = entry.get("path_tools") or []
    if not isinstance(path_tools, list) or not all(isinstance(item, str) for item in path_tools):
        errors.append(f"{where}.path_tools must be a list of strings")
        path_tools = []
    else:
        for tool in path_tools:
            if tool not in EXECUTABLE_ALLOWED_PATH_TOOLS:
                errors.append(f"{where}.path_tools names {tool!r}; allowed: "
                              f"{', '.join(sorted(EXECUTABLE_ALLOWED_PATH_TOOLS))}")

    notes = entry.get("notes", [])
    if not isinstance(notes, list) or not all(isinstance(item, str) for item in notes):
        errors.append(f"{where}.notes must be a list of strings")
        notes = []

    if len(errors) != before:
        return None
    capture: Dict[str, Any] = {
        "capture_id": capture_id,
        "command_id": command_id,
        "argv": list(argv),
        "read_only": True,
        "evidence_class": evidence_class,
        "expected_result": expected_result,
        "max_seconds": seconds,
        "cwd": cwd,
        "env_allow": list(env_allow),
        "path_tools": list(path_tools),
    }
    if "hold_after_exit_s" in entry:
        capture["hold_after_exit_s"] = hold
    if notes:
        capture["notes"] = list(notes)
    return capture


def build_terminal_capture_plan(
    brief: Any,
    *,
    project: Any,
    plan_id: Any,
    environment: Any,
    captures: Any,
    approved_by: Optional[str] = None,
    approved_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an executable terminal capture plan from a brief and a capture spec.

    Pure: reads no files, runs nothing and never invents a command. ``project``
    is the parsed ``project.yaml`` mapping; ``captures`` is the human-authored
    list of commands. The plan is APPROVED only when ``approved_by`` and
    ``approved_at`` (UTC) are both supplied; otherwise it is a DRAFT with no
    executable captures. Approval attests the preflight checklist, recorded as
    ``preflight.checked_by``/``preflight.checked_at``.
    """
    errors: List[str] = []
    if not isinstance(brief, Mapping):
        errors.append("brief must be a capture-plan JSON object")
    else:
        document = dict(brief)
        for message in validate_capture_plan(document):
            errors.append(f"brief: {message}")
        if _text(document.get("recording_policy")) == "FORBIDDEN":
            errors.append("brief.recording_policy is FORBIDDEN; this account forbids "
                          "screen recording, so no terminal capture plan can be built")

    if not isinstance(plan_id, str) or not plan_id.strip():
        errors.append("plan_id must be a non-empty string")

    project_id = ""
    if isinstance(project, Mapping):
        project_id = _text(project.get("id")) or _text(project.get("slug"))
    if not project_id:
        errors.append("project.id must be a non-empty string (from project.yaml id)")

    if isinstance(environment, Mapping):
        environment_document = dict(environment)
    elif isinstance(environment, str):
        environment_document = {"name": environment}
    else:
        environment_document = {}
    if not _text(environment_document.get("name")):
        errors.append("environment.name must be a non-empty string")

    approval_problems: List[str] = []
    given_by, given_at = approved_by is not None, approved_at is not None
    if given_by != given_at:
        approval_problems.append("approved_by and approved_at must be provided together")
    elif given_by:
        if not isinstance(approved_by, str) or not approved_by.strip():
            approval_problems.append("approved_by must be a non-empty string")
        if not isinstance(approved_at, str) or not approved_at.strip():
            approval_problems.append("approved_at must be a non-empty string")
        elif not (approved_at.endswith("Z") or approved_at.endswith("+00:00")):
            approval_problems.append("approved_at must be a UTC timestamp ending in Z or +00:00")
    errors.extend(approval_problems)
    approved = given_by and given_at and not approval_problems

    normalized: List[Dict[str, Any]] = []
    if not isinstance(captures, list):
        errors.append("captures must be a list")
    else:
        seen: set = set()
        for index, entry in enumerate(captures):
            capture = _normalize_terminal_capture(index, entry, seen, errors)
            if capture is not None:
                normalized.append(capture)
        if captures and not given_by and not given_at:
            errors.append("captures require approval: provide approved_by and approved_at "
                          "to emit an APPROVED plan; a DRAFT plan cannot contain "
                          "executable captures")
        if approved and not captures:
            errors.append("captures must contain at least one capture for an APPROVED plan")

    if errors:
        raise CapturePlanBuildError(errors)
    if not approved:
        return {
            "schema": SCHEMA,
            "status": "DRAFT",
            "plan_id": plan_id,
            "project_id": project_id,
            "captures": [],
        }
    return {
        "schema": SCHEMA,
        "status": "APPROVED",
        "plan_id": plan_id,
        "project_id": project_id,
        "approved_by": approved_by,
        "approved_at": approved_at,
        "permission_scope": "internal_review",
        "preflight": {
            **{flag: True for flag in EXECUTABLE_PREFLIGHT_FLAGS},
            "checked_by": approved_by,
            "checked_at": approved_at,
        },
        "environment": environment_document,
        "captures": normalized,
    }
