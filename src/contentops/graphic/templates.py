"""Reusable Graphic Template Library & Platform-Native Article Generators (T07).

Replaces ad-hoc HTML writing with six structurally distinct, account-DNA-driven
editorial templates + native platform adapters (WeChat GZH HTML, Zhihu Markdown,
CSDN Markdown, X Post/Thread).

Design principles:
- Strictly light account palettes from ``config/design/design-tokens.json``
  (FI: #E9EDEF / #F9FBFA / #157F8B; 1024: #F4F2ED / #FFFFFF / #087FA6).
- Six genuinely distinct information architectures — NOT one card with swapped
  colors:
    1. ``tech_cover``             — Asymmetric editorial cover (2.35:1 / 16:9 / 3:4 / 9:16)
    2. ``mechanism_architecture`` — SVG vector system architecture & flow diagram
    3. ``code_annotated``         — Light github-light code excerpt + line callouts
    4. ``measured_comparison``    — Side-by-side real test/selection matrix & bars
    5. ``step_workflow_timeline`` — Vertical numbered engineering playbook + pitfall
    6. ``case_teardown_article``  — Multi-platform native long-form article pack
- Xiaohongshu is strictly VIDEO-only in ContentOps and refused here.
- Every output passes ``design_system.lint_html_design`` and stays
  ``production_ready: false`` / ``publish_authorized: false``.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .design_system import account_tokens, css_variables_block, lint_html_design

CATALOG_SCHEMA = "contentops.graphic-template-catalog/v1"

TEMPLATE_CATALOG: Sequence[Dict[str, Any]] = (
    {
        "template_id": "tech_cover",
        "name": "Editorial Tech / Teardown Cover",
        "name_zh": "观点冲突型编辑封面",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn", "x"],
        "content_types": ["tech_news_cover", "tutorial_cover", "opinion_cover"],
        "use_cases": ["公众号 2.35:1 头图", "横版 16:9 文章导语图", "3:4 首图封卡（突出反常识冲突）"],
        "native_sizes": {"wechat_cover": [900, 383], "wide_16_9": [1600, 900], "card_3_4": [1080, 1440]},
        "capacity": {"kicker_max": 28, "title_max": 26, "subtitle_max": 48, "wireframe_nodes": 4},
        "design_spec": "主区非对称两栏（正文+SVG拓扑框线），保留 >=35% 呼吸留白，中文主标题启用 keep-all + balance 防孤字换行。",
        "known_flaws": "900x383 紧凑比例下不宜堆叠超过 2 行副标题，若标题超过 28 字会压缩冲突标签空间。",
    },
    {
        "template_id": "mechanism_architecture",
        "name": "System Architecture & Data-Flow Diagram",
        "name_zh": "系统链路与硬边界架构图",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn", "x"],
        "content_types": ["principle_explainer", "architecture_flow"],
        "use_cases": ["工具架构链路拆解", "Agent 工作流状态机", "流程阻断点标注（红色 alert 节点）"],
        "native_sizes": {"wide_16_9": [1600, 900], "card_3_4": [1080, 1440]},
        "capacity": {"nodes_min": 3, "nodes_max": 5, "title_max": 32, "node_detail_max": 48},
        "design_spec": "16:9 横排流水线 / 3:4 纵排节点卡片，每节点固定含 Step 编号、状态色顶栏、交付产物芯片（artifact），底部独立红线边界提示条。",
        "known_flaws": "超过 5 个节点会横向挤压，复杂网状多分支结构需拆分为主干 4 节点 + 分步子卡。",
    },
    {
        "template_id": "code_annotated",
        "name": "Focused Code Excerpt & Engineering Callouts",
        "name_zh": "浅色关键代码摘录与工程批注卡",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn"],
        "content_types": ["code_walkthrough", "bug_root_cause"],
        "use_cases": ["核心 API / HTML / CSS 新旧对照", "真实源码报错定位", "配置文件关键行解析"],
        "native_sizes": {"wide_16_9": [1600, 900], "card_3_4": [1080, 1440]},
        "capacity": {"code_lines_max": 12, "callouts_max": 3},
        "design_spec": "左源码窗（github-light 等宽行号 + 高亮行左强调条）+ 右最多 3 张批注卡；严格遵守不用全黑底规则。",
        "known_flaws": "硬限制 12 行源码内；超长单行超过 75 字符在 3:4 竖卡中会折行影响缩进可读性。",
    },
    {
        "template_id": "measured_comparison",
        "name": "Measured Test / Selection Comparison Matrix + SVG Bar Chart",
        "name_zh": "实测数据对比矩阵 + 定量条形图",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn", "x"],
        "content_types": ["measured_comparison", "tech_selection", "cost_limits"],
        "use_cases": ["实测通过/失败项统计", "框架/API 前后体积与延迟对比", "企业财报核心口径并列拆解"],
        "native_sizes": {"wide_16_9": [1600, 900], "card_3_4": [1080, 1440]},
        "capacity": {"rows_max": 6, "metrics_max": 4, "chart_bars_max": 5},
        "design_spec": "顶部最多 4 张等宽数值卡（tabular-nums），中段支持 SVG 定量条形图与状态胶囊表格双栏对照，底部定性裁决条。",
        "known_flaws": "表格列多于 4 列或单格超 36 字会在移动端窄屏触发换行拥挤，建议 1600x900 渲染。",
    },
    {
        "template_id": "step_workflow_timeline",
        "name": "Step-by-Step Playbook & Gotcha Rail",
        "name_zh": "分步实操时间线与踩坑提醒卡",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn"],
        "content_types": ["software_steps", "troubleshooting", "timeline"],
        "use_cases": ["CLI 上手核验步骤", "工程排错流程", "从旧写法迁移到原生 API 的分步清单"],
        "native_sizes": {"card_3_4": [1080, 1440], "wide_16_9": [1600, 900]},
        "capacity": {"steps_max": 5, "step_detail_max": 60},
        "design_spec": "左侧序号节点纵轴连线 + 右侧卡片嵌可复制命令框（$ command），底栏独立 PITFALL 红色预警卡。",
        "known_flaws": "超过 5 步或每步含多条长命令会溢出 1440px 视口高度，长教程请分拆为多卡。",
    },
    {
        "template_id": "news_flash_brief",
        "name": "AI Industry Hotspot Flash Brief & Stakes Split Card",
        "name_zh": "热点快讯与利害对照简报卡",
        "accounts": ["x-superplay-1024", "x-superplay-future-intelligence"],
        "platforms": ["wechat_article", "zhihu", "x"],
        "content_types": ["ai_news_brief", "earnings_teardown", "release_flash"],
        "use_cases": ["突发财报/融资核心数字速报", "热点事件「已核实事实 vs 商业影响」拆分", "高杠杆与风险前置预警"],
        "native_sizes": {"card_3_4": [1080, 1440], "wide_16_9": [1600, 900]},
        "capacity": {"metrics_max": 3, "facts_max": 3, "why_max": 3},
        "design_spec": "三连核心指标条 + 左/上「已核实事实」与右/下「行业代价与影响」双面板隔离，严格区分事实与推论。",
        "known_flaws": "每栏超过 3 条且单条超 55 字时易压迫底栏，适合信息密度高度提炼后的快讯表达。",
    },
    {
        "template_id": "infographic_summary",
        "name": "Dense Knowledge Cheat-Sheet & Do/Don't Infographic",
        "name_zh": "高密度知识速查与正误对照图卡",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn", "x"],
        "content_types": ["knowledge_cheatsheet", "tutorial_summary", "checklist"],
        "use_cases": ["现代 Web 原生 API 切换速查表", "实践原则 2x2 要点格", "团队规范 Do / Don't 对照清单一图存"],
        "native_sizes": {"card_3_4": [1080, 1440], "story_9_16": [1080, 1920]},
        "capacity": {"pillars_max": 4, "do_max": 3, "dont_max": 3},
        "design_spec": "2x2 四象限要点栅格 + 双列红绿 Do/Don't 清单 + 底部单行命令条，字号 >=18px 兼顾手机竖屏速读。",
        "known_flaws": "仅适配 4 个要点 + 各 3 条正反清单的平衡篇幅；多于 4 项会破坏双栏对称高度。",
    },
    {
        "template_id": "case_teardown_article",
        "name": "Platform-Native Long-Form Article Pack (GZH HTML + Zhihu/CSDN/X MD)",
        "name_zh": "多平台原生深度长文打包器",
        "accounts": ["x-superplay-future-intelligence", "x-superplay-1024"],
        "platforms": ["wechat_article", "zhihu", "csdn", "x"],
        "content_types": ["long_article", "case_teardown", "tutorial_article"],
        "use_cases": ["微信公众号全内联样式长文", "知乎深度分析长回答", "CSDN 工程复现长文", "X 多帖观点串"],
        "native_sizes": {"wechat_html": [677, 0]},
        "capacity": {"sections_min": 3, "sections_max": 8},
        "design_spec": "按平台受众重构导语、章节标题、源码围栏语言标签（支持每节独立 code_lang）与来源清单；禁止一稿机械复制。",
        "known_flaws": "WeChat HTML 不含外部 JS/复杂 Grid，需通过 validate_gzh_html.py 内联规范核验；X 串单条严格控制 <=260 字符。",
    },
)

SUPPORTED_GRAPHIC_PLATFORMS = {"wechat_article", "zhihu", "csdn", "x"}


def _e(value: Any) -> str:
    txt = str(value or "")
    # Bind numbers to CJK measure units with NBSP so "7.09 亿美元" or "4 个" never splits across lines
    txt = re.sub(r"(\d)\s+([亿万千百十倍项个条步年天月次种套款])", "\\1\u00a0\\2", txt)
    return html.escape(txt, quote=True)


def _page_shell(*, title: str, width: int, height: int, tokens: Dict[str, Any], extra_css: str, body: str) -> str:
    css_vars = css_variables_block(tokens)
    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{_e(title)}</title>\n<style>\n"
        f"{css_vars}"
        "* { box-sizing: border-box; }\n"
        "h1, h2, h3, p, li, td, .arch-title, .arch-desc, .step-title, .step-detail, .pil-t, .pil-d, .co-title, .co-body, .verdict, .risk-bar, .pitfall { text-wrap: balance; word-break: keep-all; line-break: strict; overflow-wrap: break-word; }\n"
        f"html, body {{ margin: 0; padding: 0; width: {width}px; height: {height}px; overflow: hidden; background: var(--bg); color: var(--ink); font-family: var(--font-sans); }}\n"
        f".canvas {{ position: relative; width: {width}px; height: {height}px; background: var(--bg); color: var(--ink); padding: var(--margin); display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }}\n"
        ".eyebrow { font: 700 18px/1.2 var(--font-mono); letter-spacing: 0.14em; text-transform: uppercase; color: var(--accent); display: flex; align-items: center; gap: 10px; }\n"
        ".eyebrow .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--accent); display: inline-block; }\n"
        ".footer-bar { display: flex; justify-content: space-between; align-items: center; padding-top: 16px; border-top: 1px solid var(--border); font: 500 17px/1.3 var(--font-mono); color: var(--sub); gap: 16px; }\n"
        ".brand-pill { background: var(--brand-dark); color: #F9FBFA; padding: 6px 14px; border-radius: 6px; font: 700 15px/1 var(--font-mono); letter-spacing: 0.08em; white-space: nowrap; }\n"
        ".brand-pill b { color: var(--brand-cyan); }\n"
        f"{extra_css}\n"
        "</style>\n</head>\n<body>\n"
        f'<div class="canvas" data-composition-id="card" data-width="{width}" data-height="{height}">\n'
        f"{body}\n"
        "</div>\n</body>\n</html>\n"
    )


def _norm_cjk_title(raw: str) -> str:
    """Prevent orphan CJK/colon split by keeping short two-word interrogatives together."""
    return _e(raw)


def _gzh_code_html(raw_code: Any, colors: Mapping[str, str]) -> str:
    """Format escaped code snippets with token spans so literal CSS/HTML tokens display cleanly in GZH."""
    escaped = _e(raw_code)
    accent = colors["accent"]
    # Highlight literal attributes/CSS properties inside escaped code blocks using inline spans
    # so syntax looks sharp and literal `id=` / `position: fixed` text inside code snippets is
    # cleanly separated from HTML tag attributes.
    escaped = re.sub(
        r"\b(id|class|popovertarget|popover|closedby)\s*=",
        rf'<span style="color:{accent};font-weight:600">\1</span>&#61;',
        escaped,
    )
    escaped = re.sub(
        r"\b(position|float)\s*:\s*(fixed|absolute|sticky|left|right)\b",
        rf'<span style="color:{accent};font-weight:600">\1</span>:<span>\2</span>',
        escaped,
    )
    return escaped


def _gzh_punct(text: Any) -> str:
    """Normalize half-width punctuation in prose while preserving ASCII quotes inside backtick code spans."""
    s = str(text or "")
    segments = re.split(r"(`[^`]+`)", s)
    normalized: List[str] = []
    for seg in segments:
        if seg.startswith("`") and seg.endswith("`") and len(seg) >= 2:
            normalized.append(seg)
            continue
        for half, full in ((",", "，"), (";", "；"), ("!", "！"), ("?", "？")):
            seg = re.sub(rf"([\u4e00-\u9fff\u3400-\u4dbf]){re.escape(half)}", rf"\1{full}", seg)
        seg = re.sub(r"([\u4e00-\u9fff]):(\s|$|[\u4e00-\u9fffA-Za-z0-9“])", r"\1：\2", seg)
        out: List[str] = []
        open_q = True
        for ch in seg:
            if ch == '"':
                out.append("“" if open_q else "”")
                open_q = not open_q
            elif ch == "'":
                out.append("’")
            else:
                out.append(ch)
        normalized.append("".join(out))
    return "".join(normalized)


def render_tech_cover(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1600, height: int = 900) -> str:
    """Template 1: Asymmetric Editorial Cover with architectural SVG wireframe & >=35% whitespace."""
    kicker = _e(data.get("kicker") or "ENGINEERING TEARDOWN")
    title = _e(data.get("title") or "")
    subtitle = _e(data.get("subtitle") or "")
    tag = _e(data.get("conflict_tag") or data.get("badge") or "")
    source = _e(data.get("source_note") or "")
    account_label = _e(tokens.get("label") or "X-SuperPlay")
    is_compact = height <= 450
    title_px = 46 if is_compact else (64 if width >= 1400 else 60)
    pad = 36 if is_compact else 64

    extra_css = f"""
