"""Loopback-only minimal web workbench (Issue #550 T6).

A stdlib ``http.server`` page over the same :class:`ProjectHost` commands the
CLI and agents call — no new dependency, no FastAPI/uvicorn.  The page lists
projects, shows one project's stages / gates / pending approval / receipts /
next step, and offers plan, validate, advance and the human approve/reject
forms.  Every action goes through the Host; the UI never edits files.

Security boundary:

* binds ``127.0.0.1`` only;
* every request needs the access token (a ``token`` query parameter,
  ``X-Workbench-Token`` header or ``Authorization: Bearer``), generated per
  start unless ``--token`` is given;
* ``Host`` must be the loopback authority and a present ``Origin`` must match;
* POST bodies are bounded and parsed as form-encoded or JSON only;
* ``approve`` / ``reject`` are human signatures: the form requires the reviewer
  name and an explicit confirmation checkbox, and the Host refuses anything
  that is not a named human signature.
"""

from __future__ import annotations

import json
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from .host import ACTOR_HUMAN, ACTOR_WORKBENCH, HostError, ProjectHost

BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 8790
MAX_BODY = 32_768
#: Upper bound on how much of a refused request body is drained before the
#: refusal is written; see ``Handler._drain_body``.
DRAIN_LIMIT = 1_048_576
DRAIN_CHUNK = 65_536
#: Name of the query parameter that carries the access token. Kept as a
#: constant so links are built in one place (``with_token``).
TOKEN_PARAM = "token"


def with_token(path: str, token: str) -> str:
    """Attach the access token to a loopback path."""
    separator = "&" if "?" in path else "?"
    return f"{path}{separator}{TOKEN_PARAM}={quote(token)}"


def _scores_from_text(text: str) -> Dict[str, Any]:
    scores: Dict[str, Any] = {}
    for chunk in str(text or "").replace(";", ",").split(","):
        if "=" not in chunk:
            continue
        key, _, value = chunk.partition("=")
        key = key.strip()
        if not key:
            continue
        raw = value.strip()
        try:
            scores[key] = int(raw)
        except ValueError:
            try:
                scores[key] = float(raw)
            except ValueError:
                scores[key] = raw
    return scores


def _project_from_slug(host: ProjectHost, slug: str) -> Path:
    if not slug or any(ch in slug for ch in ("/", "\\", "..", "\0")):
        raise HostError("PROJECT_MISSING", "invalid project slug")
    for candidate in (host.root / "projects" / slug,
                      host.root / "projects" / "_local" / slug):
        if candidate.is_dir():
            return candidate
    raise HostError("PROJECT_MISSING", f"no project named {slug!r}")


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{escape(title)}</title>"
        "<style>"
        "body{font:15px/1.45 system-ui,Segoe UI,sans-serif;max-width:1100px;"
        "margin:1.5rem auto;padding:0 1rem;background:#f4f6fa;color:#10151f}"
        "h1{font-size:1.5rem;margin:.2rem 0 1rem}h2{font-size:1.05rem;margin:1.2rem 0 .4rem}"
        "table{border-collapse:collapse;width:100%;background:#fff}"
        "th,td{border:1px solid #d6dbe5;padding:.4rem .55rem;text-align:left;vertical-align:top}"
        "th{background:#eef1f6;font-weight:600}"
        ".hint{color:#4a5568;margin:.2rem 0 1rem}"
        ".badge{display:inline-block;padding:.1rem .45rem;border-radius:6px;background:#e2e8f0}"
        ".ok{background:#dcfce7}.bad{background:#fee2e2}.warn{background:#fef3c7}"
        "form.inline{display:inline-block;margin:0 .4rem .4rem 0}"
        "button{font:inherit;padding:.35rem .7rem;cursor:pointer}"
        ".card{background:#fff;border:1px solid #d6dbe5;border-radius:8px;padding:.9rem 1rem;margin:.8rem 0}"
        "label{display:block;margin:.45rem 0}"
        "input[type=text],textarea{display:block;font:inherit;padding:.3rem;width:100%;"
        "max-width:520px;margin-top:.2rem}"
        "input[type=checkbox]{display:inline;width:auto;margin:0 .35rem 0 0}"
        "textarea{min-height:3.2rem}code{background:#eef1f6;padding:0 .25rem;border-radius:4px}"
        "</style></head><body>" + body + "</body></html>")


def _badge(value: Any) -> str:
    text = str(value)
    cls = "badge"
    if text in ("OK", "PASS", "APPROVED", "READY_FOR_PRODUCTION", "True"):
        cls += " ok"
    elif text in ("FAIL", "BLOCKED", "REFUSED", "REJECTED", "False"):
        cls += " bad"
    elif text in ("WARN", "PENDING_FOUNDER_REVIEW", "MISSING", "None"):
        cls += " warn"
    return f"<span class='{cls}'>{escape(text)}</span>"


