"""Read-only page locators in one named, user-supplied local research PDF.

Only the reviewed upstream text-layer parser is admitted. Never invoke Easel's
CLI, PDF fetch, MinerU, OCR, figure extraction or evidence approval.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from contentops.easel import pins
from contentops.easel.path_safety import is_linklike, linked_component

# This is an executable allowlist (one audited function revision), NOT an
# engine pin. A changed parser needs review even after an authorized upgrade.
REVIEWED_SCRIPT_BLOB = "70a04df1d0fe7e2cb7002e6dd51b7a1267ed9cfe"
MAX_PDF = 16 * 1024 * 1024


class PaperError(ValueError):
    """Stable, path-free reason suitable for display."""


def trusted_project(value: str, root: Path) -> Path:
    """Resolve only explicit research roots; never bootstrap host/provider .env."""
    from contentops.paths import OUTPUT_ROOT_ENV

    base = root.resolve() / "projects"
    configured = os.environ.get(OUTPUT_ROOT_ENV, "").strip()
    external = (Path(configured).expanduser().resolve() / "workspace") if configured else None
    raw = Path(value)
    path = raw if raw.is_absolute() else root / raw
    # Preserve the shared short-form convention when an external workspace is
    # explicitly exported. Do not read a dotenv merely to locate a private PDF.
    if external and not raw.is_absolute() and raw.parts[:2] == ("projects", "_local"):
        other = external.joinpath(*raw.parts[2:])
        if other.is_dir():
            path = other
    if ".." in path.parts:
        raise PaperError("PAPER_TRUSTED_PROJECT_REQUIRED")
    resolved = path.resolve()
    for scope in (base, external):
        if not scope or is_linklike(scope):
            continue
        allowed = scope.resolve()
        link_scope = scope
        if scope == base and not path.is_relative_to(scope):
            raw_base = root / "projects"
            if not is_linklike(raw_base) and path.is_relative_to(raw_base):
                link_scope = raw_base
        if (resolved != allowed and resolved.is_relative_to(allowed) and resolved.is_dir()
                and not linked_component(link_scope, path)):
            return resolved
    raise PaperError("PAPER_TRUSTED_PROJECT_REQUIRED")


def attachment(project: Path, value: object) -> bytes:
    if not isinstance(value, dict):
        raise PaperError("PAPER_ATTACHMENT_INVALID")
    name, digest = value.get("file"), value.get("sha256")
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,110}\.pdf", name)
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise PaperError("PAPER_ATTACHMENT_INVALID")
    path = project / "00_preresearch" / "sources" / name
    try:
        if linked_component(project, path) or not path.is_file() or path.stat().st_size > MAX_PDF:
            raise PaperError("PAPER_FILE_UNAVAILABLE")
        with path.open("rb") as stream:
            data = stream.read(MAX_PDF + 1)
    except OSError:
        raise PaperError("PAPER_FILE_UNAVAILABLE") from None
    if len(data) > MAX_PDF or not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != digest:
        raise PaperError("PAPER_BYTES_MISMATCH")
    return data


REVIEWED_PLAN_BLOB = "9e782b4a25dbc87359909f510071d3c3d60ada49"


def reviewed_parser(root: Path, *, visual: bool = False) -> tuple[bytes, str]:
    expected = REVIEWED_PLAN_BLOB if visual else REVIEWED_SCRIPT_BLOB
    filename = "render_slides.py" if visual else "paper_ingest.py"
    from verify_easel_runtime import load_workbench_tree_cache

    try:
        active = pins.active(root)
        if active != pins.workbench(root) or not active.root or active.layout != "builtin":
            raise PaperError("PAPER_ACTIVE_PARSER_UNAVAILABLE")
        rel = active.skill_root + "/paper-explainer/scripts/" + filename
        cache = load_workbench_tree_cache(root / "runtime/easel-workbench-upstream-tree.json",
                                          commit=active.commit, tree_sha256=active.tree_sha256,
                                          expected_count=active.blob_count)
        if cache.get(rel) != expected:
            raise PaperError("PAPER_PARSER_REVIEW_REQUIRED")
        path = root / active.root / rel
        if linked_component(root, path) or not path.is_file() or path.stat().st_size > 128 * 1024:
            raise PaperError("PAPER_ACTIVE_PARSER_UNAVAILABLE")
        source = path.read_bytes()
        actual = hashlib.sha1(b"blob %d\0" % len(source) + source).hexdigest()
        if actual != expected:
            raise PaperError("PAPER_PARSER_BYTES_MISMATCH")
        return source, active.commit
    except PaperError:
        raise
    except (OSError, ValueError, pins.PinError):
        raise PaperError("PAPER_ACTIVE_PARSER_UNAVAILABLE") from None


_WORKER = r'''
import importlib.util, json, re, runpy, sys
from pathlib import Path
if importlib.util.find_spec("pdfplumber") is None:
    sys.exit(12)
# Disable optional figure extraction. This route is text-only by design.
sys.modules["fitz"] = None
import pdfplumber
pdf = Path("source.pdf")
with pdfplumber.open(str(pdf)) as doc:
    count = len(doc.pages)
if not 1 <= count <= 120:
    sys.exit(13)
query = json.loads(sys.stdin.read())
ns = runpy.run_path("parser.py", run_name="_reviewed_paper_text")
ns["_parse_pdfplumber"](pdf, Path("."))
text = Path("content.txt").read_text(encoding="utf-8")
parts = re.split(r"(?m)^===== PAGE ([0-9]+) =====\s*$", text)
if [int(i) for i in parts[1::2]] != list(range(1, count + 1)):
    sys.exit(14)
normalize = lambda s: " ".join(s.casefold().split())
pages = [i for i, body in enumerate(parts[2::2], 1) if normalize(query) in normalize(body)]
print(json.dumps({"page_count": count, "pages": pages, "has_text": any(p.strip() for p in parts[2::2])}))
'''


def identified_item(project: Path, source_id: str) -> dict:
    from contentops.workflow import preresearch as research

    if not re.fullmatch(r"[\w.-]{1,80}", source_id or ""):
        raise PaperError("PAPER_SOURCE_ID_REQUIRED")
    for rel in (research.INTENT_FILE, research.BRIEF_FILE, research.EVIDENCE_FILE):
        if linked_component(project, project / rel):
            raise PaperError("PAPER_RESEARCH_PATH_UNAVAILABLE")
    intent = research._read_json(project / research.INTENT_FILE)
    brief = research._read_json(project / research.BRIEF_FILE)
    if (not brief or brief.get("schema") != research.BRIEF_SCHEMA or not intent
            or research._validate_intent(project, intent_doc=intent, brief_doc=brief)):
        raise PaperError("PAPER_ROUTED_RESEARCH_REQUIRED")
    path = project / research.EVIDENCE_FILE
    doc = research._read_json(path)
    items = doc.get("items") if isinstance(doc, dict) else None
    hits = [i for i in items if isinstance(i, dict) and i.get("id") == source_id] if isinstance(items, list) else []
    if (len(hits) != 1 or hits[0].get("kind") not in ("primary", "official")
            or not research._source_key(str(hits[0].get("url") or ""))):
        raise PaperError("PAPER_IDENTIFIED_PRIMARY_SOURCE_REQUIRED")
    return hits[0]


def locate(project: Path, root: Path, source_id: str, phrase: str) -> dict:
    if not isinstance(phrase, str) or not 2 <= len(phrase.strip()) <= 180:
        raise PaperError("PAPER_SEARCH_TERM_REQUIRED")
    item = identified_item(project, source_id)
    data = attachment(project, item.get("local_pdf"))
    parser, commit = reviewed_parser(root)
    # Both snapshots are immutable across the check/use boundary. A private
    # temporary workdir is discarded on every exit; no text is written to Git.
    with tempfile.TemporaryDirectory(prefix="contentops-paper-") as tmp:
        work = Path(tmp)
        (work / "source.pdf").write_bytes(data)
        (work / "parser.py").write_bytes(parser)
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        try:
            from process_utils import DEVNULL, PIPE, hidden_run, python_executable
            result = hidden_run([python_executable(), "-I", "-B", "-c", _WORKER],
                                    cwd=work, env=env, input=json.dumps(phrase),
                                    stdout=PIPE, stderr=DEVNULL,
                                    text=True, encoding="utf-8", timeout=45, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise PaperError("PAPER_LOCAL_PARSER_BLOCKED") from None
    if result.returncode or len(result.stdout) > 4096:
        raise PaperError({12: "PDFPLUMBER_NOT_INSTALLED", 13: "PAPER_PAGE_LIMIT",
                          14: "PAPER_PAGE_BOUNDARIES_AMBIGUOUS"}.get(
                              result.returncode, "PAPER_LOCAL_PARSE_FAILED"))
    try:
        out = json.loads(result.stdout)
        pages, count = out["pages"], out["page_count"]
        if not isinstance(count, int) or not isinstance(pages, list) or not all(
                type(p) is int and 1 <= p <= count for p in pages):
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise PaperError("PAPER_LOCAL_PARSE_FAILED") from None
    return {"state": ("SOURCE_PAGES_FOR_REVIEW" if pages else
                      "PHRASE_NOT_FOUND" if out["has_text"] else "NO_TEXT_LAYER"),
            "source_id": source_id, "source_sha256": hashlib.sha256(data).hexdigest(),
            "engine_commit": commit, "parser_blob": REVIEWED_SCRIPT_BLOB,
            "page_count": count, "pages": pages, "exhaustive": False, "claim_verified": False,
            "rights_granted": False, "production_ready": False, "publish_authorized": False}


_PLAN_WORKER = r'''
import json, re, runpy, sys
from pathlib import Path
plan = json.loads(sys.stdin.read())
api = runpy.run_path("parser.py", run_name="_reviewed_visual_method")
issues = api["validate_plan"](Path("plan.json"), plan, check_assets=False)
for msg in issues:
    # Upstream diagnostics include some input values. Return only page ordinal
    # and a stable category; do not return paths or private draft excerpts.
    index = re.match(r"slide ([0-9]+):", msg)
    fields = ("figure", "claim", "title", "steps", "metrics", "points", "density",
              "size", "version", "theme", "style", "type", "motif", "treatment")
    kind = next((k for k in fields if k in msg), "rhythm_or_layout")
    print(json.dumps({"slide": int(index.group(1)) if index else None, "field": kind}))
'''


def project_file(project: Path, directory: Path, raw: object, limit: int) -> bytes:
    if not isinstance(raw, str) or len(raw) > 220 or not raw.strip():
        raise PaperError("VISUAL_PROJECT_FILE_REQUIRED")
    if (any(ord(ch) < 32 for ch in raw) or any(c in raw for c in ("\\", ":", "~"))
            or raw.startswith("/") or any(p in (".", "..", "") for p in raw.split("/"))):
        raise PaperError("VISUAL_PROJECT_FILE_REFUSED")
    file = directory / raw
    if linked_component(project, file) or not file.is_file():
        raise PaperError("VISUAL_PROJECT_FILE_UNAVAILABLE")
    try:
        with file.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError:
        raise PaperError("VISUAL_PROJECT_FILE_UNAVAILABLE") from None
    if not data or len(data) > limit:
        raise PaperError("VISUAL_PROJECT_FILE_SIZE")
    return data


def visual_plan(project: Path, root: Path, source_id: str, relative_plan: str) -> dict:
    """Review an existing author-selected article figure plan or video storyboard.

    Uses ONLY upstream validate_plan(check_assets=False); we bind and check assets
    locally so the upstream absolute path / cwd fallback cannot inspect them.
    """
    item = identified_item(project, source_id)
    if item.get("local_pdf") is not None:
        attachment(project, item["local_pdf"])
    if not relative_plan.endswith(".json"):
        raise PaperError("VISUAL_PLAN_JSON_REQUIRED")
    raw = project_file(project, project, relative_plan, 96 * 1024)
    try:
        plan = json.loads(raw)
        slides = plan.get("slides") if isinstance(plan, dict) else None
        if not isinstance(slides, list) or not 1 <= len(slides) <= 24:
            raise ValueError()
    except (ValueError, TypeError, RecursionError):
        raise PaperError("VISUAL_PLAN_INVALID") from None
    folder = (project / relative_plan).parent
    figures = []
    for index, slide in enumerate(slides, 1):
        if not isinstance(slide, dict) or slide.get("source_ref") != source_id:
            raise PaperError("VISUAL_SLIDE_SOURCE_REQUIRED")
        figure = slide.get("figure")
        if not figure:
            continue
        if (not isinstance(figure, dict) or not isinstance(figure.get("alt"), str)
                or not figure["alt"].strip() or not isinstance(figure.get("sha256"), str)):
            raise PaperError("VISUAL_FIGURE_ALT_AND_DIGEST_REQUIRED")
        data = project_file(project, folder, figure.get("path"), MAX_PDF)
        if hashlib.sha256(data).hexdigest() != figure["sha256"]:
            raise PaperError("VISUAL_FIGURE_BYTES_MISMATCH")
        from contentops.publish.x_image import UndecodableImage, image_facts_from_bytes
        try:
            facts = image_facts_from_bytes(data)
        except UndecodableImage:
            raise PaperError("VISUAL_FIGURE_NOT_RECOGNIZED_RASTER") from None
        figures.append({"slide": index, "sha256": figure["sha256"],
                        "width": facts.width, "height": facts.height})
    source, commit = reviewed_parser(root, visual=True)
    with tempfile.TemporaryDirectory(prefix="contentops-visual-") as tmp:
        (Path(tmp) / "parser.py").write_bytes(source)
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ}
        try:
            from process_utils import DEVNULL, PIPE, hidden_run, python_executable
            proc = hidden_run([python_executable(), "-I", "-B", "-c", _PLAN_WORKER],
                                  cwd=tmp, env=env, input=json.dumps(plan), text=True,
                                  encoding="utf-8", stdout=PIPE, stderr=DEVNULL,
                                  timeout=10, check=False)
            if proc.returncode or len(proc.stdout) > 128 * 1024:
                raise ValueError()
            issues = [json.loads(line) for line in proc.stdout.splitlines()]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise PaperError("VISUAL_VALIDATOR_BLOCKED") from None
    return {"state": "VISUAL_PLAN_NEEDS_CHANGES" if issues else "VISUAL_PLAN_FOR_REVIEW",
            "source_id": source_id, "plan_sha256": hashlib.sha256(raw).hexdigest(),
            "source_record_sha256": hashlib.sha256(json.dumps(item, ensure_ascii=False,
                sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
            "engine_commit": commit, "validator_blob": REVIEWED_PLAN_BLOB, "slides": len(slides),
            "figures": figures, "issues": issues, "rendered": False, "claim_verified": False,
            "rights_granted": False, "production_ready": False, "publish_authorized": False}