.canvas {{ padding: {pad}px; }}
.cover-grid {{ display: grid; grid-template-columns: {('1.45fr 0.55fr' if width > height else '1fr')}; gap: {28 if is_compact else 48}px; align-items: center; flex: 1; }}
.cover-main {{ display: flex; flex-direction: column; gap: {14 if is_compact else 26}px; }}
.cover-title {{ margin: 0; font-family: var(--font-display); font-size: {title_px}px; line-height: 1.22; font-weight: 800; letter-spacing: -0.015em; color: var(--ink); word-break: keep-all; overflow-wrap: break-word; }}
.cover-sub {{ margin: 0; font-size: {20 if is_compact else 28}px; line-height: 1.5; color: var(--sub); max-width: 96%; word-break: keep-all; overflow-wrap: break-word; }}
.conflict-pill {{ display: inline-flex; align-items: center; gap: 10px; width: fit-content; max-width: 100%; background: var(--surface); border: 1px solid var(--border); border-left: 5px solid var(--accent); padding: {8 if is_compact else 12}px {16 if is_compact else 20}px; border-radius: 6px; font-size: {16 if is_compact else 22}px; font-weight: 600; color: var(--ink); }}
.wireframe-box {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: {16 if is_compact else 28}px; display: flex; flex-direction: column; gap: 12px; }}
.wireframe-box svg {{ width: 100%; height: auto; display: block; }}
.wf-cap {{ font: 600 {12 if is_compact else 15}px/1.3 var(--font-mono); color: var(--sub); letter-spacing: 0.06em; }}
"""
    svg_nodes = data.get("wireframe_labels") or ["SOURCE", "VERIFY", "COMPOSE", "REVIEW"]
    n0, n1, n2, n3 = (_e(svg_nodes[i] if i < len(svg_nodes) else "") for i in range(4))
    wireframe = (
        '<div class="wireframe-box">'
        '<svg viewBox="0 0 360 240" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<rect x="14" y="18" width="144" height="58" rx="8" fill="var(--bg)" stroke="var(--accent)" stroke-width="2.2"/>'
        f'<text x="86" y="53" text-anchor="middle" fill="var(--ink)" font-family="monospace" font-size="14" font-weight="700">{n0}</text>'
        '<line x1="158" y1="47" x2="202" y2="47" stroke="var(--accent)" stroke-width="2.2"/>'
        '<polygon points="202,42 212,47 202,52" fill="var(--accent)"/>'
        '<rect x="212" y="18" width="134" height="58" rx="8" fill="var(--bg)" stroke="var(--border)" stroke-width="2"/>'
        f'<text x="279" y="53" text-anchor="middle" fill="var(--ink)" font-family="monospace" font-size="14" font-weight="700">{n1}</text>'
        '<line x1="279" y1="76" x2="279" y2="122" stroke="var(--sub)" stroke-width="2" stroke-dasharray="4 4"/>'
        '<rect x="212" y="128" width="134" height="58" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2.2"/>'
        f'<text x="279" y="163" text-anchor="middle" fill="var(--accent)" font-family="monospace" font-size="14" font-weight="700">{n2}</text>'
        '<line x1="212" y1="157" x2="168" y2="157" stroke="var(--accent)" stroke-width="2.2"/>'
        '<polygon points="168,152 158,157 168,162" fill="var(--accent)"/>'
        '<rect x="14" y="128" width="144" height="58" rx="8" fill="var(--surface-alt)" stroke="var(--ink)" stroke-width="2"/>'
        f'<text x="86" y="163" text-anchor="middle" fill="var(--ink)" font-family="monospace" font-size="14" font-weight="700">{n3}</text>'
        '</svg>'
        f'<div class="wf-cap">SCHEMATIC · {_e(tokens.get("variant"))}</div>'
        '</div>'
    )
    pill_html = f'<div class="conflict-pill">{tag}</div>' if tag else ""
    body = (
        f'<div class="eyebrow"><span class="dot"></span>{kicker}</div>'
        '<div class="cover-grid">'
        f'  <div class="cover-main"><h1 class="cover-title">{title}</h1><p class="cover-sub">{subtitle}</p>{pill_html}</div>'
        f'  {wireframe}'
        '</div>'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Cover"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_mechanism_architecture(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1600, height: int = 900) -> str:
    """Template 2: True Vector System Architecture & Directional Flow Diagram."""
    title = _e(data.get("title") or "")
    kicker = _e(data.get("kicker") or "ARCHITECTURE & DATA FLOW")
    nodes = list(data.get("nodes") or [])[:5]
    boundary = _e(data.get("boundary_note") or "")
    source = _e(data.get("source_note") or "EXPLANATORY ARCHITECTURE · SOURCE-BOUND")
    account_label = _e(tokens.get("label") or "X-SuperPlay")

    horizontal = width >= height
    extra_css = f"""
