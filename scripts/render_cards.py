#!/usr/bin/env python3
"""Render cards to PNG either via deterministic JSON carousel templates (Phase 2)
or via legacy project HTML cards + pinned card-design audit.

Phase 2 Deterministic Carousel Engine (Recommended, Zero Hand-Written CSS):
    python scripts/render_cards.py --cards-json cards.json --out-dir out/ \\
        --skin editorial-warm --aspect 3:4 --account x-superplay-1024 --json

Legacy Project HTML Mode:
    python scripts/render_cards.py projects/my-note
    python scripts/render_cards.py projects/my-note --html assets/cards/cards.html \\
        --width 1080 --height 1440 --scale 1 --json

Exit codes: 0 passed, 4 blocked / DOM overflow / audit failed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "src", ROOT / "scripts"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.cards import (  # noqa: E402
    CardRenderError,
    plan,
    run,
    write_receipt,
)
from process_utils import hidden_run  # noqa: E402

BLOCKED_EXIT = 4
RUNTIME_ROOT = ROOT / ".runtime" / "easel"
CAROUSEL_SCHEMA = "contentops.carousel-cards/v1"
CAROUSEL_RENDER_SCHEMA = "contentops.carousel-render/v1"
DESIGN_TOKENS_PATH = ROOT / "config" / "design_tokens.json"
SUPPORTED_SKINS = (
    "editorial-warm",
    "tech-card-clean",
    "dark-studio",
    "clean-product",
    "chalkboard-lab",
    "pixel-hud",
    "slate-editorial",
    "obsidian-studio",
    "warm-paper",
    "pixel-grid",
)
CORE_FIVE_TEMPLATES = ("cover", "compare", "flow", "checklist", "ending")
ASPECT_DIMENSIONS: Dict[str, Tuple[int, int]] = {
    "3:4": (1080, 1440),
    "16:9": (1200, 675),
}
REQUIRED_PAGE_FIELDS: Dict[str, Tuple[str, ...]] = {
    "cover": ("title",),
    "compare": ("title", "left_points", "right_points"),
    "flow": ("title", "steps"),
    "checklist": ("title", "items"),
    "ending": ("quote",),
    "hook": ("conflict", "statement"),
    "points": ("title", "points"),
    "screenshot": ("title", "image_path"),
}
FORBIDDEN_CARD_CSS_TOKENS = (
    "@import url(http",
    "@import \"http",
    "@import 'http",
    "javascript:",
    "keyframes blink",
    "text-decoration: blink",
    "text-decoration:blink",
)


def _load_carousel_design_tokens(account_slug: str, *, theme: Optional[str] = None) -> Dict[str, Any]:
    if not DESIGN_TOKENS_PATH.is_file():
        return {}
    doc = json.loads(DESIGN_TOKENS_PATH.read_text(encoding="utf-8"))
    themes_map = doc.get("themes") or {}
    req_theme = str(theme or "").strip() or None
    if req_theme and req_theme in themes_map:
        t_cfg = themes_map[req_theme]
        t_pal = dict(t_cfg.get("palette") or {})
        if "background" in t_pal and "base" not in t_pal:
            t_pal["base"] = t_pal["background"]
        return {
            "theme": req_theme,
            "is_dark": bool(t_cfg.get("is_dark", False)),
            "palette": t_pal,
            "surface_style": dict(t_cfg.get("surface_style") or {}),
            "typography": dict(doc.get("typography") or {}),
            "overflow": dict(((doc.get("carousel") or {}).get("overflow")) or {}),
            "safe_zone_3_4": dict(((doc.get("safe_zones") or {}).get("carousel_3_4")) or {}),
        }
    base_pal = dict(doc.get("palette") or {})
    override = dict((((doc.get("account_overrides") or {}).get(account_slug)) or {}).get("palette") or {})
    merged = {**base_pal, **override}
    return {
        "theme": None,
        "is_dark": False,
        "palette": merged,
        "surface_style": {},
        "typography": dict(doc.get("typography") or {}),
        "overflow": dict(((doc.get("carousel") or {}).get("overflow")) or {}),
        "safe_zone_3_4": dict(((doc.get("safe_zones") or {}).get("carousel_3_4")) or {}),
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_account_palette(account_slug: str) -> Dict[str, str]:
    dna_path = ROOT / "config" / "accounts" / f"{account_slug}.json"
    if not dna_path.is_file():
        raise CardRenderError("ACCOUNT_NOT_FOUND", f"account DNA not found: {dna_path}")
    dna = json.loads(dna_path.read_text(encoding="utf-8"))
    palette = ((dna.get("brand") or {}).get("palette") or {})
    required = ("base", "surface", "ink", "muted", "accent", "problem")
    for key in required:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(palette.get(key) or "")):
            raise CardRenderError("INVALID_PALETTE", f"{account_slug}: missing valid hex brand.palette.{key}")
    motion_pal = (((dna.get("visual") or {}).get("motion") or {}).get("motion_profile") or {}).get("palette") or {}
    out = {k: str(palette[k]) for k in required}
    out["accent2"] = str(motion_pal.get("accent2") or "#C4DCE3")
    return out


def _resolve_asset(raw: str, base_dir: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    for root in (base_dir, ROOT):
        cand = (root / p).resolve()
        if cand.is_file():
            return cand
    return (base_dir / p).resolve()


def validate_cards_doc(
    cards_doc: Dict[str, Any],
    *,
    skin: Optional[str] = None,
    aspect: Optional[str] = None,
    account_slug: Optional[str] = None,
    asset_base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Validate cards.json against carousel schema, 6 fixed page types, and DNA palette."""
    if not isinstance(cards_doc, dict):
        raise CardRenderError("INVALID_CARDS_JSON", "cards.json root must be a JSON object")
    schema = str(cards_doc.get("schema") or CAROUSEL_SCHEMA)
    if schema != CAROUSEL_SCHEMA:
        raise CardRenderError("INVALID_SCHEMA", f"unsupported cards schema {schema!r}; expected {CAROUSEL_SCHEMA!r}")

    resolved_skin = str(skin or cards_doc.get("skin") or "editorial-warm")
    if resolved_skin not in SUPPORTED_SKINS:
        raise CardRenderError("UNSUPPORTED_SKIN", f"skin {resolved_skin!r} not in {SUPPORTED_SKINS}")

    resolved_aspect = str(aspect or cards_doc.get("aspect") or "3:4")
    if resolved_aspect not in ASPECT_DIMENSIONS:
        raise CardRenderError("UNSUPPORTED_ASPECT", f"aspect {resolved_aspect!r} not in {tuple(ASPECT_DIMENSIONS)}")
    width, height = ASPECT_DIMENSIONS[resolved_aspect]

    resolved_account = str(account_slug or cards_doc.get("account_slug") or "x-superplay-1024")
    v2_themes = {
        "dark-studio", "clean-product", "chalkboard-lab", "pixel-hud",
        "slate-editorial", "obsidian-studio", "warm-paper", "pixel-grid",
    }
    requested_theme = str(cards_doc.get("theme") or (resolved_skin if resolved_skin in v2_themes else "")).strip() or None
    design_tokens = _load_carousel_design_tokens(resolved_account, theme=requested_theme)
    if requested_theme and design_tokens.get("palette"):
        t_pal = design_tokens["palette"]
        palette = {
            "base": str(t_pal.get("base") or t_pal.get("background")),
            "surface": str(t_pal.get("surface")),
            "ink": str(t_pal.get("ink")),
            "muted": str(t_pal.get("muted")),
            "accent": str(t_pal.get("accent")),
            "accent2": str(t_pal.get("accent2") or t_pal.get("accent")),
            "problem": str(t_pal.get("problem")),
        }
    else:
        palette = load_account_palette(resolved_account)
    if isinstance(cards_doc.get("palette"), dict):
        for k in ("base", "surface", "ink", "accent", "problem"):
            v = cards_doc["palette"].get(k)
            if v and str(v).upper() != palette[k].upper():
                raise CardRenderError(
                    "PALETTE_DRIFT",
                    f"cards.json palette.{k}={v!r} conflicts with {resolved_account} palette {palette[k]!r}",
                )

    pages = cards_doc.get("pages")
    if not isinstance(pages, list) or not pages:
        raise CardRenderError("NO_PAGES", "cards.json must declare a non-empty pages list")

    base = asset_base_dir or ROOT
    normalized_pages: List[Dict[str, Any]] = []
    for idx, page in enumerate(pages):
        if not isinstance(page, dict):
            raise CardRenderError("INVALID_PAGE", f"pages[{idx}] must be an object")
        norm = dict(page)
        ptype = str(norm.get("type") or "")
        # Normalize flexible aliases for flow (stages/nodes -> steps) and checklist (points -> items)
        if ptype == "flow" and "steps" not in norm:
            for alt in ("stages", "nodes"):
                if norm.get(alt):
                    norm["steps"] = norm[alt]
                    break
        if ptype == "checklist" and "items" not in norm and norm.get("points"):
            norm["items"] = norm["points"]
        if ptype not in REQUIRED_PAGE_FIELDS:
            raise CardRenderError(
                "UNSUPPORTED_PAGE_TYPE",
                f"pages[{idx}]: type {ptype!r} must be one of {tuple(REQUIRED_PAGE_FIELDS)}",
            )
        for req_key in REQUIRED_PAGE_FIELDS[ptype]:
            val = norm.get(req_key)
            if val is None or (isinstance(val, str) and not val.strip()) or (isinstance(val, list) and not val):
                raise CardRenderError("MISSING_PAGE_SLOT", f"pages[{idx}] ({ptype}) missing required field {req_key!r}")
        if ptype in ("screenshot", "flow") and norm.get("image_path"):
            img_path = _resolve_asset(str(norm["image_path"]), base)
            if not img_path.is_file():
                raise CardRenderError("SCREENSHOT_NOT_FOUND", f"pages[{idx}] image not found: {img_path}")
        normalized_pages.append(norm)

    return {
        "schema": CAROUSEL_SCHEMA,
        "account_slug": resolved_account,
        "skin": resolved_skin,
        **({"theme": requested_theme} if requested_theme else {}),
        "aspect": resolved_aspect,
        "dimensions": {"width": width, "height": height},
        "palette": palette,
        "design_tokens": design_tokens,
        "supports_math": True,
        "kicker": str(cards_doc.get("kicker") or "X超玩 · 1024"),
        "footer_note": str(cards_doc.get("footer_note") or "真实证据 · 冷静表达"),
        "pages": json.loads(json.dumps(normalized_pages)),
    }


