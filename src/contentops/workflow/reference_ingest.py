"""Offline multi-platform reference ingestion and VIDEO.md teardown adapter.

Bridges external local downloads (douyin-downloader, WeChat Channels tools,
yt-dlp, generic folders) and structured VIDEO.md teardowns (rea-video or local
offline fallback) into ContentOps peer ledgers, content_breakdown, and
replication observation drafts.

Invariants:
  - Zero network calls, zero paid APIs, zero third-party dependencies.
  - Never emits host absolute paths into manifests, CSV rows, or receipts.
  - Never fabricates public URLs when a local capture lacks one.
  - Never auto-clears rights, approves copy, mutates DNA, or authorizes publish.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlsplit

from contentops.media import content_breakdown
from contentops.workflow import replication as repl

SCHEMA_INGEST = "contentops.reference-ingest/v1"
SCHEMA_VIDEO_MD = "contentops.video-md-breakdown/v1"
SCHEMA_PEER_IMPORT = "contentops.reference-peer-import/v1"

ALLOWED_PLATFORMS = (
    "douyin",
    "shipinhao",
    "bilibili",
    "youtube",
    "xiaohongshu",
    "kuaishou",
    "x",
    "generic",
)

_TIME_TOKEN_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2}(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*s?"
)
_RANGE_SPLIT_RE = re.compile(r"\s*(?:-->|->|[–—~]|(?<=\d)-(?=\d))\s*")
# One line of a rea-video VideoMD v1 timeline block:
#   #01 0.0-5.5 | camera ... | made~ 3D 渲染 38% · 次选 实拍 24% | remake ... | flag ...
_VIDEOMD_SHOT_RE = re.compile(
    r"^#\s*(?P<number>\d+)\s+(?P<start>\d+(?:\.\d+)?)\s*(?:[-–—~]|->)\s*"
    r"(?P<end>\d+(?:\.\d+)?)\s*(?:\|\s*(?P<fields>.*))?$"
)
_VIDEOMD_FIELD_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*~?)\s+(.*)$")
_VIDEOMD_MADE_KEY = "made"
_VIDEOMD_VISUAL_KEYS = ("story", "seen", "act", "camera", "transition", "overlay")
_VIDEOMD_NOTE_KEYS = ("material", "remake", "flag")

_LIVE_TYPES = frozenset(
    {"live", "live_footage", "camera", "talking_head", "filmed", "screen", "screen_recording", "screencast", "real"}
)
_CODE_TYPES = frozenset(
    {"code", "motion", "motion_graphics", "template", "remotion", "hyperframes", "3d", "animation", "diagram", "chart", "ui"}
)
_AI_TYPES = frozenset({"ai", "ai_video", "generated", "avatar", "digital_human", "synthetic"})

_VALID_FUNCTIONS = frozenset(repl.FUNCTIONS)


def _clean_text(value: Any, max_len: int = 240) -> str:
    text = str(value or "").replace("\r", " ").replace("\n", " ").replace("\t", " ")
    text = "".join(ch for ch in text if ord(ch) >= 32)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _ascii_slug(raw: Any, prefix: str = "id") -> str:
    text = str(raw or "").strip()
    if text and text.isascii():
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:56]
        if slug and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug):
            return slug
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def _valid_https_url(url: Any) -> str | None:
    text = str(url or "").strip()
    if not text:
        return None
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.fragment:
        return None
    return text


def _iso_utc(raw: Any) -> str | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        ts = float(raw)
        if ts > 1e12:
            ts = ts / 1000.0
        if ts <= 0:
            return None
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        except (OSError, OverflowError, ValueError):
            return None
    text = str(raw).strip()
    if re.fullmatch(r"\d{8}", text):
        try:
            dt = datetime.strptime(text, "%Y%m%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except ValueError:
            return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.utcoffset() is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return None


def _normalize_platform(raw: Any, *, fallback: str = "generic") -> str:
    text = str(raw or "").strip().lower()
    mapping = {
        "douyin": "douyin",
        "dy": "douyin",
        "tiktok": "douyin",
        "wechat": "shipinhao",
        "wechat_channels": "shipinhao",
        "wx_channel": "shipinhao",
        "wx_channels": "shipinhao",
        "shipinhao": "shipinhao",
        "channels": "shipinhao",
        "bilibili": "bilibili",
        "bili": "bilibili",
        "youtube": "youtube",
        "yt": "youtube",
        "xiaohongshu": "xiaohongshu",
        "xhs": "xiaohongshu",
        "rednote": "xiaohongshu",
        "kuaishou": "kuaishou",
        "x": "x",
        "twitter": "x",
    }
    return mapping.get(text, fallback if fallback in ALLOWED_PLATFORMS else "generic")


def _find_sibling_files(directory: Path, root: Path, stem_hint: str = "") -> tuple[str | None, str | None]:
    media_rel: str | None = None
    transcript_rel: str | None = None
    mp4s = sorted(directory.glob("*.mp4"))
    if stem_hint:
        matched = [p for p in mp4s if stem_hint in p.name]
        if matched:
            mp4s = matched
    if mp4s:
        media_rel = mp4s[0].relative_to(root).as_posix()

    for pattern in ("*.srt", "*.transcript.txt", "*.vtt"):
        cands = sorted(directory.glob(pattern))
        if stem_hint:
            matched = [p for p in cands if stem_hint in p.name]
            if matched:
                cands = matched
        if cands:
            transcript_rel = cands[0].relative_to(root).as_posix()
            break
    return media_rel, transcript_rel


def _parse_metadata_record(
    data: Mapping[str, Any],
    *,
    file_path: Path,
    root: Path,
    platform_hint: str | None = None,
) -> dict[str, Any] | None:
    if not isinstance(data, Mapping):
        return None

    # Detect source shape: douyin-downloader (meta.json / *_data.json), yt-dlp (.info.json), WeChat/generic
    is_douyin = "aweme_id" in data
    is_ytdlp = "extractor_key" in data or ("webpage_url" in data and "uploader" in data)

    if is_douyin:
        platform = _normalize_platform(platform_hint or "douyin", fallback="douyin")
        native_id = str(data.get("aweme_id") or "").strip()
        author_obj = data.get("author")
        author = author_obj.get("nickname") if isinstance(author_obj, Mapping) else author_obj
        title = _clean_text(data.get("desc") or data.get("title") or native_id, 200)
        raw_url = (
            f"https://www.douyin.com/video/{native_id}"
            if native_id
            else (data.get("share_url") or "")
        )
        stats = data.get("statistics") if isinstance(data.get("statistics"), Mapping) else {}
        metric_name = "likes" if stats.get("digg_count") is not None else ""
        metric_value = str(stats["digg_count"]) if stats.get("digg_count") is not None else ""
        raw_dur = data.get("duration")
        duration_s = (
            round(float(raw_dur) / 1000.0, 2)
            if isinstance(raw_dur, (int, float)) and raw_dur > 600
            else (round(float(raw_dur), 2) if isinstance(raw_dur, (int, float)) and raw_dur > 0 else None)
        )
        published_at = _iso_utc(data.get("create_time"))
        source_kind = "douyin_downloader"
    elif is_ytdlp:
        platform = _normalize_platform(platform_hint or data.get("extractor_key"), fallback="generic")
        native_id = str(data.get("id") or "").strip()
        author = data.get("uploader") or data.get("channel") or data.get("creator") or "unknown"
        title = _clean_text(data.get("title") or native_id, 200)
        raw_url = data.get("webpage_url") or data.get("original_url") or ""
        if data.get("view_count") is not None:
            metric_name, metric_value = "views", str(data["view_count"])
        elif data.get("like_count") is not None:
            metric_name, metric_value = "likes", str(data["like_count"])
        else:
            metric_name, metric_value = "", ""
        raw_dur = data.get("duration")
        duration_s = round(float(raw_dur), 2) if isinstance(raw_dur, (int, float)) and raw_dur > 0 else None
        published_at = _iso_utc(data.get("timestamp") or data.get("upload_date"))
        source_kind = "yt_dlp"
    else:
        raw_plat = platform_hint or data.get("platform") or data.get("source_platform")
        if not raw_plat and not any(k in data for k in ("title", "desc", "source_url", "url", "share_url")):
            return None
        platform = _normalize_platform(raw_plat, fallback="generic")
        native_id = str(data.get("id") or data.get("video_id") or data.get("object_id") or "").strip()
        author = data.get("author") or data.get("nickname") or data.get("creator") or "unknown"
        title = _clean_text(data.get("title") or data.get("desc") or data.get("description") or native_id, 200)
        raw_url = data.get("source_url") or data.get("url") or data.get("share_url") or ""
        if data.get("view_count") is not None:
            metric_name, metric_value = "views", str(data["view_count"])
        elif data.get("like_count") is not None:
            metric_name, metric_value = "likes", str(data["like_count"])
        elif data.get("likes") is not None:
            metric_name, metric_value = "likes", str(data["likes"])
        else:
            metric_name, metric_value = "", ""
        raw_dur = data.get("duration_s") or data.get("duration")
        duration_s = round(float(raw_dur), 2) if isinstance(raw_dur, (int, float)) and raw_dur > 0 else None
        published_at = _iso_utc(data.get("published_at") or data.get("publish_time") or data.get("create_time"))
        source_kind = "generic_metadata"

    url = _valid_https_url(raw_url)
    rel_meta = file_path.relative_to(root).as_posix()
    media_rel, transcript_rel = _find_sibling_files(file_path.parent, root, stem_hint=native_id)
    case_seed = f"{platform}-{native_id}" if native_id else f"{platform}-{rel_meta}"
    case_id = _ascii_slug(case_seed, prefix=platform)
    peer_alias = _ascii_slug(author, prefix="peer")

    return {
        "case_id": case_id,
        "platform": platform,
        "source_kind": source_kind,
        "native_id": native_id or case_id,
        "peer_alias": peer_alias,
        "author_label": _clean_text(author, 80) or peer_alias,
        "title": title or case_id,
        "source_url": url,
        "url_status": "CANONICAL_HTTPS" if url else "MISSING_PUBLIC_URL",
        "published_at": published_at,
        "duration_s": duration_s,
        "metric_name": metric_name,
        "metric_value": metric_value,
        "metadata_rel_path": rel_meta,
        "media_rel_path": media_rel,
        "transcript_rel_path": transcript_rel,
    }


def scan_downloads(
    download_root: Path,
    *,
    platform_hint: str | None = None,
    max_files: int = 500,
) -> dict[str, Any]:
    """Scan a local download directory and return normalized host-path-free records."""
    root = Path(download_root).resolve()
    if not root.is_dir():
        raise ValueError("download root does not exist or is not a directory")

    items: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    skipped_files = 0

    candidates: list[Path] = []
    for path in sorted(root.rglob("*.json")):
        if len(candidates) >= max_files:
            break
        if path.is_symlink() or not path.is_file():
            continue
        name = path.name.lower()
        if name.endswith("_comments.json") or name.endswith(".transcript.json"):
            continue
        if (
            name == "meta.json"
            or name.endswith("_data.json")
            or name.endswith(".info.json")
            or name.endswith("_meta.json")
            or name in {"metadata.json", "ingest-manifest.json"}
        ):
            candidates.append(path)

    for path in candidates:
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            skipped_files += 1
            continue

        records = raw.get("items") if isinstance(raw, Mapping) and isinstance(raw.get("items"), list) else [raw]
        for rec in records:
            parsed = _parse_metadata_record(rec, file_path=path, root=root, platform_hint=platform_hint)
            if parsed is None:
                skipped_files += 1
                continue
            if parsed["case_id"] in seen_case_ids:
                continue
            seen_case_ids.add(parsed["case_id"])
            items.append(parsed)

    # Also support download_manifest.jsonl if present (douyin-downloader)
    manifest_jsonl = root / "download_manifest.jsonl"
    if manifest_jsonl.is_file() and not manifest_jsonl.is_symlink():
        try:
            for line in manifest_jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                parsed = _parse_metadata_record(
                    rec, file_path=manifest_jsonl, root=root, platform_hint=platform_hint or "douyin"
                )
                if parsed and parsed["case_id"] not in seen_case_ids:
                    seen_case_ids.add(parsed["case_id"])
                    items.append(parsed)
        except (OSError, ValueError):
            skipped_files += 1

    return {
        "schema": SCHEMA_INGEST,
        "item_count": len(items),
        "skipped_files": skipped_files,
        "items": items,
        "network_called": False,
        "production_ready": False,
        "publish_authorized": False,
    }


def import_to_editorial_peers(
    items: Sequence[Mapping[str, Any]],
    data_dir: Path,
    *,
    topic: str,
    observed_at: str | None = None,
    window: str = "T+24H",
    definition: str = "native_v1",
    organic_paid: str = "unknown",
) -> dict[str, Any]:
    """Import normalized scan items into `.local/editorial-ops/{peers,peer-context}.csv`.

    Deduplicates by case_id and canonical HTTPS source_url; never fabricates URLs.
    """
    import editorial_ops as ops
    import editorial_peers as peers

    ops.slug(topic)
    ops.slug(definition)
    obs_ts = _iso_utc(observed_at) or datetime.now(timezone.utc).isoformat()
    if organic_paid not in {"organic", "paid", "unknown"}:
        raise ValueError("organic_paid must be organic, paid, or unknown")

    directory = ops.init(data_dir)
    peers.init(directory)

    existing_peers = ops.load(directory, "peers.csv")
    existing_ids = {r["case_id"] for r in existing_peers}
    existing_urls = {r["source_url"] for r in existing_peers}

    ctx_path = ops.safe_file(directory, "peer-context.csv")
    with ctx_path.open(encoding="utf-8-sig", newline="") as handle:
        existing_ctx_ids = {r["case_id"] for r in csv.DictReader(handle)}

    new_peer_rows: list[dict[str, str]] = []
    new_ctx_rows: list[dict[str, str]] = []
    skipped_missing_url = 0
    skipped_duplicate = 0

    for item in items:
        url = _valid_https_url(item.get("source_url"))
        if not url:
            skipped_missing_url += 1
            continue
        case_id = _ascii_slug(item.get("case_id") or item.get("native_id") or url, prefix="peer")
        if case_id in existing_ids or url in existing_urls:
            skipped_duplicate += 1
            continue

        platform = _normalize_platform(item.get("platform"), fallback="generic")
        peer_alias = _ascii_slug(item.get("peer_alias") or item.get("author_label") or "peer", prefix="peer")
        title = _clean_text(item.get("title") or case_id, 200)
        metric_name = _clean_text(item.get("metric_name") or "", 40)
        metric_value = _clean_text(item.get("metric_value") or "", 40)
        if not metric_name or not metric_value:
            metric_name, metric_value = "", ""

        peer_row = {
            "case_id": case_id,
            "topic": topic,
            "platform": platform,
            "source_url": url,
            "observed_at": obs_ts,
            "hook": title[:160],
            "format": "video",
            "lesson": "INGESTED_PENDING_TEARDOWN",
            "metric_name": metric_name,
            "metric_value": metric_value,
        }
        ops.validate_source(peer_row)
        new_peer_rows.append(peer_row)
        existing_ids.add(case_id)
        existing_urls.add(url)

        published_at = _iso_utc(item.get("published_at")) or obs_ts
        if case_id not in existing_ctx_ids:
            new_ctx_rows.append(
                {
                    "case_id": case_id,
                    "peer_alias": peer_alias,
                    "published_at": published_at,
                    "definition": definition,
                    "window": window,
                    "organic_paid": organic_paid,
                }
            )
            existing_ctx_ids.add(case_id)

    peers_path = ops.safe_file(directory, "peers.csv")
    if new_peer_rows:
        with peers_path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=ops.FIELDS["peers.csv"])
            writer.writerows(new_peer_rows)

    if new_ctx_rows:
        with ctx_path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=peers.FIELDS)
            writer.writerows(new_ctx_rows)

    return {
        "schema": SCHEMA_PEER_IMPORT,
        "topic": topic,
        "imported": len(new_peer_rows),
        "skipped_missing_url": skipped_missing_url,
        "skipped_duplicate": skipped_duplicate,
        "observed_at": obs_ts,
        "network_called": False,
        "production_ready": False,
        "publish_authorized": False,
    }


def _parse_seconds(token: str) -> float | None:
    text = token.strip().rstrip("sS")
    if not text:
        return None
    if ":" in text:
        parts = text.split(":")
        try:
            nums = [float(p) for p in parts]
        except ValueError:
            return None
        if len(nums) == 2:
            return round(nums[0] * 60.0 + nums[1], 3)
        if len(nums) == 3:
            return round(nums[0] * 3600.0 + nums[1] * 60.0 + nums[2], 3)
        return None
    try:
        val = float(text)
        return round(val, 3) if val >= 0 else None
    except ValueError:
        return None


def _parse_time_range(cell: str) -> tuple[float | None, float | None]:
    parts = _RANGE_SPLIT_RE.split(cell.strip())
    if len(parts) != 2:
        return None, None
    start_s = _parse_seconds(parts[0])
    end_s = _parse_seconds(parts[1])
    if start_s is None or end_s is None or end_s <= start_s:
        return None, None
    return start_s, end_s


def _primary_made_label(raw: Any) -> str:
    """Return the primary production label, before any ``· 次选 …`` alternative.

    ``rea-video`` writes a first choice plus a runner-up on one line
    (``made~ 3D 渲染 38% · 次选 实拍 24%``). Only the primary label may drive the
    production class; otherwise the runner-up silently wins.
    """
    text = str(raw or "")
    for sep in ("·", "•", "|", "次选"):
        if sep in text:
            text = text.split(sep, 1)[0]
    return text.strip()


def _classify_production(raw_type: str) -> tuple[str, bool]:
    primary = _primary_made_label(raw_type) or raw_type
    norm = re.sub(r"[^a-z0-9]+", "_", primary.strip().lower()).strip("_")
    tokens = {tok for tok in norm.split("_") if tok}
    if (
        norm in _LIVE_TYPES
        or bool(tokens & {"screen", "screencast", "live", "filmed", "camera"})
        or "实拍" in primary
        or "录屏" in primary
    ):
        return "must_self_record", True
    if (
        norm in _CODE_TYPES
        or bool(tokens & {"code", "motion", "3d", "template", "diagram", "animation", "remotion", "hyperframes"})
        or "代码" in primary
        or "模板" in primary
        or "动效" in primary
    ):
        return "visual_support_code", False
    if norm in _AI_TYPES or bool(tokens & {"ai", "avatar", "generated", "synthetic"}) or "生成" in primary:
        return "visual_support_generated", False
    return "needs_classification", False


def _infer_function(
    *,
    explicit_fn: str,
    shot_index: int,
    start_s: float | None,
    end_s: float | None,
    visual: str,
    transcript: str,
    production_class: str,
) -> tuple[str, str]:
    cand = re.sub(r"[^a-z0-9]+", "_", explicit_fn.strip().lower()).strip("_")
    if cand in _VALID_FUNCTIONS:
        return cand, "explicit"

    text = f"{visual} {transcript}".lower()
    if shot_index == 0 and (end_s is None or end_s <= 6.0):
        return "hook", "heuristic"
    if any(k in text for k in ("fail", "error", "bug", "翻车", "报错", "失败", "坑")):
        return "failure_or_boundary", "heuristic"
    if any(k in text for k in ("cost", "price", "limit", "成本", "门槛", "劝退", "边界", "局限")):
        return "cost_and_limits", "heuristic"
    if any(k in text for k in ("who", "适合", "不适合", "人群")):
        return "who_its_for", "heuristic"
    if any(k in text for k in ("code", "源码", "函数", "代码")):
        return "key_code", "heuristic"
    if any(k in text for k in ("arch", "diagram", "flow", "架构", "原理", "流程", "rag", "向量")):
        return "architecture_chain", "heuristic"
    if any(k in text for k in ("metric", "benchmark", "latency", "指标", "评测", "实测")):
        return "measured_process", "heuristic"
    if any(k in text for k in ("repo", "github", "复现", "链接")):
        return "repro", "heuristic"
    if production_class == "must_self_record":
        return "measured_process", "heuristic"
    return "transition", "heuristic"


def _frontmatter_fields(markdown_text: str) -> dict[str, Any]:
    """Read leading YAML frontmatter as plain strings plus one nested map level."""
    lines = markdown_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, Any] = {}
    current = ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        top = re.match(r"^([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
        if top:
            key, value = top.group(1), top.group(2).strip().strip("'\"")
            current = key
            fields[key] = value if value else {}
            continue
        nested = re.match(r"^\s+([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
        if nested and current:
            parent = fields.get(current)
            if not isinstance(parent, dict):
                parent = {}
                fields[current] = parent
            parent[nested.group(1)] = nested.group(2).strip().strip("'\"")
    return fields


def _videomd_identity(fields: Mapping[str, Any]) -> tuple[str, str]:
    """Recover ``(source_engine, source_id)`` from a VideoMD v1 frontmatter."""
    generator = fields.get("generator")
    generator_name = ""
    if isinstance(generator, Mapping):
        generator_name = str(generator.get("name") or "").strip()
    if generator_name:
        engine = generator_name
    elif str(fields.get("videomd") or "").strip():
        engine = "rea-video"
    else:
        engine = "rea_video_or_external"
    source_id = str(fields.get("source_id") or "").strip()
    if not source_id:
        source_id = str(fields.get("name") or "").strip()
    if not source_id:
        source = fields.get("source")
        if isinstance(source, Mapping) and source.get("file"):
            source_id = Path(str(source["file"])).stem
    return engine, source_id or "unknown"


def _fenced_block_lines(markdown_text: str, fence: str) -> list[str] | None:
    """Return the body lines of the first ```` ```<fence> ```` block, or None."""
    opener = re.compile(r"^\s*```" + re.escape(fence) + r"\s*$")
    collected: list[str] | None = None
    for line in markdown_text.splitlines():
        if collected is None:
            if opener.match(line):
                collected = []
            continue
        if line.strip().startswith("```"):
            return collected
        collected.append(line)
    return collected


