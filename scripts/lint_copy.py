#!/usr/bin/env python3
"""Deterministic anti-AI-cliché copy linter and [CUE: ...] -> timeline.json compiler.

Usage:
    python scripts/lint_copy.py --file script/master.md --type video --json
    python scripts/lint_copy.py --project projects/my-video --json
    python scripts/lint_copy.py --file script.md --word-timestamps wt.json --audio voice.wav --timeline-out timeline.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "scripts", ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

RULES_PATH = ROOT / "config" / "voice_samples" / "ai_cliche_rules.json"
BLOCKED_EXIT = 4

CUE_RE = re.compile(
    r"\[CUE:\s*(pip|card|highlight)\s+([^\]]+?)\s*\]",
    re.IGNORECASE,
)
PAUSE_TAG_RE = re.compile(r"<#\s*\d+(?:\.\d+)?\s*#>")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
CODE_SPAN_RE = re.compile(r"`[^`]*`")
CLAUSE_SPLIT_RE = re.compile(r"[，。！？；：、,\.!?;:\n（）()【】「」]+")
CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
ASCII_WORD_RE = re.compile(r"[A-Za-z0-9_.\-/]+")
ENUM_PREFIX_RE = re.compile(
    r"^(?:[-*+]\s*)?(?:第[一二三四五六七八九十\d]+[点条步项部分]?[：:、.\s]*|"
    r"(?:首先|其次|再次|此外|另外|最后|总而言之)[，,：:\s]|"
    r"[（(]?(?:\d+|[一二三四五六七八九十]+)[）)\.、]\s*)"
)


def load_rules(rules_path: Optional[Path] = None) -> Dict[str, Any]:
    path = rules_path or RULES_PATH
    if not path.is_file():
        return {
            "max_spoken_clause_chars": 28,
            "max_parallel_lines": 3,
            "buzzword_line_limit": 2,
            "buzzword_doc_limit": 3,
            "max_abstract_streak": 3,
            "opening_hook_window_chars": 24,
            "banned_phrases": [
                "在当今时代", "在这个快节奏的时代", "不得不说", "总而言之",
                "综上所述", "不仅如此", "归根结底", "值得一提的是", "值得注意的是",
                "不可否认", "毫无疑问", "让我们一起来看", "让我们一起", "赋能", "降本增效",
            ],
            "banned_patterns": [r"随着.{1,18}的发展"],
            "buzzword_stacking_tokens": ["抓手", "闭环", "痛点", "维度", "生态", "矩阵"],
            "concrete_entity_nouns": [
                "终端", "截图", "录屏", "日志", "源码", "代码", "报错", "内存", "显存",
                "帧率", "字幕", "音色", "音频", "视频", "脚本", "仓库", "接口", "数据库",
                "向量", "矩阵", "公式", "模型", "配置", "模板", "管线", "回执", "路由表",
                "毫秒", "帧", "行", "倍", "实测", "踩坑", "数据", "指标", "样本",
            ],
            "opening_hook_signals": [
                "实测", "踩坑", "报错", "失败", "崩溃", "卡死", "归零", "翻倍", "直接",
                "别再", "不要", "为什么", "居然", "其实", "反常识", "痛点", "对比", "差距",
                "全绿", "砍掉", "删掉", "解决", "问题", "卡住", "翻车",
            ],
            "enumeration_prefixes": ["第一", "第二", "第三", "第四", "首先", "其次", "最后"],
        }
    return json.loads(path.read_text(encoding="utf-8"))


_CHINESE_NUM_UNIT_RE = re.compile(r"[一二三两四五六七八九十百千万亿]+[个帧行秒分步倍层条次家款套]")
_DIGIT_RE = re.compile(r"\d+(?:\.\d+)?%?")


def _has_concrete_entity(text: str, entity_nouns: Sequence[str]) -> bool:
    if _DIGIT_RE.search(text) or _CHINESE_NUM_UNIT_RE.search(text):
        return True
    if re.search(r"[A-Za-z][A-Za-z0-9_.\-/]{1,}", text):
        return True
    return any(noun and noun in text for noun in entity_nouns)


def _has_opening_hook(opening_text: str, hook_signals: Sequence[str], entity_nouns: Sequence[str]) -> bool:
    if any(ch in opening_text for ch in ("?", "？", "!", "！")):
        return True
    if _DIGIT_RE.search(opening_text) or _CHINESE_NUM_UNIT_RE.search(opening_text):
        return True
    if any(sig and sig in opening_text for sig in hook_signals):
        return True
    # Concrete technical artifact + action/problem verb also qualifies as a hook
    return _has_concrete_entity(opening_text, entity_nouns) and any(
        w in opening_text for w in ("打架", "出错", "拉回", "省掉", "缩到", "卡", "慢", "错", "难", "坑")
    )


def _spoken_units(text: str) -> int:
    """Count Chinese characters plus whole ASCII word tokens (URL/code stripped)."""
    cleaned = CODE_SPAN_RE.sub(" ", text)
    cleaned = MD_LINK_RE.sub(lambda m: m.group(1), cleaned)
    cjk_count = len(CJK_CHAR_RE.findall(cleaned))
    remainder = CJK_CHAR_RE.sub(" ", cleaned)
    word_count = len(ASCII_WORD_RE.findall(remainder))
    return cjk_count + word_count


def parse_narration_script(text: str) -> Dict[str, Any]:
    """Parse spoken script lines, <pause> tags, and [CUE: pip|card|highlight ...] directives."""
    cues: List[Dict[str, Any]] = []
    spoken_lines: List[str] = []
    parsed_lines: List[Dict[str, Any]] = []

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(("#", ">", "```", "|")):
            continue

        line_cues: List[Dict[str, Any]] = []
        for match in CUE_RE.finditer(stripped):
            kind = match.group(1).lower()
            parts = [p.strip() for p in match.group(2).split("|") if p.strip()]
            target_kw = parts[0] if parts else ""
            cue_row: Dict[str, Any] = {
                "line": lineno,
                "kind": kind,
                "target_keyword": target_kw,
                "label": parts[1] if len(parts) > 1 else target_kw,
                "extra": parts[2] if len(parts) > 2 else "",
            }
            line_cues.append(cue_row)
            cues.append(cue_row)

        tts_line = CUE_RE.sub("", stripped).strip()
        plain_line = PAUSE_TAG_RE.sub("", tts_line).strip()
        if tts_line:
            spoken_lines.append(tts_line)
        parsed_lines.append({
            "line": lineno,
            "raw": stripped,
            "tts_line": tts_line,
            "plain_line": plain_line,
            "cues": line_cues,
        })

    return {
        "clean_tts_text": "\n".join(spoken_lines),
        "cues": cues,
        "lines": parsed_lines,
    }


def _parallel_lead(line: str) -> Optional[str]:
    clean = re.sub(r"^[-*+]\s*", "", PAUSE_TAG_RE.sub("", CUE_RE.sub("", line)).strip())
    if not clean or clean.startswith(("#", ">", "```")):
        return None
    if ENUM_PREFIX_RE.match(clean):
        return "__ENUM__"
    cjk_prefix = "".join(CJK_CHAR_RE.findall(clean[:6])[:3])
    if len(cjk_prefix) >= 2:
        return f"__PREFIX:{cjk_prefix[:2]}"
    return None


def lint_copy(
    text: str,
    *,
    mode: str = "video",
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically check copy against banned AI clichés, stacking, parallelism, and cadence."""
    cfg = rules or load_rules()
    banned = [str(x) for x in (cfg.get("banned_phrases") or [])]
    banned_patterns = [re.compile(str(p)) for p in (cfg.get("banned_patterns") or []) if str(p).strip()]
    buzzwords = [str(x) for x in (cfg.get("buzzword_stacking_tokens") or [])]
    entity_nouns = [str(x) for x in (cfg.get("concrete_entity_nouns") or [])]
    hook_signals = [str(x) for x in (cfg.get("opening_hook_signals") or [])]
    max_clause = int(cfg.get("max_spoken_clause_chars") or 28)
    max_parallel = int(cfg.get("max_parallel_lines") or 3)
    buzz_line_limit = int(cfg.get("buzzword_line_limit") or 2)
    buzz_doc_limit = int(cfg.get("buzzword_doc_limit") or 3)
    max_abstract_streak = int(cfg.get("max_abstract_streak") or 3)
    hook_window_chars = int(cfg.get("opening_hook_window_chars") or 24)

    violations: List[Dict[str, Any]] = []
    doc_buzz_hits: List[Tuple[int, str]] = []
    max_clause_seen = 0
    parallel_runs_max = 0

    lines = text.splitlines()
    current_parallel_kind: Optional[str] = None
    parallel_start = 0
    parallel_count = 0
    sentence_index = 0
    spoken_records: List[Dict[str, Any]] = []
    abstract_streak: List[Dict[str, Any]] = []

    def flush_abstract_streak() -> None:
        if len(abstract_streak) >= max_abstract_streak:
            first = abstract_streak[0]
            last = abstract_streak[-1]
            violations.append({
                "line": first["line"],
                "end_line": last["line"],
                "sentence_index": first["sentence_index"],
                "severity": "error",
                "rule": "NO_CONCRETE_ENTITIES_STREAK",
                "token": f"{len(abstract_streak)} consecutive abstract lines",
                "detail": (
                    f"第 {first['sentence_index']}-{last['sentence_index']} 句"
                    f"（第 {first['line']}-{last['line']} 行）连续 {len(abstract_streak)} 句没有具体数字或实体名词"
                ),
                "suggestion": (
                    f"在第 {first['sentence_index']} 句附近补入真实耗时/数量指标、报错原文或具体工具名词"
                    "（例如：'跑了 3 次全是 120ms 延迟，排查出是 FFmpeg 没锁 bt709'）。"
                ),
                "snippet": first["text"][:80],
            })
        abstract_streak.clear()

    def flush_parallel(end_line: int) -> None:
        nonlocal parallel_runs_max, current_parallel_kind, parallel_start, parallel_count
        if parallel_count > parallel_runs_max:
            parallel_runs_max = parallel_count
        if current_parallel_kind and parallel_count > max_parallel:
            violations.append({
                "line": parallel_start,
                "end_line": end_line,
                "sentence_index": max(1, sentence_index - parallel_count + 1),
                "severity": "error",
                "rule": "EXCESS_PARALLELISM",
                "token": f"{parallel_count} consecutive parallel lines",
                "detail": f"连续排比达到 {parallel_count} 组（第 {parallel_start}-{end_line} 行），超过上限 {max_parallel} 组",
                "suggestion": "删掉模板式排比，保留最关键的 1 个因果转折，用口语直接说'先看结果，再看原因'。",
                "snippet": lines[parallel_start - 1].strip()[:60],
            })
        current_parallel_kind = None
        parallel_start = 0
        parallel_count = 0

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(("#", ">", "```", "|")):
            flush_parallel(idx - 1)
            continue

        body_line = PAUSE_TAG_RE.sub("", CUE_RE.sub("", stripped)).strip()
        body_no_links = MD_LINK_RE.sub(lambda m: m.group(1), CODE_SPAN_RE.sub("", body_line))
        if body_no_links:
            sentence_index += 1
            spoken_records.append({
                "line": idx,
                "sentence_index": sentence_index,
                "text": body_no_links,
                "units": _spoken_units(body_no_links),
            })
            if _has_concrete_entity(body_no_links, entity_nouns):
                flush_abstract_streak()
            else:
                abstract_streak.append({"line": idx, "sentence_index": sentence_index, "text": body_no_links})

        # 1. Hard-banned AI clichés (exact phrases + regex patterns)
        matched_phrases: set[str] = set()
        for phrase in banned:
            if phrase and phrase in body_no_links:
                matched_phrases.add(phrase)
                col = body_no_links.find(phrase) + 1
                violations.append({
                    "line": idx,
                    "column": col,
                    "sentence_index": sentence_index,
                    "severity": "error",
                    "rule": "BANNED_AI_CLICHE",
                    "token": phrase,
                    "detail": f"第 {sentence_index} 句（第 {idx} 行）命中高频 AI 套话 {phrase!r}",
                    "suggestion": f"直接删掉「{phrase}」，改成口语实测开头或直接抛结论（如：'实测下来……' / '直接看报错……'）。",
                    "snippet": body_no_links[:80],
                })
        for pat in banned_patterns:
            m = pat.search(body_no_links)
            if m and m.group(0) not in matched_phrases:
                tok = m.group(0)
                violations.append({
                    "line": idx,
                    "column": m.start() + 1,
                    "sentence_index": sentence_index,
                    "severity": "error",
                    "rule": "BANNED_AI_CLICHE",
                    "token": tok,
                    "detail": f"第 {sentence_index} 句（第 {idx} 行）命中 AI 宏观空话句式 {tok!r}",
                    "suggestion": f"删掉空泛背景铺垫「{tok}」，直接切入具体的业务问题、版本号或报错现场。",
                    "snippet": body_no_links[:80],
                })

        # 2. Buzzword stacking per line + document accumulation
        line_buzz_hits: List[str] = []
        for token in buzzwords:
            if token and token in body_no_links:
                occurrences = body_no_links.count(token)
                line_buzz_hits.extend([token] * occurrences)
                for _ in range(occurrences):
                    doc_buzz_hits.append((idx, token))
        if len(line_buzz_hits) >= buzz_line_limit:
            violations.append({
                "line": idx,
                "column": 1,
                "sentence_index": sentence_index,
                "severity": "error",
                "rule": "BUZZWORD_STACKING",
                "token": ", ".join(line_buzz_hits),
                "detail": f"第 {sentence_index} 句（第 {idx} 行）堆砌黑话词 {len(line_buzz_hits)} 次: {line_buzz_hits}",
                "suggestion": "把抽象黑话（抓手/闭环/痛点/维度等）换成具体动词和数字，例如把'打通闭环'改成'接通这 2 个脚本'。",
                "snippet": body_no_links[:80],
            })

        # 3. Consecutive parallelism & semicolon-heavy single-line parallelism
        semicolon_parts = [p.strip() for p in re.split(r"[；;]+", body_no_links) if p.strip()]
        if len(semicolon_parts) > max_parallel:
            violations.append({
                "line": idx,
                "column": 1,
                "sentence_index": sentence_index,
                "severity": "error",
                "rule": "EXCESS_PARALLELISM",
                "token": f"{len(semicolon_parts)} semicolon clauses",
                "detail": f"第 {sentence_index} 句（第 {idx} 行）分号排比达 {len(semicolon_parts)} 组，超过上限 {max_parallel} 组",
                "suggestion": "拆成 1-2 句短口播，每句只讲 1 个动作或结果。",
                "snippet": body_no_links[:80],
            })
        lead = _parallel_lead(stripped)
        if lead and lead == current_parallel_kind:
            parallel_count += 1
        else:
            flush_parallel(idx - 1)
            if lead:
                current_parallel_kind = lead
                parallel_start = idx
                parallel_count = 1

        # 4. Spoken clause length <= 28 Chinese chars (video mode)
        if mode == "video":
            for clause in CLAUSE_SPLIT_RE.split(body_no_links):
                c_text = clause.strip()
                if not c_text:
                    continue
                units = _spoken_units(c_text)
                if units > max_clause_seen:
                    max_clause_seen = units
                if units > max_clause:
                    violations.append({
                        "line": idx,
                        "column": max(1, body_no_links.find(c_text) + 1),
                        "sentence_index": sentence_index,
                        "severity": "error",
                        "rule": "SPOKEN_CLAUSE_TOO_LONG",
                        "token": f"{units} chars (>{max_clause})",
                        "detail": f"第 {sentence_index} 句（第 {idx} 行）口播单句无断句长度 {units} > {max_clause}: {c_text[:40]}",
                        "suggestion": f"口播单句建议 <= 18 字（上限 {max_clause} 字），请在主谓/因果处加逗号或句号断句。",
                        "snippet": c_text[:80],
                    })

    flush_parallel(len(lines))
    flush_abstract_streak()

    # 5. Opening 3-second hook check (when copy is substantive >= 12 spoken units)
    total_units = sum(r["units"] for r in spoken_records)
    if mode == "video" and total_units >= 12 and spoken_records:
        acc_text = ""
        acc_units = 0
        for rec in spoken_records:
            acc_text += rec["text"]
            acc_units += rec["units"]
            if acc_units >= hook_window_chars:
                break
        if not _has_opening_hook(acc_text, hook_signals, entity_nouns):
            first_rec = spoken_records[0]
            violations.append({
                "line": first_rec["line"],
                "column": 1,
                "sentence_index": first_rec["sentence_index"],
                "severity": "error",
                "rule": "MISSING_OPENING_HOOK",
                "token": acc_text[:30],
                "detail": f"前 3 秒开篇（第 {first_rec['line']} 行）缺少冲突、反常识或具体结果钩子",
                "suggestion": "前 3 秒先抛反常识结论、报错结果或数字对比，例如：'实测跑了 3 次全挂了，真凶居然是这个参数。'",
                "snippet": first_rec["text"][:80],
            })

    if len(doc_buzz_hits) > buzz_doc_limit:
        first_line = doc_buzz_hits[0][0]
        tokens = [t for _, t in doc_buzz_hits]
        violations.append({
            "line": first_line,
            "column": 1,
            "sentence_index": 1,
            "severity": "error",
            "rule": "BUZZWORD_DENSITY_EXCEEDED",
            "token": ", ".join(tokens),
            "detail": f"全文高频堆砌抽象术语 {len(doc_buzz_hits)} 次（上限 {buzz_doc_limit}）: {tokens}",
            "suggestion": "全文删掉至少一半管理/咨询黑话，改用'做了什么 -> 测出什么数'的口语表达。",
            "snippet": lines[first_line - 1].strip()[:80],
        })

    parsed = parse_narration_script(text)
    return {
        "schema": "contentops.copy-lint/v1",
        "ok": len(violations) == 0,
        "mode": mode,
        "violations": violations,
        "stats": {
            "line_count": len(lines),
            "spoken_line_count": len(parsed["lines"]),
            "cue_count": len(parsed["cues"]),
            "parallel_runs_max": parallel_runs_max,
            "max_clause_chars": max_clause_seen,
            "buzzword_hits": len(doc_buzz_hits),
        },
        "clean_tts_text": parsed["clean_tts_text"],
        "cues": parsed["cues"],
    }