def _expand_carousel_includes(raw_html: str) -> str:
    """Inline-expand local @INLINE carousel assets safely inside templates/carousel."""
    carousel_root = (ROOT / "templates" / "carousel").resolve()

    def _repl(match: re.Match[str]) -> str:
        rel = match.group(1).strip()
        cand = (carousel_root / rel).resolve()
        try:
            cand.relative_to(carousel_root)
        except ValueError:
            raise CardRenderError("FORBIDDEN_TEMPLATE_EFFECT", f"invalid carousel include path: {rel!r}") from None
        if not cand.is_file():
            raise CardRenderError("TEMPLATE_MISSING", f"carousel shared include missing: {rel}")
        return cand.read_text(encoding="utf-8")

    return re.sub(r"(?:/\*|//)\s*@INLINE:([^\s*]+)\s*(?:\*/)?", _repl, raw_html)


def hydrate_carousel_html(
    validated_doc: Dict[str, Any],
    *,
    work_dir: Path,
    asset_base_dir: Path,
) -> Path:
    """Stage template HTML, fonts, and screenshot assets cleanly inside work_dir."""
    skin = validated_doc["skin"]
    tpl_html = ROOT / "templates" / "carousel" / skin / "index.html"
    if not tpl_html.is_file():
        raise CardRenderError("TEMPLATE_MISSING", f"carousel template not found: {tpl_html}")

    raw_html = _expand_carousel_includes(tpl_html.read_text(encoding="utf-8"))
    lowered = raw_html.casefold()
    for token in FORBIDDEN_CARD_CSS_TOKENS:
        if token in lowered:
            raise CardRenderError("FORBIDDEN_TEMPLATE_EFFECT", f"template contains forbidden token: {token!r}")

    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # Portable font discovery (no hardcoded OS C:/Windows/Fonts assumption): copy only optional bundled fonts if provided.
    custom_fonts_dir = os.environ.get("CONTENTOPS_CAROUSEL_FONTS_DIR", "").strip()
    if custom_fonts_dir and Path(custom_fonts_dir).is_dir():
        fonts_dir = work_dir / "fonts"
        fonts_dir.mkdir(parents=True, exist_ok=True)
        for font_file in Path(custom_fonts_dir).iterdir():
            if font_file.suffix.lower() in (".ttf", ".otf", ".ttc", ".woff2") and font_file.is_file():
                shutil.copy2(font_file, fonts_dir / font_file.name)

    assets_dir = work_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    staged = json.loads(json.dumps(validated_doc))
    used_names: set[str] = set()
    for page in staged["pages"]:
        if page.get("image_path"):
            src = _resolve_asset(str(page["image_path"]), asset_base_dir)
            if src.is_file():
                name = src.name
                stem, suffix = src.stem, src.suffix
                counter = 1
                while name in used_names:
                    name = f"{stem}-{counter}{suffix}"
                    counter += 1
                used_names.add(name)
                shutil.copy2(src, assets_dir / name)
                page["image_path"] = f"assets/{name}"

    injected = json.dumps(staged, ensure_ascii=False).replace("</", "<\\/")
    rendered_html = raw_html.replace("__CARDS_JSON__", injected)
    index_path = work_dir / "index.html"
    index_path.write_text(rendered_html, encoding="utf-8")
    return index_path