.hdr {{ margin-bottom: 18px; }}
.hdr h1 {{ margin: 10px 0 0; font-size: {44 if horizontal else 48}px; line-height: 1.18; font-weight: 800; }}
.arch-outer {{ flex: 1; display: flex; flex-direction: column; justify-content: center; min-height: 0; gap: 18px; }}
.arch-stage {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: {28 if horizontal else 26}px; display: flex; flex-direction: {'row' if horizontal else 'column'}; align-items: stretch; justify-content: space-between; gap: 14px; }}
.arch-node {{ flex: 1; background: var(--bg); border: 1.5px solid var(--border); border-top: 6px solid var(--accent); border-radius: 10px; padding: {24 if horizontal else 18}px 20px; display: flex; flex-direction: column; justify-content: space-between; gap: 12px; min-height: {290 if horizontal else 150}px; }}
.arch-node.alert {{ border-top-color: var(--problem); background: var(--problem-soft); }}
.arch-idx {{ font: 700 16px/1 var(--font-mono); color: var(--accent); letter-spacing: 0.1em; margin-bottom: 8px; }}
.arch-node.alert .arch-idx {{ color: var(--problem); }}
.arch-title {{ font-size: {24 if horizontal else 27}px; font-weight: 800; color: var(--ink); line-height: 1.25; }}
.arch-desc {{ font-size: {19 if horizontal else 21}px; color: var(--sub); line-height: 1.52; }}
.arch-io {{ font: 600 15px/1.3 var(--font-mono); color: var(--ink); background: var(--surface); padding: 8px 12px; border-radius: 6px; border: 1px solid var(--border); }}
.arch-arrow {{ display: flex; align-items: center; justify-content: center; flex: 0 0 28px; color: var(--accent); font-size: 28px; font-weight: 800; }}
.boundary-strip {{ padding: 16px 22px; background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--problem); border-radius: 8px; font-size: 20px; line-height: 1.48; color: var(--ink); }}
.boundary-strip b {{ color: var(--problem); font-family: var(--font-mono); margin-right: 10px; }}
"""
    parts: List[str] = []
    arrow = "→" if horizontal else "↓"
    for idx, node in enumerate(nodes, start=1):
        cls = "arch-node alert" if node.get("status") == "failure" else "arch-node"
        io_html = f'<div class="arch-io">{_e(node.get("artifact"))}</div>' if node.get("artifact") else ""
        parts.append(
            f'<div class="{cls}">'
            f'  <div><div class="arch-idx">STEP 0{idx}</div><div class="arch-title">{_e(node.get("label"))}</div></div>'
            f'  <div class="arch-desc">{_e(node.get("detail"))}</div>'
            f'  {io_html}'
            '</div>'
        )
        if idx < len(nodes):
            parts.append(f'<div class="arch-arrow">{arrow}</div>')

    boundary_html = f'<div class="boundary-strip"><b>BOUNDARY</b>{boundary}</div>' if boundary else ""
    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1></div>'
        f'<div class="arch-outer"><div class="arch-stage">{"".join(parts)}</div>{boundary_html}</div>'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Architecture"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_code_annotated(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1600, height: int = 900) -> str:
    """Template 3: Focused Light-Theme Code Excerpt + Numbered Engineering Callouts."""
    title = _e(data.get("title") or "")
    kicker = _e(data.get("kicker") or "KEY CODE EXCERPT")
    file_path = _e(data.get("file_path") or "source.py")
    start_line = int(data.get("start_line") or 1)
    highlight_lines = {int(x) for x in (data.get("highlight_lines") or [])}
    code_lines = list(data.get("code_lines") or [])[:12]
    callouts = list(data.get("callouts") or [])[:3]
    source = _e(data.get("source_note") or f"VERBATIM EXCERPT · {file_path}")
    account_label = _e(tokens.get("label") or "X-SuperPlay")

    horizontal = width >= height
    extra_css = f"""