def cues_to_plan_spec(
    parsed_script: Dict[str, Any],
    *,
    account_slug: str = "x-superplay-1024",
    template: str = "tech-demo-pip",
    default_media: Optional[str] = None,
) -> Dict[str, Any]:
    """Convert parsed [CUE: pip|card|highlight ...] directives into render_hyperframes plan_spec."""
    beats: List[Dict[str, Any]] = []
    pips: List[Dict[str, Any]] = []
    highlights: List[str] = []

    explicit_default = str(default_media or "").strip()

    for cue in parsed_script.get("cues") or []:
        kind = cue.get("kind")
        kw = str(cue.get("target_keyword") or "").strip()
        label = str(cue.get("label") or kw).strip()
        extra = str(cue.get("extra") or "").strip()
        if not kw:
            continue

        if kind == "highlight":
            if kw not in highlights:
                highlights.append(kw)
        elif kind == "pip":
            media_path = extra or explicit_default
            if not media_path:
                raise ValueError(
                    f"[CUE: pip | {kw}] requires an explicit media path in the CUE directive "
                    "or explicit --default-media"
                )
            pips.append({
                "id": f"pip-{len(pips)+1}",
                "trigger_keyword": kw,
                "duration_ms": 3400,
                "label": f"实测 · {label}",
                "caption": label,
                "media_path": media_path,
                "media_fit": "contain",
                "position": "bottom-right",
                "transition_duration_s": 0.25,
            })
            if kw not in highlights:
                highlights.append(kw)
        elif kind == "card":
            if template == "insight-cards":
                card_type = label if label in ("hook_cover", "metric_zoom", "split_compare", "conclusion_quote") else "metric_zoom"
                beats.append({
                    "id": f"beat-{len(beats)+1}",
                    "trigger_keyword": kw if beats else None,
                    "card_type": card_type,
                    "transition": "fade_slide_up",
                    "transition_duration_s": 0.25,
                    "slots": {
                        "tag": f"关键转折 · {kw}",
                        "title": extra or label,
                        "value": extra or kw,
                        "label": label,
                        "quote": extra or label,
                    },
                })
            else:
                card_media = extra if extra.endswith((".png", ".jpg", ".mp4")) else explicit_default
                if not card_media:
                    raise ValueError(
                        f"[CUE: card | {kw}] on tech-demo-pip requires an explicit media path "
                        "or explicit --default-media"
                    )
                beats.append({
                    "id": f"beat-{len(beats)+1}",
                    "trigger_keyword": kw if beats else None,
                    "transition": "fade_slide_up",
                    "transition_duration_s": 0.25,
                    "slots": {
                        "tag": f"节点 · {kw}",
                        "headline": extra or label,
                        "summary": f"口播触发词：{kw}",
                        "media_path": card_media,
                    },
                })
            if kw not in highlights:
                highlights.append(kw)

    if not beats:
        first_plain = (parsed_script.get("lines") or [{}])[0].get("plain_line") or "开篇实测"
        if template != "insight-cards" and not explicit_default:
            raise ValueError(
                "tech-demo-pip requires at least one explicit beat media path or --default-media"
            )
        beats.append({
            "id": "beat-1",
            "transition": "fade_slide_up",
            "transition_duration_s": 0.25,
            "slots": (
                {"tag": "实测结论", "title": first_plain[:24], "conflict": "直接看实测证据"}
                if template == "insight-cards"
                else {"tag": "实测主画布", "headline": first_plain[:24], "media_path": explicit_default}
            ),
        })

    return {
        "header": {"kicker": account_slug, "episode_tag": "SCRIPT-CUE"},
        "caption_highlights": highlights,
        "beats": beats,
        "pips": pips,
    }