def render_cards_json(
    *,
    cards_json_path: Path,
    out_dir: Path,
    skin: Optional[str] = None,
    aspect: Optional[str] = None,
    account_slug: Optional[str] = None,
    receipt_out: Optional[Path] = None,
    prefix: str = "card",
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Compile cards.json -> HTML -> Playwright PNGs with Fail-Fast DOM overflow verification."""
    if not cards_json_path.is_file():
        raise CardRenderError("CARDS_JSON_MISSING", f"cards JSON file not found: {cards_json_path}")
    cards_doc = json.loads(cards_json_path.read_text(encoding="utf-8"))
    base_dir = cards_json_path.parent.resolve()
    validated = validate_cards_doc(
        cards_doc,
        skin=skin,
        aspect=aspect,
        account_slug=account_slug,
        asset_base_dir=base_dir,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    staging_dir = out_dir / f".staging-{validated['skin']}-{validated['aspect'].replace(':', 'x')}"
    index_html = hydrate_carousel_html(validated, work_dir=staging_dir, asset_base_dir=base_dir)

    width = validated["dimensions"]["width"]
    height = validated["dimensions"]["height"]
    pw_payload: Dict[str, Any] = {}

    if not dry_run:
        node_bin = shutil.which("node")
        if not node_bin:
            raise CardRenderError("NODE_NOT_FOUND", "node executable is required for Playwright card rendering")
        mjs = ROOT / "templates" / "carousel" / "render_cards.mjs"
        cmd = [
            node_bin,
            str(mjs),
            "--html", str(index_html),
            "--out-dir", str(out_dir),
            "--width", str(width),
            "--height", str(height),
            "--prefix", prefix,
        ]
        res = hidden_run(cmd, timeout=180, check=False)
        if res.returncode != 0:
            detail = (res.stderr or res.stdout or "").strip()
            code = "DOM_OVERFLOW_DETECTED" if "DOM_OVERFLOW_DETECTED" in detail else "PLAYWRIGHT_RENDER_FAILED"
            try:
                err_doc = json.loads(detail)
                if isinstance(err_doc, dict) and err_doc.get("summary"):
                    detail = f"{err_doc['summary']} | {detail}"
            except ValueError:
                pass
            raise CardRenderError(code, detail[-1800:])
        pw_payload = json.loads(res.stdout or "{}")

    rendered_cards = []
    for item in pw_payload.get("cards") or []:
        p = Path(item["path"])
        rendered_cards.append({
            "page_index": item["page_index"],
            "type": item["type"],
            "path": p.as_posix(),
            "width": item["width"],
            "height": item["height"],
            "sha256": _sha256_file(p) if p.is_file() else None,
            "overflow_passed": bool((item.get("overflow_check") or {}).get("passed", True)),
        })

    receipt: Dict[str, Any] = {
        "schema": CAROUSEL_RENDER_SCHEMA,
        "status": "DRY_RUN_VALIDATED" if dry_run else "PASS",
        "cards_json": cards_json_path.resolve().as_posix(),
        "cards_json_sha256": _sha256_file(cards_json_path),
        "account_slug": validated["account_slug"],
        "skin": validated["skin"],
        "aspect": validated["aspect"],
        "dimensions": validated["dimensions"],
        "staging_html": index_html.as_posix(),
        "card_count": len(rendered_cards) if not dry_run else len(validated["pages"]),
        "overflow_checks": pw_payload.get("overflow_checks") or [],
        "cards": rendered_cards,
        "chromium_executable": pw_payload.get("executablePath"),
        "production_ready": False,
        "publish_authorized": False,
    }
    if receipt_out is not None:
        receipt_out.parent.mkdir(parents=True, exist_ok=True)
        receipt_out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def _card_python() -> str:
    """The interpreter for legacy Easel card tools, defaulting to this one."""
    return os.environ.get("CONTENTOPS_CARD_PYTHON") or sys.executable


def _runner(argv, *, timeout: int = 300):
    """Run one legacy card tool through the repository's hidden-window subprocess layer."""
    return hidden_run(argv, timeout=timeout, check=False)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("project", nargs="?", default=None, help="Project dir (optional when --cards-json is passed)")
    parser.add_argument("--cards-json", default=None, help="Phase 2 deterministic cards.json input")
    parser.add_argument("--skin", default=None, choices=SUPPORTED_SKINS)
    parser.add_argument("--aspect", default=None, choices=tuple(ASPECT_DIMENSIONS))
    parser.add_argument("--account", default=None, help="Account slug for brand.palette DNA")
    parser.add_argument("--prefix", default="card", help="Output PNG prefix (e.g. card-01.png)")
    parser.add_argument("--receipt", default=None, help="Explicit receipt JSON path")
    parser.add_argument("--dry-run", action="store_true", help="Validate schema & hydrate HTML without launching browser")
    parser.add_argument("--html", default=None, help="Legacy HTML file (default: <project>/assets/cards/cards.html)")
    parser.add_argument("--out-dir", default=None, help="PNG output directory")
    parser.add_argument("--selector", default=".card", help="CSS selector per card (legacy mode)")
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1440)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--workbench-runtime", action="store_true", help="Legacy v0.3 runtime guard")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    project: Optional[Path] = None
    if args.project:
        project = Path(args.project)
        if not project.is_absolute():
            project = (ROOT / project).resolve()

    cards_json_path: Optional[Path] = Path(args.cards_json) if args.cards_json else None
    if cards_json_path and not cards_json_path.is_absolute():
        cards_json_path = (ROOT / cards_json_path).resolve()
    if cards_json_path is None and args.html is None and project is not None and (project / "cards.json").is_file():
        cards_json_path = (project / "cards.json").resolve()

    # Phase 2 Deterministic Carousel Engine path
    if cards_json_path is not None:
        out_dir = Path(args.out_dir).resolve() if args.out_dir else (
            (project / "assets" / "cards").resolve() if project else cards_json_path.parent / "cards-out"
        )
        receipt_out = Path(args.receipt).resolve() if args.receipt else (
            (project / "receipts" / "card-render.json").resolve() if project else (out_dir / "card-render.json")
        )
        try:
            receipt = render_cards_json(
                cards_json_path=cards_json_path,
                out_dir=out_dir,
                skin=args.skin,
                aspect=args.aspect,
                account_slug=args.account,
                receipt_out=receipt_out,
                prefix=args.prefix,
                dry_run=bool(args.dry_run),
            )
        except CardRenderError as exc:
            payload = {**exc.as_dict(), "cards_json": cards_json_path.as_posix()}
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else f"BLOCKED ({exc.code}): {exc.detail}")
            return BLOCKED_EXIT
        print(json.dumps(receipt, ensure_ascii=False, indent=2) if args.json else (
            f"status {receipt['status']} skin={receipt['skin']} aspect={receipt['aspect']} cards={receipt['card_count']} receipt={receipt_out.as_posix()}"
        ))
        return 0

    if project is None:
        parser.error("either a <project> directory or --cards-json is required")

    # Legacy HTML/Easel path preserved unchanged for backward compatibility
    try:
        runtime_root = RUNTIME_ROOT
        if args.workbench_runtime:
            raise CardRenderError(
                "CANDIDATE_BROWSER_ISOLATION_REQUIRED",
                "v0.3 card rendering requires a verified isolated browser and candidate output path",
            )
        p = plan(
            project,
            runtime_root=runtime_root,
            html=Path(args.html) if args.html else None,
            out_dir=Path(args.out_dir) if args.out_dir else None,
            selector=args.selector,
            width=args.width,
            height=args.height,
            scale=args.scale,
        )
        receipt = run(p, card_python=_card_python(), runner=_runner, timeout=args.timeout)
    except CardRenderError as exc:
        payload = {**exc.as_dict(), "project": project.as_posix()}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"project    {project.as_posix()}")
            print(f"status     BLOCKED ({exc.code})")
            print(f"detail     {exc.detail}")
        return BLOCKED_EXIT

    target = write_receipt(project, receipt)
    if args.json:
        print(json.dumps({**receipt, "written": target.as_posix()}, ensure_ascii=False, indent=2))
    else:
        print(f"project    {project.as_posix()}")
        print(f"html       {receipt['html']['path']}")
        print(f"cards      {receipt['card_count']}")
        for card in receipt["cards"]:
            mark = "PASS" if card["pass"] else "FAIL"
            print(f"  {mark:4} {card['path']:14} {card['size']}  span {card['span']}  dead {card['bottom_dead']}  gap {card['max_gap']}")
            for problem in card["problems"]:
                print(f"        - {problem}")
        if receipt["ignored_existing"]:
            print(f"ignored    {', '.join(receipt['ignored_existing'])} (not produced by this run)")
        print(f"audit      {receipt['audit_status']}")
        print(f"status     {receipt['status']}")
        print(f"publish    {receipt['publish_authorized']}")
        print(f"receipt    {target.as_posix()}")

    return 0 if receipt["audit_status"] == "PASS" else BLOCKED_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