def render_list(host: ProjectHost, token: str) -> str:
    payload = host.list_projects()
    rows = []
    for item in payload["projects"]:
        link = with_token(f"/project/{quote(item['slug'])}", token)
        rows.append(
            "<tr>"
            f"<td><a href='{escape(link)}'>{escape(item['project'])}</a>"
            f"{' <span class=hint>(sandbox)</span>' if item['sandbox'] else ''}</td>"
            f"<td>{escape(item['format'])}</td>"
            f"<td>{_badge(item['production'])}</td>"
            f"<td>{_badge(item['qc'])}</td>"
            f"<td>{_badge(item['human_review'])}</td>"
            f"<td>{escape(str(item['waiting_on']))}</td>"
            f"<td>{escape(str(item['next_step'] or '-'))}</td>"
            "</tr>")
    body = (
        "<h1>ContentOps Workbench</h1>"
        "<p class='hint'>Loopback only. Read-only board plus validated Project Host "
        "commands. Nothing here publishes; only a named human review signature "
        "sets production_ready.</p>"
        f"<p class='hint'>{payload['count']} projects. Token-protected; this URL is "
        "the operator's session.</p>"
        "<table><thead><tr><th>Project</th><th>Format</th><th>Production</th>"
        "<th>QC</th><th>Human review</th><th>Waiting on</th><th>Next step</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
    return _page("ContentOps Workbench", body)


def render_board(host: ProjectHost, slug: str, token: str, notice: str = "") -> str:
    project = _project_from_slug(host, slug)
    status = host.project_status(project)
    review = status["review"]
    hidden = f"<input type='hidden' name='token' value='{escape(token)}'>"
    stage_rows = []
    for name, stage in status["stages"].items():
        receipts = ", ".join(escape(item) for item in stage["receipts"]) or "-"
        stage_rows.append(
            f"<tr><td>{escape(name)}</td><td>{_badge(stage['state'])}</td>"
            f"<td>{_badge(stage['ok'])}</td><td>{escape(str(stage['updated_at'] or '-'))}</td>"
            f"<td>{receipts}</td></tr>")
    next_step = status["next_step"]
    next_text = "-"
    if next_step:
        blockers = next_step.get("blockers") or []
        next_text = (f"<b>{escape(next_step['id'])}</b> "
                     f"<code>{escape(' '.join(next_step['argv']))}</code>")
        if blockers:
            next_text += ("<br><span class='badge bad'>BLOCKED</span> "
                          + "; ".join(escape(f"{b['code']}: {b['detail']}")
                                      for b in blockers))
    receipt_rows = []
    for item in status["receipts"]:
        receipt_rows.append(
            f"<tr><td>{escape(item['source'])}</td><td>{escape(str(item['kind']))}</td>"
            f"<td>{escape(str(item['stage']))}</td><td>{_badge(item['state'])}</td>"
            f"<td>{_badge(item['ok'])}</td></tr>")
    action_form = (
        f"<form class='inline' method='post' action='/project/{quote(slug)}/action'>"
        f"{hidden}<input type='hidden' name='command' value='plan'>"
        "<button>Plan (dry-run)</button></form>"
        f"<form class='inline' method='post' action='/project/{quote(slug)}/action'>"
        f"{hidden}<input type='hidden' name='command' value='validate'>"
        "<button>Validate</button></form>"
        f"<form class='inline' method='post' action='/project/{quote(slug)}/action'>"
        f"{hidden}<input type='hidden' name='command' value='advance'>"
        "<button>Advance next stage</button></form>")
    review_block = (
        f"<p>State {_badge(review.get('state'))} · decision {_badge(review.get('decision'))} "
        f"· reviewer {escape(str(review.get('reviewer') or '-'))}</p>"
        f"<p>Video <code>{escape(str(review.get('video_target')))}</code> "
        f"current={_badge(review.get('video_current'))} · evidence current="
        f"{_badge(review.get('quality_evidence_current'))} · approved={_badge(review.get('approved'))} "
        f"({escape(str(review.get('reason')))})</p>")
    if review.get("blockers"):
        review_block += "<p>" + "; ".join(
            escape(f"{b['code']}: {b['detail']}") for b in review["blockers"]) + "</p>"
    if review.get("can_sign"):
        approve_form = (
            f"<form method='post' action='/project/{quote(slug)}/action' class='card'>"
            f"{hidden}<input type='hidden' name='command' value='approve'>"
            "<h2>Sign APPROVE (named human)</h2>"
            "<label>Reviewer name <input type='text' name='reviewer' required maxlength='120'></label>"
            "<label>Scores (comma separated key=value) "
            "<input type='text' name='scores' value='hook=4, clarity=4' required maxlength='300'></label>"
            "<label>Note <textarea name='note' maxlength='1000'></textarea></label>"
            "<label><input type='checkbox' name='confirm' value='yes' required> "
            "I am the named reviewer and I confirm this APPROVE signature.</label>"
            "<button>Sign APPROVE</button></form>")
        reject_form = (
            f"<form method='post' action='/project/{quote(slug)}/action' class='card'>"
            f"{hidden}<input type='hidden' name='command' value='reject'>"
            "<h2>Sign REJECT (named human)</h2>"
            "<label>Reviewer name <input type='text' name='reviewer' required maxlength='120'></label>"
            "<label>Reason <textarea name='reason' required maxlength='1000'></textarea></label>"
            "<label>Note <textarea name='note' maxlength='1000'></textarea></label>"
            "<label><input type='checkbox' name='confirm' value='yes' required> "
            "I am the named reviewer and I confirm this REJECT signature.</label>"
            "<button>Sign REJECT</button></form>")
    else:
        approve_form = (
            "<p class='hint'>No signable review is pending; see the blockers above.</p>")
        reject_form = ""
    try:
        from contentops.ledger import read_events
        events = read_events(project)[-10:]
    except Exception:  # noqa: BLE001 - the board still renders without the log
        events = []
    event_rows = "".join(
        f"<tr><td>{escape(str(e.get('seq')))}</td><td>{escape(str(e.get('at')))}</td>"
        f"<td>{escape(str(e.get('kind')))}</td><td>{escape(str(e.get('actor')))}</td>"
        f"<td>{escape(str(e.get('command')))}</td><td>{escape(str(e.get('summary')))}</td></tr>"
        for e in events)
    banner = (f"<p class='card'><b>Result:</b> {escape(notice)}</p>" if notice else "")
    body = (
        f"<p><a href='{escape(with_token('/', token))}'>← all projects</a></p>"
        f"<h1>{escape(status['project'])} <span class='hint'>({escape(status['format'])})</span></h1>"
        + banner +
        f"<p class='hint'>Waiting on {_badge(status['waiting_on'])} · production_ready "
        f"{_badge(status['production_ready'])} · publish_authorized "
        f"{_badge(status['publish_authorized'])} · ledger head "
        f"<code>{escape(status['ledger']['head_sha256'][:12])}</code> · events "
        f"{escape(str((status['ledger']['events'] or {}).get('count')))}</p>"
        "<h2>Stages</h2><table><thead><tr><th>Stage</th><th>State</th><th>OK</th>"
        "<th>Updated</th><th>Receipts</th></tr></thead><tbody>" + "".join(stage_rows) +
        "</tbody></table>"
        "<h2>Next step</h2><p>" + next_text + "</p>"
        "<h2>Host commands</h2><p class='hint'>Same Project Host commands the CLI and "
        "agents call. Each write returns an operation receipt.</p>" + action_form +
        "<h2>Human review</h2>" + review_block + approve_form + reject_form +
        "<h2>Receipts</h2><table><thead><tr><th>Source</th><th>Kind</th><th>Stage</th>"
        "<th>State</th><th>OK</th></tr></thead><tbody>" + "".join(receipt_rows) +
        "</tbody></table>"
        "<h2>Ledger events (last 10)</h2><table><thead><tr><th>Seq</th><th>At</th>"
        "<th>Kind</th><th>Actor</th><th>Command</th><th>Summary</th></tr></thead>"
        "<tbody>" + event_rows + "</tbody></table>")
    return _page(f"Workbench · {status['slug']}", body)


def _notice_for(result: Dict[str, Any]) -> str:
    command = result.get("command") or "command"
    if result.get("status"):
        status = str(result["status"])
    elif "ok" in result:
        status = "ok" if result.get("ok") else "problems"
    elif result.get("dry_run"):
        status = "dry-run"
    else:
        status = "ok"
    text = f"{command}: {status}"
    if result.get("error"):
        text += f" ({result['error'].get('code')})"
    if result.get("decision"):
        text += f" decision={result['decision']} reviewer={result.get('reviewer')}"
    if result.get("waiting_on"):
        text += f" waiting_on={result['waiting_on']}"
    return text


def _dispatch(host: ProjectHost, project: Path, command: str,
              data: Dict[str, str]) -> Dict[str, Any]:
    """Map a web command to the same Host method the CLI calls."""
    if command == "plan":
        return host.plan(project)
    if command == "validate":
        return host.validate(project)
    if command == "status":
        return host.project_status(project)
    if command == "review":
        return host.review(project)
    if command == "advance":
        return host.advance(project, actor_kind=ACTOR_WORKBENCH,
                            actor_name="workbench-web")
    if command == "run-stage":
        return host.run_stage(project, str(data.get("stage") or ""),
                              actor_kind=ACTOR_WORKBENCH, actor_name="workbench-web")
    if command == "approve":
        return host.approve(
            project, reviewer=str(data.get("reviewer") or "").strip(),
            scores=_scores_from_text(data.get("scores") or ""),
            note=str(data.get("note") or ""),
            confirm=str(data.get("confirm") or "") == "yes",
            actor_kind=ACTOR_HUMAN,
            actor_name=str(data.get("reviewer") or "").strip())
    if command == "reject":
        return host.reject(
            project, reviewer=str(data.get("reviewer") or "").strip(),
            reason=str(data.get("reason") or ""),
            scores=_scores_from_text(data.get("scores") or "") or None,
            note=str(data.get("note") or ""),
            confirm=str(data.get("confirm") or "") == "yes",
            actor_kind=ACTOR_HUMAN,
            actor_name=str(data.get("reviewer") or "").strip())
    raise HostError("COMMAND_UNKNOWN", f"unknown command {command!r}")


def handler(host: ProjectHost, access_token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ContentOpsWorkbench/1.0"

        def log_message(self, *args: Any) -> None:  # quiet; no token in logs
            pass

        # ---------------------------------------------------------- security --
        def _authorized(self, extra: Optional[str] = None) -> bool:
            parsed = urlsplit(self.path)
            supplied = extra or None
            query = parse_qs(parsed.query)
            if not supplied and query.get("token"):
                supplied = query["token"][0]
            if not supplied:
                supplied = self.headers.get("X-Workbench-Token")
            auth = self.headers.get("Authorization") or ""
            if not supplied and auth.lower().startswith("bearer "):
                supplied = auth[7:].strip()
            return bool(supplied) and secrets.compare_digest(supplied, access_token)

        def _trusted_host(self) -> bool:
            port = self.server.server_port
            return self.headers.get("Host") in {f"127.0.0.1:{port}",
                                                 f"localhost:{port}"}

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return True
            return origin == f"http://127.0.0.1:{self.server.server_port}"

        def _send(self, status: int, body: bytes, content_type: str,
                  extra: Optional[Dict[str, str]] = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            # ``same-origin`` (not ``no-referrer``): Chrome derives the form
            # POST ``Origin`` header from the referrer policy, and ``no-referrer``
            # makes it send ``Origin: null``, which the Origin check refuses.
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; "
                             "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _html(self, status: int, page: str) -> None:
            self._send(status, page.encode("utf-8"), "text/html; charset=utf-8")

        def _json(self, status: int, payload: Any) -> None:
            self._send(status, json.dumps(payload, ensure_ascii=False, indent=2)
                       .encode("utf-8"), "application/json; charset=utf-8")

        def _deny(self, status: int, code: str) -> None:
            self._json(status, {"ok": False, "error": code})

        # ---------------------------------------------------------- GET --
        def do_GET(self) -> None:
            if not self._trusted_host():
                return self._deny(403, "HOST_REFUSED")
            if not self._authorized():
                return self._deny(401, "TOKEN_REQUIRED")
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            try:
                if path in ("/", ""):
                    return self._html(200, render_list(host, access_token))
                parts = [unquote(p) for p in path.strip("/").split("/")]
                if len(parts) == 2 and parts[0] == "project":
                    notice = (query.get("notice") or [""])[0]
                    return self._html(200, render_board(host, parts[1],
                                                        access_token, notice))
                if path == "/api/projects":
                    return self._json(200, host.list_projects())
                if len(parts) >= 3 and parts[0] == "api" and parts[1] == "project":
                    project = _project_from_slug(host, parts[2])
                    if len(parts) == 3:
                        return self._json(200, {
                            "schema": "contentops.workbench-api/v1",
                            "status": host.project_status(project),
                            "review": host.review(project)})
                    if len(parts) == 4 and parts[3] in ("plan", "validate", "review", "ledger"):
                        command = parts[3]
                        if command == "plan":
                            return self._json(200, host.plan(project))
                        if command == "validate":
                            return self._json(200, host.validate(project))
                        if command == "review":
                            return self._json(200, host.review(project))
                        return self._json(200, host.ledger(project))
                return self._deny(404, "NOT_FOUND")
            except HostError as exc:
                return self._json(404 if exc.code == "PROJECT_MISSING" else 409,
                                  {"ok": False, "error": exc.code, "detail": exc.detail})

        def do_HEAD(self) -> None:
            self.do_GET()

        # ---------------------------------------------------------- POST --
        def _declared_length(self) -> Optional[int]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            return length if length > 0 else None

        def _drain_body(self) -> None:
            """Best-effort, bounded discard of an unread request body.

            Refusing a POST without reading what the peer is still writing
            makes the peer see a connection reset instead of the error
            response once the server closes the socket (Windows: WinError
            10053).  Reading up to ``DRAIN_LIMIT`` declared bytes first lets
            the refusal arrive intact; a larger declaration is refused
            without draining.
            """
            remaining = min(self._declared_length() or 0, DRAIN_LIMIT)
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, DRAIN_CHUNK))
                if not chunk:
                    return
                remaining -= len(chunk)

        def _read_body(self) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
            length = self._declared_length()
            if length is None:
                return None, "INVALID_LENGTH"
            if length > MAX_BODY:
                self._drain_body()
                return None, "INVALID_LENGTH"
            raw = self.rfile.read(length)
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                return None, "INVALID_ENCODING"
            content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if content_type == "application/json":
                try:
                    data = json.loads(text)
                except ValueError:
                    return None, "INVALID_JSON"
                if not isinstance(data, dict):
                    return None, "INVALID_JSON"
                return {str(k): ("" if v is None else str(v)) for k, v in data.items()}, None
            if content_type == "application/x-www-form-urlencoded":
                try:
                    parsed = parse_qs(text, keep_blank_values=True, strict_parsing=True,
                                      max_num_fields=30)
                except ValueError:
                    return None, "INVALID_FORM"
                if any(len(v) != 1 for v in parsed.values()):
                    return None, "INVALID_FORM"
                return {k: v[0] for k, v in parsed.items()}, None
            return None, "INVALID_CONTENT_TYPE"

        def do_POST(self) -> None:
            if not self._trusted_host():
                self._drain_body()
                return self._deny(403, "HOST_REFUSED")
            if not self._origin_ok():
                self._drain_body()
                return self._deny(403, "ORIGIN_REFUSED")
            parsed = urlsplit(self.path)
            parts = [unquote(p) for p in parsed.path.strip("/").split("/")]
            data, problem = self._read_body()
            if data is None:
                return self._deny(400, problem or "INVALID_BODY")
            # A browser form carries the token as a hidden field; API clients
            # send it as a header/query.  Either way it must match.
            if not self._authorized(data.get("token")):
                return self._deny(401, "TOKEN_REQUIRED")
            try:
                if len(parts) == 3 and parts[0] == "project" and parts[2] == "action":
                    slug = parts[1]
                    project = _project_from_slug(host, slug)
                    command = str(data.get("command") or "")
                    result = _dispatch(host, project, command, data)
                    notice = _notice_for(result)
                    location = (with_token(f"/project/{quote(slug)}", access_token)
                                + f"&notice={quote(notice)}")
                    return self._send(303, b"", "text/plain; charset=utf-8",
                                      {"Location": location})
                if len(parts) == 4 and parts[0] == "api" and parts[1] == "project":
                    project = _project_from_slug(host, parts[2])
                    result = _dispatch(host, project, parts[3], data)
                    return self._json(200, result)
                return self._deny(404, "NOT_FOUND")
            except HostError as exc:
                return self._json(404 if exc.code == "PROJECT_MISSING" else 409,
                                  {"ok": False, "error": exc.code, "detail": exc.detail})
    return Handler


def make_server(host: ProjectHost, *, port: int = 0,
                token: Optional[str] = None) -> Tuple[ThreadingHTTPServer, str]:
    """Build the loopback server. ``port=0`` picks a free port (for tests)."""
    if token is None:
        token = secrets.token_urlsafe(24)
    if not isinstance(token, str) or len(token) < 8:
        raise HostError("TOKEN_TOO_SHORT", "the workbench token must be at least 8 characters")
    server = ThreadingHTTPServer((BIND_HOST, port), handler(host, token))
    server.daemon_threads = True
    return server, token


def serve(host: ProjectHost, *, port: int = DEFAULT_PORT,
          token: Optional[str] = None) -> int:
    server, token = make_server(host, port=port, token=token)
    url = with_token(f"http://{BIND_HOST}:{server.server_port}/", token)
    print(f"ContentOps Workbench (loopback only): {url}", flush=True)
    print("Human review signatures require the reviewer name and the confirm box. "
          "Nothing here publishes.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