def _resolve_project_copy(project: Path, explicit_mode: str = "auto") -> Tuple[str, str]:
    master = project / "script" / "master.md"
    script_json = project / "script" / "script.json"
    draft = project / "draft.md"
    if explicit_mode == "graphic" or (explicit_mode == "auto" and not master.is_file() and not script_json.is_file() and draft.is_file()):
        if not draft.is_file():
            raise FileNotFoundError(f"draft.md not found in {project}")
        return "graphic", draft.read_text(encoding="utf-8")
    if master.is_file():
        return "video", master.read_text(encoding="utf-8")
    if script_json.is_file():
        data = json.loads(script_json.read_text(encoding="utf-8"))
        lines = [str(row.get("narration") or "") for row in (data.get("lines") or []) if isinstance(row, dict)]
        return "video", "\n".join(lines)
    if draft.is_file():
        return "graphic", draft.read_text(encoding="utf-8")
    raise FileNotFoundError(f"no master.md, script.json, or draft.md found under {project}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Lint copy for AI clichés and compile [CUE: ...] into timeline.json.")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--file", default="", help="Markdown or text copy file to lint")
    src.add_argument("--project", default="", help="Project directory under projects/<slug>")
    parser.add_argument("--type", default="auto", choices=("auto", "video", "graphic"))
    parser.add_argument("--rules", default="", help="Optional custom ai_cliche_rules.json")
    parser.add_argument("--word-timestamps", default="", help="MiniMax word_timestamps.json for timeline compilation")
    parser.add_argument("--audio", default="", help="Audio WAV path for timeline compilation")
    parser.add_argument("--account", default="x-superplay-1024", help="Account slug for palette")
    parser.add_argument("--template", default="tech-demo-pip", choices=("tech-demo-pip", "insight-cards"))
    parser.add_argument("--default-media", default="", help="Explicit fallback media path when a CUE directive omits one")
    parser.add_argument("--plan-out", default="", help="Optional output path for compiled plan.json")
    parser.add_argument("--timeline-out", default="", help="Optional output path for compiled timeline.json")
    parser.add_argument("--brief", default="", help="Optional brief.json to validate raw-material contract")
    parser.add_argument("--strict-brief", action="store_true", help="Fail if project brief.json lacks raw-material fields")
    parser.add_argument("--receipt", default="", help="Optional path to write lint receipt JSON")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    rules = load_rules(Path(args.rules) if args.rules else None)
    project_path: Optional[Path] = None
    try:
        if args.file:
            p = Path(args.file)
            if not p.is_file():
                raise FileNotFoundError(f"copy file not found: {p}")
            mode = "video" if args.type == "auto" else args.type
            text = p.read_text(encoding="utf-8")
        else:
            project_path = Path(args.project)
            if not project_path.is_absolute():
                project_path = (ROOT / project_path).resolve()
            mode, text = _resolve_project_copy(project_path, explicit_mode=args.type)
    except (FileNotFoundError, OSError, ValueError) as exc:
        err = {"ok": False, "state": "BLOCKED", "detail": str(exc)}
        print(json.dumps(err, ensure_ascii=False, indent=2))
        return BLOCKED_EXIT

    report = lint_copy(text, mode=mode, rules=rules)

    brief_path: Optional[Path] = None
    if args.brief:
        brief_path = Path(args.brief)
        if not brief_path.is_absolute():
            brief_path = (ROOT / brief_path).resolve()
    elif project_path is not None and (project_path / "00_brief" / "brief.json").is_file():
        brief_path = project_path / "00_brief" / "brief.json"

    if brief_path is not None or args.strict_brief:
        from contentops.routing.brief import validate_brief_materials

        if brief_path is None or not brief_path.is_file():
            report["brief_check"] = {
                "ok": False,
                "missing": ["brief.json"],
                "problems": ["00_brief/brief.json is missing"],
            }
            if args.strict_brief:
                report["ok"] = False
                report["violations"].append({
                    "line": 1,
                    "sentence_index": 0,
                    "severity": "error",
                    "rule": "BRIEF_MISSING",
                    "token": "brief.json",
                    "detail": "STRICT 模式缺少 00_brief/brief.json 原材料输入",
                    "suggestion": "先创建包含 core_thesis / real_evidence(>=2) / local_assets(>=1) / target_pain 的 brief.json。",
                    "snippet": "",
                })
        else:
            brief_doc = json.loads(brief_path.read_text(encoding="utf-8"))
            b_check = validate_brief_materials(brief_doc, project=project_path)
            report["brief_check"] = b_check
            if not b_check["ok"] and (args.strict_brief or bool(args.brief)):
                report["ok"] = False
                report["violations"].append({
                    "line": 1,
                    "sentence_index": 0,
                    "severity": "error",
                    "rule": "BRIEF_MATERIALS_INCOMPLETE",
                    "token": ", ".join(b_check["missing"]),
                    "detail": "; ".join(b_check["problems"]),
                    "suggestion": "补齐 brief.json 中的 core_thesis、real_evidence(>=2)、local_assets(>=1)、target_pain。",
                    "snippet": str(brief_path),
                })

    if report["ok"] and (args.plan_out or args.timeline_out):
        parsed = parse_narration_script(text)
        plan_spec = cues_to_plan_spec(
            parsed,
            account_slug=args.account,
            template=args.template,
            default_media=args.default_media,
        )
        if args.plan_out:
            po = Path(args.plan_out)
            po.parent.mkdir(parents=True, exist_ok=True)
            po.write_text(json.dumps(plan_spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if args.timeline_out:
            if not args.word_timestamps or not args.audio:
                print(json.dumps({"ok": False, "state": "BLOCKED", "detail": "--timeline-out requires --word-timestamps and --audio"}, ensure_ascii=False, indent=2))
                return BLOCKED_EXIT
            import render_hyperframes as rh
            wt_doc = json.loads(Path(args.word_timestamps).read_text(encoding="utf-8"))
            timeline = rh.build_timeline(
                account_slug=args.account,
                template=args.template,
                word_timestamps_doc=wt_doc,
                plan_spec=plan_spec,
                audio_path=Path(args.audio),
            )
            rh.validate_timeline(timeline, base_dir=ROOT)
            to = Path(args.timeline_out)
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(json.dumps(timeline, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            report["timeline_out"] = str(to)

    if args.receipt:
        rp = Path(args.receipt)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        status = "PASS" if report["ok"] else "BLOCKED"
        print(f"copy-lint  {status} (mode={report['mode']}, violations={len(report['violations'])})")
        for v in report["violations"]:
            s_idx = v.get("sentence_index")
            s_lbl = f" 第{s_idx}句" if s_idx else ""
            print(f"  L{v['line']}{s_lbl}: [{v['rule']}] {v['detail']}")
            if v.get("suggestion"):
                print(f"    -> 改写建议: {v['suggestion']}")

    return 0 if report["ok"] else BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
