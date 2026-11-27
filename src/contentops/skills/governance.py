"""Skills Governance Audit: separate installed, parseable, declared, executable, and effective.

Root-cause finding (T01/T02):
The host machine carries >250 global skills across ``~/.agents/skills``,
``~/.claude/skills``, and Codex paths. On Codex CLI, this overflows the model
skills context budget (dropping ALL skill descriptions and 233 skills). Inside
ContentOps, only 4 capabilities were declared in ``runtime/skill-registry.json``
while 5 core ``x-superplay-*`` skills remained marked ``UNMERGED`` since
2026-11-04 and account DNAs referenced retired Easel v0.2.1 ``skills/openclaw/``
paths.

This module provides a deterministic, offline audit classifying every
content-relevant skill honestly without inventing runtime readiness or execution
authority.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

SCHEMA = "contentops.skill-governance-audit/v1"

#: Empirical host warning ceiling (observed on this Windows/Codex environment) before CLI prompt injection degrades.
SAFE_HOST_SKILL_BUDGET = 60

#: ContentOps minimal-sufficient skill allowlist across video, graphic, copy, and research.
CONTENTOPS_ALLOWLIST_SKILLS: Sequence[str] = (
    "contentops-production-gates",
    "contentops-remotion-clips",
    "x-superplay-huashu-motion",
    "x-superplay-copy-orchestrator",
    "x-superplay-source-research",
    "x-superplay-capture-plan",
    "x-superplay-broll-production",
    "x-superplay-design-direction",
    "b-roll-finder",
    "huashu-art-motion",
    "media-use",
    "shuorenhua",
    "ian-xiaohei-illustrations",
    "ian-xiaohei-scenes",
    "self-media-wechat-publisher",
    "hyperframes",
    "hyperframes-cli",
    "hyperframes-core",
    "hyperframes-creative",
    "hyperframes-animation",
    "hyperframes-keyframes",
)

#: Known overlapping / conflicting skill clusters in shared host stores.
OVERLAP_CLUSTERS: Dict[str, Sequence[str]] = {
    "chinese_humanizer": ("shuorenhua", "humanizer-zh", "zh-writing-humanizer", "human-writing-skill"),
    "video_motion_engines": ("huashu-art-motion", "x-superplay-huashu-motion", "hyperframes", "video-shotcraft", "jacky-motion"),
    "copywriting": ("x-superplay-copy-orchestrator", "copywriting", "creator-style-copywriter", "self-media-platform-copywriting"),
    "visual_design": ("x-superplay-design-direction", "high-end-visual-design", "minimalist-ui", "canvas-design", "card-design"),
    "graphic_illustration": ("ian-xiaohei-illustrations", "ian-xiaohei-scenes", "imagegen-frontend-web"),
}

#: Core content-production skill roster with clear stage ownership.
CORE_ROSTER: Sequence[Dict[str, str]] = (
    {"id": "contentops-production-gates", "stage": "gates", "role": "Fail-closed VIDEO / GRAPHIC_TEXT preflight gates", "source": "repo"},
    {"id": "x-superplay-copy-orchestrator", "stage": "copy", "role": "Canonical evidence-bound topic copy & format derivatives", "source": "shared"},
    {"id": "x-superplay-source-research", "stage": "research", "role": "Rights-aware source candidate shortlist", "source": "shared"},
    {"id": "x-superplay-capture-plan", "stage": "capture", "role": "Per-beat cropped screen-recording contract (1024 only)", "source": "shared"},
    {"id": "x-superplay-broll-production", "stage": "assets", "role": "Evidence-first B-roll & material duty plan", "source": "shared"},
    {"id": "x-superplay-design-direction", "stage": "visual", "role": "Episode visual direction & anti-fatigue rules", "source": "shared"},
    {"id": "x-superplay-huashu-motion", "stage": "motion", "role": "Account-DNA local non-paid Huashu motion render adapter", "source": "repo"},
    {"id": "huashu-art-motion", "stage": "motion", "role": "Upstream Huashu Art Motion director/grammar/render skill", "source": "shared"},
    {"id": "media-use", "stage": "assets", "role": "Local-only BGM/SFX/image resolver (requires host runtime lock)", "source": "shared"},
    {"id": "contentops-remotion-clips", "stage": "motion", "role": "Pinned Remotion 4.0.543 clip templates (optional)", "source": "repo"},
    {"id": "shuorenhua", "stage": "polish", "role": "Chinese anti-AI-slop editorial pass (facts preserved)", "source": "shared"},
    {"id": "ian-xiaohei-illustrations", "stage": "illustration", "role": "Optional host-invoked shot/prompt skill for GRAPHIC_TEXT", "source": "shared"},
)


def _front_matter(text: str) -> Dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    out: Dict[str, str] = {}
    key: Optional[str] = None
    for raw in text[3:end].splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line[:1] in (" ", "\t") and key:
            out[key] = f"{out[key]} {line.strip()}".strip()
            continue
        if ":" in line:
            k, _, v = line.partition(":")
            key = k.strip()
            out[key] = v.strip().strip('"').strip("'")
    return out


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _check_skill_file(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {"installed": False, "parseable": False, "issues": ["SKILL_MD_MISSING"]}
    text = path.read_text(encoding="utf-8", errors="replace")
    meta = _front_matter(text)
    issues: List[str] = []
    if not text.startswith("---"):
        issues.append("MISSING_YAML_FRONTMATTER")
    if not meta.get("name"):
        issues.append("MISSING_NAME")
    if not meta.get("description"):
        issues.append("MISSING_DESCRIPTION")
    elif len(meta["description"]) < 25:
        issues.append("WEAK_DESCRIPTION_UNDERTRIGGER_RISK")
    if "feat/content-router" in text or "not on the default branch yet" in text:
        issues.append("STALE_UNMERGED_BANNER")
    return {
        "installed": True,
        "parseable": "MISSING_YAML_FRONTMATTER" not in issues and "MISSING_NAME" not in issues,
        "name": meta.get("name") or path.parent.name,
        "description_len": len(meta.get("description") or ""),
        "issues": issues,
    }


def audit_skills(root: Path, *, shared_root: Optional[Path] = None) -> Dict[str, Any]:
    """Run the full 9-state governance audit across repo + shared skill store."""
    root = Path(root).resolve()
    shared = Path(shared_root) if shared_root else (Path.home() / ".agents" / "skills")
    registry = _read_json(root / "runtime" / "skill-registry.json")
    declared = {row["id"]: row for row in registry.get("skills") or [] if isinstance(row, dict) and row.get("id")}
    status_doc = _read_json(root / "runtime" / "content-skill-status.json")
    status_by_id = {row["id"]: row for row in status_doc.get("skills") or [] if isinstance(row, dict) and row.get("id")}

    # Scan shared store for total count (context-budget overflow detection)
    shared_skills: List[str] = []
    unparseable_shared: List[str] = []
    if shared.is_dir():
        for skill_md in sorted(shared.glob("*/SKILL.md")):
            shared_skills.append(skill_md.parent.name)
            info = _check_skill_file(skill_md)
            if not info["parseable"]:
                unparseable_shared.append(skill_md.parent.name)

    roster_rows: List[Dict[str, Any]] = []
    for item in CORE_ROSTER:
        sid = item["id"]
        reg = declared.get(sid)
        st = status_by_id.get(sid)
        if item["source"] == "repo":
            if reg and (reg.get("discovery") or {}).get("root") == "repo":
                skill_md = root / reg["discovery"]["dir"] / "SKILL.md"
            else:
                skill_md = root / "skills" / sid / "SKILL.md"
        else:
            skill_md = shared / sid / "SKILL.md"

        file_info = _check_skill_file(skill_md)
        has_canonical = bool(reg and (root / str(reg.get("canonical_path") or "")).is_file())
        if reg and has_canonical:
            governance_state = "DECLARED_EXECUTABLE"
        elif file_info["installed"] and st and st.get("references"):
            governance_state = "ADVISORY_WITH_UNMERGED_REFS"
        elif file_info["installed"]:
            governance_state = "INSTALLED_ADVISORY_ONLY"
        else:
            governance_state = "NOT_INSTALLED"

        roster_rows.append({
            "id": sid,
            "stage": item["stage"],
            "role": item["role"],
            "source": item["source"],
            "installed": file_info["installed"],
            "parseable": file_info["parseable"],
            "declared_in_registry": bool(reg),
            "canonical_adapter_present": has_canonical,
            "governance_state": governance_state,
            "issues": file_info["issues"],
            "path": str(skill_md) if file_info["installed"] else None,
        })

    # Detect active overlap clusters in shared store
    overlaps: List[Dict[str, Any]] = []
    shared_set = set(shared_skills)
    for cluster, names in OVERLAP_CLUSTERS.items():
        present = [n for n in names if n in shared_set or (root / "skills" / n / "SKILL.md").is_file()]
        if len(present) > 1:
            overlaps.append({
                "cluster": cluster,
                "present_skills": present,
                "recommendation": f"Use ContentOps progressive Context Pack to pin one primary owner per stage instead of exposing all {len(present)} simultaneously.",
            })

    # Check account DNA stale openclaw paths
    stale_dna_paths: List[Dict[str, str]] = []
    for dna_path in sorted((root / "config" / "accounts").glob("*.json")):
        dna = _read_json(dna_path)
        for step in dna.get("skill_route") or []:
            script = str(step.get("script") or "")
            if script.startswith("skills/openclaw/"):
                stale_dna_paths.append({
                    "account": dna_path.name,
                    "step": str(step.get("step") or ""),
                    "script": script,
                    "note": "Legacy Easel v0.2.1 openclaw path (Easel v0.3.0 uses skills/builtin/; resolved via skill_paths.resolve_skill_dir)",
                })

    budget_overflow = len(shared_skills) > SAFE_HOST_SKILL_BUDGET
    return {
        "schema": SCHEMA,
        "host_store": {
            "path": str(shared),
            "present": shared.is_dir(),
            "installed_count": len(shared_skills),
            "safe_budget": SAFE_HOST_SKILL_BUDGET,
            "budget_overflow_risk": budget_overflow,
            "budget_warning": (
                f"{len(shared_skills)} shared skills exceed empirical host warning ceiling ({SAFE_HOST_SKILL_BUDGET}); "
                "Codex CLI truncates/strips descriptions on overflow. Use isolated ContentOps profile "
                "(`scripts/skill_route.py --isolate-codex ...`) + progressive Context Pack."
                if budget_overflow else None
            ),
            "unparseable_skills": unparseable_shared,
        },
        "summary": {
            "declared_capabilities": len(declared),
            "core_roster_count": len(roster_rows),
            "installed_core": sum(1 for r in roster_rows if r["installed"]),
            "executable_core": sum(1 for r in roster_rows if r["governance_state"] == "DECLARED_EXECUTABLE"),
            "overlap_clusters": len(overlaps),
            "stale_dna_openclaw_refs": len(stale_dna_paths),
        },
        "core_roster": roster_rows,
        "overlap_clusters": overlaps,
        "stale_dna_paths": stale_dna_paths,
        "execution_authorized": False,
    }


def audit_global_skill_roots(
    *,
    shared_root: Optional[Path] = None,
    codex_home: Optional[Path] = None,
    claude_root: Optional[Path] = None,
    gemini_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read-only inventory + reversible archive proposal across global Coding Agent skill roots."""
    import os

    home = Path.home()
    roots = {
        "shared_agents": Path(shared_root) if shared_root else (home / ".agents" / "skills"),
        "codex_home": Path(codex_home or os.environ.get("CODEX_HOME") or (home / ".codex")) / "skills",
        "claude_skills": Path(claude_root) if claude_root else (home / ".claude" / "skills"),
        "gemini_skills": Path(gemini_root) if gemini_root else (home / ".gemini" / "skills"),
    }
    root_summaries: Dict[str, Any] = {}
    archive_candidates: List[Dict[str, Any]] = []
    allow_set = set(CONTENTOPS_ALLOWLIST_SKILLS)

    for label, root_dir in roots.items():
        if not root_dir.is_dir():
            root_summaries[label] = {"path": str(root_dir), "present": False, "top_dirs": 0, "skill_md_count": 0}
            continue
        top_dirs = sorted(d for d in root_dir.iterdir() if d.is_dir())
        skill_mds = sorted(root_dir.rglob("SKILL.md"))
        broken: List[str] = []
        multi_dirs: Dict[str, int] = {}
        for d in top_dirs:
            cnt = sum(1 for _ in d.rglob("SKILL.md"))
            if cnt > 1:
                multi_dirs[d.name] = cnt
            name = d.name
            if label in ("codex_home", "shared_agents"):
                reason = None
                impact = "No impact to ContentOps; non-core duplicate/temp/heavy pack."
                if name.startswith(("__tmp", "_tmp", "_repos")):
                    reason = "temp_or_scratch_repo"
                elif name.endswith("-main") and (root_dir / name[:-5]).is_dir():
                    reason = "duplicate_repo_archive_with_main_suffix"
                    impact = f"Removes redundant copy; primary folder `{name[:-5]}` remains untouched."
                elif cnt >= 10:
                    reason = f"heavy_multi_skill_bundle ({cnt} nested SKILL.md files triggering traversal/budget limits)"
                elif (d / "SKILL.md").is_file():
                    info = _check_skill_file(d / "SKILL.md")
                    if not info["parseable"]:
                        reason = "unparseable_missing_yaml_frontmatter"
                        broken.append(name)
                elif name not in allow_set and label == "codex_home":
                    reason = "non_contentops_global_skill_in_codex_root"
                if reason:
                    archive_candidates.append({
                        "root": label,
                        "name": name,
                        "source_path": str(d),
                        "nested_skill_md": cnt,
                        "reason": reason,
                        "impact_scope": impact,
                    })
        for sm in skill_mds:
            if not _check_skill_file(sm)["parseable"]:
                rel = sm.relative_to(root_dir).as_posix()
                if rel not in broken:
                    broken.append(rel)
        root_summaries[label] = {
            "path": str(root_dir),
            "present": True,
            "top_dirs": len(top_dirs),
            "skill_md_count": len(skill_mds),
            "multi_skill_bundles": multi_dirs,
            "unparseable_files": broken[:25],
        }

    return {
        "schema": "contentops.global-skill-archive-plan/v1",
        "destructive_action_taken": False,
        "requires_owner_approval_to_modify_global": True,
        "allowlist": list(CONTENTOPS_ALLOWLIST_SKILLS),
        "roots": root_summaries,
        "archive_candidates_count": len(archive_candidates),
        "archive_candidates": archive_candidates,
        "reversible_restore_note": "Never delete global skills directly; move approved archive candidates to `<root>/.archive-YYYYMMDD/` with a rollback JSON map.",
    }