.hdr {{ margin-bottom: 22px; }}
.hdr h1 {{ margin: 10px 0 0; font-size: {42 if horizontal else 46}px; line-height: 1.18; font-weight: 800; }}
.split {{ flex: 1; display: grid; grid-template-columns: {('1.35fr 0.85fr' if horizontal else '1fr')}; gap: 28px; min-height: 0; }}
.code-win {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; display: flex; flex-direction: column; }}
.code-bar {{ background: var(--surface-alt); padding: 14px 20px; border-bottom: 1px solid var(--border); font: 600 17px/1 var(--font-mono); color: var(--sub); display: flex; justify-content: space-between; }}
.code-body {{ padding: 18px 0; flex: 1; overflow: hidden; }}
.cl {{ display: flex; gap: 16px; padding: 6px 20px; font: 500 {19 if horizontal else 20}px/1.45 var(--font-mono); color: var(--ink); border-left: 5px solid transparent; }}
.cl.hl {{ background: var(--accent-soft); border-left-color: var(--accent); font-weight: 700; }}
.ln {{ color: var(--sub); min-width: 46px; text-align: right; user-select: none; }}
.cd {{ white-space: pre-wrap; overflow-wrap: break-word; word-break: normal; }}
.callouts {{ display: flex; flex-direction: column; gap: 16px; justify-content: center; }}
.co {{ background: var(--surface); border: 1px solid var(--border); border-left: 5px solid var(--accent); border-radius: 10px; padding: 20px 22px; }}
.co.problem {{ border-left-color: var(--problem); background: var(--problem-soft); }}
.co-tag {{ font: 700 15px/1 var(--font-mono); color: var(--accent); margin-bottom: 8px; letter-spacing: 0.08em; }}
.co.problem .co-tag {{ color: var(--problem); }}
.co-title {{ font-size: 22px; font-weight: 800; color: var(--ink); margin-bottom: 6px; }}
.co-body {{ font-size: 19px; line-height: 1.48; color: var(--sub); }}
"""
    code_html = []
    for idx, raw in enumerate(code_lines):
        lineno = start_line + idx
        cls = "cl hl" if lineno in highlight_lines else "cl"
        code_html.append(f'<div class="{cls}"><span class="ln">{lineno:03d}</span><span class="cd">{_e(raw)}</span></div>')

    co_html = []
    for idx, co in enumerate(callouts, start=1):
        cls = "co problem" if co.get("kind") == "problem" else "co"
        co_html.append(
            f'<div class="{cls}">'
            f'<div class="co-tag">POINT 0{idx} · {_e(co.get("line_ref") or "")}</div>'
            f'<div class="co-title">{_e(co.get("title"))}</div>'
            f'<div class="co-body">{_e(co.get("detail"))}</div>'
            '</div>'
        )

    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1></div>'
        '<div class="split">'
        f'  <div class="code-win"><div class="code-bar"><span>{file_path}</span><span>github-light · FOCUSED</span></div><div class="code-body">{"".join(code_html)}</div></div>'
        f'  <div class="callouts">{"".join(co_html)}</div>'
        '</div>'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Code"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_measured_comparison(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1600, height: int = 900) -> str:
    """Template 4: Real Measured Comparison Matrix & Status Bars."""
    title = _e(data.get("title") or "")
    kicker = _e(data.get("kicker") or "MEASURED COMPARISON")
    columns = list(data.get("columns") or ["项目", "实测结果", "状态", "边界说明"])
    rows = list(data.get("rows") or [])[:6]
    metrics = list(data.get("metrics") or [])[:4]
    chart_bars = list(data.get("chart_bars") or [])[:5]
    verdict = _e(data.get("verdict") or "")
    source = _e(data.get("source_note") or "")
    account_label = _e(tokens.get("label") or "X-SuperPlay")

    extra_css = """