def _map_lists_timeline(map_lines: Sequence[str]) -> bool:
    """Whether a ``videomd-map`` block points at ``video/timeline.md``."""
    for line in map_lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        target = entry.split("|", 1)[0].strip().strip("`").strip()
        if target.replace("\\", "/") == "video/timeline.md":
            return True
    return False


def _safe_timeline_path(base_dir: Path) -> Path:
    """Resolve ``base_dir/video/timeline.md``, refusing symlinks and escapes."""
    root = Path(base_dir).resolve()
    video_dir = root / "video"
    candidate = video_dir / "timeline.md"
    if video_dir.is_symlink() or candidate.is_symlink():
        raise ValueError("video/timeline.md must not be a symlink")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ValueError(
            "VIDEO.md maps to video/timeline.md but no such file exists beside it"
        ) from exc
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("video/timeline.md escapes the directory of VIDEO.md") from exc
    if not resolved.is_file():
        raise ValueError("video/timeline.md is not a regular file")
    return resolved


def _videomd_shots(lines: Sequence[str]) -> list[dict[str, Any]]:
    """Parse the ``#NN start-end | key value | …`` lines of a timeline block."""
    shots: list[dict[str, Any]] = []
    for raw_line in lines:
        entry = raw_line.strip()
        if not entry or entry.startswith("```"):
            continue
        match = _VIDEOMD_SHOT_RE.match(entry)
        if not match:
            continue
        fields: dict[str, str] = {}
        for segment in (match.group("fields") or "").split("|"):
            key_match = _VIDEOMD_FIELD_RE.match(segment.strip())
            if key_match:
                fields.setdefault(key_match.group(1), key_match.group(2).strip())

        def field(name: str, _fields: Mapping[str, str] = fields) -> str:
            for key in (name, f"{name}~"):
                value = _fields.get(key)
                if value:
                    return value
            return ""

        start_s = round(float(match.group("start")), 3)
        end_s = round(float(match.group("end")), 3)
        raw_type = _primary_made_label(field(_VIDEOMD_MADE_KEY)) or "unknown"
        visual = _clean_text(
            " | ".join(
                f"{name}: {value}"
                for name in _VIDEOMD_VISUAL_KEYS
                if (value := field(name))
            ),
            300,
        )
        notes = _clean_text(
            " | ".join(
                f"{name}: {value}" for name in _VIDEOMD_NOTE_KEYS if (value := field(name))
            ),
            300,
        )
        prod_class, evidence_slot = _classify_production(raw_type)
        fn_name, fn_source = _infer_function(
            explicit_fn="",
            shot_index=len(shots),
            start_s=start_s,
            end_s=end_s,
            visual=visual,
            transcript="",
            production_class=prod_class,
        )
        shots.append(
            {
                "index": int(match.group("number")),
                "start_s": start_s,
                "end_s": end_s,
                "raw_type": raw_type,
                "production_class": prod_class,
                "evidence_capable_slot": evidence_slot,
                "function": fn_name,
                "function_source": fn_source,
                "visual": visual,
                "transcript": "",
                "notes": notes,
            }
        )
    if not shots:
        raise ValueError("videomd-timeline block contains no shot lines")
    return shots


