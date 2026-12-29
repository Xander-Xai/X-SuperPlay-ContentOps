#!/usr/bin/env python3
"""Offline end-to-end creator journey smoke regression (Closeout-T7, #540).

Exercises one synthetic temporary project through the full creator lifecycle
with zero network calls, zero credentials, zero rendering, zero browser
launches, zero paid providers and zero publication:

  1. pre-copy research     scripts/preresearch.py init / intent / check / approve
  2. creator POV grill     scripts/creator_grill.py init / check / confirm
  3. contentops.py next    blank -> precopy-research -> creator-grill ->
                           copy-review -> delivery -> publish-backfill ->
                           ops-review, verified at every milestone
  4. graphic 7 platforms   offline delivery brief, compliance audit and
                           package -> adapter handoff for all seven platforms
  5. video M5 boundaries   make_content.py check and contentops.py next
                           --track video stay fail-closed on missing or
                           unapproved receipts
  6. backfill & ops view   publish_backfill.py --record/--list,
                           dual_draft_view.py, platform_matrix.py
  7. diagnostic bundle     scripts/diagnostic_bundle.py redacts a seeded fake
                           secret sentinel and refuses it under --strict

Network blocking (two layers)
-----------------------------
* In-process: ``socket.create_connection``, ``socket.socket.connect``,
  ``socket.socket.connect_ex`` and ``urllib.request.urlopen`` are replaced with
  a blocker that records the attempt and raises ``NetworkBlocked``.
* Subprocesses: every child process runs with a throwaway directory prepended
  to ``PYTHONPATH`` containing a ``sitecustomize.py``. Python imports
  ``sitecustomize`` during interpreter start-up, before any script code runs,
  so the same socket/urllib functions raise ``NetworkBlocked`` in the child
  and append a line to a guard log file. Each test asserts that both the
  in-process attempt list and the subprocess guard log are empty.

Every assertion is wrapped in a stage label (for example
``[precopy-research]``) so a contract drift fails loudly with the exact
milestone that broke. Run standalone:
``python tests/test_e2e_creator_journey.py``.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import sys
import tempfile
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from process_utils import hidden_run, python_executable  # noqa: E402
from contentops.platforms import (  # noqa: E402
    graphic_brief,
    graphic_specs,
    multichannel,
    platform_audit,
)
from contentops.workflow import copy_review, creator_grill, preresearch  # noqa: E402
import graphic_offline  # noqa: E402

PYTHON = python_executable()
ACCOUNT = "x-superplay-1024"
TOPIC = "离线端到端创作者旅程契约核验"
REVIEWER = "Synthetic Founder"
REVIEWED_AT = "2026-12-29T00:00:00Z"
PUBLISHED_AT = "2026-12-01T00:00:00Z"
CONTENT_ID = "e2e-001"
ZHIHU_URL = "https://zhuanlan.zhihu.com/p/123456789"
GRAPHIC_PLATFORMS = (
    "wechat_article",
    "zhihu",
    "csdn",
    "x",
    "juejin",
    "toutiao",
    "weibo",
)
NET_LOG_ENV = "CONTENTOPS_E2E_NET_LOG"

PROJECT_READING = (
    "# 项目通读记录\n\n"
    "## 读过的文件\n\n"
    "- `docs/RUNBOOK.md` — 稳定的离线运行命令与门禁顺序。\n"
    "- `scripts/make_content.py` — 生产前的门禁检查与阻塞错误码。\n"
    "- `scripts/contentops.py` — 只读的下一步指引与阶段检测。\n"
    "- `docs/CONTENT-LIFECYCLE-STAGES.md` — 视频与图文双线的阶段契约。\n\n"
    "## 得到的事实\n\n"
    "这是一份完全合成的离线契约夹具：所有事实都只用于验证本地门禁流程与回执格式，"
    "不来自真实网页抓取，也不包含任何真实账号数据。研究阶段只核对本地文件与门禁逻辑，"
    "不会渲染视频、不会生成平台草稿、不会调用任何付费服务，更不会对外发布。"
    "任何“已验证”的表述都只指本地文件一致性，不代表线上结果或真实生产环境。\n"
)

OUTLINE = (
    "# 本期内容大纲\n\n"
    "## 主题与受众\n\n"
    "- 第一条：说明离线创作者旅程的每一步门禁分别检查什么，以及为什么必须先有具名人工确认才能进入下一步。\n"
    "- 第二条：列出证据来源与明确边界，只使用合成夹具和本地只读契约，不联网、不渲染、不调用付费服务，也不对外发布。\n"
    "- 第三条：给出可重复执行的离线检查命令与产物路径，让下一位操作者不依赖任何线上状态就能复核整条链路。\n"
)

BOUNDARY = (
    "# 边界声明\n\n"
    "本阶段只做离线契约核验，不渲染、不发布、不联网、不调用付费服务。\n\n"
    "- `production_ready: false`\n"
    "- `publish_authorized: false`\n\n"
    "合成夹具的边界声明：任何“已验证”仅指本地离线契约与文件一致性，不代表真实渲染或线上发布结果。\n"
)

EVIDENCE = {
    "schema": "contentops.precopy-research-evidence/v1",
    "items": [
        {
            "kind": "official",
            "title": "Synthetic official guide (fixture, never fetched)",
            "url": "https://example.org/guide",
            "excerpt": "synthetic fixture source",
        }
    ],
    "single_source_limit": "只使用一份合成官方来源，仅用于离线契约验证，未经独立交叉核对。",
}

GRILL = """# Creator POV Grill（创作前真人观点访谈）

## Q1 — 核心立场 / 反直觉判断（stance）
- **调研锚点**：门禁顺序
- **问题**：你怎么看这条离线流水线？
- **我的回答**：我认为先把每一步门禁顺序固定下来，比多写几个功能脚本更重要，顺序不能乱。

## Q2 — 真实经历 / 踩坑细节（experience）
- **调研锚点**：回执绑定
- **问题**：踩过什么坑？
- **我的回答**：我们之前漏写一个回执，整条链只能重来，所以现在先查状态再动手。

## Q3 — 取舍与劝退边界（tradeoff）
- **调研锚点**：自动化边界
- **问题**：什么时候劝退？
- **我的回答**：需要人判断的事情不要交给脚本，宁可停下来问清楚再继续。