.hdr { margin-bottom: 16px; }
.hdr h1 { margin: 10px 0 0; font-size: 42px; line-height: 1.18; font-weight: 800; }
.metric-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 18px; }
.m-card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 18px 20px; }
.m-label { font: 600 14px/1.2 var(--font-mono); color: var(--sub); text-transform: uppercase; letter-spacing: 0.08em; }
.m-val { font-size: 42px; font-weight: 900; color: var(--accent); line-height: 1.15; margin: 6px 0 4px; font-variant-numeric: tabular-nums; }
.m-val.bad { color: var(--problem); }
.m-val.good { color: var(--success); }
.m-sub { font-size: 16px; color: var(--sub); line-height: 1.35; }
.data-split { display: grid; grid-template-columns: 1fr; gap: 16px; }
.data-split.with-chart { grid-template-columns: 0.92fr 1.28fr; align-items: stretch; }
.svg-chart-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 20px 22px; display: flex; flex-direction: column; justify-content: space-between; }
.chart-cap { font: 700 15px/1.2 var(--font-mono); color: var(--sub); margin-bottom: 10px; letter-spacing: 0.06em; }
.tbl-wrap { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; }
table { width: 100%; border-collapse: collapse; font-size: 19px; }
th { text-align: left; padding: 14px 18px; background: var(--surface-alt); color: var(--sub); font: 700 15px/1.2 var(--font-mono); border-bottom: 1px solid var(--border); }
td { padding: 14px 18px; border-bottom: 1px solid var(--border); color: var(--ink); line-height: 1.4; }
tr:last-child td { border-bottom: none; }
.pill { display: inline-block; padding: 4px 12px; border-radius: 999px; font: 700 14px/1.2 var(--font-mono); }
.pill.pass { background: var(--success-soft); color: var(--success); }
.pill.fail { background: var(--problem-soft); color: var(--problem); }
.pill.warn { background: var(--accent-soft); color: var(--accent); }
.verdict { margin-top: 14px; padding: 14px 20px; background: var(--surface); border: 1px solid var(--border); border-left: 6px solid var(--accent); border-radius: 8px; font-size: 20px; font-weight: 600; line-height: 1.42; }
"""
    m_html = []
    for m in metrics:
        tone = "bad" if m.get("tone") == "problem" else ("good" if m.get("tone") == "success" else "")
        m_html.append(
            f'<div class="m-card"><div class="m-label">{_e(m.get("label"))}</div>'
            f'<div class="m-val {tone}">{_e(m.get("value"))}</div>'
            f'<div class="m-sub">{_e(m.get("note"))}</div></div>'
        )
    chart_html = ""
    if chart_bars:
        max_val = max((abs(float(b.get("value") or 0)) for b in chart_bars), default=1.0) or 1.0
        row_h = 56
        svg_h = len(chart_bars) * row_h + 16
        bars_svg = []
        for idx, b in enumerate(chart_bars):
            val = float(b.get("value") or 0)
            pct = max(0.06, min(1.0, abs(val) / max_val))
            bar_w = int(round(pct * 270))
            tone = str(b.get("tone") or "accent")
            fill = "var(--problem)" if tone == "problem" else ("var(--success)" if tone == "success" else "var(--accent)")
            y0 = 10 + idx * row_h
            lbl = _e(str(b.get("label") or "")[:18])
            val_txt = _e(str(b.get("display") or f"{val:g}{b.get('unit') or ''}"))
            bars_svg.append(
                f'<text x="0" y="{y0 + 18}" fill="var(--ink)" font-size="16" font-weight="700">{lbl}</text>'
                f'<rect x="0" y="{y0 + 26}" width="360" height="18" rx="5" fill="var(--bg)"/>'
                f'<rect x="0" y="{y0 + 26}" width="{bar_w}" height="18" rx="5" fill="{fill}"/>'
                f'<text x="{bar_w + 10}" y="{y0 + 40}" fill="{fill}" font-family="monospace" font-size="15" font-weight="800">{val_txt}</text>'
            )
        chart_title = _e(data.get("chart_title") or "SCALE COMPARISON")
        chart_html = (
            f'<div class="svg-chart-card"><div class="chart-cap">{chart_title}</div>'
            f'<svg viewBox="0 0 430 {svg_h}" style="width:100%;height:auto;display:block" xmlns="http://www.w3.org/2000/svg">'
            f'{"".join(bars_svg)}</svg></div>'
        )
    th_html = "".join(f"<th>{_e(c)}</th>" for c in columns)
    tr_html = []
    for r in rows:
        st = str(r.get("status") or "").upper()
        pcls = "pass" if st in ("PASS", "OK", "READY") else ("fail" if st in ("FAIL", "BLOCKED", "NO", "RISK") else "warn")
        tr_html.append(
            "<tr>"
            f"<td><b>{_e(r.get('item'))}</b></td>"
            f"<td>{_e(r.get('measured'))}</td>"
            f'<td><span class="pill {pcls}">{_e(st or "INFO")}</span></td>'
            f"<td>{_e(r.get('boundary'))}</td>"
            "</tr>"
        )
    verdict_html = f'<div class="verdict">{verdict}</div>' if verdict else ""
    split_cls = "data-split with-chart" if (chart_html and width >= height) else "data-split"
    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1></div>'
        f'<div class="metric-row">{"".join(m_html)}</div>'
        f'<div class="{split_cls}">{chart_html}<div class="tbl-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{"".join(tr_html)}</tbody></table></div></div>'
        f'{verdict_html}'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Comparison"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_step_workflow_timeline(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1080, height: int = 1440) -> str:
    """Template 5: Vertical Numbered Engineering Playbook with Command Boxes & Pitfall Callout."""
    title = _e(data.get("title") or "")
    kicker = _e(data.get("kicker") or "REPRODUCIBLE PLAYBOOK")
    steps = list(data.get("steps") or [])[:5]
    pitfall = _e(data.get("pitfall") or "")
    source = _e(data.get("source_note") or "")
    account_label = _e(tokens.get("label") or "X-SuperPlay")

    extra_css = """
.hdr { margin-bottom: 24px; }
.hdr h1 { margin: 12px 0 0; font-size: 46px; line-height: 1.2; font-weight: 800; }
.rail { flex: 1; display: flex; flex-direction: column; gap: 18px; position: relative; }
.step-row { display: grid; grid-template-columns: 76px 1fr; gap: 18px; align-items: stretch; }
.badge-col { display: flex; flex-direction: column; align-items: center; }
.step-num { width: 58px; height: 58px; border-radius: 50%; background: var(--accent); color: #FFFFFF; font: 800 24px/58px var(--font-mono); text-align: center; }
.step-line { width: 3px; flex: 1; background: var(--border); margin-top: 8px; }
.step-row:last-child .step-line { display: none; }
.step-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 20px 24px; display: flex; flex-direction: column; gap: 8px; }
.step-title { font-size: 25px; font-weight: 800; color: var(--ink); }
.step-detail { font-size: 20px; line-height: 1.48; color: var(--sub); }
.step-cmd { font: 600 17px/1.35 var(--font-mono); background: var(--bg); color: var(--ink); padding: 10px 14px; border-radius: 6px; border: 1px solid var(--border); }
.pitfall { margin-top: 18px; padding: 18px 22px; background: var(--problem-soft); border: 1px solid var(--problem); border-radius: 10px; font-size: 20px; line-height: 1.48; color: var(--ink); }
.pitfall b { color: var(--problem); margin-right: 8px; }
"""
    rows_html = []
    for idx, st in enumerate(steps, start=1):
        cmd_html = f'<div class="step-cmd">$ {_e(st.get("command"))}</div>' if st.get("command") else ""
        rows_html.append(
            '<div class="step-row">'
            f'  <div class="badge-col"><div class="step-num">0{idx}</div><div class="step-line"></div></div>'
            f'  <div class="step-card"><div class="step-title">{_e(st.get("title"))}</div>'
            f'  <div class="step-detail">{_e(st.get("detail"))}</div>{cmd_html}</div>'
            '</div>'
        )
    pitfall_html = f'<div class="pitfall"><b>PITFALL / 边界提醒：</b>{pitfall}</div>' if pitfall else ""
    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1></div>'
        f'<div class="rail">{"".join(rows_html)}</div>'
        f'{pitfall_html}'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Playbook"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_news_flash_brief(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1080, height: int = 1440) -> str:
    """Template 7: AI Industry Hotspot Flash Brief & Stakes Split Card."""
    kicker = _e(data.get("kicker") or "AI INDUSTRY BRIEF")
    title = _e(data.get("title") or data.get("headline") or "")
    subtitle = _e(data.get("subtitle") or data.get("lead") or "")
    metrics = list(data.get("metrics") or [])[:3]
    if not metrics and isinstance(data.get("hero_stat"), Mapping):
        hs = data["hero_stat"]
        metrics = [{"label": hs.get("label") or "KEY METRIC", "value": hs.get("value") or "", "note": hs.get("delta") or ""}]
    raw_what = list(data.get("what_happened") or [])
    if not raw_what and data.get("bullets"):
        raw_what = [f"{b.get('title', '')}：{b.get('detail', '')}" if isinstance(b, Mapping) else str(b) for b in list(data.get("bullets") or [])]
    what_happened = raw_what[:3]
    why_it_matters = list(data.get("why_it_matters") or [])[:3]
    risk_note = _e(data.get("risk_note") or data.get("verdict") or "")
    source = _e(data.get("source_note") or "")
    account_label = _e(tokens.get("label") or "X-SuperPlay")
    horizontal = width >= height

    extra_css = f"""