def _video_md_result(
    shots: Sequence[Mapping[str, Any]],
    *,
    source_engine: str,
    source_id: str,
    source_format: str,
) -> dict[str, Any]:
    has_timings = all(s["start_s"] is not None and s["end_s"] is not None for s in shots)
    total_s = (
        round(max((s["end_s"] or 0.0) for s in shots), 3) if has_timings and shots else None
    )
    must_record = sum(1 for s in shots if s["production_class"] == "must_self_record")
    visual_code = sum(1 for s in shots if s["production_class"] == "visual_support_code")
    return {
        "schema": SCHEMA_VIDEO_MD,
        "source_id": source_id,
        "source_engine": source_engine,
        "source_format": source_format,
        "shot_count": len(shots),
        "has_measured_timings": has_timings,
        "duration_s": total_s,
        "summary": {
            "must_self_record_shots": must_record,
            "visual_support_code_shots": visual_code,
            "other_shots": len(shots) - must_record - visual_code,
        },
        "shots": [dict(s) for s in shots],
        "advisory_only": True,
        "needs_human_review": True,
    }


def _table_shots(
    headers: Sequence[str], rows: Sequence[Sequence[str]]
) -> list[dict[str, Any]]:
    """Parse the rows of a ContentOps markdown shot table into shot dicts."""

    def _col(names: tuple[str, ...]) -> int | None:
        for idx, h in enumerate(headers):
            for n in names:
                if n in h:
                    return idx
        return None

    idx_time = _col(("time", "range", "时段", "时间"))
    idx_start = _col(("start", "开始"))
    idx_end = _col(("end", "结束"))
    idx_type = _col(("type", "mode", "origin", "制作", "类型"))
    idx_visual = _col(("visual", "scene", "desc", "画面", "镜头"))
    idx_text = _col(("transcript", "audio", "spoken", "文案", "台词", "字幕"))
    idx_fn = _col(("function", "role", "功能", "节拍"))
    idx_notes = _col(("note", "remake", "复刻", "备注"))

    shots: list[dict[str, Any]] = []
    for shot_idx, cells in enumerate(rows):
        start_s: float | None = None
        end_s: float | None = None
        if idx_time is not None:
            start_s, end_s = _parse_time_range(cells[idx_time])
        if (start_s is None or end_s is None) and idx_start is not None and idx_end is not None:
            start_s = _parse_seconds(cells[idx_start])
            end_s = _parse_seconds(cells[idx_end])

        raw_type = cells[idx_type] if idx_type is not None else "unknown"
        visual = _clean_text(cells[idx_visual] if idx_visual is not None else "", 300)
        transcript = _clean_text(cells[idx_text] if idx_text is not None else "", 300)
        explicit_fn = cells[idx_fn] if idx_fn is not None else ""
        notes = _clean_text(cells[idx_notes] if idx_notes is not None else "", 300)

        prod_class, evidence_slot = _classify_production(raw_type)
        fn_name, fn_source = _infer_function(
            explicit_fn=explicit_fn,
            shot_index=shot_idx,
            start_s=start_s,
            end_s=end_s,
            visual=visual,
            transcript=transcript,
            production_class=prod_class,
        )
        shots.append(
            {
                "index": shot_idx + 1,
                "start_s": start_s,
                "end_s": end_s,
                "raw_type": raw_type or "unknown",
                "production_class": prod_class,
                "evidence_capable_slot": evidence_slot,
                "function": fn_name,
                "function_source": fn_source,
                "visual": visual,
                "transcript": transcript,
                "notes": notes,
            }
        )
    return shots