## Q4 — 一句话金句 / 读者记忆点（emotion_or_hook）
- **调研锚点**：面向创作者
- **问题**：只能留一句怎么说？
- **我的回答**：让机器做检查，让真人做决定。

## Q5 — 不说什么 / 表达禁区（boundary）
- **调研锚点**：未验证边界
- **问题**：这篇内容明确不吹什么？
- **我的回答**：不宣称线上发布成功，也不把离线测试当成真实验收。
"""

ARTICLE = (
    "# 离线端到端图文契约核验\n\n"
    "这是一篇用于离线契约回归的合成文章，只说明流程与边界，不包含任何真实发布内容，"
    "也不声称任何线上结果或生产就绪状态。\n"
)

SITECUSTOMIZE_SOURCE = '''"""Block sockets and urllib in every Python subprocess of the E2E suite."""
import os
import socket


class NetworkBlocked(RuntimeError):
    pass


def _record(label):
    path = os.environ.get("CONTENTOPS_E2E_NET_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(label + "\\n")
    except OSError:
        pass


def _blocker(label):
    def _blocked(*args, **kwargs):
        _record(label)
        raise NetworkBlocked("NETWORK_BLOCKED: " + label)
    return _blocked


socket.create_connection = _blocker("socket.create_connection")
socket.socket.connect = _blocker("socket.socket.connect")
socket.socket.connect_ex = _blocker("socket.socket.connect_ex")

try:
    import urllib.request
    urllib.request.urlopen = _blocker("urllib.request.urlopen")
except Exception:
    pass
'''


class NetworkBlocked(RuntimeError):
    """Raised by the in-process network guard."""


def _expect(condition: bool, stage: str, message: str) -> None:
    if not condition:
        raise AssertionError(f"[{stage}] {message}")


@contextlib.contextmanager
def _stage(name: str):
    """Prefix any failure inside the block with the exact journey stage name."""
    try:
        yield
    except AssertionError as exc:
        text = str(exc)
        if text.startswith(f"[{name}]"):
            raise
        raise AssertionError(f"[{name}] {text}") from exc
    except Exception as exc:  # noqa: BLE001 - report the failing stage loudly
        raise AssertionError(
            f"[{name}] unexpected {type(exc).__name__}: {exc}"
        ) from exc


class _Guard:
    def __init__(self, env: dict[str, str], log: Path, in_process: list[str]) -> None:
        self.env = env
        self.log = log
        self.in_process_attempts = in_process

    def run(self, argv, *, timeout: int = 120):
        return hidden_run(list(argv), cwd=str(ROOT), timeout=timeout, env=dict(self.env))

    def subprocess_attempts(self) -> list[str]:
        if not self.log.exists():
            return []
        return [
            line
            for line in self.log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def assert_zero_network(self, stage: str) -> None:
        _expect(
            not self.in_process_attempts,
            stage,
            f"in-process network attempts: {self.in_process_attempts}",
        )
        _expect(
            not self.subprocess_attempts(),
            stage,
            f"subprocess network attempts: {self.subprocess_attempts()}",
        )


@contextlib.contextmanager
def _network_guard(work: Path):
    """Block network access in-process and in every child Python process."""
    guard_dir = work / "_netguard"
    guard_dir.mkdir(parents=True, exist_ok=True)
    (guard_dir / "sitecustomize.py").write_text(SITECUSTOMIZE_SOURCE, encoding="utf-8")
    log = guard_dir / "attempts.log"
    attempts: list[str] = []

    def _blocker(label: str):
        def _blocked(*args, **kwargs):
            attempts.append(label)
            raise NetworkBlocked(f"NETWORK_BLOCKED: {label}")

        return _blocked

    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(guard_dir) + (os.pathsep + existing if existing else "")
    env[NET_LOG_ENV] = str(log)
    # Hermetic product root: an operator .env pointing CONTENTOPS_OUTPUT_ROOT at
    # a real workspace cannot change how the temporary fixture project is judged.
    env["CONTENTOPS_OUTPUT_ROOT"] = str(work / "_output_root")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    original_socket_methods = {
        name: socket.socket.__dict__.get(name) for name in ("connect", "connect_ex")
    }
    original_create_connection = socket.create_connection
    original_urlopen = urllib.request.urlopen
    socket.create_connection = _blocker("socket.create_connection")
    for name in original_socket_methods:
        setattr(socket.socket, name, _blocker(f"socket.socket.{name}"))
    urllib.request.urlopen = _blocker("urllib.request.urlopen")
    try:
        yield _Guard(env, log, attempts)
    finally:
        socket.create_connection = original_create_connection
        urllib.request.urlopen = original_urlopen
        for name, value in original_socket_methods.items():
            if value is None:
                delattr(socket.socket, name)
            else:
                setattr(socket.socket, name, value)


def _run(guard: _Guard, args: list[str], stage: str, *, expect_rc: int = 0, timeout: int = 120):
    proc = guard.run([PYTHON, *args], timeout=timeout)
    _expect(
        proc.returncode == expect_rc,
        stage,
        f"{args[0]} exited {proc.returncode}, expected {expect_rc}; "
        f"stdout={proc.stdout[:300]!r} stderr={proc.stderr[:300]!r}",
    )
    return proc


def _run_json(guard: _Guard, args: list[str], stage: str, *, expect_rc: int = 0):
    proc = _run(guard, args, stage, expect_rc=expect_rc)
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise AssertionError(
            f"[{stage}] {args[0]} produced non-JSON: stdout={proc.stdout[:200]!r} "
            f"stderr={proc.stderr[:200]!r}"
        ) from exc


def _next(guard: _Guard, project: Path, stage: str, *, expected_stage: str,
          track: str | None = None, expected_state: str | None = None) -> dict:
    args = ["scripts/contentops.py", "next", "--project", str(project), "--json"]
    if track is not None:
        args += ["--track", track]
    payload = _run_json(guard, args, stage)
    _expect(payload.get("schema") == "contentops.creator-next/v1", stage,
            f"next schema={payload.get('schema')!r}")
    _expect(payload.get("read_only") is True, stage, "next must stay read_only=true")
    _expect(payload.get("auto_approved") is False, stage, "next must stay auto_approved=false")
    _expect(payload.get("production_ready") is False, stage,
            "next must never claim production_ready=true")
    _expect(payload.get("publish_authorized") is False, stage,
            "next must never claim publish_authorized=true")
    serialized = json.dumps(payload, ensure_ascii=False)
    _expect('"production_ready": true' not in serialized, stage,
            "serialized next output claimed production_ready=true")
    _expect('"publish_authorized": true' not in serialized, stage,
            "serialized next output claimed publish_authorized=true")
    _expect("--execute" not in serialized, stage,
            "next output emitted an --execute command")
    _expect(payload.get("stage") == expected_stage, stage,
            f"stage={payload.get('stage')!r}, expected {expected_stage!r}; "
            f"missing_gates={payload.get('missing_gates')}")
    if expected_state is not None:
        _expect(payload.get("state") == expected_state, stage,
                f"state={payload.get('state')!r}, expected {expected_state!r}")
    if track is not None:
        _expect(payload.get("track") == track, stage,
                f"track={payload.get('track')!r}, expected {track!r}")
    return payload


def _intent(pipeline: str) -> dict:
    return {
        "schema": preresearch.INTENT_SCHEMA,
        "account_id": ACCOUNT,
        "account_profile_version": "acc-x-superplay-1024@v3",
        "route_mode": "USER_TOPIC",
        "topic": TOPIC,
        "target_pipeline": pipeline,
        "route_context": {"mode": "USER_TOPIC", "topic_origin": "USER_INPUT"},
        "created_at": REVIEWED_AT,
    }


def _write_router_brief(project: Path, pipeline: str) -> None:
    intent = _intent(pipeline)
    path = project / "00_brief" / "brief.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema": preresearch.BRIEF_SCHEMA,
                "intent": intent,
                "route": intent["route_context"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _fill_research_artifacts(project: Path) -> None:
    folder = project / "00_preresearch"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "project-reading.md").write_text(PROJECT_READING, encoding="utf-8")
    (folder / "outline.md").write_text(OUTLINE, encoding="utf-8")
    (folder / "evidence-list.json").write_text(
        json.dumps(EVIDENCE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "boundary.md").write_text(BOUNDARY, encoding="utf-8")


def _seed_approved_research_in_process(project: Path, pipeline: str) -> None:
    """Video fixture: write the complete packet, then sign it through the gate API."""
    _write_router_brief(project, pipeline)
    folder = project / "00_preresearch"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content-intent.json").write_text(
        json.dumps(_intent(pipeline), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _fill_research_artifacts(project)
    report = preresearch.check(project)
    if not (report["ok"] or report["state"] == "AWAITING_APPROVAL"):
        raise AssertionError(f"video research fixture incomplete: {report['problems']}")
    preresearch.approve(project, reviewer=REVIEWER, opinion="Reviewed synthetic sources")


def _seed_confirmed_grill(project: Path) -> None:
    folder = project / "00_preresearch"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "creator-grill.md").write_text(GRILL, encoding="utf-8")
    receipt = creator_grill.confirm_creator_grill(
        project, reviewer=REVIEWER, opinion="Recorded synthetic verbatim answers"
    )
    if receipt.get("status") != "CONFIRMED":
        raise AssertionError(f"creator grill fixture did not confirm: {receipt}")


def _socket_connect_blocked() -> None:
    sock = socket.socket()
    try:
        sock.connect(("127.0.0.1", 9))
    finally:
        sock.close()


TESTS: list[tuple[str, object]] = []


def test(fn):
    TESTS.append((fn.__name__, fn))
    return fn


@test
def test_network_guard_blocks_sockets_and_urlopen() -> None:
    stage = "network-guard"
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        with _network_guard(work) as guard:
            with _stage(stage):
                for label, call in (
                    ("socket.create_connection",
                     lambda: socket.create_connection(("127.0.0.1", 9), timeout=1)),
                    ("socket.socket.connect", _socket_connect_blocked),
                    ("urllib.request.urlopen",
                     lambda: urllib.request.urlopen("https://example.invalid/")),
                ):
                    try:
                        call()
                    except NetworkBlocked:
                        continue
                    raise AssertionError(f"[{stage}] in-process {label} was not blocked")

                proc = guard.run(
                    [PYTHON, "-c",
                     "import socket; socket.create_connection(('127.0.0.1', 9), timeout=1)"],
                    timeout=30,
                )
                _expect(proc.returncode != 0, stage,
                        "subprocess socket.create_connection was not blocked")
                _expect("NETWORK_BLOCKED" in (proc.stderr or ""), stage,
                        f"missing NETWORK_BLOCKED marker: {proc.stderr[:200]!r}")

                proc = guard.run(
                    [PYTHON, "-c",
                     "import urllib.request; urllib.request.urlopen('https://example.invalid/')"],
                    timeout=30,
                )
                _expect(proc.returncode != 0, stage, "subprocess urlopen was not blocked")
                _expect("NETWORK_BLOCKED" in (proc.stderr or ""), stage,
                        f"missing NETWORK_BLOCKED marker: {proc.stderr[:200]!r}")

                _expect(len(guard.in_process_attempts) >= 3, stage,
                        f"in-process attempts={guard.in_process_attempts}")
                sub = guard.subprocess_attempts()
                _expect(len(sub) >= 2, stage, f"subprocess attempts={sub}")
    print("[ok] 1. network guard blocks sockets and urllib in-process and in subprocesses")


@test
def test_graphic_creator_journey_offline_end_to_end() -> None:
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        with _network_guard(work) as guard:
            project = work / "graphic-journey"
            project.mkdir()

            # Blank project: the guide starts at pre-copy research.
            with _stage("contentops-next"):
                blank = _next(guard, project, "contentops-next",
                              expected_stage="precopy-research",
                              expected_state="NOT_STARTED")
                _expect(blank.get("track") == "unknown", "contentops-next",
                        f"blank track={blank.get('track')!r}")
                _expect("preresearch.py" in blank["next_command"]
                        and "init" in blank["next_command"],
                        "contentops-next",
                        f"blank next_command={blank['next_command']!r}")

            # Stage 1: pre-copy research (init -> intent -> check -> approve).
            with _stage("precopy-research"):
                init = _run_json(
                    guard,
                    ["scripts/preresearch.py", "init", "--project", str(project)],
                    "precopy-research",
                )
                _expect(init.get("state") == "SCAFFOLDED", "precopy-research",
                        f"init state={init.get('state')!r}")
                _expect(len(init.get("created") or []) == 4, "precopy-research",
                        f"init created={init.get('created')!r}")
                _expect(init.get("production_ready") is False
                        and init.get("publish_authorized") is False,
                        "precopy-research",
                        "scaffold must not authorize production or publication")

                _write_router_brief(project, "TEXT_ARTICLE")
                bound = _run_json(
                    guard,
                    ["scripts/preresearch.py", "intent", "--project", str(project)],
                    "precopy-research",
                )
                _expect(bound.get("state") == "INTENT_BOUND", "precopy-research",
                        f"intent state={bound.get('state')!r}")
                _expect(bound.get("route_mode") == "USER_TOPIC", "precopy-research",
                        f"route_mode={bound.get('route_mode')!r}")

                scaffold = _run_json(
                    guard,
                    ["scripts/preresearch.py", "check", "--project", str(project)],
                    "precopy-research",
                    expect_rc=4,
                )
                _expect(scaffold.get("ok") is False, "precopy-research",
                        "scaffold templates alone must not pass check")
                _expect(scaffold.get("state") == "INCOMPLETE", "precopy-research",
                        f"scaffold state={scaffold.get('state')!r}")

                _fill_research_artifacts(project)
                pending = _run_json(
                    guard,
                    ["scripts/preresearch.py", "check", "--project", str(project)],
                    "precopy-research",
                    expect_rc=4,
                )
                _expect(pending.get("state") == "AWAITING_APPROVAL", "precopy-research",
                        f"filled state={pending.get('state')!r} "
                        f"problems={pending.get('problems')}")

            with _stage("contentops-next"):
                waiting = _next(guard, project, "contentops-next",
                                expected_stage="precopy-research",
                                expected_state="AWAITING_APPROVAL")
                _expect("preresearch.py" in waiting["next_command"]
                        and "approve" in waiting["next_command"],
                        "contentops-next",
                        f"waiting-research next_command={waiting['next_command']!r}")

            with _stage("precopy-research"):
                unconfirmed = _run_json(
                    guard,
                    ["scripts/preresearch.py", "approve", "--project", str(project),
                     "--reviewer", REVIEWER, "--opinion", "Verified synthetic sources"],
                    "precopy-research",
                    expect_rc=2,
                )
                _expect(unconfirmed.get("code") == "CONFIRMATION_REQUIRED", "precopy-research",
                        f"approve without --confirm must be refused: {unconfirmed}")

                approved = _run_json(
                    guard,
                    ["scripts/preresearch.py", "approve", "--project", str(project),
                     "--reviewer", REVIEWER, "--opinion", "Verified synthetic sources",
                     "--confirm"],
                    "precopy-research",
                )
                _expect(approved.get("state") == "PRECOPY_RESEARCH_APPROVED", "precopy-research",
                        f"approve state={approved.get('state')!r}")
                record = approved.get("record") or {}
                _expect(record.get("status") == "APPROVED"
                        and record.get("reviewer") == REVIEWER,
                        "precopy-research", f"approval receipt={record!r}")
                _expect(record.get("production_ready") is False
                        and record.get("publish_authorized") is False,
                        "precopy-research",
                        "approval receipt must not authorize production or publication")

                final_check = _run_json(
                    guard,
                    ["scripts/preresearch.py", "check", "--project", str(project)],
                    "precopy-research",
                )
                _expect(final_check.get("ok") is True
                        and final_check.get("state") == "APPROVED",
                        "precopy-research", f"final check state={final_check.get('state')!r}")
                _expect(final_check.get("intent_bound_to_brief") is True, "precopy-research",
                        "research intent must stay bound to the router brief")
                _expect(final_check.get("production_ready") is False
                        and final_check.get("publish_authorized") is False,
                        "precopy-research",
                        "approved research is not production or publication approval")
                research_sha = final_check.get("artifacts_sha256")
                _expect(isinstance(research_sha, str) and len(research_sha) == 64,
                        "precopy-research", "missing research fingerprint")

            # Stage 2: creator POV grill (init -> check -> confirm).
            with _stage("contentops-next"):
                payload = _next(guard, project, "contentops-next",
                                expected_stage="creator-grill",
                                expected_state="MISSING")
                _expect("creator_grill.py" in payload["next_command"], "contentops-next",
                        f"grill next_command={payload['next_command']!r}")

            with _stage("creator-grill"):
                ginit = _run_json(
                    guard,
                    ["scripts/creator_grill.py", "init", "--project", str(project)],
                    "creator-grill",
                )
                _expect(ginit.get("ok") is True and ginit.get("status") == "INITIALIZED",
                        "creator-grill", f"init={ginit!r}")

                template_check = _run_json(
                    guard,
                    ["scripts/creator_grill.py", "check", "--project", str(project)],
                    "creator-grill",
                    expect_rc=4,
                )
                _expect(template_check.get("ok") is False
                        and template_check.get("status") == "INCOMPLETE",
                        "creator-grill",
                        f"template status={template_check.get('status')!r}")

                (project / "00_preresearch" / "creator-grill.md").write_text(
                    GRILL, encoding="utf-8"
                )
                unsigned = _run_json(
                    guard,
                    ["scripts/creator_grill.py", "check", "--project", str(project)],
                    "creator-grill",
                    expect_rc=4,
                )
                _expect(unsigned.get("status") == "UNSIGNED", "creator-grill",
                        f"unsigned status={unsigned.get('status')!r}")
                _expect(unsigned.get("answered_count") == 5, "creator-grill",
                        f"answered_count={unsigned.get('answered_count')}")

                confirmed = _run_json(
                    guard,
                    ["scripts/creator_grill.py", "confirm", "--project", str(project),
                     "--reviewer", REVIEWER,
                     "--opinion", "Recorded synthetic verbatim answers", "--confirm"],
                    "creator-grill",
                )
                _expect(confirmed.get("ok") is True, "creator-grill",
                        f"confirm={confirmed!r}")
                receipt = confirmed.get("receipt") or {}
                _expect(receipt.get("status") == "CONFIRMED"
                        and receipt.get("reviewer") == REVIEWER,
                        "creator-grill", f"grill receipt={receipt!r}")

                grill_check = _run_json(
                    guard,
                    ["scripts/creator_grill.py", "check", "--project", str(project)],
                    "creator-grill",
                )
                _expect(grill_check.get("ok") is True
                        and grill_check.get("status") == "CONFIRMED",
                        "creator-grill",
                        f"grill check status={grill_check.get('status')!r}")

            with _stage("contentops-next"):
                payload = _next(guard, project, "contentops-next",
                                expected_stage="copy-review", track="graphic")
                _expect("copy_review.py" in payload["next_command"]
                        and "--delivery" in payload["next_command"],
                        "contentops-next",
                        f"copy-review next_command={payload['next_command']!r}")

            # Stage 3/6: copy review -> delivery -> publish-backfill -> ops-review.
            with _stage("copy-review"):
                (project / "brief.json").write_text(
                    json.dumps(
                        {
                            "platform": "zhihu",
                            "title": "离线端到端图文契约核验",
                            "account_slug": ACCOUNT,
                            "content_id": CONTENT_ID,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
                (project / "article.md").write_text(ARTICLE, encoding="utf-8")

                before = copy_review.delivery_review_status(
                    project, research_sha256=research_sha, root=ROOT
                )
                _expect(before.get("ok") is False
                        and before.get("state") == "NOT_REVIEWED",
                        "copy-review", f"before review state={before.get('state')!r}")

                # The CLI only trusts projects/<slug>; a temp fixture must fail
                # closed at that trust boundary instead of writing a receipt.
                blocked = _run_json(
                    guard,
                    ["scripts/copy_review.py", str(project), "--delivery", "--approve",
                     "--reviewer", REVIEWER, "--opinion", "Reviewed synthetic article",
                     "--confirm", "--json"],
                    "copy-review",
                    expect_rc=1,
                )
                _expect(blocked.get("action") == "BLOCKED"
                        and blocked.get("code") == "PROJECT_OUTSIDE_REPO",
                        "copy-review",
                        f"outside-repo CLI must fail closed: {blocked}")

                copy_review.decide_delivery(
                    project,
                    status_value="APPROVED",
                    reviewer=REVIEWER,
                    opinion="Reviewed synthetic article",
                    reviewed_at=REVIEWED_AT,
                    research_sha256=research_sha,
                )
                gate = copy_review.delivery_review_status(
                    project, research_sha256=research_sha, root=ROOT
                )
                _expect(gate.get("ok") is True and gate.get("state") == "APPROVED",
                        "copy-review", f"review gate state={gate.get('state')!r}")
                semantic_sha = gate.get("semantic_sha256")
                _expect(isinstance(semantic_sha, str) and len(semantic_sha) == 64,
                        "copy-review", "missing delivery semantic fingerprint")

            with _stage("contentops-next"):
                payload = _next(guard, project, "contentops-next",
                                expected_stage="delivery")
                _expect("zhihu_deliver.py" in payload["next_command"],
                        "contentops-next",
                        f"delivery next_command={payload['next_command']!r}")
                _expect(payload["checks"]["delivery"]["ok"] is False,
                        "contentops-next",
                        "delivery must not be ok before a handoff receipt exists")

            with _stage("delivery"):
                handoff = {
                    "schema": "contentops.zhihu-deliver/v1",
                    "platform": "zhihu",
                    "status": "DRAFT_VERIFIED",
                    "published": False,
                    "publish_authorized": False,
                    "production_ready": False,
                    "account_slug": ACCOUNT,
                    "content_id": CONTENT_ID,
                    "reviewed_semantic_sha256": semantic_sha,
                    "readback": {"ok": True},
                    "readback_check": {"ok": True},
                }
                receipt_dir = project / "receipts"
                receipt_dir.mkdir(parents=True, exist_ok=True)
                (receipt_dir / "zhihu-delivery-receipt.json").write_text(
                    json.dumps(handoff, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                _expect(handoff["published"] is False
                        and handoff["publish_authorized"] is False
                        and handoff["production_ready"] is False,
                        "delivery",
                        "offline handoff fixture must not claim publication")

            with _stage("contentops-next"):
                payload = _next(guard, project, "contentops-next",
                                expected_stage="publish-backfill")
                _expect(payload["missing_gates"] == ["publish-backfill"],
                        "contentops-next",
                        f"missing_gates={payload['missing_gates']}")
                _expect("publish_backfill.py" in payload["next_command"]
                        and "--record" in payload["next_command"],
                        "contentops-next",
                        f"backfill next_command={payload['next_command']!r}")

            with _stage("publish-backfill"):
                recorded = _run_json(
                    guard,
                    ["scripts/publish_backfill.py", "--record", "--project", str(project),
                     "--platform", "zhihu", "--id", CONTENT_ID, "--url", ZHIHU_URL,
                     "--published-at", PUBLISHED_AT, "--confirmed-by", REVIEWER],
                    "publish-backfill",
                )
                receipt = recorded.get("receipt") or {}
                _expect(receipt.get("schema") == "contentops.publish-backfill/v1",
                        "publish-backfill", f"schema={receipt.get('schema')!r}")
                _expect(receipt.get("status") == "PUBLISHED_RECORDED",
                        "publish-backfill", f"status={receipt.get('status')!r}")
                _expect(receipt.get("post_url") == ZHIHU_URL,
                        "publish-backfill", f"post_url={receipt.get('post_url')!r}")
                _expect(receipt.get("confirmed_by") == REVIEWER,
                        "publish-backfill", f"confirmed_by={receipt.get('confirmed_by')!r}")
                stored = (project / "receipts" / "publish_backfill"
                          / f"backfill-zhihu-{CONTENT_ID}.json")
                _expect(stored.is_file(), "publish-backfill",
                        f"missing receipt file {stored.name}")

                duplicate = _run(
                    guard,
                    ["scripts/publish_backfill.py", "--record", "--project", str(project),
                     "--platform", "zhihu", "--id", CONTENT_ID, "--url", ZHIHU_URL,
                     "--published-at", PUBLISHED_AT, "--confirmed-by", REVIEWER],
                    "publish-backfill",
                    expect_rc=1,
                )
                _expect("BACKFILL_DUPLICATE" in (duplicate.stderr + duplicate.stdout),
                        "publish-backfill",
                        "a duplicate manual publication claim must be refused")

                listing = _run_json(
                    guard,
                    ["scripts/publish_backfill.py", "--list", "--project", str(project),
                     "--json"],
                    "publish-backfill",
                )
                receipts = listing.get("receipts") or []
                _expect(len(receipts) == 1, "publish-backfill",
                        f"listed {len(receipts)} receipts")
                _expect(receipts[0].get("platform") == "zhihu"
                        and receipts[0].get("content_id") == CONTENT_ID,
                        "publish-backfill", f"listed receipt={receipts[0]!r}")
                _expect((listing.get("summary") or {}).get("total") == 1,
                        "publish-backfill", f"summary={listing.get('summary')!r}")

            with _stage("contentops-next"):
                payload = _next(guard, project, "contentops-next",
                                expected_stage="ops-review")
                _expect(payload["missing_gates"] == [], "contentops-next",
                        f"missing_gates={payload['missing_gates']}")
                _expect("ops_brief.py" in payload["next_command"], "contentops-next",
                        f"ops next_command={payload['next_command']!r}")
                _expect(any("dual_draft_view.py" in command
                            for command in payload["next_commands"]),
                        "contentops-next",
                        f"ops next_commands={payload['next_commands']!r}")

            with _stage("ops-review"):
                bundle = {
                    "local_drafts": [{
                        "entry_id": "ld-1",
                        "platform": "zhihu",
                        "account": ACCOUNT,
                        "content_id": "e2e-local-only",
                        "content_version": "v1",
                        "local_state": "draft_ready",
                        "timestamp": REVIEWED_AT,
                    }],
                    "backfills": [{
                        "entry_id": "bf-1",
                        "platform": "zhihu",
                        "account": ACCOUNT,
                        "content_id": CONTENT_ID,
                        "content_version": "v1",
                        "post_url": ZHIHU_URL,
                        "timestamp": REVIEWED_AT,
                        "remote_state": "confirmed",
                    }],
                }
                bundle_path = work / "dual-draft-bundle.json"
                bundle_path.write_text(
                    json.dumps(bundle, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                view = _run_json(
                    guard,
                    ["scripts/dual_draft_view.py", "--input", str(bundle_path), "--json"],
                    "ops-review",
                )
                _expect(view.get("schema") == "contentops.dual-draft-view/v1",
                        "ops-review", f"schema={view.get('schema')!r}")
                _expect(view.get("read_only") is True
                        and view.get("network_called") is False
                        and view.get("auto_retry_allowed") is False,
                        "ops-review", "dual draft view must stay read-only and offline")
                rows = {row.get("entry_id"): row for row in view.get("rows") or []}
                _expect(set(rows) == {"ld-1", "bf-1"}, "ops-review",
                        f"rows={sorted(rows)}")
                _expect(rows["ld-1"].get("local_state") == "draft_ready",
                        "ops-review", f"local row={rows['ld-1']!r}")
                _expect(rows["bf-1"].get("data_source") == "manual_backfill",
                        "ops-review", f"backfill row={rows['bf-1']!r}")
                _expect(rows["bf-1"].get("post_url") == ZHIHU_URL,
                        "ops-review", f"backfill row={rows['bf-1']!r}")

                matrix = _run_json(
                    guard,
                    ["scripts/platform_matrix.py", "--json"],
                    "ops-review",
                )
                _expect(matrix.get("schema") == "contentops.unified-platform-matrix/v1",
                        "ops-review", f"schema={matrix.get('schema')!r}")
                _expect(matrix.get("read_only") is True
                        and matrix.get("network_called") is False
                        and matrix.get("registry_modified") is False,
                        "ops-review", "platform matrix must stay read-only and offline")
                graphic_ids = {
                    row.get("platform_id")
                    for row in matrix.get("rows") or []
                    if row.get("track") == "GRAPHIC_TEXT"
                }
                missing = [pid for pid in GRAPHIC_PLATFORMS if pid not in graphic_ids]
                _expect(not missing, "ops-review",
                        f"matrix missing graphic platforms: {missing}")

            guard.assert_zero_network("network-guard")
    print("[ok] 2. graphic creator journey runs blank -> ops-review offline with "
          "zero network calls")


@test
def test_graphic_seven_platform_offline_brief_audit_packaging() -> None:
    stage = "graphic-7-platform"
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        with _network_guard(work) as guard:
            with _stage(stage):
                ids = tuple(graphic_specs.platform_ids())
                _expect(set(ids) == set(GRAPHIC_PLATFORMS), stage,
                        f"graphic platform ids drifted: {ids}")
                _expect(set(multichannel.delivery_platform_ids()) == set(GRAPHIC_PLATFORMS),
                        stage,
                        f"delivery platform ids={multichannel.delivery_platform_ids()!r}")
                # Native offline graphic export handles the six non-X editorial
                # targets; X remains the separate editorial workflow, so the
                # exact existing subset is asserted rather than a fake adapter.
                _expect(set(graphic_offline.SUPPORTED) == set(GRAPHIC_PLATFORMS) - {"x"},
                        stage,
                        f"graphic_offline native export subset={sorted(graphic_offline.SUPPORTED)}")

                body = (
                    "## 背景\n\n基于公开源码与离线合成记录的契约核验。\n\n"
                    "## 结论\n\n明确适用边界与复现步骤，所有数据均为合成样例。\n"
                )
                project = work / "packaging-fixture"
                project.mkdir()
                (project / "draft.md").write_text(body, encoding="utf-8")
                package = {
                    "schema": "contentops.graphic-package/v1",
                    "bundle_id": "bundle-e2e-7p",
                    "bundle_sha256": "a" * 64,
                    "title": "离线端到端图文契约核验",
                    "draft": {"path": "draft.md"},
                    "_package_root": str(project),
                    "status": "AWAITING_MANUAL_REVIEW",
                    "human_review": "NOT_STARTED",
                    "images": [],
                    "publish_authorized": False,
                    "tags": ["契约", "离线", "回归", "流程", "发布"],
                }
                for pid in GRAPHIC_PLATFORMS:
                    brief = graphic_brief.build_delivery_brief(
                        platform=pid,
                        account_slug=ACCOUNT,
                        topic=TOPIC,
                        pillar="",
                        title="离线端到端图文契约核验",
                        digest="用于离线契约验证的合成摘要，不含真实发布。",
                        cover_hook="",
                        cover_subtitle="",
                        cover_art="",
                        highlights=[],
                    )
                    _expect(brief.get("schema") == graphic_brief.DELIVERY_BRIEF_SCHEMA,
                            stage, f"{pid}: brief schema={brief.get('schema')!r}")
                    _expect(brief.get("platform") == pid, stage,
                            f"{pid}: brief platform={brief.get('platform')!r}")
                    _expect(brief.get("publish_authorized", False) is False, stage,
                            f"{pid}: brief must not claim publish_authorized")
                    _expect(brief.get("production_ready", False) is False, stage,
                            f"{pid}: brief must not claim production_ready")
                    _expect(brief.get("creator_grill_required") is True, stage,
                            f"{pid}: new graphic brief must require creator grill")
                    validation = graphic_brief.validate_delivery_brief(
                        brief, pid, project_dir=project, root=ROOT,
                        check_writing_context=False,
                    )
                    _expect(validation.ok is True, stage,
                            f"{pid}: brief blockers={list(validation.blockers)[:4]}")

                    audit = platform_audit.audit_platform_compliance(
                        pid, "离线端到端图文契约核验", body
                    )
                    _expect(audit.get("ok") is True and not audit.get("blockers"),
                            stage, f"{pid}: audit blockers={audit.get('blockers')!r}")

                    adapter = multichannel.MultiChannelAdapter(pid)
                    draft = adapter.pack(package, {"account_slug": ACCOUNT})
                    result = adapter.validate(draft)
                    _expect(result.ok is True, stage,
                            f"{pid}: draft validation errors={list(result.errors)!r}")
                    handoff = adapter.prepare_handoff(draft)
                    _expect(handoff.get("schema") == multichannel.DELIVERY_SCHEMA,
                            stage, f"{pid}: handoff schema={handoff.get('schema')!r}")
                    _expect(handoff.get("publish_authorized") is False, stage,
                            f"{pid}: handoff publish_authorized must be false")
                    _expect(handoff.get("publish_mode") == "MANUAL_ONLY", stage,
                            f"{pid}: publish_mode={handoff.get('publish_mode')!r}")
                    _expect(handoff.get("publication_state") == "AWAITING_MANUAL_PUBLISH",
                            stage,
                            f"{pid}: publication_state={handoff.get('publication_state')!r}")
                    _expect(handoff.get("human_review") == "PENDING", stage,
                            f"{pid}: human_review={handoff.get('human_review')!r}")
                    if pid == "x":
                        _expect("COVER_REQUIRED" not in draft.blockers, stage,
                                "x: unexpected cover blocker")
                    else:
                        _expect("COVER_REQUIRED" in draft.blockers, stage,
                                f"{pid}: a package without images must surface COVER_REQUIRED")

                denied = dict(package, publish_authorized=True)
                try:
                    multichannel.MultiChannelAdapter("zhihu").pack(
                        denied, {"account_slug": ACCOUNT}
                    )
                except multichannel.AdapterError:
                    pass
                else:
                    raise AssertionError(
                        f"[{stage}] a package claiming publish_authorized must be refused"
                    )
            guard.assert_zero_network(stage)
    print("[ok] 3. seven graphic platforms build briefs, pass compliance audit and "
          "produce manual-only adapter handoffs")


@test
def test_video_m5_offline_preflight_fail_closed() -> None:
    stage = "video-m5-preflight"
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        with _network_guard(work) as guard:
            project = work / "video-m5"
            project.mkdir()
            with _stage(stage):
                blank = _next(guard, project, stage, track="video",
                              expected_stage="precopy-research")
                _expect(blank.get("track") == "video", stage,
                        f"track={blank.get('track')!r}")
                blank_check = _run_json(
                    guard,
                    ["scripts/make_content.py", "check", "--project", str(project)],
                    stage,
                    expect_rc=4,
                )
                _expect(blank_check.get("ok") is False, stage,
                        "blank video check must fail closed")
                _expect(blank_check.get("production_ready") is False
                        and blank_check.get("publish_authorized") is False,
                        stage, "blank video check must not authorize anything")

                _seed_approved_research_in_process(project, "VIDEO")
                _seed_confirmed_grill(project)
                (project / "script").mkdir(parents=True, exist_ok=True)
                (project / "script" / "master.md").write_text(
                    "# Master copy\n\nSynthetic video copy for offline contract checks.\n",
                    encoding="utf-8",
                )
                decision = copy_review.decide(
                    project,
                    status_value="APPROVED",
                    reviewer=REVIEWER,
                    opinion="Reviewed synthetic video copy",
                    reviewed_at=REVIEWED_AT,
                )
                _expect(decision.get("status") == "APPROVED", stage,
                        f"copy decision={decision!r}")

                ready = _next(guard, project, stage, track="video",
                              expected_stage="produce")
                _expect(
                    ready.get("missing_gates")
                    == ["produce", "qc", "human-review", "publish-backfill"],
                    stage, f"missing_gates={ready.get('missing_gates')}",
                )
                _expect(ready["checks"]["production"]["ok"] is False, stage,
                        "production must not be ok without receipts")
                _expect("make_content.py" in ready["next_command"], stage,
                        f"next_command={ready['next_command']!r}")

                blocked_check = _run_json(
                    guard,
                    ["scripts/make_content.py", "check", "--project", str(project)],
                    stage,
                    expect_rc=4,
                )
                _expect(blocked_check.get("schema") == "contentops.production-gate-check/v1",
                        stage, f"schema={blocked_check.get('schema')!r}")
                _expect(blocked_check.get("ok") is False, stage,
                        "make_content check must be ok=false without production intent")
                _expect(blocked_check.get("production_ready") is False
                        and blocked_check.get("publish_authorized") is False,
                        stage, "production gate check must not authorize production")
                _expect(
                    any(gate.get("ok") is False
                        for gate in blocked_check.get("gates") or []),
                    stage, f"gates={blocked_check.get('gates')!r}",
                )

                video = project / "final" / f"{project.name}.mp4"
                video.parent.mkdir(parents=True, exist_ok=True)
                video.write_bytes(b"\x00synthetic-mp4-bytes")
                receipts = project / "receipts"
                receipts.mkdir(parents=True, exist_ok=True)
                for name in ("produce-video.json", "qc-report.json", "human-review.json"):
                    (receipts / name).write_text("{}\n", encoding="utf-8")
                fake = _next(guard, project, stage, track="video",
                             expected_stage="produce")
                _expect(fake["checks"]["production"]["ok"] is False, stage,
                        "an empty produce receipt must not satisfy production")
                _expect(fake["checks"]["qc"]["ok"] is False, stage,
                        "an empty QC receipt must not satisfy QC")
                _expect(fake["checks"]["human_review"]["ok"] is False, stage,
                        "an empty human-review receipt must not satisfy review")
                _expect(fake.get("stage") not in {"publish-backfill", "ops-review"},
                        stage,
                        f"unapproved receipts advanced stage={fake.get('stage')!r}")
            guard.assert_zero_network(stage)
    print("[ok] 4. video M5 preflight fails closed on missing and unapproved receipts")


@test
def test_diagnostic_bundle_redacts_seeded_sentinel() -> None:
    stage = "diagnostic-bundle"
    sentinel = "sk-" + "Z" * 24
    with tempfile.TemporaryDirectory() as raw:
        work = Path(raw)
        with _network_guard(work) as guard:
            with _stage(stage):
                empty = _run_json(
                    guard, ["scripts/diagnostic_bundle.py", "--json"], stage
                )
                _expect(empty.get("schema") == "contentops.diagnostic-bundle/v1",
                        stage, f"schema={empty.get('schema')!r}")
                _expect(empty.get("mode") == "local_dry_run", stage,
                        f"mode={empty.get('mode')!r}")
                _expect(empty.get("read_only") is True
                        and empty.get("network_called") is False,
                        stage, "empty bundle must be read-only and offline")
                _expect(empty.get("outbound_sent") is False
                        and empty.get("webhook_enabled") is False,
                        stage, "empty bundle must never send outbound data")
                _expect((empty.get("redaction_summary") or {}).get("secrets_redacted") == 0,
                        stage, "empty bundle must report zero redactions")

                seeded = {
                    "health_summary": {
                        "status": "ok",
                        "checks_passed": 3,
                        "checks_failed": 0,
                        "notes": [f"seeded token {sentinel} must not survive"],
                    },
                    "gate_summary": {
                        "status": "pass",
                        "blockers": [f"seeded blocker {sentinel}"],
                        "warnings": [],
                        "notes": ["host path C:\\Users\\Synthetic\\secret.txt"],
                    },
                    "receipt_summaries": [{
                        "receipt_id": "rcpt-e2e",
                        "platform": "zhihu",
                        "account": ACCOUNT,
                        "action": "record",
                        "status": "PUBLISHED_RECORDED",
                        "summary": f"token {sentinel}",
                        "timestamp": REVIEWED_AT,
                        "api_key": "DUMMY_DISALLOWED_FIELD",
                    }],
                    "observations": [{
                        "step": "creator-journey",
                        "cost_usd": 0,
                        "cost_provenance": "measured",
                        "latency_ms": 5,
                        "latency_provenance": "measured",
                    }],
                }
                seeded_path = work / "diagnostic-input.json"
                seeded_path.write_text(
                    json.dumps(seeded, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                proc = _run(
                    guard,
                    ["scripts/diagnostic_bundle.py", "--input", str(seeded_path),
                     "--json"],
                    stage,
                )
                _expect(sentinel not in proc.stdout, stage,
                        "seeded secret sentinel leaked into the diagnostic bundle")
                bundle = json.loads(proc.stdout)
                serialized = json.dumps(bundle, ensure_ascii=False)
                _expect(sentinel not in serialized, stage,
                        "seeded secret sentinel leaked into bundle fields")
                _expect("<REDACTED>" in serialized, stage,
                        "redacted bundle must carry the <REDACTED> marker")
                _expect("<PRIVATE_ROOT>" in serialized, stage,
                        "host-local path must be replaced with <PRIVATE_ROOT>")
                redaction = bundle.get("redaction_summary") or {}
                _expect(redaction.get("secrets_redacted", 0) >= 3, stage,
                        f"secrets_redacted={redaction.get('secrets_redacted')}")
                _expect(redaction.get("paths_redacted", 0) >= 1, stage,
                        f"paths_redacted={redaction.get('paths_redacted')}")
                _expect(redaction.get("dropped_fields", 0) >= 1, stage,
                        f"dropped_fields={redaction.get('dropped_fields')}")
                _expect(bundle.get("network_called") is False
                        and bundle.get("outbound_sent") is False,
                        stage, "bundle generation must stay offline")
                _expect("DUMMY_DISALLOWED_FIELD" not in serialized, stage,
                        "a disallowed field value leaked into the bundle")

                strict = _run(
                    guard,
                    ["scripts/diagnostic_bundle.py", "--input", str(seeded_path),
                     "--strict", "--json"],
                    stage,
                    expect_rc=2,
                )
                _expect("SECRET_DETECTED_IN_DIAGNOSTIC_BUNDLE" in (strict.stderr or ""),
                        stage, f"strict refusal stderr={strict.stderr[:160]!r}")
                _expect(sentinel not in (strict.stdout + strict.stderr), stage,
                        "strict refusal must not echo the secret")
                _expect(strict.stdout.strip() == "", stage,
                        "strict refusal must not print a bundle")
            guard.assert_zero_network(stage)
    print("[ok] 5. diagnostic bundle redacts the seeded secret sentinel and "
          "--strict refuses it")


def main() -> int:
    from test_harness import run_suite

    return run_suite(TESTS, "e2e creator journey")


if __name__ == "__main__":
    sys.exit(main())