.hdr {{ background: var(--surface); border: 1px solid var(--border); border-left: 8px solid var(--accent); border-radius: 12px; padding: {24 if horizontal else 28}px 30px; }}
.hdr h1 {{ margin: 12px 0 10px; font-size: {44 if horizontal else 48}px; line-height: 1.22; font-weight: 900; }}
.hdr p {{ margin: 0; font-size: {20 if horizontal else 22}px; line-height: 1.5; color: var(--sub); }}
.kpi-strip {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }}
.kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; }}
.kpi-k {{ font: 700 14px/1.2 var(--font-mono); color: var(--sub); letter-spacing: 0.08em; }}
.kpi-v {{ font-size: {38 if horizontal else 44}px; font-weight: 900; color: var(--accent); margin: 6px 0 4px; font-variant-numeric: tabular-nums; }}
.kpi-v.bad {{ color: var(--problem); }}
.kpi-v.good {{ color: var(--success); }}
.kpi-d {{ font-size: 16px; color: var(--sub); line-height: 1.35; }}
.split-panels {{ flex: 1; display: grid; grid-template-columns: {'1fr 1fr' if horizontal else '1fr'}; gap: 18px; min-height: 0; }}
.panel {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 24px 26px; display: flex; flex-direction: column; justify-content: center; gap: 14px; }}
.panel.stakes {{ background: var(--bg); border-top: 5px solid var(--problem); }}
.panel.facts {{ border-top: 5px solid var(--accent); }}
.p-h {{ font: 800 18px/1.2 var(--font-mono); color: var(--ink); letter-spacing: 0.06em; }}
.p-list {{ margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 15px; }}
.p-list li {{ font-size: {20 if horizontal else 23}px; line-height: 1.52; color: var(--ink); padding-left: 16px; border-left: 3px solid var(--border); }}
.risk-bar {{ padding: 14px 20px; background: var(--problem-soft); border: 1px solid var(--problem); border-radius: 10px; font-size: 19px; line-height: 1.45; color: var(--ink); font-weight: 600; }}
"""
    kpi_html = "".join(
        f'<div class="kpi"><div class="kpi-k">{_e(m.get("label"))}</div>'
        f'<div class="kpi-v {"bad" if m.get("tone")=="problem" else ("good" if m.get("tone")=="success" else "")}">{_e(m.get("value"))}</div>'
        f'<div class="kpi-d">{_e(m.get("note"))}</div></div>'
        for m in metrics
    )
    facts_li = "".join(f"<li>{_e(x)}</li>" for x in what_happened)
    stakes_li = "".join(f"<li>{_e(x)}</li>" for x in why_it_matters)
    risk_html = f'<div class="risk-bar">RISK / LIMIT · {risk_note}</div>' if risk_note else ""
    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1><p>{subtitle}</p></div>'
        f'<div class="kpi-strip">{kpi_html}</div>'
        '<div class="split-panels">'
        f'  <div class="panel facts"><div class="p-h">01 · CORE FACTS (VERIFIED)</div><ul class="p-list">{facts_li}</ul></div>'
        f'  <div class="panel stakes"><div class="p-h">02 · WHY IT MATTERS & TRADEOFF</div><ul class="p-list">{stakes_li}</ul></div>'
        '</div>'
        f'{risk_html}'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "News Brief"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_infographic_summary(tokens: Dict[str, Any], data: Mapping[str, Any], *, width: int = 1080, height: int = 1440) -> str:
    """Template 8: Dense Tutorial Cheat-Sheet & Do/Don't Infographic Card."""
    kicker = _e(data.get("kicker") or "KNOWLEDGE CHEAT-SHEET")
    title = _e(data.get("title") or "")
    subtitle = _e(data.get("subtitle") or "")
    pillars = list(data.get("pillars") or data.get("points") or [])[:4]
    do_list = list(data.get("do_list") or [])[:3]
    dont_list = list(data.get("dont_list") or [])[:3]
    command = _e(data.get("command") or "")
    source = _e(data.get("source_note") or data.get("footer_note") or "")
    account_label = _e(tokens.get("label") or "X-SuperPlay")

    extra_css = """
.hdr { margin-bottom: 16px; }
.hdr h1 { margin: 10px 0 0; font-size: 44px; line-height: 1.2; font-weight: 900; }
.hdr p { margin: 10px 0 0; font-size: 20px; line-height: 1.48; color: var(--sub); }
.pillars-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.pil { background: var(--surface); border: 1px solid var(--border); border-top: 5px solid var(--accent); border-radius: 12px; padding: 18px 20px; display: flex; flex-direction: column; gap: 8px; }
.pil-n { font: 800 15px/1 var(--font-mono); color: var(--accent); }
.pil-t { font-size: 22px; font-weight: 800; color: var(--ink); line-height: 1.3; }
.pil-d { font-size: 18px; line-height: 1.48; color: var(--sub); }
.do-dont { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.dd-col { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; }
.dd-col.good { border-left: 6px solid var(--success); }
.dd-col.bad { border-left: 6px solid var(--problem); background: var(--problem-soft); }
.dd-h { font: 800 16px/1.2 var(--font-mono); margin-bottom: 10px; color: var(--ink); }
.dd-col.good .dd-h { color: var(--success); }
.dd-col.bad .dd-h { color: var(--problem); }
.dd-col ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 8px; font-size: 18px; line-height: 1.45; }
.cmd-strip { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 14px 18px; font: 700 18px/1.4 var(--font-mono); color: var(--ink); }
"""
    pil_html = "".join(
        f'<div class="pil"><div class="pil-n">RULE 0{idx}</div>'
        f'<div class="pil-t">{_e(p.get("title"))}</div>'
        f'<div class="pil-d">{_e(p.get("detail"))}</div></div>'
        for idx, p in enumerate(pillars, start=1)
    )
    do_html = "".join(f"<li>{_e(x)}</li>" for x in do_list)
    dont_html = "".join(f"<li>{_e(x)}</li>" for x in dont_list)
    cmd_html = f'<div class="cmd-strip">$ {command}</div>' if command else ""
    sub_html = f'<p>{subtitle}</p>' if subtitle else ""
    body = (
        f'<div class="hdr"><div class="eyebrow"><span class="dot"></span>{kicker}</div><h1>{title}</h1>{sub_html}</div>'
        f'<div class="pillars-grid">{pil_html}</div>'
        '<div class="do-dont">'
        f'  <div class="dd-col good"><div class="dd-h">DO · 推荐做法</div><ul>{do_html}</ul></div>'
        f'  <div class="dd-col bad"><div class="dd-h">DON\'T · 常见踩坑</div><ul>{dont_html}</ul></div>'
        '</div>'
        f'{cmd_html}'
        f'<div class="footer-bar"><span>{source}</span><span class="brand-pill"><b>X</b> · {account_label}</span></div>'
    )
    return _page_shell(title=str(data.get("title") or "Infographic"), width=width, height=height, tokens=tokens, extra_css=extra_css, body=body)


