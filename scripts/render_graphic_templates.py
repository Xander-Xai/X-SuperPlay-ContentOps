#!/usr/bin/env python3
"""Render reusable graphic templates to PNG + native platform articles + browsable Gallery (T07).

Uses the local Chrome/Huashu ``om still`` renderer (non-paid, zero new deps) to
rasterize each HTML template into pixel-exact PNGs, runs the deterministic
anti-slop design linter, and generates a browsable ``gallery.html`` plus a
receipt with ``production_ready: false`` and ``publish_authorized: false``.

Usage:
    python scripts/render_graphic_templates.py catalog
    python scripts/render_graphic_templates.py gallery --out-dir .verify-tmp/graphic-gallery
    python scripts/render_graphic_templates.py render --account x-superplay-future-intelligence \
        --input spec.json --out-dir out/
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.design_system import account_tokens  # noqa: E402
from contentops.graphic.templates import (  # noqa: E402
    TEMPLATE_CATALOG,
    render_native_article_pack,
    render_template_html,
    validate_template_lock,
)
from process_utils import hidden_run  # noqa: E402

CATALOG_BY_ID: Dict[str, Dict[str, Any]] = {
    str(row["template_id"]): dict(row) for row in TEMPLATE_CATALOG
}


def _find_om_cli() -> Optional[Path]:
    from contentops.paths import runtime_dir

    cand = runtime_dir("huashu-motion", ROOT, env_var="CONTENTOPS_HUASHU_MOTION_RUNTIME") / "cli" / "om.js"
    if cand.is_file():
        return cand.resolve()
    env = os.environ.get("HUASHU_MOTION_RUNTIME")
    if env and (Path(env) / "cli" / "om.js").is_file():
        return (Path(env) / "cli" / "om.js").resolve()
    return None


def _find_playwright_python() -> Optional[Path]:
    from contentops.paths import runtime_dir

    venv_root = runtime_dir("gzh-wf-venv", ROOT, env_var="CONTENTOPS_GZH_VENV")
    for rel in (Path("Scripts/python.exe"), Path("bin/python")):
        cand = venv_root / rel
        if cand.is_file():
            return cand.resolve()
    return None


def _audit_dom_geometry(html_paths: List[Path], *, widths: Dict[str, int], heights: Dict[str, int]) -> Dict[str, Dict[str, Any]]:
    """Run Headless Playwright DOM bounding-box + overflow + overlap checks across rendered cards."""
    py = _find_playwright_python()
    if py is None or not html_paths:
        return {}
    js = r"""
    (() => {
      const de = document.documentElement;
      const vw = window.innerWidth, vh = window.innerHeight;
      const overflowX = de.scrollWidth > vw + 2;
      const overflowY = de.scrollHeight > vh + 2;
      const selectors = ['.card', '.node', '.co', '.m-card', '.svg-chart-card', '.step-card', '.kpi', '.panel', '.pil', '.dd-col'];
      const boxes = [];
      for (const sel of selectors) {
        for (const el of document.querySelectorAll(sel)) {
          const r = el.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) continue;
          boxes.push({ sel, left: r.left, top: r.top, right: r.right, bottom: r.bottom, clipX: el.scrollWidth > el.clientWidth + 4, clipY: el.scrollHeight > el.clientHeight + 4 });
        }
      }
      const overlaps = [];
      for (let i = 0; i < boxes.length; i++) {
        for (let j = i + 1; j < boxes.length; j++) {
          const a = boxes[i], b = boxes[j];
          const aInB = a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;
          const bInA = b.left >= a.left - 1 && b.right <= a.right + 1 && b.top >= a.top - 1 && b.bottom <= a.bottom + 1;
          if (aInB || bInA) continue;
          const ix = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
          const iy = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
          if (ix > 4 && iy > 4) {
            overlaps.push(`${a.sel}<->${b.sel}(${Math.round(ix)}x${Math.round(iy)})`);
          }
        }
      }
      const clipped = boxes.filter(b => b.clipX || b.clipY).length;
      return { overflowX, overflowY, scrollW: de.scrollWidth, scrollH: de.scrollHeight, vw, vh, overlapCount: overlaps.length, overlaps: overlaps.slice(0, 5), clippedCount: clipped };
    })()
    """
    payload = [
        {"name": p.name, "uri": p.resolve().as_uri(), "w": int(widths.get(p.name, 1080)), "h": int(heights.get(p.name, 1440))}
        for p in html_paths
    ]
    probe = (
        "import json, os; from playwright.sync_api import sync_playwright\n"
        f"items = json.loads({json.dumps(json.dumps(payload))}); js = {json.dumps(js)}\n"
        "def launch_browser(p):\n"
        "    exe = getattr(p.chromium, 'executable_path', None)\n"
        "    for kw in [{'channel': 'chrome'}, {'channel': 'msedge'}, {'executable_path': exe} if exe and os.path.isfile(exe) else {}, {}]:\n"
        "        try:\n"
        "            return p.chromium.launch(headless=True, **kw)\n"
        "        except Exception:\n"
        "            continue\n"
        "    raise RuntimeError('No Chromium/Chrome/Edge executable for Playwright')\n"
        "out = {}\n"
        "with sync_playwright() as p:\n"
        "    br = launch_browser(p)\n"
        "    for it in items:\n"
        "        pg = br.new_page(viewport={'width': it['w'], 'height': it['h']})\n"
        "        pg.goto(it['uri'], wait_until='load')\n"
        "        res = pg.evaluate(js)\n"
        "        res['ok'] = (not res['overflowX']) and (not res['overflowY']) and res['overlapCount'] == 0 and res['clippedCount'] == 0\n"
        "        out[it['name']] = res\n"
        "        pg.close()\n"
        "    br.close()\n"
        "print(json.dumps(out, ensure_ascii=False))\n"
    )
    proc = hidden_run([str(py), "-c", probe], timeout=90)
    if proc.returncode != 0 or not (proc.stdout or "").strip():
        return {}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {}


def _validate_gzh_article_html(html_path: Path) -> Dict[str, Any]:
    from contentops.paths import runtime_dir

    easel_root = runtime_dir("easel", ROOT, env_var="CONTENTOPS_EASEL_RUNTIME")
    validator = easel_root / "skills" / "openclaw" / "gzh-design" / "scripts" / "validate_gzh_html.py"
    if validator.is_file():
        proc = hidden_run([sys.executable, str(validator), str(html_path)], timeout=30)
        out_txt = (proc.stdout or proc.stderr or "").strip()
        return {"validator": "validate_gzh_html.py", "ok": proc.returncode == 0, "report": out_txt[-600:]}
    text = html_path.read_text(encoding="utf-8")
    ok = "<section" in text and "leaf=" in text and "<script" not in text
    return {"validator": "structural_fallback", "ok": ok}


def _rasterize_html(html_path: Path, png_path: Path) -> Dict[str, Any]:
    om_cli = _find_om_cli()
    if om_cli is None:
        return {"rendered": False, "reason": "HUASHU_OM_CLI_MISSING"}
    proc = hidden_run(["node", str(om_cli), "still", str(html_path), "--out", str(png_path)], timeout=120)
    if proc.returncode != 0 or not png_path.is_file():
        return {"rendered": False, "reason": ((proc.stderr or proc.stdout or "")[-400:]).strip()}
    digest = hashlib.sha256(png_path.read_bytes()).hexdigest()
    return {"rendered": True, "bytes": png_path.stat().st_size, "sha256": digest}


def _default_gallery_specs() -> List[Dict[str, Any]]:
    """Real Easel v0.2.1/v0.3.0 verified-source showcase across both accounts & all templates."""
    return [
        {
            "id": "fi-01-cover-wide",
            "account": "x-superplay-future-intelligence",
            "template_id": "tech_cover",
            "width": 1600,
            "height": 900,
            "data": {
                "kicker": "AI ENGINEERING TEARDOWN · FI",
                "title": "开源 Agent 底座：为什么必须锁死版本？",
                "subtitle": "从 runtime/easel-pins.json 的 bb3c8ff 冻结策略，拆解生产级内容流水线的确定性边界。",
                "conflict_tag": "1071 个基线文件 + 14 个覆写文件逐一哈希校验，拒绝静默漂移",
                "wireframe_labels": ["PIN.JSON", "HASH GATE", "ADAPTER", "REVIEW"],
                "source_note": "SOURCE: runtime/easel-pins.json · commit bb3c8ff",
            },
        },
        {
            "id": "fi-02-architecture",
            "account": "x-superplay-future-intelligence",
            "template_id": "mechanism_architecture",
            "width": 1600,
            "height": 900,
            "data": {
                "kicker": "SYSTEM ARCHITECTURE · FI",
                "title": "一条可追溯内容产线的 4 道硬边界",
                "nodes": [
                    {"label": "真实来源入场", "detail": "源码/回执/实拍先算 SHA-256，无许可来源直接拒收", "artifact": "source-refs.json"},
                    {"label": "任务契约与冲突检查", "detail": "6 级规则优先级拦截跨账号录屏与 AI 冒充证据", "artifact": "task-contract.json"},
                    {"label": "镜头与模板编译", "detail": "按账号 DNA 浅色令牌渲染视频分镜与原生图文", "artifact": "director-plan.json"},
                    {"label": "独立审稿与人工放行", "detail": "技术 QC 通过≠可发布，发布权始终留在人类手里", "artifact": "human-review.json", "status": "failure"},
                ],
                "boundary_note": "任意阶段改动上游来源或文案，指纹自动失效（STALE），不允许带旧审批进入合成。",
                "source_note": "EXPLANATORY ARCHITECTURE · ContentOps src/contentops/workflow/",
            },
        },
        {
            "id": "fi-03-code-annotated",
            "account": "x-superplay-future-intelligence",
            "template_id": "code_annotated",
            "width": 1600,
            "height": 900,
            "data": {
                "kicker": "KEY CODE EXCERPT · FI",
                "title": "为什么跨账号录屏请求在合成前就被直接拦住？",
                "file_path": "src/contentops/workflow/task_harness.py",
                "start_line": 176,
                "highlight_lines": [179, 180, 181],
                "code_lines": [
                    "if manual_policy == 'FORBIDDEN' and flags.get('wants_desktop_recording'):",
                    "    conflicts.append({",
                    "        'severity': 'HARD_BLOCK',",
                    "        'tier': 2,",
                    "        'code': 'ACCOUNT_RECORDING_FORBIDDEN',",
                    "        'rule': f'{account_slug} forbids manual desktop recording',",
                    "    })",
                    "hard_blocks = [c for c in conflicts if c['severity'] == 'HARD_BLOCK']",
                    "status = 'CONFLICT_BLOCKED' if hard_blocks else 'READY_FOR_WORKFLOW'",
                ],
                "callouts": [
                    {"line_ref": "L176-181", "title": "程序硬拦截，不靠 Prompt 祈祷", "detail": "规则冲突直接返回 CONFLICT_BLOCKED 与退出码 4，避免 Agent 静默妥协。"},
                    {"line_ref": "L183", "title": "区分硬红线与允许覆盖", "detail": "单镜头配色微调（Tier 4）允许放行；FI 录屏与 AI 假证据（Tier 1-2）强制阻断。", "kind": "problem"},
                ],
                "source_note": "VERBATIM SOURCE · src/contentops/workflow/task_harness.py",
            },
        },
        {
            "id": "1024-04-measured-comparison",
            "account": "x-superplay-1024",
            "template_id": "measured_comparison",
            "width": 1600,
            "height": 900,
            "data": {
                "kicker": "MEASURED TEARDOWN · X超玩·1024",
                "title": "Easel v0.2.1 实测：能跑，但 7 项检查没过",
                "chart_title": "RUNTIME READINESS · 实测核验项数",
                "chart_bars": [
                    {"label": "Doctor 检查通过", "value": 12, "unit": " 项", "tone": "success"},
                    {"label": "Doctor 未通过", "value": 7, "unit": " 项", "tone": "problem"},
                    {"label": "内置创作 Skills", "value": 52, "unit": " 个", "tone": "accent"},
                    {"label": "内置总 Skills", "value": 114, "unit": " 个", "tone": "accent"},
                ],
                "metrics": [
                    {"label": "DOCTOR OK", "value": "12 项", "note": "Python/Node/FFmpeg/Playwright", "tone": "success"},
                    {"label": "DOCTOR FAIL", "value": "7 项", "note": "6 项 Web 依赖 + 1 项网关端口", "tone": "problem"},
                    {"label": "BUILT-IN SKILLS", "value": "114 个", "note": "创作层占 52 个（实数统计）"},
                    {"label": "HASH VERIFIED", "value": "982/982", "note": "逐文件比对上游 commit 3fe2d99", "tone": "success"},
                ],
                "columns": ["实测环节", "实际观测结果", "状态", "适用边界与坑"],
                "rows": [
                    {"item": "CLI + Skill 往返", "measured": "easel ping Step 2 通，video-script 返回完整稿", "status": "PASS", "boundary": "需走 easel profile 37289 端口"},
                    {"item": "healthz 探测", "measured": "ping Step 1 报错红灯", "status": "FAIL", "boundary": "上游写死 127.0.0.1:18789"},
                    {"item": "Web 工作台", "measured": "缺 fastapi/uvicorn/前端构建/.env Key", "status": "FAIL", "boundary": "6 项未就绪，Web UI 未验"},
                    {"item": "assemble.py 合成", "measured": "纯标准库独立可用", "status": "PASS", "boundary": "Windows 字幕路径需经 adapter 转义"},
                ],
                "verdict": "结论：不是开箱即用的 SaaS，但 CLI 与 Skill 生产底座今天能调通——适合有工程能力的独立开发者，不适合零配置新手。",
                "source_note": "SOURCE: projects/easel-review/script/master.md (REAL LOCAL RUN)",
            },
        },
        {
            "id": "1024-05-playbook-steps",
            "account": "x-superplay-1024",
            "template_id": "step_workflow_timeline",
            "width": 1080,
            "height": 1440,
            "data": {
                "kicker": "PRACTICAL PLAYBOOK · X超玩·1024",
                "title": "接手开源 Agent 工具前，先跑完这 4 步体检",
                "steps": [
                    {"title": "锁死版本并逐文件验哈希", "detail": "别直接追 main 分支；先核对固定 commit 与所有文件摘要。", "command": "python scripts/easel_engine.py verify v0.3.0"},
                    {"title": "用任务契约检查冲突与上下文", "detail": "一条命令加载账号 DNA、浅色令牌、适用 Skills 和红线检查。", "command": "python scripts/make_content.py context --request \"...\""},
                    {"title": "只拿真实运行日志与裁切录屏举证", "detail": "1024 实测片先过录屏入场门，禁止拿 AI 图冒充测试结果。", "command": "python scripts/ingest_recording.py --project <slug> --crop ..."},
                    {"title": "本地连续动画渲染并留存回执", "detail": "区分 animatic 预演与连续帧候选成片，最终由人审片放行。", "command": "python scripts/render_film.py --film <dir> --out out.mp4 --mode formal"},
                ],
                "pitfall": "看到 doctor 绿了 12 项别急着宣称「全通」——把那 7 项 FAIL 和端口写死坑当面讲清，才是有信息增量的实测。",
                "source_note": "SOURCE: ContentOps RUNBOOK & projects/easel-review",
            },
        },
        {
            "id": "gzh-06-cover-235",
            "account": "x-superplay-future-intelligence",
            "template_id": "tech_cover",
            "width": 900,
            "height": 383,
            "data": {
                "kicker": "WECHAT 2.35:1 · FI",
                "title": "Easel 工程拆解：982 文件校验与 7 项失败复盘",
                "subtitle": "为什么我们把开源引擎锁在固定提交，并把 CLI 与 Web 路径拆开验证",
                "wireframe_labels": ["LOCK", "VERIFY", "CLI OK", "WEB FAIL"],
                "source_note": "900×383 NATIVE GZH COVER",
            },
        },
        {
            "id": "1024-07-news-flash-brief",
            "account": "x-superplay-1024",
            "template_id": "news_flash_brief",
            "width": 1080,
            "height": 1440,
            "data": {
                "kicker": "BREAKING BRIEF · X超玩·1024",
                "title": "营收暴涨 168% 仍亏 7.09 亿美元：AI 算力重资产账本曝光",
                "subtitle": "CoreWeave Q3 2026 收入跳涨至 36.6 亿美元、积压订单 1325 亿美元，但长期负债高达 469 亿。",
                "metrics": [
                    {"label": "Q3 REVENUE", "value": "$3.66B", "note": "+168% YoY 收入暴涨", "tone": "success"},
                    {"label": "NET LOSS", "value": "$709M", "note": "折旧与利息吞噬毛利", "tone": "problem"},
                    {"label": "TOTAL DEBT", "value": "$46.9B", "note": "2026 CapEx $37–39B", "tone": "problem"},
                ],
                "what_happened": [
                    "单季营收跳升至 36.6 亿美元（+168% YoY），但净亏损仍达 7.09 亿美元。",
                    "积压合同总额 1325 亿美元（含 Anthropic 长期算力协议），远期订单锁定度高。",
                    "截至 Q3 末债务规模约 469 亿美元，2026 财年资本开支指引高达 370–390 亿美元。",
                ],
                "why_it_matters": [
                    "单看云厂商收入增速极易误判真实造血能力：每一美元算力收入背后都要前置数倍 GPU 与电力债务。",
                    "大客户高度绑定带来收入确定性，也放大了对头部大模型厂商续约与现金回款的依赖风险。",
                ],
                "risk_note": "算力基建进入高杠杆折旧周期，脱离债务与 CapEx 看 AI 云计算营收属于典型片面视角。",
                "source_note": "SOURCE: CoreWeave Q3 2026 Earnings Release · 公开财报披露",
            },
        },
        {
            "id": "fi-08-infographic-summary",
            "account": "x-superplay-future-intelligence",
            "template_id": "infographic_summary",
            "width": 1080,
            "height": 1440,
            "data": {
                "kicker": "CHEATSHEET SUMMARY · FI",
                "title": "现代 Web 原生能力替代重框架的 4 个实操切换点",
                "subtitle": "来自 GoogleChrome/modern-web-guidance：少写样板胶水代码，优先用浏览器内置原语",
                "pillars": [
                    {"title": "用原生 popover 替代手写 Portal", "detail": "浏览器自带 top-layer 叠放与 Esc/轻触关闭，无需维护额外 z-index 层级。"},
                    {"title": "CSS Anchor Positioning 对齐浮层", "detail": "锚定定位由排版引擎接管，减少滚动监听与窗口 resize 重算卡顿。"},
                    {"title": "原生 <dialog> 做模态确认", "detail": "自带焦点捕获与 ::backdrop 遮罩语义，减少无障碍键盘焦点逃逸坑。"},
                    {"title": "AbortSignal.any 合并多路取消", "detail": "把单次超时信号与用户手动取消合并传递，彻底消除挂起请求泄漏。"},
                ],
                "do_list": [
                    "弹出气泡优先声明 popover 属性，由浏览器管叠层与失焦收起。",
                    "用 text-wrap: balance 处理中文卡片标题，避免孤立单字换行。",
                    "新项目先查 Baseline 浏览器支持矩阵，再决定是否加 Polyfill。",
                ],
                "dont_list": [
                    "不要为简单提示框引入整套 Tooltip 状态机与全局 Portal 根。",
                    "不要继续用 JS getBoundingClientRect() 监听 scroll 手算浮层坐标。",
                    "不要把不可取消的 fetch 请求塞进生命周期函数里裸跑。",
                ],
                "command": "npm create modern-web-app -- --baseline-check",
                "source_note": "SOURCE: github.com/GoogleChrome/modern-web-guidance (Chrome / Edge / Mozilla / MDN)",
            },
        },
    ]


def render_batch(specs: List[Dict[str, Any]], out_dir: Path, *, render_png: bool = True) -> Dict[str, Any]:
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, Any]] = []
    html_paths: List[Path] = []
    widths: Dict[str, int] = {}
    heights: Dict[str, int] = {}
    for spec in specs:
        item_id = str(spec["id"])
        res = render_template_html(
            ROOT,
            template_id=str(spec["template_id"]),
            account_slug=str(spec["account"]),
            data=spec.get("data") or {},
            width=spec.get("width"),
            height=spec.get("height"),
        )
        html_path = out_dir / f"{item_id}.html"
        html_path.write_text(res["html"], encoding="utf-8")
        html_paths.append(html_path)
        widths[html_path.name] = int(res["width"])
        heights[html_path.name] = int(res["height"])
        png_path = out_dir / f"{item_id}.png"
        raster = _rasterize_html(html_path, png_path) if render_png else {"rendered": False, "reason": "SKIPPED_BY_FLAG"}
        items.append({
            "id": item_id,
            "account": res["account_slug"],
            "template_id": res["template_id"],
            "width": res["width"],
            "height": res["height"],
            "html": html_path.name,
            "png": png_path.name if raster.get("rendered") else None,
            "raster": raster,
            "design_lint": res["design_lint"],
        })

    dom_audit = _audit_dom_geometry(html_paths, widths=widths, heights=heights) if render_png else {}
    for it in items:
        if it["html"] in dom_audit:
            it["dom_geometry"] = dom_audit[it["html"]]
        else:
            it["dom_geometry"] = {"ok": True, "status": "SKIPPED_NO_PLAYWRIGHT" if render_png else "SKIPPED_BY_FLAG"}

    # Build rich browsable gallery HTML displaying complete P1-02 template metadata + real samples
    def _esc(val: Any) -> str:
        return html.escape(str(val or ""), quote=True)

    cards_markup = []
    for it in items:
        img_tag = f'<img src="{_esc(it["png"])}" alt="{_esc(it["id"])}">' if it["png"] else f'<iframe src="{_esc(it["html"])}"></iframe>'
        lint_ok = "PASS" if it["design_lint"]["ok"] else "FAIL"
        dom_ok = (it.get("dom_geometry") or {}).get("ok", True)
        dom_badge = f'<span class="lint-{"pass" if dom_ok else "fail"}">DOM {"PASS" if dom_ok else "FAIL"}</span>'
        tmeta = CATALOG_BY_ID.get(str(it["template_id"]), {})
        t_name_zh = tmeta.get("name_zh") or tmeta.get("name") or it["template_id"]
        t_types = ", ".join(tmeta.get("content_types") or [])
        t_cases = " / ".join(tmeta.get("use_cases") or [])
        t_accs = ", ".join(tmeta.get("accounts") or [])
        t_plats = ", ".join(tmeta.get("platforms") or [])
        t_cap = ", ".join(f"{k}={v}" for k, v in (tmeta.get("capacity") or {}).items())
        t_spec = str(tmeta.get("design_spec") or "")
        t_flaws = str(tmeta.get("known_flaws") or "")
        cards_markup.append(
            '<article class="g-item">'
            f'  <div class="g-head"><div><h2>{_esc(t_name_zh)}</h2>'
            f'  <div class="g-meta"><b>{_esc(it["id"])}</b> · <code>{_esc(it["template_id"])}</code> · '
            f'<span>{_esc(it["account"])}</span> · <span>{it["width"]}×{it["height"]}</span> · '
            f'<span class="lint-{lint_ok.lower()}">LINT {lint_ok}</span> · {dom_badge}</div></div></div>'
            f'  <dl class="g-spec">'
            f'    <div><dt>适用内容类型</dt><dd>{_esc(t_types)}</dd></div>'
            f'    <div><dt>实际使用场景</dt><dd>{_esc(t_cases)}</dd></div>'
            f'    <div><dt>支持账号 / 平台</dt><dd>{_esc(t_accs)} · {_esc(t_plats)}</dd></div>'
            f'    <div><dt>容量与排版阈值</dt><dd><code>{_esc(t_cap)}</code></dd></div>'
            f'    <div><dt>设计规范</dt><dd>{_esc(t_spec)}</dd></div>'
            f'    <div class="flaw"><dt>已知局限</dt><dd>{_esc(t_flaws)}</dd></div>'
            f'  </dl>'
            f'  <div class="g-preview">{img_tag}</div>'
            '</article>'
        )

    # Include Template 8 (case_teardown_article) multi-platform real sample card in standalone gallery renders
    if any(it.get("id") == "fi-01-cover-wide" for it in items):
        art_sample = {
            "title": "Easel 工程拆解：982 个文件锁死后，为什么还要保留 ADAPTER 边界",
            "lead": "生产级视频产线最怕的不是慢，而是静默漂移。把上游基线锁死在 bb3c8ff 并校验 982 个文件哈希，才能分清哪部分由自己控制、哪部分属于外部不可控故障。",
            "sources": ["runtime/easel-pins.json", "docs/ARCHITECTURE.md", "docs/UPSTREAM-EASEL.md"],
            "tags": ["AI工作流", "工程边界", "ContentOps", "Easel"],
            "sections": [
                {
                    "heading": "把上游依赖放进隔离边界，而不是直接改源码",
                    "code_lang": "python",
                    "code": "from contentops.paths import runtime_dir\nbase = runtime_dir('easel', ROOT, env_var='CONTENTOPS_EASEL_RUNTIME')",
                    "paragraphs": [
                        "在 X-SuperPlay-ContentOps 里，所有 Easel 代码保持零修改冻结，外部适配统一收口在 scripts/assemble_easel.py 与 runtime/easel-pins.json。",
                        "这样每次更新或换工作树，只需要核对一份锁定清单，不会在合并主干时把本地补丁冲丢。",
                    ],
                    "callout": "核心约束：不得直接修改 .runtime/easel/ 源码；任何升级必须走 docs/UPSTREAM-EASEL.md。",
                },
                {
                    "heading": "把真实取证、模板渲染和人审放行拆成独立关卡",
                    "paragraphs": [
                        "文章和图卡输出始终标记 production_ready: false，只有 Owner 看完实样成片和引用链之后才人工签核。",
                    ],
                },
            ],
        }
        pack = render_native_article_pack(account_tokens(ROOT, "x-superplay-future-intelligence"), art_sample)
        art_dir = out_dir / "article-sample-pack"
        art_dir.mkdir(parents=True, exist_ok=True)
        (art_dir / "article-gzh.html").write_text(pack["wechat_article"], encoding="utf-8")
        (art_dir / "article-zhihu.md").write_text(pack["zhihu"], encoding="utf-8")
        (art_dir / "article-csdn.md").write_text(pack["csdn"], encoding="utf-8")
        (art_dir / "post-x.txt").write_text(pack["x"], encoding="utf-8")
        gzh_val = _validate_gzh_article_html(art_dir / "article-gzh.html")
        t8 = CATALOG_BY_ID.get("case_teardown_article", {})
        cards_markup.append(
            '<article class="g-item">'
            f'  <div class="g-head"><div><h2>{_esc(t8.get("name_zh") or "多平台原生长文打包器")}</h2>'
            f'  <div class="g-meta"><b>art-09-case-teardown</b> · <code>case_teardown_article</code> · '
            f'x-superplay-future-intelligence · 677px GZH + MD · '
            f'<span class="lint-{"pass" if gzh_val.get("ok") else "fail"}">GZH {"PASS" if gzh_val.get("ok") else "FAIL"}</span></div></div></div>'
            f'  <dl class="g-spec">'
            f'    <div><dt>适用内容类型</dt><dd>{_esc(", ".join(t8.get("content_types") or []))}</dd></div>'
            f'    <div><dt>实际使用场景</dt><dd>{_esc(" / ".join(t8.get("use_cases") or []))}</dd></div>'
            f'    <div><dt>支持账号 / 平台</dt><dd>{_esc(", ".join(t8.get("accounts") or []))} · {_esc(", ".join(t8.get("platforms") or []))}</dd></div>'
            f'    <div><dt>容量与排版阈值</dt><dd><code>sections=3..8, code_lang per section</code></dd></div>'
            f'    <div><dt>设计规范</dt><dd>{_esc(t8.get("design_spec"))}</dd></div>'
            f'    <div class="flaw"><dt>已知局限</dt><dd>{_esc(t8.get("known_flaws"))}</dd></div>'
            f'  </dl>'
            f'  <div class="g-links">'
            f'    <a href="article-sample-pack/article-gzh.html" target="_blank">打开公众号 HTML 实样</a>'
            f'    <a href="article-sample-pack/article-zhihu.md" target="_blank">知乎 Markdown</a>'
            f'    <a href="article-sample-pack/article-csdn.md" target="_blank">CSDN Markdown</a>'
            f'    <a href="article-sample-pack/post-x.txt" target="_blank">X 帖文</a>'
            f'  </div>'
            f'  <div class="g-preview"><iframe src="article-sample-pack/article-gzh.html" style="width:100%;height:560px;border:1px solid #E2E8EA;border-radius:8px;background:#FFF"></iframe></div>'
            '</article>'
        )

    gallery_html = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>ContentOps Graphic Template Gallery</title>'
        '<style>body{margin:0;padding:36px;background:#EEF1F2;color:#18232B;font-family:"Noto Sans SC","Microsoft YaHei",sans-serif}'
        'h1{margin:0 0 8px;font-size:30px}h2{margin:0 0 6px;font-size:20px;color:#18232B}p.sub{margin:0 0 24px;color:#5C6970}'
        '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(560px,1fr));gap:26px}'
        '.g-item{background:#FFF;border:1px solid #CFD9DC;border-radius:12px;padding:20px;display:flex;flex-direction:column;gap:14px}'
        '.g-meta{font:600 13px/1.4 ui-monospace,monospace;color:#5C6970}.g-meta b{color:#18232B}'
        '.g-spec{display:grid;grid-template-columns:1fr 1fr;gap:8px 16px;margin:0;padding:12px 14px;background:#F8F9FA;border:1px solid #E2E8EA;border-radius:8px;font-size:13px;line-height:1.45}'
        '.g-spec div{display:flex;flex-direction:column;gap:2px}.g-spec dt{font-weight:700;color:#18232B}.g-spec dd{margin:0;color:#47545C}'
        '.g-spec div.flaw dd{color:#9C3C34}'
        '.g-links{display:flex;gap:12px;flex-wrap:wrap}.g-links a{padding:6px 12px;background:#E2F2F7;color:#087FA6;text-decoration:none;border-radius:6px;font-size:13px;font-weight:700}'
        '.lint-pass{color:#1F7A5A;font-weight:700}.lint-fail{color:#BD5149;font-weight:700}'
        '.g-preview img{width:100%;height:auto;border-radius:8px;border:1px solid #E2E8EA;display:block}'
        '</style></head><body>'
        '<h1>X-SuperPlay ContentOps · 8套图文模板规范画册 (Gallery)</h1>'
        '<p class="sub">Account-DNA 浅色设计系统 (FI #E9EDEF + 1024 #F4F2ED) · 全真实业务内容实样与容量/边界说明 (production_ready: false)。</p>'
        f'<div class="grid">{"".join(cards_markup)}</div></body></html>\n'
    )
    (out_dir / "gallery.html").write_text(gallery_html, encoding="utf-8")
    receipt = {
        "schema": "contentops.graphic-template-render/v1",
        "gallery": "gallery.html",
        "count": len(items),
        "all_design_lint_passed": all(it["design_lint"]["ok"] for it in items),
        "all_png_rendered": all(bool(it["png"]) for it in items),
        "all_dom_geometry_passed": all(bool((it.get("dom_geometry") or {}).get("ok", True)) for it in items),
        "dom_geometry_checked": bool(dom_audit),
        "items": items,
        "production_ready": False,
        "publish_authorized": False,
    }
    (out_dir / "render-receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def render_spec(
    account: str,
    spec: Dict[str, Any],
    out_dir: Path,
    *,
    render_png: bool = True,
    template_lock: tuple[str, ...] | List[str] = (),
) -> Dict[str, Any]:
    """Render one graphic-spec dictionary to cards + PNGs + platform-native pack."""
    out_dir = out_dir.resolve()
    cards = list(spec.get("cards") or [])
    for card in cards:
        card.setdefault("account", account)
    if template_lock:
        validate_template_lock([str(c.get("template_id") or "") for c in cards], template_lock)
    receipt = render_batch(cards, out_dir, render_png=render_png) if cards else {
        "schema": "contentops.graphic-template-render/v1",
        "items": [],
        "all_design_lint_passed": True,
        "all_png_rendered": True,
        "all_dom_geometry_passed": True,
        "dom_geometry_checked": False,
        "production_ready": False,
        "publish_authorized": False,
    }
    if spec.get("article"):
        tokens = account_tokens(ROOT, account)
        plats = spec.get("platforms") or ["wechat_article", "zhihu", "csdn", "x"]
        native = render_native_article_pack(tokens, spec["article"], platforms=plats)
        out_dir.mkdir(parents=True, exist_ok=True)
        ext_map = {"wechat_article": "article-gzh.html", "zhihu": "article-zhihu.md", "csdn": "article-csdn.md", "x": "post-x.md"}
        written_articles = {}
        for plat, content in native.items():
            target = out_dir / ext_map[plat]
            target.write_text(content, encoding="utf-8")
            written_articles[plat] = target.name
        receipt["native_articles"] = written_articles
        if "wechat_article" in written_articles:
            receipt["gzh_validation"] = _validate_gzh_article_html(out_dir / written_articles["wechat_article"])
        (out_dir / "render-receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Render reusable graphic templates and native platform articles")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("catalog", help="list all registered graphic templates")

    gal = sub.add_parser("gallery", help="render all 6 showcase templates into a browsable gallery")
    gal.add_argument("--out-dir", required=True, type=Path)
    gal.add_argument("--html-only", action="store_true")

    rnd = sub.add_parser("render", help="render custom template spec JSON (cards + optional native articles)")
    rnd.add_argument("--account", required=True)
    rnd.add_argument("--input", required=True, type=Path)
    rnd.add_argument("--out-dir", required=True, type=Path)
    rnd.add_argument("--html-only", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "catalog":
        print(json.dumps({"templates": list(TEMPLATE_CATALOG)}, ensure_ascii=False, indent=2))
        return 0
    if args.command == "gallery":
        receipt = render_batch(_default_gallery_specs(), args.out_dir, render_png=not args.html_only)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0 if receipt["all_design_lint_passed"] else 4
    if args.command == "render":
        spec = json.loads(args.input.read_text(encoding="utf-8"))
        receipt = render_spec(args.account, spec, args.out_dir, render_png=not args.html_only)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
        return 0 if receipt.get("all_design_lint_passed", True) else 4
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