def build_codex_isolation_profile(
    root: Path,
    out_dir: Path,
    *,
    allow_names: Optional[Sequence[str]] = None,
    model: str = "gpt-6-luna",
    base_codex_home: Optional[Path] = None,
    shared_root: Optional[Path] = None,
    extra_skill_roots: Optional[Sequence[Path]] = None,
    include_auth: bool = True,
) -> Dict[str, Any]:
    """Materialise a clean project-scoped CODEX_HOME profile without modifying global skill stores.

    Uses Codex's native `[skills.bundled]` and `[[skills.config]]` controls to suppress
    unrelated global `~/.agents/skills` entries and unused marketplace plugins, exposing
    only the minimal ContentOps skill set without touching user global directories.
    """
    import os
    import shutil

    root = Path(root).resolve()
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    skills_dir = out / "skills"
    if skills_dir.exists():
        shutil.rmtree(skills_dir)
    skills_dir.mkdir(parents=True, exist_ok=True)

    allow = set(allow_names or CONTENTOPS_ALLOWLIST_SKILLS)
    shared = Path(shared_root) if shared_root else (Path.home() / ".agents" / "skills")
    base_home = Path(base_codex_home or os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))

    # Discover every shared skill that Codex unconditionally scans under ~/.agents/skills;
    # keep ONLY one clean allowlisted entry per skill name and disable all others.
    kept: Dict[str, Path] = {}
    disabled: List[Path] = []
    excluded_subparts = ("archive", "_repos", "__tmp-academic", "__tmp-launchdarkly", ".archive")

    if shared.is_dir():
        for sm in sorted(shared.rglob("SKILL.md")):
            name = sm.parent.name
            bad_sub = any(part in sm.parts for part in excluded_subparts)
            if name in allow and not bad_sub and name not in kept:
                kept[name] = sm
            else:
                disabled.append(sm)

    # Expose missing allowlisted repo/extra skills into isolated profile skills_dir
    search_roots = [root / "skills"]
    if extra_skill_roots:
        search_roots.extend(Path(r) for r in extra_skill_roots)
    else:
        for cand in (Path.home() / ".gemini" / "skills", base_home / "skills"):
            if cand.is_dir():
                search_roots.append(cand)

    copied_profile_skills: List[str] = []
    for extra_root in search_roots:
        if not extra_root.is_dir():
            continue
        for sm in sorted(extra_root.rglob("SKILL.md")):
            if any(part in sm.parts for part in excluded_subparts):
                continue
            name = sm.parent.name
            if name in allow and name not in kept:
                dest = skills_dir / name
                shutil.copytree(sm.parent, dest, dirs_exist_ok=True)
                kept[name] = dest / "SKILL.md"
                copied_profile_skills.append(name)

    lines = [
        "# Generated by ContentOps skills governance (isolated profile; global stores untouched)",
        f'model = {json.dumps(model)}',
        'approval_policy = "on-request"',
        'sandbox_mode = "workspace-write"',
        "",
        f"[projects.{json.dumps(str(root).lower())}]",
        'trust_level = "trusted"',
        "",
        "[skills.bundled]",
        "enabled = false",
        "",
    ]
    # Disable heavyweight/OAuth plugins unrelated to ContentOps when present in base marketplaces
    for plugin_id in (
        "canva@openai-curated",
        "figma@openai-curated",
        "documents@openai-primary-runtime",
        "spreadsheets@openai-primary-runtime",
        "presentations@openai-primary-runtime",
        "pdf@openai-primary-runtime",
        "template-creator@openai-primary-runtime",
        "visualize@openai-bundled",
        "chatgpt-bridge@chatgpt-bridge",
    ):
        lines.extend([f'[plugins.{json.dumps(plugin_id)}]', "enabled = false", ""])

    for sm in disabled:
        lines.extend([
            "[[skills.config]]",
            f"path = {json.dumps(str(sm))}",
            "enabled = false",
        ])

    (out / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    auth_copied = False
    if include_auth:
        auth_src = base_home / "auth.json"
        if auth_src.is_file():
            shutil.copy2(auth_src, out / "auth.json")
            auth_copied = True

    return {
        "schema": "contentops.codex-isolation-profile/v1",
        "profile_dir": str(out),
        "config_toml": str(out / "config.toml"),
        "auth_copied": auth_copied,
        "active_skills_count": len(kept),
        "active_skills": sorted(kept.keys()),
        "profile_copied_skills": sorted(copied_profile_skills),
        "disabled_shared_count": len(disabled),
        "global_directories_modified": False,
        "usage": f'set CODEX_HOME={out} && codex exec -s workspace-write "..."',
    }