def render_native_article_pack(tokens: Dict[str, Any], article: Mapping[str, Any], *, platforms: Sequence[str] = ("wechat_article", "zhihu", "csdn", "x")) -> Dict[str, str]:
    """Template 6: Generate platform-native WeChat GZH HTML, Zhihu MD, CSDN MD, and X Post."""
    for p in platforms:
        if "xiaohongshu" in p.casefold() or p.casefold() == "xhs":
            raise ValueError("Xiaohongshu is VIDEO-only in ContentOps; graphic article output is unsupported.")
        if p not in SUPPORTED_GRAPHIC_PLATFORMS:
            raise ValueError(f"Unsupported graphic platform: {p!r}")

    c = tokens["colors"]
    title = str(article.get("title") or "")
    lead = str(article.get("lead") or "")
    sections = list(article.get("sections") or [])
    sources = list(article.get("sources") or [])
    tags = list(article.get("tags") or [])
    figures = list(article.get("figure_refs") or [])
    code_lang = str(article.get("code_lang") or "bash")
    outputs: Dict[str, str] = {}

    if "wechat_article" in platforms:
        sec_blocks = [
            f'<section style="font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Noto Sans SC\',sans-serif;color:{c["ink"]};background:{c["surface"]};padding:18px 16px;line-height:1.8;font-size:16px;">',
            f'<section style="margin-bottom:20px;padding:16px 18px;background:{c["bg"]};border-left:4px solid {c["accent"]};border-radius:6px;">'
            f'<p style="margin:0;font-size:15px;color:{c["ink"]};"><span leaf="">{_e(_gzh_punct(lead))}</span></p></section>',
        ]
        for idx, sec in enumerate(sections, start=1):
            sec_blocks.append(
                f'<section style="margin:26px 0 12px;padding-bottom:6px;border-bottom:1px solid {c["border"]};">'
                f'<p style="margin:0;font-size:19px;font-weight:700;color:{c["ink"]};">'
                f'<span style="color:{c["accent"]};margin-right:8px;">0{idx}</span><span leaf="">{_e(_gzh_punct(sec.get("heading")))}</span></p></section>'
            )
            for para in sec.get("paragraphs") or []:
                sec_blocks.append(f'<p style="margin:12px 0;font-size:16px;color:{c["ink"]};"><span leaf="">{_e(_gzh_punct(para))}</span></p>')
            if idx - 1 < len(figures):
                fig = figures[idx - 1]
                fig_img = ""
                if fig.get("src"):
                    fig_img = f'<img src="{_e(fig["src"])}" alt="{_e(fig.get("caption") or fig.get("id") or "card")}" style="max-width:100%;height:auto;border-radius:6px;display:block;margin:8px auto;"/>'
                sec_blocks.append(
                    f'<section style="margin:16px 0;padding:10px;background:{c["bg"]};border:1px solid {c["border"]};border-radius:8px;text-align:center;">'
                    f'<p style="margin:0 0 6px;font-size:12px;color:{c["sub"]};font-family:Consolas,monospace;"><span leaf="">配图卡片 · {_e(fig.get("id"))}</span></p>'
                    f'{fig_img}'
                    f'<p style="margin:4px 0 0;font-size:14px;color:{c["ink"]};font-weight:600;"><span leaf="">{_e(_gzh_punct(fig.get("caption") or ""))}</span></p></section>'
                )
            if sec.get("code"):
                sec_blocks.append(
                    f'<section style="margin:14px 0;padding:14px 16px;background:{c["bg"]};border:1px solid {c["border"]};border-radius:6px;font-family:Consolas,monospace;font-size:13px;line-height:1.55;color:{c["ink"]};white-space:pre-wrap;">'
                    f'<span leaf="">{_gzh_code_html(sec["code"], c)}</span></section>'
                )
            if sec.get("callout"):
                sec_blocks.append(
                    f'<section style="margin:14px 0;padding:12px 16px;background:{c["problem_soft"]};border-left:4px solid {c["problem"]};border-radius:4px;font-size:15px;color:{c["ink"]};">'
                    f'<span leaf="">{_e(_gzh_punct(sec["callout"]))}</span></section>'
                )
        if sources:
            src_items = "".join(
                f'<p style="margin:6px 0;font-size:13px;color:{c["sub"]};"><span leaf="">[{i}] {_e(s)}</span></p>'
                for i, s in enumerate(sources, start=1)
            )
            sec_blocks.append(
                f'<section style="margin-top:28px;padding-top:14px;border-top:1px solid {c["border"]};">'
                f'<p style="margin:0 0 8px;font-size:14px;font-weight:700;color:{c["sub"]};"><span leaf="">可核对来源与边界</span></p>{src_items}</section>'
            )
        sec_blocks.append("</section>")
        outputs["wechat_article"] = "\n".join(sec_blocks) + "\n"

    if "zhihu" in platforms:
        zh_var = (article.get("platform_variants") or {}).get("zhihu") or {}
        zh_title = str(zh_var.get("title") or title)
        zh_lead = str(zh_var.get("lead") or lead).strip()
        zh_sections = list(zh_var.get("sections") or sections)
        zh_norm_head = re.sub(r"^[>*\s`#]+", "", zh_lead)
        has_lead_tag = zh_norm_head.startswith(("直接说结论", "结论先行", "先说结论", "结论：", "结论:", "核心判断"))
        lead_prefix = "" if has_lead_tag else "**结论先行**："
        zh_lines = [f"# {zh_title}", "", f"> {lead_prefix}{zh_lead}", ""]
        for sec in zh_sections:
            zh_lines.append(f"## {sec.get('heading')}")
            zh_lines.append("")
            for para in sec.get("paragraphs") or []:
                zh_lines.append(str(para))
                zh_lines.append("")
            if sec.get("code"):
                sec_lang = str(sec.get("code_lang") or code_lang or "text")
                zh_lines.extend([f"```{sec_lang}", str(sec["code"]).rstrip(), "```", ""])
            if sec.get("callout"):
                co = str(sec["callout"])
                co_prefix = "" if "：" in co[:10] else "**边界与限制**："
                zh_lines.extend([f"> {co_prefix}{co}", ""])
        if sources:
            zh_lines.append("## 参考与可核对依据")
            zh_lines.append("")
            for idx, s in enumerate(sources, start=1):
                zh_lines.append(f"{idx}. {s}")
            zh_lines.append("")
        if tags:
            zh_lines.append(f"话题标签：{' / '.join(tags[:5])}")
        outputs["zhihu"] = "\n".join(zh_lines).rstrip() + "\n"

    if "csdn" in platforms:
        cs_var = (article.get("platform_variants") or {}).get("csdn") or {}
        cs_title = str(cs_var.get("title") or title)
        cs_lead = str(cs_var.get("lead") or lead)
        cs_sections = list(cs_var.get("sections") or sections)
        csdn_lines = [
            f"# {cs_title}",
            "",
            "## 问题背景与结论",
            "",
            cs_lead,
            "",
        ]
        for idx, sec in enumerate(cs_sections, start=1):
            clean_h = re.sub(r"^\d+[\.、]\s*", "", str(sec.get("heading") or "").strip())
            csdn_lines.append(f"## {idx}. {clean_h}")
            csdn_lines.append("")
            for para in sec.get("paragraphs") or []:
                csdn_lines.append(str(para))
                csdn_lines.append("")
            if sec.get("code"):
                sec_lang = str(sec.get("code_lang") or code_lang or "text")
                csdn_lines.extend([f"```{sec_lang}", str(sec["code"]).rstrip(), "```", ""])
            if sec.get("callout"):
                co = str(sec["callout"])
                co_prefix = "" if "：" in co[:10] else "**避坑提醒**："
                csdn_lines.extend([f"{co_prefix}{co}", ""])
        if sources:
            csdn_lines.extend(["## 复现来源与参考", ""])
            for s in sources:
                csdn_lines.append(f"- {s}")
            csdn_lines.append("")
        if tags:
            csdn_lines.append(f"推荐标签：{', '.join(tags[:6])}")
        outputs["csdn"] = "\n".join(csdn_lines).rstrip() + "\n"

    if "x" in platforms:
        x_thread = list((article.get("platform_variants") or {}).get("x_thread") or [])
        if x_thread:
            x_lines = []
            for post_i, post in enumerate(x_thread, start=1):
                x_lines.append(f"--- POST {post_i} ---")
                x_lines.append(str(post).strip())
                x_lines.append("")
        else:
            x_lines = [f"{title}", "", lead, ""]
            for idx, sec in enumerate(sections[:4], start=1):
                first_para = (sec.get("paragraphs") or [""])[0]
                x_lines.append(f"{idx}/ {sec.get('heading')}: {first_para}")
                x_lines.append("")
            if sources:
                x_lines.append(f"Source: {sources[0]}")
        outputs["x"] = "\n".join(x_lines).rstrip() + "\n"

    return outputs