def parse_video_md(markdown_text: str, *, base_dir: Path | None = None) -> dict[str, Any]:
    """Parse an open VIDEO.md into normalized shots and DNA duties.

    Two on-disk shapes are accepted:

    * the ContentOps markdown shot table (``| Shot | Time | Type | … |``);
    * ``rea-video`` VideoMD v1 — a fenced ```` ```videomd-timeline ```` block of
      ``#NN start-end | key value | …`` lines. A root ``VIDEO.md`` that only
      maps ``video/timeline.md`` through its ```` ```videomd-map ```` block is
      followed when ``base_dir`` (the root document's directory) is given, and
      only if the mapped file stays inside ``base_dir`` and is not a symlink.
    """
    if not isinstance(markdown_text, str) or not markdown_text.strip():
        raise ValueError("VIDEO.md content is empty")

    fields = _frontmatter_fields(markdown_text)
    source_engine, source_id = _videomd_identity(fields)
    for line in markdown_text.splitlines()[:25]:
        m_eng = re.match(r"^\s*[-*]?\s*source_engine\s*:\s*([A-Za-z0-9_.-]+)", line, re.IGNORECASE)
        if m_eng:
            source_engine = m_eng.group(1)
        m_id = re.match(r"^\s*[-*]?\s*source_id\s*:\s*([A-Za-z0-9_.-]+)", line, re.IGNORECASE)
        if m_id:
            source_id = m_id.group(1)

    timeline_lines = _fenced_block_lines(markdown_text, "videomd-timeline")
    if timeline_lines is not None:
        return _video_md_result(
            _videomd_shots(timeline_lines),
            source_engine=source_engine,
            source_id=source_id,
            source_format="videomd_v1",
        )

    lines = markdown_text.splitlines()
    headers: list[str] = []
    rows: list[list[str]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and line.endswith("|") and i + 1 < len(lines):
            sep = lines[i + 1].strip()
            if sep.startswith("|") and set(sep.replace("|", "").replace(":", "").replace("-", "").strip()) == set():
                headers = [c.strip().lower() for c in line.strip("|").split("|")]
                i += 2
                while i < len(lines):
                    row_line = lines[i].strip()
                    if not (row_line.startswith("|") and row_line.endswith("|")):
                        break
                    cells = [c.strip() for c in row_line.strip("|").split("|")]
                    if len(cells) < len(headers):
                        cells.extend([""] * (len(headers) - len(cells)))
                    rows.append(cells[: len(headers)])
                    i += 1
                break
        i += 1

    if headers and rows:
        return _video_md_result(
            _table_shots(headers, rows),
            source_engine=source_engine,
            source_id=source_id,
            source_format="shot_table",
        )

    map_lines = _fenced_block_lines(markdown_text, "videomd-map")
    if map_lines is not None and _map_lists_timeline(map_lines):
        if base_dir is None:
            raise ValueError(
                "VIDEO.md maps its shots to video/timeline.md; pass base_dir to load it"
            )
        timeline_path = _safe_timeline_path(Path(base_dir))
        mapped_lines = _fenced_block_lines(
            timeline_path.read_text(encoding="utf-8-sig"), "videomd-timeline"
        )
        if mapped_lines is None:
            raise ValueError("video/timeline.md has no videomd-timeline block")
        return _video_md_result(
            _videomd_shots(mapped_lines),
            source_engine=source_engine,
            source_id=source_id,
            source_format="videomd_v1",
        )

    raise ValueError("VIDEO.md must contain a markdown shot table or a videomd-timeline block")


def _fmt_mmss(sec: float) -> str:
    sec = max(0.0, float(sec))
    mins = int(sec // 60)
    rem = sec - mins * 60
    if abs(rem - round(rem)) < 0.05:
        return f"{mins:02d}:{int(round(rem)):02d}"
    return f"{mins:02d}:{rem:05.2f}"


def _read_transcript(path: Path) -> str:
    """Read one local transcript, or refuse."""
    if not path.is_file():
        raise ValueError(f"no local transcript at {path.name}")
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"the transcript {path.name} is not readable UTF-8 text") from exc


def run_content_breakdown(
    *,
    srt_path: Path | None = None,
    download_dir: Path | None = None,
    case_id: str | None = None,
    source_id: str | None = None,
    duration_ms: int | None = None,
    language: str = "unknown",
) -> dict[str, Any]:
    """Run the offline L1 content breakdown over a local transcript.

    Two local sources are accepted, and exactly one of them:

    * ``srt_path`` — a local ``.srt`` file.
    * ``download_dir`` — a local download folder; one scanned item is selected
      (by ``case_id``, or when the folder holds exactly one item) and its local
      ``.srt`` is read.

    The breakdown is the first tier of
    :func:`contentops.media.content_breakdown.build_content_breakdown`:
    provided subtitles only. There is no network call, no paid API call and no
    OCR tier, so the result is a reading of a local file and nothing more.

    Fail-closed: a missing transcript, an ambiguous folder or a malformed SRT
    raises ``ValueError`` rather than returning an empty breakdown that a
    reader could mistake for "nothing to say".
    """
    if (srt_path is None) == (download_dir is None):
        raise ValueError(
            "give exactly one of srt_path (a local .srt) or download_dir "
            "(a scanned download folder)"
        )

    rel_path = ""
    if srt_path is not None:
        transcript = Path(srt_path)
        if not transcript.is_file():
            raise ValueError(f"no local transcript at {transcript.name}")
        rel_path = transcript.name
        resolved_source_id = source_id or transcript.stem
    else:
        scan = scan_downloads(Path(download_dir))
        items = list(scan.get("items") or [])
        if not items:
            raise ValueError("the download folder holds no usable item to break down")
        if case_id:
            matches = [item for item in items if item.get("case_id") == case_id]
            if not matches:
                raise ValueError(f"no scanned item with case_id {case_id!r}")
            item = matches[0]
        elif len(items) == 1:
            item = items[0]
        else:
            raise ValueError(
                f"the download folder holds {len(items)} items; name one with "
                "--case-id"
            )
        relative = str(item.get("transcript_rel_path") or "")
        if not relative:
            raise ValueError(
                f"the scanned item {item.get('case_id')!r} has no local transcript; "
                "a breakdown needs the .srt that ships with the download"
            )
        root = Path(download_dir).resolve()
        transcript = (root / relative).resolve()
        try:
            transcript.relative_to(root)
        except ValueError as exc:
            raise ValueError("the transcript path escapes the download folder") from exc
        rel_path = transcript.relative_to(root).as_posix()
        resolved_source_id = source_id or str(item.get("case_id") or transcript.stem)
        if duration_ms is None and item.get("duration_s"):
            duration_ms = int(round(float(item["duration_s"]) * 1000))

    text = _read_transcript(Path(srt_path) if srt_path is not None else transcript)
    cues = content_breakdown.parse_srt(text)
    if duration_ms is None and cues:
        duration_ms = max(int(cue["end_ms"]) for cue in cues)

    breakdown = content_breakdown.build_content_breakdown(
        source_id=resolved_source_id,
        language=language,
        duration_ms=duration_ms,
        subtitles=text,
    )
    if breakdown.get("network_called") or breakdown.get("paid_api_called"):
        raise ValueError("the offline breakdown reported a network or paid call")

    return {
        **breakdown,
        "source": {
            "source_id": resolved_source_id,
            "transcript_rel_path": rel_path,
            "transcript_bytes": len(text.encode("utf-8")),
        },
        "production_ready": False,
        "publish_authorized": False,
    }


def build_fallback_video_md(
    *,
    source_id: str,
    duration_s: float,
    scenes: Sequence[Mapping[str, Any]] | None = None,
    srt_text: str | None = None,
    breakdown: Mapping[str, Any] | None = None,
) -> str:
    """Offline fallback VIDEO.md generator when external teardown tools are absent."""
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")

    if breakdown is None and srt_text:
        breakdown = content_breakdown.build_content_breakdown(
            source_id=source_id,
            duration_ms=int(round(duration_s * 1000)),
            subtitles=srt_text,
        )

    spoken = list((breakdown or {}).get("spoken_transcript") or [])
    cleaned_scenes: list[tuple[float, float]] = []
    for item in scenes or []:
        if not isinstance(item, Mapping):
            continue
        # scene_detect.py emits ``contentops.scene-candidates/v1`` records with
        # ``start_seconds``/``end_seconds``; hand-written scenes use ``start_s``/``end_s``.
        raw_start = item.get("start_s")
        raw_end = item.get("end_s")
        if raw_start is None:
            raw_start = item.get("start_seconds")
        if raw_end is None:
            raw_end = item.get("end_seconds")
        try:
            s = float(raw_start)
            e = float(raw_end)
        except (TypeError, ValueError):
            continue
        if 0.0 <= s < e:
            cleaned_scenes.append((round(s, 3), round(min(e, duration_s), 3)))

    if not cleaned_scenes:
        # Uniform fallback beats (3s hook + ~6s slices)
        cleaned_scenes.append((0.0, round(min(3.0, duration_s), 3)))
        cursor = cleaned_scenes[0][1]
        while cursor + 0.25 < duration_s:
            nxt = round(min(cursor + 6.0, duration_s), 3)
            cleaned_scenes.append((cursor, nxt))
            cursor = nxt

    lines = [
        f"# VIDEO.md (Offline Fallback): {source_id}",
        "",
        f"- source_id: {source_id}",
        "- source_engine: offline_fallback",
        f"- duration_s: {round(duration_s, 3)}",
        "- advisory_only: true",
        "- needs_human_review: true",
        "",
        "| Shot | Time | Type | Visual | Transcript | Function | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for idx, (start_s, end_s) in enumerate(cleaned_scenes, 1):
        start_ms = int(round(start_s * 1000))
        end_ms = int(round(end_s * 1000))
        overlap_texts = [
            _clean_text(seg.get("text"), 160)
            for seg in spoken
            if int(seg.get("end_ms", 0)) > start_ms and int(seg.get("start_ms", 0)) < end_ms
        ]
        transcript_cell = " ".join(t for t in overlap_texts if t).replace("|", "/")[:180]
        fn_name, _ = _infer_function(
            explicit_fn="",
            shot_index=idx - 1,
            start_s=start_s,
            end_s=end_s,
            visual="",
            transcript=transcript_cell,
            production_class="needs_classification",
        )
        lines.append(
            f"| {idx} | {_fmt_mmss(start_s)}-{_fmt_mmss(end_s)} | unknown | "
            f"Pending human visual check | {transcript_cell} | {fn_name} | Offline fallback cut |"
        )
    return "\n".join(lines) + "\n"


def _infer_peer_pattern_candidate(
    parsed_video_md: Mapping[str, Any],
    *,
    case_id: str,
    reviewer: str,
) -> dict[str, Any]:
    shots = list(parsed_video_md.get("shots") or [])
    first = shots[0] if shots else {}
    first_text = f"{first.get('visual', '')} {first.get('transcript', '')}".lower()
    all_text = " ".join(
        f"{s.get('visual', '')} {s.get('transcript', '')}" for s in shots
    ).lower()

    if any(k in first_text for k in ("contrast", "vs", "对比", "before", "split")):
        hook_type = "contrast"
    elif any(k in first_text for k in ("?", "？", "why", "为什么", "如何")):
        hook_type = "question"
    elif any(k in first_text for k in ("result", "结论", "效果", "数据")):
        hook_type = "result"
    elif any(k in first_text for k in ("fail", "error", "痛点", "翻车", "坑")):
        hook_type = "problem"
    elif first.get("production_class") == "must_self_record":
        hook_type = "demonstration"
    else:
        hook_type = "unknown"

    if any(k in all_text for k in ("compare", "vs", "对比")):
        narrative = "comparison"
    elif any(k in all_text for k in ("fail", "fix", "解决", "痛点", "problem")):
        narrative = "problem_solution"
    elif any(k in all_text for k in ("step", "tutorial", "walkthrough", "实测", "演示")):
        narrative = "walkthrough"
    else:
        narrative = "explanation"

    if any(k in all_text for k in ("code", "diagram", "arch", "架构", "原理")):
        title_promise = "explanation"
        cover_type = "diagram"
    elif narrative == "comparison":
        title_promise = "comparison"
        cover_type = "result"
    else:
        title_promise = "unknown"
        cover_type = "unknown"

    evidence_shots = [s["index"] for s in shots if s.get("evidence_capable_slot")]
    evidence_loc = (
        f"shots {evidence_shots} (must_self_record)" if evidence_shots else "unverified_needs_human_check"
    )
    return {
        "case_id": _ascii_slug(case_id, prefix="case"),
        "hook_type": hook_type,
        "title_promise": title_promise,
        "cover_type": cover_type,
        "narrative": narrative,
        "evidence_location": evidence_loc,
        "original_application": "PENDING_ORIGINAL_ADAPTATION_BY_FOUNDER",
        "reviewer": _clean_text(reviewer, 80) or "PENDING",
        "status": "CANDIDATE_NEEDS_HUMAN_REVIEW",
        "advisory_only": True,
    }


def build_observation_draft(
    parsed_video_md: Mapping[str, Any],
    *,
    account_slug: str,
    reference_rel_path: str,
    reference_sha256: str,
    duration_s: float,
    observer: str,
    case_id: str = "reference-case",
    rights_cleared_by: str = "",
    rights_decided_at: str = "",
    rights_scope: str = "study_only",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build a `contentops.reference-observation/v1` draft + peer-pattern candidate.

    Leaves `rights.cleared_by` empty unless explicitly supplied by a named human,
    so `replication.probe_reference()` remains fail-closed until cleared.
    """
    if not str(observer or "").strip():
        raise ValueError("observer must name who reviewed the reference")
    if duration_s <= 0:
        raise ValueError("duration_s must be positive")
    if rights_scope not in repl.RIGHTS_SCOPES:
        raise ValueError(f"rights_scope must be one of {repl.RIGHTS_SCOPES}")

    raw_shots = list(parsed_video_md.get("shots") or [])
    if not raw_shots:
        raise ValueError("parsed VIDEO.md contains no shots")

    has_timings = bool(parsed_video_md.get("has_measured_timings"))
    mode = repl.FRAME_VIEWED if has_timings else repl.TRANSCRIPT_ONLY

    obs_shots: list[dict[str, Any]] = []
    prev_end = 0.0
    for s in raw_shots:
        fn_name = str(s.get("function") or "transition")
        if fn_name not in _VALID_FUNCTIONS:
            fn_name = "transition"
        entry: dict[str, Any] = {
            "function": fn_name,
            "evidence": mode,
            "production_class": s.get("production_class", "needs_classification"),
            "evidence_capable_slot": bool(s.get("evidence_capable_slot")),
            "notes": _clean_text(s.get("visual") or s.get("notes") or "", 240),
        }
        if mode == repl.FRAME_VIEWED:
            start_s = max(prev_end, float(s["start_s"]))
            end_s = min(float(duration_s), float(s["end_s"]))
            if end_s <= start_s:
                continue
            entry["start_s"] = round(start_s, 3)
            entry["end_s"] = round(end_s, 3)
            prev_end = end_s
        obs_shots.append(entry)

    if not obs_shots:
        raise ValueError("no valid ordered shots remained within duration_s")

    observation = {
        "schema": repl.SCHEMA_OBSERVATION,
        "account_slug": account_slug,
        "source": {
            "path": reference_rel_path,
            "sha256": reference_sha256,
            "duration_s": round(float(duration_s), 3),
        },
        "observation": {
            "mode": mode,
            "observer": str(observer).strip(),
            "source_engine": parsed_video_md.get("source_engine", "unknown"),
            "source_case_id": _ascii_slug(case_id, prefix="case"),
        },
        "rights": {
            "cleared_by": str(rights_cleared_by or "").strip(),
            "decided_at": str(rights_decided_at or "").strip(),
            "scope": rights_scope,
        },
        "shots": obs_shots,
        "advisory_only": True,
        "production_ready": False,
        "publish_authorized": False,
    }
    candidate = _infer_peer_pattern_candidate(
        parsed_video_md, case_id=case_id, reviewer=observer
    )
    return observation, candidate
