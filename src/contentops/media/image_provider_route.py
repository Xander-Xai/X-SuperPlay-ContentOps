"""One entry for generative images: choose a provider per task, or do not run.

The problem this solves
-----------------------
Three ways to make a picture now exist for the same content task:

- **MiniMax** — a real, billing-guarded provider already wired in
  :mod:`contentops.media.minimax_image` and exposed by ``scripts/generate_image.py``;
- **Codex subscription ImageGen** — a capability that may or may not be exposed
  by the host's own tool surface. A Skill being installed is not the same thing
  as a callable tool, so this module never assumes one;
- **ChatGPT web, by hand** — a person generates the picture in their own
  subscription and hands the file back.

What was missing was not another adapter. It was a **door**: one place that asks
which of these this task is allowed to use, records the answer, and refuses to
generate anything until a person has answered. That is this module.

The four rules that make it fail closed
---------------------------------------
1. **No selection, no generation.** :func:`require_selection` raises when the
   task has no recorded choice. A default configuration is not an answer.
2. **No inheritance.** A selection names one ``task_id``. Yesterday's approval
   for another article authorises nothing, and a code-implementation approval is
   not an image approval.
3. **No fallback.** When the chosen provider is unavailable, the answer is a
   refusal plus the available choices — never a silent switch to MiniMax, and
   never a silent switch to a paid API key.
4. **No cost invention.** A provider whose price or quota is unknown reports
   ``COST_UNKNOWN``. Subscribing to a plan is not the same as a picture being
   free, and neither is written down as ``0``.

The manual path is real
-----------------------
``chatgpt_web_manual`` is not a stub. :func:`new_handoff` writes a task a person
can act on — the exact prompt, negative constraints, aspect and size, references,
and the import directory — and :func:`import_result` resumes that same task from
the returned file: digest, container, dimensions, duplicate refusal, technical QC.
A hand-produced file is never marked as a provider call and never as published.

What this module does not do
----------------------------
It does not call MiniMax, does not start a process, does not open a browser, and
never returns, prints or stores a credential value. The actual MiniMax call
happens in :mod:`contentops.media.image_execution`, behind this gate.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from contentops.media import image_qc
from contentops.media.image_container import ImageContainerError, sniff_image_file

__all__ = [
    "HANDOFF_SCHEMA",
    "IMPORT_SCHEMA",
    "PROVIDERS",
    "SELECTION_SCHEMA",
    "ProviderSelectionRequired",
    "ProviderUnavailable",
    "TaskFormatError",
    "import_result",
    "load_selection",
    "names_an_assistant",
    "new_handoff",
    "new_selection",
    "official_credential_resolver",
    "plan_execution",
    "probe",
    "read_handoff",
    "require_selection",
    "validate_selection",
    "write_handoff",
]

SELECTION_SCHEMA = "contentops.image-provider-selection/v1"
HANDOFF_SCHEMA = "contentops.image-handoff/v1"
IMPORT_SCHEMA = "contentops.image-import/v1"

#: The four answers a person can give. ``no_generative`` is a real choice, not an
#: absence of one: a data chart rendered from HTML costs no quota and should not
#: have to pass a generation gate to exist.
MINIMAX = "minimax"
CODEX_IMAGEGEN = "codex_imagegen"
CHATGPT_WEB_MANUAL = "chatgpt_web_manual"
NO_GENERATIVE = "no_generative"

PROVIDERS = (MINIMAX, CODEX_IMAGEGEN, CHATGPT_WEB_MANUAL, NO_GENERATIVE)

#: Providers that would spend something. ``no_generative`` never does.
SPENDING_PROVIDERS = (MINIMAX, CODEX_IMAGEGEN)

#: Provider-neutral status vocabulary. Deliberately not a second state machine:
#: these are *availability* answers only, and the media pipeline keeps its own
#: attempt/recovery states.
PROVIDER_STATES = (
    "IMPLEMENTED",          # a code path exists in this repository
    "NOT_CONFIGURED",       # no credential or runtime found
    "UNAVAILABLE",          # probed and refused, or the host does not expose it
    "MANUAL_ONLY",          # a person must do the step by design
    "NEEDS_AUTHORIZATION",  # runnable, but needs this task's recorded choice
    "COST_UNKNOWN",         # runnable, and neither price nor quota is observable
    "AUTHORIZED",           # this task has a valid selection
)

#: Handoff lifecycle. ``AWAITING_HUMAN_GENERATION`` is the only state a new task
#: starts in, and there is no transition from it that a program performs alone.
HANDOFF_STATES = (
    "AWAITING_HUMAN_GENERATION",
    "PARTIALLY_IMPORTED",
    "IMPORTED_AWAITING_QC",
)

#: Names that must never appear as the authorising person. An assistant may
#: prepare a task; it may not answer for the owner.
_ASSISTANT_TOKENS = frozenset({
    "ai", "assistant", "agent", "bot", "claude", "codex", "chatgpt", "gpt",
    "llm", "model", "assistant_model",
})
_ASSISTANT_SUBSTRINGS = ("模型", "助手", "自动", "人工智能")

#: Default round budget. Two attempts is the repository's standing suggestion:
#: enough to fix one bad render, not enough to iterate forever on someone's quota.
DEFAULT_MAX_ROUNDS = 2


class TaskFormatError(ValueError):
    """A selection or handoff file is not readable."""


class ProviderSelectionRequired(RuntimeError):
    """No valid per-task choice exists, so no generative call may happen."""


class ProviderUnavailable(RuntimeError):
    """The chosen provider cannot run. Re-choose; never fall back."""


def _names_an_assistant(value: str) -> bool:
    text = str(value or "").strip().lower()
    if not text:
        return False
    tokens = set(re.split(r"[\s_\-./:;,()\[\]{}]+", text))
    if tokens & _ASSISTANT_TOKENS:
        return True
    if re.search(r"(?<![a-z])(ai|llm|gpt)(?![a-z])", text):
        return True
    return any(marker in text for marker in _ASSISTANT_SUBSTRINGS)


def names_an_assistant(value: str) -> bool:
    """Public view of the rule: an assistant name may not authorise anything."""
    return _names_an_assistant(value)


# ---------------------------------------------------------------------------
# availability, without spending anything
# ---------------------------------------------------------------------------


def probe(*, environment: Optional[Mapping[str, str]] = None,
          host_tools: Optional[Mapping[str, str]] = None,
          credential_resolver: Optional[Callable[[], bool]] = None
          ) -> Dict[str, Dict[str, Any]]:
    """Report what each provider *could* do here, without generating anything.

    ``host_tools`` is how the host declares a native tool it actually exposes.
    It is an explicit argument on purpose: this module cannot look inside a host,
    and guessing that "a Skill is installed" means "a tool is callable" is
    exactly the mistake that produced a broken Codex expectation before.

    ``credential_resolver`` is how a caller adds the official CLI's own config
    file to the environment check. Keep it out of the default so a probe with an
    explicit ``environment`` describes exactly that mapping; a caller that wants
    the real host path passes :func:`official_credential_resolver`.

    A probe never costs money and never returns or prints a credential value —
    only whether one is present.
    """
    environment = dict(environment or {})
    host_tools = dict(host_tools or {})
    minimax_key = any(environment.get(name) for name in
                      ("MINIMAX_SUBSCRIPTION_KEY", "MINIMAX_API_KEY"))
    if not minimax_key and credential_resolver is not None:
        try:
            minimax_key = bool(credential_resolver())
        except Exception:  # noqa: BLE001 - availability must never raise
            minimax_key = False
    report: Dict[str, Dict[str, Any]] = {
        MINIMAX: {
            "state": "NEEDS_AUTHORIZATION" if minimax_key else "NOT_CONFIGURED",
            "detail": (
                "MiniMax image generation is implemented and billing-guarded."
                if minimax_key else
                "No MiniMax subscription/key variable is present in this "
                "environment; the provider cannot be authorised here."
            ),
            "cost": "UNKNOWN",
            "cost_note": (
                "The plan exposes percentage windows, not a per-image price. An "
                "unknown cost is recorded as UNKNOWN, never as 0."
            ),
            "billing_mode": "subscription",
            "payg_allowed": False,
        },
        CODEX_IMAGEGEN: {
            "state": "NEEDS_AUTHORIZATION" if host_tools.get(CODEX_IMAGEGEN) else "UNAVAILABLE",
            "detail": (
                "The host declares a native ImageGen tool for this session."
                if host_tools.get(CODEX_IMAGEGEN) else
                "This host does not expose a verified native ImageGen tool. An "
                "installed Skill is not a callable tool; a manual handoff or "
                "MiniMax is the honest alternative."
            ),
            "cost": "UNKNOWN",
            "cost_note": (
                "Consumes the ChatGPT subscription's own image allowance. The "
                "allowance is not observable from here, so it is UNKNOWN."
            ),
            "billing_mode": "subscription",
            "payg_allowed": False,
            "api_fallback_allowed": False,
        },
        CHATGPT_WEB_MANUAL: {
            "state": "MANUAL_ONLY",
            "detail": (
                "A person generates the picture in the ChatGPT web app and hands "
                "the file back. No credentials, no browser automation, no "
                "internal endpoint."
            ),
            "cost": "UNKNOWN",
            "cost_note": "Uses the person's own subscription allowance; not observable here.",
            "billing_mode": "person_manual",
            "payg_allowed": False,
        },
        NO_GENERATIVE: {
            "state": "IMPLEMENTED",
            "detail": (
                "Deterministic HTML/SVG rendering, a real screenshot, or an "
                "already-licensed asset. No generative provider is called and no "
                "quota is spent."
            ),
            "cost": "ZERO_BY_CONSTRUCTION",
            "cost_note": "No provider is invoked, so there is no generation cost.",
            "billing_mode": "none",
            "payg_allowed": False,
        },
    }
    return report


# ---------------------------------------------------------------------------
# the selection record
# ---------------------------------------------------------------------------


def official_credential_resolver() -> bool:
    """Whether the official CLI's own config supplies a MiniMax credential.

    The ops entry resolves a key from an environment variable *or* the CLI config
    file, so a probe that only looks at the environment under-reports a provider
    that would in fact run. This asks the same resolver and returns a boolean;
    the credential value is never returned or printed.
    """
    from contentops.media.credentials import resolve_credential

    try:
        return resolve_credential().usable
    except Exception:  # noqa: BLE001 - absence is a boolean answer here
        return False
    return True


def new_selection(*, task_id: str, provider: str, image_count: int,
                  authorized_by: str, authorized_at: str,
                  max_rounds: int = DEFAULT_MAX_ROUNDS,
                  cash_budget: Optional[float] = None,
                  currency: Optional[str] = None,
                  scope: str = "",
                  content_sha256: str = "",
                  acknowledge_unknown_cost: bool = False) -> Dict[str, Any]:
    """Build the record of a person's choice for ONE task.

    The caller is expected to have asked. This function does not ask and does not
    authorise by itself — it is the shape of the answer that will be checked.

    ``content_sha256`` binds the choice to the task content that was approved, so
    a later edit to the prompts or the picture list cancels the choice instead of
    silently reusing it. ``acknowledge_unknown_cost`` is the person saying they
    understand a cash budget cannot cap a provider whose price is unobservable.
    """
    return {
        "schema": SELECTION_SCHEMA,
        "task_id": str(task_id or "").strip(),
        "provider": str(provider or "").strip(),
        "image_count": image_count,
        "rounds_used": 0,
        "images_delivered": 0,
        "max_rounds": max_rounds,
        "cash_budget": cash_budget,
        "currency": currency,
        "scope": str(scope or "").strip(),
        "content_sha256": str(content_sha256 or "").strip().lower(),
        "acknowledge_unknown_cost": bool(acknowledge_unknown_cost),
        "authorized_by": str(authorized_by or "").strip(),
        "authorized_at": str(authorized_at or "").strip(),
        "note": (
            "One task, one choice. A batch approved here covers the stated count "
            "and rounds only; a new provider, more pictures or another round needs "
            "a new answer."
        ),
    }


def load_selection(path: Path) -> Dict[str, Any]:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TaskFormatError(f"{path} does not exist") from exc
    except json.JSONDecodeError as exc:
        raise TaskFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise TaskFormatError(f"{path} is a {type(payload).__name__}, not an object")
    if payload.get("schema") != SELECTION_SCHEMA:
        raise TaskFormatError(
            f"{path} declares schema {payload.get('schema')!r}; expected {SELECTION_SCHEMA}")
    return payload


def validate_selection(selection: Mapping[str, Any]) -> List[str]:
    """Every reason this selection cannot authorise a call, as plain strings."""
    problems: List[str] = []
    if selection.get("schema") != SELECTION_SCHEMA:
        problems.append(f"SELECTION_SCHEMA: expected {SELECTION_SCHEMA}")
    task_id = str(selection.get("task_id") or "").strip()
    if not task_id:
        problems.append("SELECTION_TASK_MISSING: a selection must name the task it "
                        "covers; an unnamed approval covers nothing")
    provider = str(selection.get("provider") or "").strip()
    if provider not in PROVIDERS:
        problems.append(f"SELECTION_PROVIDER_UNKNOWN: {provider!r} is not one of "
                        f"{list(PROVIDERS)}")
    count = selection.get("image_count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        problems.append(f"SELECTION_COUNT_INVALID: image_count is {count!r}")
    max_rounds = selection.get("max_rounds")
    if not isinstance(max_rounds, int) or isinstance(max_rounds, bool) or max_rounds < 1:
        problems.append(f"SELECTION_ROUNDS_INVALID: max_rounds is {max_rounds!r}")
    used = selection.get("rounds_used", 0)
    if not isinstance(used, int) or isinstance(used, bool) or used < 0:
        problems.append(f"SELECTION_ROUNDS_INVALID: rounds_used is {used!r}")
    budget = selection.get("cash_budget")
    if budget is not None and (not isinstance(budget, (int, float))
                               or isinstance(budget, bool) or not math.isfinite(budget) or budget < 0):
        problems.append(f"SELECTION_BUDGET_INVALID: cash_budget is {budget!r}")
    if budget is not None and not str(selection.get("currency") or "").strip():
        problems.append("SELECTION_BUDGET_INVALID: a cash budget needs a currency")
    delivered = selection.get("images_delivered", 0)
    if not isinstance(delivered, int) or isinstance(delivered, bool) or delivered < 0:
        problems.append(f"SELECTION_COUNT_INVALID: images_delivered is {delivered!r}")
    content_sha = str(selection.get("content_sha256") or "").strip()
    if content_sha and not re.fullmatch(r"[0-9a-f]{64}", content_sha.lower()):
        problems.append("SELECTION_CONTENT_INVALID: content_sha256 is not a sha256 "
                        "digest")
    authorized_by = str(selection.get("authorized_by") or "").strip()
    if not authorized_by:
        problems.append("SELECTION_NOT_AUTHORIZED: authorized_by is empty; the gate "
                        "does not authorise itself")
    elif _names_an_assistant(authorized_by):
        problems.append(
            f"SELECTION_SELF_AUTHORIZED: authorized_by {authorized_by!r} names an "
            "assistant; a coding agent may prepare the choice and may not make it")
    if not str(selection.get("authorized_at") or "").strip():
        problems.append("SELECTION_NOT_AUTHORIZED: authorized_at is empty")
    return problems


def require_selection(selection: Optional[Mapping[str, Any]], *,
                      task_id: str,
                      provider: Optional[str] = None,
                      image_count: Optional[int] = None,
                      rounds_used: Optional[int] = None) -> Mapping[str, Any]:
    """Gate one call against the task's recorded choice.

    Raises :class:`ProviderSelectionRequired` with every problem at once, so the
    operator sees the whole answer they owe rather than one line at a time.
    """
    if not selection:
        raise ProviderSelectionRequired(
            "no recorded provider choice for this task. Ask the owner to choose: "
            f"{list(PROVIDERS)}. A default configuration, a previous task's choice "
            "and an implementation approval are all not this task's answer")

    problems = validate_selection(selection)
    recorded_task = str(selection.get("task_id") or "").strip()
    if recorded_task != str(task_id or "").strip():
        problems.append(
            f"SELECTION_TASK_MISMATCH: the selection covers {recorded_task!r}, not "
            f"{task_id!r}; an approval never carries over to another task")

    recorded_provider = str(selection.get("provider") or "").strip()
    if provider is not None and recorded_provider != str(provider).strip():
        problems.append(
            f"SELECTION_PROVIDER_MISMATCH: the owner chose {recorded_provider!r}, "
            f"not {provider!r}; changing provider needs a new answer, not a retry")

    if image_count is not None:
        allowed = selection.get("image_count")
        if isinstance(allowed, int) and image_count > allowed:
            problems.append(
                f"SELECTION_COUNT_EXCEEDED: {image_count} picture(s) requested "
                f"against an approved {allowed}; more pictures need a new answer")

    used = selection.get("rounds_used", 0) if rounds_used is None else rounds_used
    max_rounds = selection.get("max_rounds")
    if isinstance(max_rounds, int) and isinstance(used, int) and used >= max_rounds:
        problems.append(
            f"SELECTION_ROUNDS_EXHAUSTED: {used} of {max_rounds} round(s) used; "
            "another attempt needs explicit approval")

    if problems:
        raise ProviderSelectionRequired("; ".join(problems))
    return selection


# ---------------------------------------------------------------------------
# planning: what would happen, before anything happens
# ---------------------------------------------------------------------------


def plan_execution(task: Mapping[str, Any], selection: Optional[Mapping[str, Any]],
                   capabilities: Optional[Mapping[str, Mapping[str, Any]]] = None
                   ) -> Dict[str, Any]:
    """Return what this task is allowed to do next. Never executes it.

    This is the function a coding agent calls *before* it mentions a provider
    call, so the question it asks the owner is grounded in a real probe rather
    than an assumption about what the host can do.
    """
    task_id = str(task.get("task_id") or "").strip()
    if not task_id:
        raise TaskFormatError("the task has no task_id; a selection cannot cover it")
    requested = task.get("images")
    requested_count = len(requested) if isinstance(requested, list) else 0
    needs_generative = bool(task.get("needs_generative", True))

    capabilities = capabilities or probe()

    if not needs_generative:
        return {
            "action": "DETERMINISTIC_ONLY",
            "task_id": task_id,
            "requested_images": requested_count,
            "note": (
                "this task declares it needs no generative picture, so there is "
                "nothing to authorize; a chart rendered from HTML costs no quota"
            ),
        }

    if selection is None:
        return {
            "action": "ASK_OWNER",
            "task_id": task_id,
            "requested_images": requested_count,
            "needs_generative": needs_generative,
            "choices": [
                {
                    "provider": provider,
                    "state": capabilities.get(provider, {}).get("state", "UNAVAILABLE"),
                    "detail": capabilities.get(provider, {}).get("detail", ""),
                    "cost": capabilities.get(provider, {}).get("cost", "UNKNOWN"),
                }
                for provider in PROVIDERS
            ],
            "note": (
                "A deterministic chart does not need this gate; a generative "
                "picture does, and no provider runs until the owner answers."
            ),
        }

    selection = require_selection(selection, task_id=task_id,
                                  image_count=requested_count or None)
    provider = str(selection.get("provider") or "")

    if provider == NO_GENERATIVE:
        if task.get("generative_required"):
            raise ProviderUnavailable(
                "the owner chose no_generative, but this task declares that a "
                "generative picture is required; the request and the choice "
                "disagree, so neither is silently overridden")
        return {
            "action": "DETERMINISTIC_ONLY",
            "task_id": task_id,
            "provider": provider,
            "requested_images": requested_count,
            "note": "no provider is called and no generation quota is spent",
        }

    state = str(capabilities.get(provider, {}).get("state") or "UNAVAILABLE")
    if state in ("UNAVAILABLE", "NOT_CONFIGURED"):
        raise ProviderUnavailable(
            f"the owner chose {provider!r}, which reports {state}: "
            f"{capabilities.get(provider, {}).get('detail', '')}. Do not switch "
            "provider and do not fall back to a paid API key — ask again")

    if provider == CHATGPT_WEB_MANUAL:
        return {
            "action": "CREATE_HANDOFF",
            "task_id": task_id,
            "provider": provider,
            "requested_images": requested_count,
            "note": "a person generates the files; this task resumes on import",
        }

    if provider == CODEX_IMAGEGEN:
        return {
            "action": "HOST_NATIVE_CALL",
            "task_id": task_id,
            "provider": provider,
            "requested_images": requested_count,
            "api_fallback_allowed": False,
            "note": (
                "the host exposes the native tool; the call is made through the "
                "host, never through a paid Images API and never with an "
                "OPENAI_API_KEY fallback"
            ),
        }

    return {
        "action": "PROVIDER_CALL",
        "task_id": task_id,
        "provider": provider,
        "requested_images": requested_count,
        "entry": "python scripts/image_task.py <project> --task <id> --execute",
        "legacy_entry": "python scripts/generate_image.py --project <project> --task <id>",
        "cost": capabilities.get(provider, {}).get("cost", "UNKNOWN"),
        "note": (
            "the existing MiniMax entry point keeps its own billing guard, cache "
            "and one-attempt rule; this plan authorises nothing by itself"
        ),
    }


# ---------------------------------------------------------------------------
# the manual handoff, and the return trip
# ---------------------------------------------------------------------------


def new_handoff(task: Mapping[str, Any], selection: Mapping[str, Any],
                *, created_at: str, host_native: bool = False) -> Dict[str, Any]:
    """Turn an approved manual choice into a task a person can act on.

    Refuses unless the selection names ``chatgpt_web_manual`` — a handoff is not a
    way to smuggle in a provider the owner did not choose.
    """
    provider = str(selection.get("provider") or "")
    if provider != (CODEX_IMAGEGEN if host_native else CHATGPT_WEB_MANUAL):
        raise ProviderSelectionRequired(
            f"a manual handoff needs provider {CHATGPT_WEB_MANUAL!r}; the recorded "
            f"choice is {provider!r}")
    task_id = str(task.get("task_id") or "").strip()
    require_selection(selection, task_id=task_id,
                      image_count=len(task.get("images") or []))

    images = []
    for index, entry in enumerate(task.get("images") or [], start=1):
        if not isinstance(entry, dict):
            raise TaskFormatError(f"image entry {index} is not an object")
        images.append({
            "id": str(entry.get("id") or f"image-{index}"),
            "role": str(entry.get("role") or ""),
            "prompt": str(entry.get("prompt") or ""),
            "negative_constraints": [str(item) for item in
                                     (entry.get("negative_constraints") or [])],
            "aspect": str(entry.get("aspect") or ""),
            "width": entry.get("width"),
            "height": entry.get("height"),
            "references": [str(item) for item in (entry.get("references") or [])],
            "alt_required": entry.get("alt_required", True),
            "imported": None,
        })
    return {
        "schema": HANDOFF_SCHEMA,
        "task_id": task_id,
        "provider": provider,
        "created_at": str(created_at or "").strip(),
        "status": "AWAITING_HUMAN_GENERATION",
        "selection_task_id": str(selection.get("task_id") or ""),
        "grant_id": selection.get("grant_id"),
        "content_sha256": selection.get("content_sha256"),
        "scope": str(selection.get("scope") or ""),
        "import_dir": str(task.get("import_dir") or "assets/image-imports"),
        "images": images,
        "resume": (
            "Place each file in import_dir, then run "
            "`python scripts/image_task.py --import <task> --image <id> --file <path>` "
            "with the same task directory. The task continues; nothing is re-asked."
        ),
        "note": (
            "No provider is called. A file that arrives here is a human handoff, "
            "not a provider receipt, and stays generated / evidence_capable=false."
        ),
    }


def write_handoff(project: Path, handoff: Mapping[str, Any]) -> Path:
    project = Path(project)
    receipts = project / "receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    target = receipts / f"image-handoff-{handoff['task_id']}.json"
    target.write_text(json.dumps(dict(handoff), indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return target


def read_handoff(path: Path) -> Dict[str, Any]:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TaskFormatError(f"{path} does not exist") from exc
    except json.JSONDecodeError as exc:
        raise TaskFormatError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema") != HANDOFF_SCHEMA:
        raise TaskFormatError(f"{path} is not a {HANDOFF_SCHEMA} record")
    return payload


def _inside(directory: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(directory.resolve())
        return True
    except (ValueError, OSError):
        return False


def import_result(handoff: Mapping[str, Any], *, image_id: str, file_path: Path,
                  project: Path) -> Dict[str, Any]:
    """Resume a manual task from the file a person produced.

    The three things this must get right, and does:

    - **the same task** — the returned file is attached to the ``image_id`` that
      asked for it, so the coding session does not lose context;
    - **no double count** — identical bytes already imported for another slot are
      refused, and a slot that already has a file cannot be filled twice;
    - **no promotion** — the result is ``generated=True``,
      ``evidence_capable=False``, ``production_ready=False`` and
      ``human_review=PENDING_FOUNDER_REVIEW``. A person still looks at it.
    """
    project = Path(project)
    status = str(handoff.get("status") or "")
    if status not in ("AWAITING_HUMAN_GENERATION", "PARTIALLY_IMPORTED"):
        raise TaskFormatError(
            f"handoff status is {status!r}; only an awaiting or partially imported "
            "task can take another file")

    images = [entry for entry in (handoff.get("images") or []) if isinstance(entry, dict)]
    target = next((entry for entry in images
                   if str(entry.get("id")) == str(image_id)), None)
    if target is None:
        raise TaskFormatError(
            f"handoff {handoff.get('task_id')!r} has no image {image_id!r}; "
            f"it asked for {[entry.get('id') for entry in images]}")
    if target.get("imported"):
        raise TaskFormatError(
            f"image {image_id!r} already imported "
            f"({target['imported'].get('sha256', '')[:12]}…); replacing it needs a "
            "new task, not a silent overwrite")

    path = Path(file_path)
    if not path.is_absolute():
        path = project / path
    if not path.is_file():
        raise TaskFormatError(f"{path} does not exist")
    import_dir = project / str(handoff.get("import_dir") or "assets/image-imports")
    if not _inside(import_dir, path):
        raise TaskFormatError(
            f"{path} is outside the task import directory {import_dir}; move the "
            "file there so the evidence stays with the task")

    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    for entry in images:
        imported = entry.get("imported") or {}
        if imported.get("sha256") == digest and str(entry.get("id")) != str(image_id):
            raise TaskFormatError(
                f"these bytes are already imported as {entry.get('id')!r}; two "
                "slots cannot claim the same file")

    try:
        container = sniff_image_file(path)
    except ImageContainerError as exc:
        raise TaskFormatError(f"{path} is not a readable image: {exc}") from exc

    qc = image_qc.measure_image(path)
    if not qc.approved:
        raise TaskFormatError("Imported file failed technical QC: " + "; ".join(qc.reasons))
    width = qc.width if qc.width is not None else target.get("width")
    height = qc.height if qc.height is not None else target.get("height")
    # Dimensions are only enforced when a decoder actually measured the file. A
    # host without Pillow cannot tell 800px from 1600px, and inventing agreement
    # would be worse than recording that the measurement did not happen — the QC
    # block keeps `approved: false` with the reason in that case.
    if qc.width is not None and target.get("width") and qc.width != target.get("width"):
        raise TaskFormatError(
            f"{path.name} is {qc.width}px wide against the requested "
            f"{target.get('width')}px; the wrong canvas cannot be cropped silently")
    if qc.height is not None and target.get("height") and qc.height != target.get("height"):
        raise TaskFormatError(
            f"{path.name} is {qc.height}px high against the requested "
            f"{target.get('height')}px")

    try:
        # Both sides resolved: on Windows a temporary project can come back as an
        # 8.3 short path while the file uses the long name.
        recorded = path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError as exc:
        # Never fall back to an absolute host path in a receipt.
        raise TaskFormatError(
            f"{path} resolves outside {project}; an imported file is recorded "
            "relative to the task it belongs to") from exc

    target["imported"] = {
        "path": recorded,
        "sha256": digest,
        "container": container,
        "width": width,
        "height": height,
        "bytes": len(raw),
        "technical_qc": qc.as_dict(),
        "generated": True,
        "evidence_capable": False,
    }

    remaining = [entry for entry in images if not entry.get("imported")]
    return {
        "schema": IMPORT_SCHEMA,
        "task_id": handoff.get("task_id"),
        "provider": handoff.get("provider"),
        "provider_kind": ("host_handoff" if handoff.get("provider") == CODEX_IMAGEGEN else "human_handoff"),
        "image_id": image_id,
        "path": recorded,
        "sha256": digest,
        "container": container,
        "width": width,
        "height": height,
        "technical_qc": qc.as_dict(),
        "generated": True,
        "evidence_capable": False,
        "production_ready": False,
        "human_review": "PENDING_FOUNDER_REVIEW",
        "handoff_status": "IMPORTED_AWAITING_QC" if not remaining else "PARTIALLY_IMPORTED",
        "remaining_images": [entry.get("id") for entry in remaining],
        "note": (
            "imported by hand; the file is a human handoff, not a provider receipt, "
            "and a technical QC pass is not an aesthetic or brand approval"
        ),
    }