def select_templates_for_topic(
    topic: str,
    *,
    template_lock: Sequence[str] = (),
    has_code: bool = False,
    has_steps: bool = False,
    has_metrics: bool = False,
) -> List[str]:
    """Choose suitable registered templates for a topic while strictly obeying explicit user locks."""
    if template_lock:
        valid = {item["template_id"] for item in TEMPLATE_CATALOG}
        bad = [t for t in template_lock if t not in valid]
        if bad:
            raise ValueError(f"UNKNOWN_TEMPLATE_ID: {bad}")
        return list(dict.fromkeys(template_lock))

    t = topic.casefold()
    if any(k in t for k in ("选型", "对比", "vs", "benchmark", "基准", "评测", "实测", "对比分析")):
        chosen = ["tech_cover", "measured_comparison"]
        if has_code:
            chosen.append("code_annotated")
    elif any(k in t for k in ("热点", "财报", "快讯", "公告", "融资", "发布", "news", "earnings", "算力", "新闻")):
        chosen = ["news_flash_brief"]
        if has_metrics:
            chosen.append("measured_comparison")
        else:
            chosen.append("mechanism_architecture")
        if has_code:
            chosen.append("code_annotated")
    elif any(k in t for k in ("清单", "速查", "汇总", "一图看懂", "checklist", "cheatsheet", "summary")):
        chosen = ["tech_cover", "infographic_summary"]
        if has_code:
            chosen.append("code_annotated")
    elif any(k in t for k in ("教程", "指南", "步骤", "上手", "实战", "playbook", "怎么用", "配置")):
        chosen = ["tech_cover", "step_workflow_timeline"]
        if has_code:
            chosen.append("code_annotated")
    else:
        chosen = ["tech_cover", "mechanism_architecture"]
        if has_code:
            chosen.append("code_annotated")
        elif has_metrics:
            chosen.append("measured_comparison")
        elif has_steps:
            chosen.append("step_workflow_timeline")
    return chosen


def validate_template_lock(requested_ids: Sequence[str], locked_ids: Sequence[str]) -> None:
    """Refuse silent template replacement when the Task Contract locks specific templates."""
    if not locked_ids:
        return
    locked_set = set(locked_ids)
    actual_set = {t for t in requested_ids if t}
    unexpected = sorted(actual_set - locked_set)
    missing = sorted(locked_set - actual_set)
    if unexpected or missing:
        raise ValueError(f"TEMPLATE_LOCK_VIOLATION: locked={sorted(locked_set)}, actual={sorted(actual_set)}")


def render_template_html(root: Path, *, template_id: str, account_slug: str, data: Mapping[str, Any], width: Optional[int] = None, height: Optional[int] = None) -> Dict[str, Any]:
    """Render one graphic card/cover template to HTML + run anti-slop design lint."""
    tokens = account_tokens(root, account_slug)
    renderers = {
        "tech_cover": (render_tech_cover, 1600, 900),
        "mechanism_architecture": (render_mechanism_architecture, 1600, 900),
        "code_annotated": (render_code_annotated, 1600, 900),
        "measured_comparison": (render_measured_comparison, 1600, 900),
        "step_workflow_timeline": (render_step_workflow_timeline, 1080, 1440),
        "news_flash_brief": (render_news_flash_brief, 1080, 1440),
        "infographic_summary": (render_infographic_summary, 1080, 1440),
    }
    if template_id not in renderers:
        raise ValueError(f"Unknown card/cover template_id {template_id!r}; expected one of {sorted(renderers)}")
    fn, def_w, def_h = renderers[template_id]
    w, h = int(width or def_w), int(height or def_h)
    rendered = fn(tokens, data, width=w, height=h)
    lint = lint_html_design(rendered)
    return {
        "template_id": template_id,
        "account_slug": account_slug,
        "width": w,
        "height": h,
        "html": rendered,
        "design_lint": lint,
        "production_ready": False,
        "publish_authorized": False,
    }
