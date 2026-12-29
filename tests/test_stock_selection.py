"""Offline contract tests for stock_selection and stock_media helpers (Slice 423-B3).

CI runs this file directly: ``python tests/test_stock_selection.py``. No network,
no API key, no real media provider, and no ffmpeg/ffprobe binary is required:
video measurements mock ``ffprobe_json`` and ``video_timeline_check``, and
images are synthetic Pillow fixtures in resolved temporary directories.
"""

from __future__ import annotations

import copy
import hashlib
import json
import socket
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
for item in (ROOT / "src", ROOT / "scripts"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))

from contentops.media import rights_gate as rg  # noqa: E402
from contentops.media import stock_media as sm  # noqa: E402
from contentops.media import storyboard_adapter as sa  # noqa: E402
from contentops.workflow.m5_transaction import VideoTransactionError  # noqa: E402

try:
    from contentops.media import stock_selection as ss  # noqa: E402
except ImportError:
    ss = None  # type: ignore[assignment]


PEXELS_PHOTO_PAYLOAD = {
    "photos": [{
        "id": 101,
        "width": 1080,
        "height": 1920,
        "url": "https://www.pexels.com/photo/server-rack-101/",
        "photographer": "Ada",
        "alt": "server rack network cables",
        "src": {
            "original": "https://images.pexels.com/photos/101/photo.jpeg",
            "portrait": "https://images.pexels.com/photos/101/photo.jpeg?w=400&h=600",
        },
    }],
}

PEXELS_VIDEO_PAYLOAD = {
    "videos": [{
        "id": 202,
        "url": "https://www.pexels.com/video/network-rack-202/",
        "image": "https://images.pexels.com/videos/202/preview.jpg?auto=compress",
        "duration": 12,
        "user": {"name": "Bo"},
        "video_files": [
            {
                "file_type": "video/mp4",
                "width": 1080,
                "height": 1920,
                "link": "https://videos.pexels.com/video-files/202/portrait.mp4",
            },
            {
                "file_type": "video/mp4",
                "width": 1920,
                "height": 1080,
                "link": "https://videos.pexels.com/video-files/202/landscape.mp4",
            },
        ],
    }],
}

PIXABAY_PHOTO_PAYLOAD = {
    "hits": [{
        "id": 303,
        "pageURL": "https://pixabay.com/images/server-303/",
        "user": "Cy",
        "tags": "server,rack,network",
        "imageWidth": 2160,
        "imageHeight": 3840,
        "largeImageURL": "https://cdn.pixabay.com/photo/303.jpg",
        "previewURL": "https://cdn.pixabay.com/photo/303-150.jpg?q=1",
    }],
}

PIXABAY_VIDEO_PAYLOAD = {
    "hits": [{
        "id": 404,
        "pageURL": "https://pixabay.com/videos/datacenter-404/",
        "user": "Di",
        "tags": "network,datacenter,server",
        "duration": 9,
        "videos": {
            "large": {
                "url": "https://cdn.pixabay.com/video/404/large.mp4",
                "width": 1920,
                "height": 1080,
            },
            "medium": {
                "url": "https://cdn.pixabay.com/video/404/portrait.mp4",
                "width": 1080,
                "height": 1920,
            },
        },
    }],
}

IMAGE_IDENTITY = {
    "provider": "pexels_photos",
    "provider_id": "101",
    "source_url": "https://www.pexels.com/photo/server-rack-101/",
    "author": "TEST_FIXTURE_SYNTHETIC_AUTHOR",
    "license_id": "Pexels-License",
}

VIDEO_IDENTITY = {
    "provider": "pexels_videos",
    "provider_id": "202",
    "source_url": "https://www.pexels.com/video/network-rack-202/",
    "author": "TEST_FIXTURE_SYNTHETIC_AUTHOR",
    "license_id": "Pexels-License",
}


def _require_ss():
    if ss is None:
        raise AssertionError("contentops.media.stock_selection is not implemented")
    return ss


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _expect_error(code: str, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        text = str(exc)
        if code not in text:
            raise AssertionError(
                f"expected error containing {code!r}, got {type(exc).__name__}: {text}"
            ) from exc
        return exc
    raise AssertionError(f"expected error containing {code!r}, but call succeeded")


def _make_png(path: Path, width: int, height: int, color=(20, 80, 160)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), color).save(path, format="PNG")
    return path


def _make_fake_mp4(path: Path, marker: bytes = b"synthetic-silent-mp4-v1") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + marker)
    return path


def _mock_video_probe(width: int = 1080, height: int = 1920, *,
                      extra_streams: list[dict] | None = None,
                      sar: str = "1:1",
                      side_data: list[dict] | None = None,
                      tags: dict | None = None) -> dict:
    stream: dict = {
        "index": 0,
        "codec_type": "video",
        "codec_name": "h264",
        "width": width,
        "height": height,
        "sample_aspect_ratio": sar,
        "side_data_list": side_data or [],
        "tags": tags or {},
    }
    streams = [stream] + (extra_streams or [])
    return {"streams": streams, "format": {"duration": "2.5"}}


def _mock_timeline(duration_s: float = 2.5, *, ok: bool = True,
                   start_s: float = 0.0, frames: int = 30) -> dict:
    return {
        "ok": ok,
        "video_start_s": start_s,
        "video_end_s": start_s + duration_s,
        "decoded_frames": frames,
    }


def _make_project(tmp_root: Path, *, width: int = 1080, height: int = 1920,
                  account: str = "demo", authored_lines: bool = False) -> tuple[Path, Path, dict]:
    base = Path(tmp_root).resolve()
    root = base / "repo"
    project = root / "projects" / "demo-project"
    project.mkdir(parents=True, exist_ok=True)

    _write_json(root / "config" / "accounts" / f"{account}.json", {
        "schema": "contentops.account-dna/v2",
        "slug": account,
        "evidence": {"manual_recording": "ALLOWED_CROPPED"},
    })
    (project / "project.yaml").write_text(
        f"schema: contentops.project/v1\n"
        f"account_slug: {account}\n"
        f"target:\n"
        f"  resolution: {width}x{height}\n"
        f"  platform: bilibili\n",
        encoding="utf-8",
    )
    main_img = _make_png(project / "assets" / "main.png", width, height, (12, 70, 160))
    _write_json(project / "sources" / "assets.json", {
        "schema": sm.MANIFEST_SCHEMA,
        "assets": [{
            "id": "main",
            "repo_path": "project://assets/main.png",
            "sha256": _sha_bytes(main_img.read_bytes()),
            "permission": "CREATED_BY_OWNER",
            "type": "diagram",
            "generated": True,
            "evidence_capable": False,
        }],
    })
    visual_shots = [
        {
            "shot_id": "primary",
            "segment_id": "C1",
            "asset_id": "main",
            "roll": "A_ROLL",
            "visual_role": "explain",
            "motion_mode": "SOURCE",
            "visual_focus": "Primary architectural explanation",
            "duration_weight": 1,
        },
        {
            "shot_id": "cutaway",
            "segment_id": "C1",
            "roll": "B_ROLL",
            "visual_role": "context",
            "motion_mode": "SOURCE",
            "visual_focus": "Illustrative server rack context cutaway",
            "duration_weight": 1,
        },
    ]
    script = {
        "schema": "contentops.m5-script/v1",
        "lines": [{
            "id": "C1",
            "asset_id": "main",
            "narration": "Synthetic architecture overview line",
            "caption": "Architecture overview",
            "claim": None,
        }],
        "visual_shots": visual_shots,
    }
    _write_json(project / "script" / "script.json", script)
    _write_json(project / "script" / "claims.json", {
        "schema": "contentops.claim-ledger/v1",
        "claims": [],
    })
    if authored_lines:
        lines_doc = {
            "schema": "contentops.authored-lines/v1",
            "beats": [{
                "placement_id": "C1",
                "text": "Synthetic architecture overview line",
            }],
            "visual_shots": copy.deepcopy(visual_shots),
        }
        _write_json(project / "script" / "lines.json", lines_doc)
        _write_json(project / "script" / "asset-map.json", {
            "schema": "contentops.asset-map/v1",
            "mapping": {"primary": "main", "C1": "main"},
        })
    return root, project, script


def _approve_review(project: Path, import_result: dict, *,
                    reviewer: str = "TEST_FIXTURE_REVIEWER",
                    reviewed_at: str = "2026-12-24",
                    mutate=None) -> str:
    mod = _require_ss()
    payload = copy.deepcopy(import_result["unapproved_review_template"])
    payload.update(state="APPROVED", reviewed_by=reviewer, reviewed_at=reviewed_at)
    payload["stock_clip"].update({flag: True for flag in mod.REVIEW_FLAGS})
    if mutate is not None:
        mutate(payload)
    rel = import_result["suggested_review_path"]
    _write_json(project / rel, payload)
    return rel


# ---------------------------------------------------------------------------
# Group A: stock_media helper contract tests
# ---------------------------------------------------------------------------

def test_stock_media_source_identity_and_official_page_validation():
    ok_cases = [
        ("pexels_photos", "101", "https://www.pexels.com/zh-cn/photo/server-rack-101/", "Ada", "Pexels-License", "image"),
        ("pexels_videos", "202", "https://pexels.com/video/202/", "Bo", "Pexels-License", "video"),
        ("pixabay_photos", "303", "https://pixabay.com/images/rack-303/", "Cy", "Pixabay-Content-License", "image"),
        ("pixabay_videos", "404", "https://www.pixabay.com/videos/datacenter-404/", "Di", "Pixabay-Content-License", "video"),
    ]
    for provider, pid, url, author, lic, kind in ok_cases:
        ident = sm.source_identity(provider, pid, url, author, lic, kind)
        assert ident["provider"] == provider
        assert ident["provider_id"] == pid
        assert ident["source_url"] == url
        assert ident["author"] == author
        assert ident["license_id"] == lic
        assert ident["kind"] == kind

    bad_identity_cases = [
        ("unknown", "101", "https://www.pexels.com/photo/101/", "Ada", "Pexels-License", "image"),
        ("pexels_photos", "101", "https://www.pexels.com/photo/101/", "Ada", "Pexels-License", "video"),
        ("pexels_photos", "101", "https://www.pexels.com/photo/101/", "Ada", "MIT", "image"),
        ("pexels_photos", "0101", "https://www.pexels.com/photo/0101/", "Ada", "Pexels-License", "image"),
        ("pexels_photos", "abc", "https://www.pexels.com/photo/abc/", "Ada", "Pexels-License", "image"),
        ("pexels_photos", "101", "https://www.pexels.com/photo/101/", "   ", "Pexels-License", "image"),
        ("pexels_photos", "101", "https://www.pexels.com/photo/101/", "Ada\nEvil", "Pexels-License", "image"),
    ]
    for args in bad_identity_cases:
        _expect_error("STOCK_SOURCE_IDENTITY_INVALID", sm.source_identity, *args)

    bad_page_cases = [
        "http://www.pexels.com/photo/101/",
        "https://evil.example.com/photo/101/",
        "https://user:pass@www.pexels.com/photo/101/",
        "https://www.pexels.com:8443/photo/101/",
        "https://www.pexels.com/photo/101/?ref=track",
        "https://www.pexels.com/photo/101/#frag",
        "https://www.pexels.com/photo/999/",
        "https://www.pexels.com/photo/%31%30%31/",
    ]
    for url in bad_page_cases:
        _expect_error(
            "STOCK_SOURCE_PAGE_MISMATCH",
            sm.source_identity,
            "pexels_photos", "101", url, "Ada", "Pexels-License", "image",
        )

    _expect_error(
        "STOCK_SOURCE_PAGE_KIND_MISMATCH",
        sm.source_identity,
        "pexels_videos", "202", "https://www.pexels.com/photo/202/", "Bo", "Pexels-License", "video",
    )


def test_stock_media_rank_candidates_resets_state_and_enforces_hard_boundaries():
    # Stale accepted/score must be reset; zero keyword overlap is rejected.
    cand = sm.parse_response("pexels_photos", PEXELS_PHOTO_PAYLOAD)[0]
    cand.accepted = True
    cand.score = 999.0
    ranked = sm.rank_candidates([cand], sm.StockQuery(keyword="unrelated ocean mountain"))
    assert ranked[0].accepted is False
    assert ranked[0].score == 0.0
    assert any("relevance unverified" in r for r in ranked[0].reasons)

    # Zero width/height rejected.
    cand.width = 0
    ranked_zero = sm.rank_candidates([cand], sm.StockQuery(keyword="server"))
    assert ranked_zero[0].accepted is False

    # Multi-variant video parsing picks landscape variant for landscape query.
    v_payload = copy.deepcopy(PEXELS_VIDEO_PAYLOAD)
    v_payload["videos"][0]["title"] = "network rack"
    v_query = sm.StockQuery(keyword="network", kind="video", orientation="landscape", min_duration_s=2.0)
    v_rows = sm.rank_candidates(sm.parse_response("pexels_videos", v_payload), v_query)
    assert len(v_rows) == 2
    assert v_rows[0].accepted is True
    assert (v_rows[0].width, v_rows[0].height) == (1920, 1080)
    assert v_rows[1].accepted is False

    # Pixabay photo dimensions are bounded to 1280 for largeImageURL.
    p_photo = sm.parse_response("pixabay_photos", PIXABAY_PHOTO_PAYLOAD)[0]
    assert max(p_photo.width, p_photo.height) <= 1280
    assert (p_photo.width, p_photo.height) == (720, 1280)

    # Request parameter contract matches official APIs.
    p_url = sm._request_for("pexels_videos", v_query, "FAKE").full_url
    x_url = sm._request_for("pixabay_videos", v_query, "FAKE").full_url
    y_url = sm._request_for(
        "pixabay_photos", sm.StockQuery(keyword="network", orientation="portrait", per_page=1), "FAKE"
    ).full_url
    assert "min_duration" not in p_url
    assert "orientation=" not in x_url
    assert "orientation=vertical" in y_url
    assert "safesearch=true" in y_url
    assert "per_page=3" in y_url

    # preview_candidates keeps clean source_url and strips query from preview_url.
    ok_rows = sm.rank_candidates(sm.parse_response("pexels_photos", PEXELS_PHOTO_PAYLOAD),
                                 sm.StockQuery(keyword="server rack", kind="image"))
    previews = sm.preview_candidates(sm.SearchResult("READY", ok_rows))
    assert previews[0]["source_url"] == "https://www.pexels.com/photo/server-rack-101/"
    assert previews[0]["preview_url"] == "https://images.pexels.com/photos/101/photo.jpeg"
    assert previews[0]["accepted"] is True


def test_stock_media_default_network_and_dns_disabled_fail_closed():
    grant = sm.StockAuthorization(granted_by="founder", granted_at="2026-11-09", scope="search_only")
    dl_grant = sm.StockAuthorization(granted_by="founder", granted_at="2026-11-09",
                                     scope="search_and_download", max_downloads=1)
    assert grant.valid() is True
    assert dl_grant.allows_download() is True
    assert sm.StockAuthorization("founder", "9999-01-01", "search_only").valid() is False
    assert sm.StockAuthorization("founder", "not-a-date", "search_only").valid() is False
    assert sm.StockAuthorization("founder", "2026-11-09", "bad_scope").valid() is False
    assert sm.StockAuthorization("founder", "2026-11-09", "search_only", max_downloads=-1).valid() is False
    assert sm.StockAuthorization("founder", "2026-11-09", "search_only", max_downloads=True).valid() is False

    cand = sm.parse_response("pexels_photos", PEXELS_PHOTO_PAYLOAD)[0]
    cand.accepted = True

    with mock.patch("urllib.request.build_opener", side_effect=AssertionError("real network")), \
            mock.patch("socket.getaddrinfo", side_effect=AssertionError("real DNS")):
        _expect_error(
            "STOCK_REAL_NETWORK_DISABLED",
            sm.default_transport,
            urllib.request.Request("https://api.pexels.com/v1/search?query=rack"),
        )
        _expect_error(
            "STOCK_REAL_DNS_DISABLED",
            sm.validate_download_url,
            "https://images.pexels.com/photos/101/photo.jpeg",
            resolver=None,
        )
        _expect_error(
            "STOCK_REAL_DNS_DISABLED",
            sm.validate_download_url,
            "https://images.pexels.com/photos/101/photo.jpeg",
            resolver=socket.getaddrinfo,
        )

        with tempfile.TemporaryDirectory() as raw:
            cache = Path(raw).resolve() / "cache"
            proj = Path(raw).resolve() / "repo" / "projects" / "p1"
            proj.mkdir(parents=True)
            assert sm.search(sm.StockQuery("server"), authorization=grant, cache_root=cache).state == sm.STATE_NOT_AUTHORIZED
            assert sm.search(sm.StockQuery("server"), authorization=grant, cache_root=cache,
                             transport=sm.default_transport, env={"PEXELS_API_KEY": "k"}).state == sm.STATE_NOT_AUTHORIZED
            assert sm.search(sm.StockQuery("server"), authorization=grant, cache_root=cache,
                             transport=lambda _r: (200, {}, b"{}"), env=None).state == sm.STATE_NOT_AUTHORIZED
            assert sm.download(cand, authorization=dl_grant, project_dir=proj)["state"] == "BLOCKED"
            assert sm.download(cand, authorization=dl_grant, project_dir=proj,
                               transport=sm.default_transport, resolver=lambda *_a, **_k: [])["state"] == "BLOCKED"
            assert sm.download(cand, authorization=dl_grant, project_dir=proj,
                               transport=lambda _r: (200, {}, b""), resolver=None)["state"] == "BLOCKED"


def test_stock_media_cache_rejects_corrupt_mismatched_or_linklike_entries():
    with tempfile.TemporaryDirectory() as raw:
        cache_root = Path(raw).resolve() / "cache"
        now = datetime(2026, 12, 24, tzinfo=timezone.utc)
        cache = sm.SearchCache(cache_root, clock=lambda: now)
        query = sm.StockQuery(keyword="server rack", kind="image")
        cache.put("pexels_photos", query, PEXELS_PHOTO_PAYLOAD)
        assert cache.get("pexels_photos", query) == PEXELS_PHOTO_PAYLOAD

        # Tamper provider/schema/query -> ignored (cache miss).
        path = cache.path_for("pexels_photos", query)
        doc = _read_json(path)
        for bad_patch in (
            {"schema": "wrong/v1"},
            {"provider": "pixabay_photos"},
            {"query": {**query.as_dict(), "keyword": "tampered"}},
            {"response": ["not-a-dict"]},
        ):
            _write_json(path, {**doc, **bad_patch})
            assert cache.get("pexels_photos", query) is None
        _write_json(path, doc)

        # Linklike cache path refuses both get and put.
        with mock.patch("contentops.easel.path_safety.is_linklike", return_value=True):
            assert cache.get("pexels_photos", query) is None
            _expect_error("STOCK_CACHE_PATH_INVALID", cache.put, "pexels_photos", query, PEXELS_PHOTO_PAYLOAD)


def test_stock_media_registered_source_and_manifest_helpers():
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw).resolve() / "repo"
        project = root / "projects" / "p1"
        project.mkdir(parents=True)

        # Empty manifest returns empty structure.
        doc, by_id = sm.load_manifest(project)
        assert doc["schema"] == sm.MANIFEST_SCHEMA
        assert by_id == {}

        # Invalid & duplicate manifests fail closed.
        _write_json(project / sm.MANIFEST, {"schema": "wrong/v1", "assets": []})
        _expect_error("STOCK_ASSET_MANIFEST_INVALID", sm.load_manifest, project)
        _write_json(project / sm.MANIFEST, {
            "schema": sm.MANIFEST_SCHEMA,
            "assets": [{"id": "dup"}, {"id": "dup"}],
        })
        _expect_error("STOCK_ASSET_MANIFEST_DUPLICATE", sm.load_manifest, project)
        (project / sm.MANIFEST).unlink()

        # Identity predicates (including case-insensitive STOCK- and stock_provider_id).
        assert sm.is_stock({"origin": "STOCK_PROVIDER"}) is True
        assert sm.is_stock({"origin": "stock_provider"}) is True
        assert sm.is_stock({"type": "EXTERNAL_BROLL_VIDEO"}) is True
        assert sm.is_stock({"id": "STOCK-0123456789abcdef"}) is True
        assert sm.is_stock({"stock_provider_id": "101"}) is True
        assert sm.is_stock({"id": "main", "type": "diagram"}) is False
        assert sm.stock_reference("project://assets/imported/stock/x.mp4") is True
        assert sm.stock_reference(r"project://assets\imported\stock\x.mp4") is True
        assert sm.stock_reference("project://assets/imported/./stock/x.mp4") is True
        assert sm.stock_reference("project://assets/main.png") is False
        assert sm.stock_reference(None) is False

        # Register local supplied bytes cleanly and verify idempotent reuse & refusals.
        stock_file = _make_png(project / "assets" / "imported" / "stock" / "sample.png", 1080, 1920)
        digest = sm.sha_file(stock_file)
        assert sm.stock_path(stock_file) is True
        row = {
            "state": "LOCAL_SUPPLIED",
            "path": "assets/imported/stock/sample.png",
            "sha256": digest,
            "kind": "image",
            **IMAGE_IDENTITY,
        }
        # Outside-root project refused.
        outside = Path(raw).resolve() / "outside"
        outside.mkdir()
        assert sm.register(row, project_dir=outside, repo_root=root)["state"] == "REGISTRATION_REFUSED"

        # Future acquisition date refused.
        assert sm.register(row, project_dir=project, repo_root=root, downloaded_at="9999-01-01")["state"] == "REGISTRATION_REFUSED"

        # Valid registration succeeds as PENDING_HUMAN_REVIEW.
        reg = sm.register(row, project_dir=project, repo_root=root, downloaded_at="2026-12-20")
        assert reg["state"] == "RIGHTS_REVIEW_REQUIRED"
        assert reg["reused"] is False
        assert reg["publish_authorized"] is False
        assert reg["distribution_authorized"] is False
        assert reg["evidence_capable"] is False

        # Reuse returns reused=True without modifying existing review file.
        review_path = project / reg["rights_review"]
        review_before = review_path.read_bytes()
        reg_again = sm.register(row, project_dir=project, repo_root=root, downloaded_at="2026-12-21")
        assert reg_again["reused"] is True
        assert review_path.read_bytes() == review_before

        # Provenance conflict with different provider_id refused.
        conflict_row = {**row, "provider_id": "999", "source_url": "https://www.pexels.com/photo/999/"}
        assert sm.register(conflict_row, project_dir=project, repo_root=root)["state"] == "REGISTRATION_REFUSED"

        # registered_source detects byte mutation and sidecar tamper.
        _, by_id = sm.load_manifest(project)
        asset = by_id[reg["asset_id"]]
        assert sm.is_pending_stock(asset) is True
        path, prov, sidecar = sm.registered_source(project, root, asset)
        assert path == stock_file.resolve()
        assert prov["sha256"] == digest

        sidecar_bytes = sidecar.read_bytes()
        sidecar.write_text(json.dumps({**prov, "author": "TAMPERED"}), encoding="utf-8")
        _expect_error("STOCK_PROVENANCE_CHANGED", sm.registered_source, project, root, asset)
        sidecar.write_bytes(sidecar_bytes)

        stock_bytes = stock_file.read_bytes()
        stock_file.write_bytes(stock_bytes + b"mutated")
        _expect_error("STOCK_LOCAL_BYTES_CHANGED", sm.registered_source, project, root, asset)
        stock_file.write_bytes(stock_bytes)


# ---------------------------------------------------------------------------
# Group B: stock_selection cache planning, target & policy refusals
# ---------------------------------------------------------------------------

def test_plan_cached_empty_cache_returns_needs_local_asset_without_network():
    mod = _require_ss()
    with mock.patch("urllib.request.build_opener", side_effect=AssertionError("network")), \
            mock.patch("socket.getaddrinfo", side_effect=AssertionError("DNS")):
        for width, height, expected_orientation in ((1080, 1920, "portrait"), (1920, 1080, "landscape")):
            with tempfile.TemporaryDirectory() as raw:
                root, project, _ = _make_project(Path(raw), width=width, height=height)
                cache = Path(raw).resolve() / "cache"
                plan = mod.plan_cached(project, root, "cutaway", 1.5, "server rack", kind="video", cache_root=cache)
                assert plan["state"] == "NEEDS_LOCAL_ASSET"
                assert plan["cache_hits"] == 0
                assert plan["requests"] == 0
                assert plan["network_enabled"] is False
                assert plan["production_ready"] is False
                assert plan["publish_authorized"] is False
                assert plan["candidates"] == []
                assert plan["placement"]["target"]["orientation"] == expected_orientation


def test_plan_cached_reads_verified_local_cache_without_network():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1080, height=1920)
        cache_root = Path(raw).resolve() / "cache"
        cache = sm.SearchCache(cache_root)
        query = sm.StockQuery(
            keyword="server rack",
            kind="image",
            orientation="portrait",
            min_duration_s=0.0,
            min_width=1080,
            min_height=1920,
        )
        cache.put("pexels_photos", query, PEXELS_PHOTO_PAYLOAD)

        with mock.patch("urllib.request.build_opener", side_effect=AssertionError("network")), \
                mock.patch("socket.getaddrinfo", side_effect=AssertionError("DNS")):
            plan = mod.plan_cached(project, root, "cutaway", 2.0, "server rack", kind="image", cache_root=cache_root)
        assert plan["state"] == "CACHE_PREVIEW_ONLY"
        assert plan["cache_hits"] == 1
        assert plan["requests"] == 0
        assert plan["network_enabled"] is False
        assert plan["production_ready"] is False
        assert plan["publish_authorized"] is False
        assert len(plan["candidates"]) == 1
        assert plan["candidates"][0]["accepted"] is True
        assert plan["candidates"][0]["source_url"] == "https://www.pexels.com/photo/server-rack-101/"


def test_plan_cached_rejects_bad_keyword_kind_window_and_placement():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, script = _make_project(Path(raw))
        cache = Path(raw).resolve() / "cache"

        # Invalid keyword or kind
        for bad_kw in ("", "   ", "a" * 101, "line\nbreak"):
            _expect_error(
                "STOCK_PUBLIC_NEUTRAL_KEYWORD_REQUIRED",
                mod.plan_cached, project, root, "cutaway", 1.0, bad_kw, cache_root=cache,
            )
        _expect_error(
            "STOCK_PUBLIC_NEUTRAL_KEYWORD_REQUIRED",
            mod.plan_cached, project, root, "cutaway", 1.0, "server", kind="audio", cache_root=cache,
        )

        # Invalid seconds window
        for bad_s in (0.0, 0.05, 61.0, float("nan"), float("inf"), True):
            _expect_error(
                "STOCK_REVIEWED_WINDOW_REQUIRED",
                mod.plan_cached, project, root, "cutaway", bad_s, "server", cache_root=cache,
            )

        # Non-illustrative / A_ROLL / proof / ANIMATE / evidence_ref / blank focus placement refused
        script_path = project / "script" / "script.json"
        for bad_patch in (
            {"roll": "A_ROLL"},
            {"visual_role": "proof"},
            {"motion_mode": "ANIMATE"},
            {"evidence_ref": "claim-1"},
            {"visual_focus": "   "},
        ):
            mutated = copy.deepcopy(script)
            mutated["visual_shots"][1].update(bad_patch)
            _write_json(script_path, mutated)
            _expect_error(
                "STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED",
                mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache,
            )

        # Standalone B-roll work without an A_ROLL main visual is refused.
        broll_only = copy.deepcopy(script)
        broll_only["visual_shots"] = [broll_only["visual_shots"][1]]
        _write_json(script_path, broll_only)
        _expect_error(
            "STOCK_NOT_STANDALONE_WORK",
            mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache,
        )

        # Missing segment cue refused.
        missing_cue = copy.deepcopy(script)
        missing_cue["lines"] = []
        _write_json(script_path, missing_cue)
        _expect_error(
            "STOCK_CUE_REQUIRED",
            mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache,
        )


def test_target_and_root_policy_refusals():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, script = _make_project(Path(raw))
        cache = Path(raw).resolve() / "cache"

        # Project outside trusted repo root
        outside = Path(raw).resolve() / "untrusted"
        outside.mkdir()
        _expect_error(
            "STOCK_PROJECT_OUTSIDE_ROOT",
            mod.plan_cached, outside, root, "cutaway", 1.0, "server", cache_root=cache,
        )

        yaml_path = project / "project.yaml"
        orig_yaml = yaml_path.read_text(encoding="utf-8")

        # Duplicate target block in project.yaml
        yaml_path.write_text(
            orig_yaml + "target:\n  resolution: 1080x1920\n",
            encoding="utf-8",
        )
        _expect_error("STOCK_TARGET_REQUIRED", mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache)

        # Non-native resolution (1:1 square)
        yaml_path.write_text(
            "schema: contentops.project/v1\naccount_slug: demo\ntarget:\n  resolution: 1000x1000\n",
            encoding="utf-8",
        )
        _expect_error("STOCK_NATIVE_TARGET_REQUIRED", mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache)

        # Missing/undeclared account DNA
        yaml_path.write_text(
            "schema: contentops.project/v1\naccount_slug: missing-account\ntarget:\n  resolution: 1080x1920\n",
            encoding="utf-8",
        )
        _expect_error("STOCK_ACCOUNT_REQUIRED", mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache)
        yaml_path.write_text(orig_yaml, encoding="utf-8")

        # Empty visual_shots and duplicate shot_ids
        script_path = project / "script" / "script.json"
        _write_json(script_path, {**script, "visual_shots": []})
        _expect_error("STOCK_EXPLICIT_BROLL_PLAN_REQUIRED", mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache)

        dup = copy.deepcopy(script)
        dup["visual_shots"].append(dict(dup["visual_shots"][1]))
        _write_json(script_path, dup)
        _expect_error("STOCK_PLACEMENT_ID_INVALID", mod.plan_cached, project, root, "cutaway", 1.0, "server", cache_root=cache)


# ---------------------------------------------------------------------------
# Group C: Local silent visual admission (import_local, inventory, review_candidate)
# ---------------------------------------------------------------------------

def test_import_local_image_and_video_admits_silent_native_visual_with_review_template():
    mod = _require_ss()
    # 1. Portrait PNG image admission
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1080, height=1920)
        src_png = _make_png(Path(raw).resolve() / "incoming.png", 1080, 1920, (30, 120, 60))
        res = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.5)
        assert res["state"] == "NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW"
        assert res["reused"] is False
        assert res["requests"] == 0
        assert res["publish_authorized"] is False
        assert res["measured_display"] == {
            "kind": "image",
            "width": 1080,
            "height": 1920,
            "format": "PNG",
            "audio_streams": 0,
            "duration_s": None,
            "decoded_frames": 1,
        }
        tpl = res["unapproved_review_template"]
        assert tpl["state"] == "PENDING_HUMAN_REVIEW"
        assert tpl["reviewed_by"] == ""
        for flag in mod.REVIEW_FLAGS:
            assert tpl["stock_clip"][flag] is False

        # Inventory lists the pending stock asset.
        inv = mod.inventory(project, root)
        assert inv["state"] == "LOCAL_STOCK_INVENTORY"
        assert inv["requests"] == 0
        assert inv["publish_authorized"] is False
        assert len(inv["assets"]) == 1
        assert inv["assets"][0]["asset_id"] == res["asset_id"]
        assert inv["assets"][0]["state"] == "RIGHTS_REVIEW_REQUIRED"

        # review_candidate reproduces the same binding & refuses unknown asset_id.
        rev = mod.review_candidate(project, root, res["asset_id"], "cutaway", 1.5)
        assert rev["state"] == "NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW"
        assert rev["unapproved_review_template"] == tpl
        _expect_error("STOCK_CANDIDATE_NOT_REGISTERED", mod.review_candidate, project, root, "stock-0000000000000000", "cutaway", 1.5)

        # Idempotent re-import returns reused=True without altering manifest bytes.
        manifest_before = (project / sm.MANIFEST).read_bytes()
        again = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.5)
        assert again["reused"] is True
        assert again["asset_id"] == res["asset_id"]
        assert (project / sm.MANIFEST).read_bytes() == manifest_before

    # 2. Landscape silent MP4 admission with mocked ffprobe_json & video_timeline_check
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1920, height=1080)
        src_mp4 = _make_fake_mp4(Path(raw).resolve() / "incoming.mp4")
        with mock.patch.object(mod, "ffprobe_json", return_value=_mock_video_probe(1920, 1080)), \
                mock.patch.object(mod, "video_timeline_check", return_value=_mock_timeline(2.5, frames=30)):
            res = mod.import_local(project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=2.0)
        assert res["state"] == "NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW"
        assert res["measured_display"] == {
            "kind": "video",
            "width": 1920,
            "height": 1080,
            "format": "h264",
            "audio_streams": 0,
            "duration_s": 2.5,
            "decoded_frames": 30,
        }


def test_import_local_refuses_bad_files_links_geometry_audio_duration_and_conflicts():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1080, height=1920)
        base = Path(raw).resolve()

        # Missing file / empty file / linklike source_file
        _expect_error("STOCK_LOCAL_FILE_INVALID", mod.import_local, project, root, base / "missing.png",
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        empty = base / "empty.png"
        empty.write_bytes(b"")
        _expect_error("STOCK_LOCAL_FILE_INVALID", mod.import_local, project, root, empty,
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)

        good_png = _make_png(base / "good.png", 1080, 1920)
        with mock.patch.object(mod, "is_linklike", return_value=True):
            _expect_error("STOCK_LOCAL_FILE_INVALID", mod.import_local, project, root, good_png,
                          **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)

        # Wrong image suffix or mismatched format (PNG saved as .jpg)
        bad_suffix = base / "bad.bmp"
        bad_suffix.write_bytes(b"BM\x00\x00")
        _expect_error("STOCK_LOCAL_IMAGE_FORMAT_INVALID", mod.import_local, project, root, bad_suffix,
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)

        wrong_ext = base / "actually_png.jpg"
        wrong_ext.write_bytes(good_png.read_bytes())
        _expect_error("STOCK_IMAGE_REQUIRES_SINGLE_NORMALIZED_DISPLAY", mod.import_local, project, root, wrong_ext,
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)

        # Wrong geometry (landscape/small image for 1080x1920 portrait target)
        small_png = _make_png(base / "small.png", 640, 360)
        _expect_error("STOCK_ACTUAL_NATIVE_GEOMETRY_MISMATCH", mod.import_local, project, root, small_png,
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)

        # Video with audio stream, non-1:1 SAR, Display Matrix, rotate tag
        src_mp4 = _make_fake_mp4(base / "clip.mp4")
        for bad_probe in (
            _mock_video_probe(1080, 1920, extra_streams=[{"codec_type": "audio", "codec_name": "aac"}]),
            _mock_video_probe(1080, 1920, sar="4:3"),
            _mock_video_probe(1080, 1920, side_data=[{"side_data_type": "Display Matrix"}]),
            _mock_video_probe(1080, 1920, tags={"rotate": "90"}),
        ):
            with mock.patch.object(mod, "ffprobe_json", return_value=bad_probe):
                _expect_error("STOCK_SILENT_SINGLE_NORMALIZED_DISPLAY_REQUIRED",
                              mod.import_local, project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=1.0)

        # Unverified video timeline (ok=False, non-zero start, >60s)
        for bad_tl in (
            _mock_timeline(2.0, ok=False),
            _mock_timeline(2.0, ok=True, start_s=0.1),
            _mock_timeline(65.0, ok=True),
        ):
            with mock.patch.object(mod, "ffprobe_json", return_value=_mock_video_probe(1080, 1920)), \
                    mock.patch.object(mod, "video_timeline_check", return_value=bad_tl):
                _expect_error("STOCK_DISPLAY_TIMELINE_UNVERIFIED",
                              mod.import_local, project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=1.0)

        # Video shorter than requested seconds
        with mock.patch.object(mod, "ffprobe_json", return_value=_mock_video_probe(1080, 1920)), \
                mock.patch.object(mod, "video_timeline_check", return_value=_mock_timeline(0.8, frames=10)):
            _expect_error("STOCK_ACTUAL_VIDEO_TOO_SHORT",
                          mod.import_local, project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=1.5)

        # Provenance conflict on re-import with different provider_id
        mod.import_local(project, root, good_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        _expect_error(
            "STOCK_PROVENANCE_CONFLICT",
            mod.import_local, project, root, good_png,
            **{**IMAGE_IDENTITY, "provider_id": "999", "source_url": "https://www.pexels.com/photo/999/"},
            shot_id="cutaway", seconds=1.0,
        )

        # Target collision when stock file already exists with different bytes
        another_png = _make_png(base / "another.png", 1080, 1920, (200, 10, 10))
        digest = sm.sha_file(another_png)
        collision = project / sm.STOCK_DIR / f"{digest[:16]}-101.png"
        collision.write_bytes(b"different-bytes-at-same-name")
        _expect_error("STOCK_LOCAL_ID_COLLISION", mod.import_local, project, root, another_png,
                      **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)


# ---------------------------------------------------------------------------
# Group D: Named human review & selection (select_reviewed, verify_registered)
# ---------------------------------------------------------------------------

def test_select_reviewed_and_verify_registered_positive_and_idempotent():
    mod = _require_ss()
    for authored_lines in (False, True):
        with tempfile.TemporaryDirectory() as raw:
            root, project, _ = _make_project(Path(raw), authored_lines=authored_lines)
            src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (50, 90, 140))
            imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.2)
            review_ref = _approve_review(project, imported)

            selected = mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.2, review_ref)
            assert selected["state"] == "REVIEWED_BROLL_SELECTED"
            assert selected["asset_id"] == imported["asset_id"]
            assert selected["shot_id"] == "cutaway"
            assert selected["reused"] is False
            assert selected["production_ready"] is False
            assert selected["publish_authorized"] is False
            assert selected["requests"] == 0
            assert selected["next_step"] == "REVIEW_CURRENT_COPY_BEFORE_PRODUCTION"

            # Re-selecting with exact same state is idempotent (reused=True).
            again = mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.2, review_ref)
            assert again["reused"] is True

            # Verify manifest row and verify_registered authority hashes.
            _, rows = sm.load_manifest(project)
            asset = rows[imported["asset_id"]]
            assert asset["permission"] == "LICENSED"
            assert asset["usage_scope"] == sm.STOCK_SCOPE
            assert asset["visual_use_authorized"] is True
            assert asset["distribution_authorized"] is False
            authority = mod.verify_registered(project, root, asset)
            assert authority["asset_sha256"] == asset["sha256"]
            assert authority["rights_review_sha256"] == selected["review_sha256"]
            assert len(authority["placement_sha256"]) == 64

            # In authored_lines mode, both lines.json and asset-map.json were updated.
            if authored_lines:
                assert _read_json(project / mod.ASSET_MAP)["mapping"]["cutaway"] == imported["asset_id"]
                lines_shots = _read_json(project / mod.AUTHORED_LINES)["visual_shots"]
                assert lines_shots[1]["asset_id"] == imported["asset_id"]
            else:
                script_shots = _read_json(project / mod.M5_SCRIPT)["visual_shots"]
                assert script_shots[1]["asset_id"] == imported["asset_id"]


def test_select_reviewed_refuses_missing_review_flags_attribution_and_assignment_violations():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, script = _make_project(Path(raw))
        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (50, 90, 140))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        aid = imported["asset_id"]

        # Unregistered asset refused.
        _expect_error("STOCK_CANDIDATE_NOT_REGISTERED",
                      mod.select_reviewed, project, root, "stock-0000000000000000", "cutaway", 1.0, "assets/x.json")

        # Unapproved template (PENDING_HUMAN_REVIEW) refused.
        pending_ref = imported["suggested_review_path"]
        _write_json(project / pending_ref, imported["unapproved_review_template"])
        _expect_error("STOCK_NAMED_RIGHTS_AND_PLACEMENT_REVIEW_REQUIRED",
                      mod.select_reviewed, project, root, aid, "cutaway", 1.0, pending_ref)

        # Missing each single flag in REVIEW_FLAGS is refused.
        for flag in mod.REVIEW_FLAGS:
            ref = _approve_review(project, imported, mutate=lambda d, f=flag: d["stock_clip"].update({f: False}))
            _expect_error("STOCK_NAMED_RIGHTS_AND_PLACEMENT_REVIEW_REQUIRED",
                          mod.select_reviewed, project, root, aid, "cutaway", 1.0, ref)

        # Changed attribution refused.
        bad_attr_ref = _approve_review(project, imported, mutate=lambda d: d.update(attribution="Someone Else"))
        _expect_error("STOCK_SOURCE_ATTRIBUTION_CHANGED",
                      mod.select_reviewed, project, root, aid, "cutaway", 1.0, bad_attr_ref)

        # Blank reviewer refused by Rights Gate.
        blank_rev_ref = _approve_review(project, imported, reviewer="")
        try:
            mod.select_reviewed(project, root, aid, "cutaway", 1.0, blank_rev_ref)
        except rg.RightsError:
            pass
        else:
            raise AssertionError("expected RightsError for blank reviewed_by")

        # Path escape on review_ref refused.
        _expect_error("VIDEO_TRANSACTION_UNSAFE_PATH",
                      mod.select_reviewed, project, root, aid, "cutaway", 1.0, "../escape.json")

        # Symlink / linklike review_ref refused.
        valid_ref = _approve_review(project, imported)
        with mock.patch("contentops.workflow.m5_transaction.is_linklike",
                        side_effect=lambda p: Path(p).name.endswith(".rights.json")):
            _expect_error("VIDEO_TRANSACTION_UNSAFE_PATH",
                          mod.select_reviewed, project, root, aid, "cutaway", 1.0, valid_ref)

        # Primary cue cannot use stock asset (even with a freshly bound approved review).
        primary_use = copy.deepcopy(script)
        primary_use["lines"][0]["asset_id"] = aid
        _write_json(project / mod.M5_SCRIPT, primary_use)
        primary_ref = _approve_review(project, mod.review_candidate(project, root, aid, "cutaway", 1.0))
        _expect_error("STOCK_CANNOT_BE_PRIMARY_CUE",
                      mod.select_reviewed, project, root, aid, "cutaway", 1.0, primary_ref)

        # Repeat use on another shot refused (even with a freshly bound approved review).
        repeat_use = copy.deepcopy(script)
        repeat_use["visual_shots"].append({
            **repeat_use["visual_shots"][1],
            "shot_id": "cutaway-2",
            "asset_id": aid,
        })
        _write_json(project / mod.M5_SCRIPT, repeat_use)
        repeat_ref = _approve_review(project, mod.review_candidate(project, root, aid, "cutaway", 1.0))
        _expect_error("STOCK_REPEAT_REQUIRES_DISTINCT_REVIEWED_CLIP",
                      mod.select_reviewed, project, root, aid, "cutaway", 1.0, repeat_ref)


def test_verify_registered_refuses_mutated_bytes_provenance_review_and_script_drift():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw))
        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (50, 90, 140))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        aid = imported["asset_id"]

        # Pending (unselected) row refused.
        _, rows = sm.load_manifest(project)
        _expect_error("STOCK_RIGHTS_REVIEW_REQUIRED", mod.verify_registered, project, root, rows[aid])

        # Select validly.
        review_ref = _approve_review(project, imported)
        mod.select_reviewed(project, root, aid, "cutaway", 1.0, review_ref)
        _, rows = sm.load_manifest(project)
        asset = rows[aid]
        assert mod.verify_registered(project, root, asset)["asset_sha256"] == asset["sha256"]

        # distribution_authorized=True refused.
        _expect_error("STOCK_RIGHTS_REVIEW_REQUIRED",
                      mod.verify_registered, project, root, {**asset, "distribution_authorized": True})

        # Mutated asset file bytes refused.
        stock_path = project / asset["repo_relative_path"]
        stock_bytes = stock_path.read_bytes()
        stock_path.write_bytes(stock_bytes + b"tamper")
        _expect_error("STOCK_LOCAL_BYTES_CHANGED", mod.verify_registered, project, root, asset)
        stock_path.write_bytes(stock_bytes)

        # Mutated provenance sidecar refused.
        prov_path = project / asset["source_provenance"]
        prov_bytes = prov_path.read_bytes()
        prov_path.write_bytes(prov_bytes + b" ")
        _expect_error("STOCK_PROVENANCE_CHANGED", mod.verify_registered, project, root, asset)
        prov_path.write_bytes(prov_bytes)

        # Mutated rights review file (even whitespace edit changes digest) refused.
        review_path = project / review_ref
        review_bytes = review_path.read_bytes()
        review_path.write_bytes(review_bytes + b"\n")
        _expect_error("STOCK_RIGHTS_REVIEW_CHANGED", mod.verify_registered, project, root, asset)
        review_path.write_bytes(review_bytes)

        # Mutated visual_focus in script refused.
        script_path = project / mod.M5_SCRIPT
        script_bytes = script_path.read_bytes()
        altered = _read_json(script_path)
        altered["visual_shots"][1]["visual_focus"] = "Different visual meaning"
        _write_json(script_path, altered)
        _expect_error("STOCK_PLACEMENT_OR_SOURCE_STALE", mod.verify_registered, project, root, asset)

        # Clearing asset_id from shot refused.
        unselected = _read_json(script_path)
        unselected["visual_shots"][1].pop("asset_id", None)
        unselected["visual_shots"][1]["visual_focus"] = json.loads(script_bytes)["visual_shots"][1]["visual_focus"]
        _write_json(script_path, unselected)
        _expect_error("STOCK_CURRENT_PLACEMENT_NOT_SELECTED", mod.verify_registered, project, root, asset)
        script_path.write_bytes(script_bytes)


# ---------------------------------------------------------------------------
# Group E: selected_ids, stock_digests, production_manifest_bytes, validate_plan
# ---------------------------------------------------------------------------

def test_selected_ids_stock_digests_and_production_manifest_bytes():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw))

        # Untyped legacy project with no stock returns None from production_manifest_bytes.
        legacy_script = {
            "schema": "contentops.m5-script/v1",
            "lines": [{"id": "C1", "asset_id": "main", "narration": "hi"}],
        }
        _write_json(project / mod.M5_SCRIPT, legacy_script)
        manifest = _read_json(project / sm.MANIFEST)
        assert mod.production_manifest_bytes(project, manifest) is None
        assert mod.selected_ids(project) == {"main"}
        assert mod.stock_digests(manifest["assets"]) == set()

    # Typed project: importing an unused pending stock candidate keeps production_manifest_bytes unchanged;
    # selecting it changes production_manifest_bytes.
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw))
        before_bytes = mod.production_manifest_bytes(project, _read_json(project / sm.MANIFEST))
        assert before_bytes is not None

        unused_png = _make_png(Path(raw).resolve() / "unused.png", 1080, 1920, (11, 22, 33))
        unused = mod.import_local(project, root, unused_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        after_import_manifest = _read_json(project / sm.MANIFEST)
        assert mod.production_manifest_bytes(project, after_import_manifest) == before_bytes
        assert mod.stock_digests(after_import_manifest["assets"]) == {
            unused["unapproved_review_template"]["stock_clip"]["asset_sha256"]
        }

        review_ref = _approve_review(project, unused)
        mod.select_reviewed(project, root, unused["asset_id"], "cutaway", 1.0, review_ref)
        after_select_manifest = _read_json(project / sm.MANIFEST)
        assert mod.selected_ids(project) == {"main", unused["asset_id"]}
        assert mod.production_manifest_bytes(project, after_select_manifest) != before_bytes


def test_validate_plan_positive_and_fail_closed_negatives():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw))
        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (50, 90, 140))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        review_ref = _approve_review(project, imported)
        mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.0, review_ref)

        script = _read_json(project / mod.M5_SCRIPT)
        mod.validate_plan(project, root, script)

        # Primary line pointing to stock refused.
        bad_line = copy.deepcopy(script)
        bad_line["lines"][0]["asset_id"] = imported["asset_id"]
        _expect_error("STOCK_CANNOT_BE_PRIMARY_CUE", mod.validate_plan, project, root, bad_line)

        # Alias row copying stock bytes under a non-stock ID refused.
        manifest_path = project / sm.MANIFEST
        manifest_bytes = manifest_path.read_bytes()
        doc = _read_json(manifest_path)
        alias_file = project / "assets" / "alias.png"
        alias_file.write_bytes(src_png.read_bytes())
        doc["assets"].append({
            "id": "alias-copy",
            "repo_path": "project://assets/alias.png",
            "sha256": sm.sha_file(alias_file),
            "permission": "OWNED",
            "type": "image",
        })
        _write_json(manifest_path, doc)
        alias_script = copy.deepcopy(script)
        alias_script["visual_shots"][0]["asset_id"] = "alias-copy"
        _expect_error("STOCK_ALIAS_REVIEW_REQUIRED", mod.validate_plan, project, root, alias_script)
        manifest_path.write_bytes(manifest_bytes)

        # Pending/unreviewed stock asset on shot refused.
        other_png = _make_png(Path(raw).resolve() / "pending.png", 1080, 1920, (99, 10, 50))
        pending = mod.import_local(project, root, other_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        pending_script = copy.deepcopy(script)
        pending_script["visual_shots"][1]["asset_id"] = pending["asset_id"]
        _expect_error("STOCK_RIGHTS_REVIEW_REQUIRED", mod.validate_plan, project, root, pending_script)

        # Duplicate stock asset across shots / non-B_ROLL refused.
        dup_script = copy.deepcopy(script)
        dup_script["visual_shots"].append({**dup_script["visual_shots"][1], "shot_id": "cutaway-2"})
        _expect_error("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED", mod.validate_plan, project, root, dup_script)

        bad_role_script = copy.deepcopy(script)
        bad_role_script["visual_shots"][1]["visual_role"] = "proof"
        _expect_error("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED", mod.validate_plan, project, root, bad_role_script)

        # Stale shot focus compared to authoritative script refused.
        stale_focus = copy.deepcopy(script)
        stale_focus["visual_shots"][1]["visual_focus"] = "Drifted focus"
        _expect_error("STOCK_PLACEMENT_OR_SOURCE_STALE", mod.validate_plan, project, root, stale_focus)

    # AUTHORED_LINES mode: projected cue narration drift refused.
    with tempfile.TemporaryDirectory() as raw:
        root, project, script = _make_project(Path(raw), authored_lines=True)
        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (50, 90, 140))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        review_ref = _approve_review(project, imported)
        mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.0, review_ref)

        projected = copy.deepcopy(script)
        projected["visual_shots"][1]["asset_id"] = imported["asset_id"]
        mod.validate_plan(project, root, projected)

        projected["lines"][0]["narration"] = "Drifted narration text"
        _expect_error("STOCK_PROJECTED_CUE_STALE", mod.validate_plan, project, root, projected)


# ---------------------------------------------------------------------------
# Group F: verify_selected_shot, verify_board_timing, verify_board
# ---------------------------------------------------------------------------

def test_verify_selected_shot_positive_and_non_stock_passthrough():
    mod = _require_ss()
    # 1. Image stock shot + non-stock shot
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1080, height=1920)
        non_stock_shot = {
            "shot_id": "primary",
            "segment_id": "C1",
            "asset_id": "main",
            "image": "project://assets/main.png",
            "source": "project://assets/main.png",
            "roll": "A_ROLL",
            "visual_role": "explain",
            "motion_mode": "SOURCE",
            "duration": 1.0,
            "duration_s": 1.0,
        }
        assert mod.verify_selected_shot(project, root, non_stock_shot) is None

        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (44, 88, 132))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.2)
        review_ref = _approve_review(project, imported)
        mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.2, review_ref)
        _, rows = sm.load_manifest(project)
        asset = rows[imported["asset_id"]]
        image_shot = {
            "shot_id": "cutaway",
            "segment_id": "C1",
            "asset_id": asset["id"],
            "image": asset["repo_path"],
            "source": asset["repo_path"],
            "roll": "B_ROLL",
            "visual_role": "context",
            "visual_focus": "Illustrative server rack context cutaway",
            "motion_mode": "SOURCE",
            "start": 1.0,
            "end": 2.2,
            "duration": 1.2,
            "duration_s": 1.2,
        }
        auth = mod.verify_selected_shot(project, root, image_shot)
        assert auth is not None
        assert auth["asset_sha256"] == asset["sha256"]

    # 2. Video stock shot (mocked probe/timeline during import & select)
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1920, height=1080)
        src_mp4 = _make_fake_mp4(Path(raw).resolve() / "cutaway.mp4")
        with mock.patch.object(mod, "ffprobe_json", return_value=_mock_video_probe(1920, 1080)), \
                mock.patch.object(mod, "video_timeline_check", return_value=_mock_timeline(2.5, frames=30)):
            imported = mod.import_local(project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=1.5)
            review_ref = _approve_review(project, imported)
            mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.5, review_ref)
        _, rows = sm.load_manifest(project)
        asset = rows[imported["asset_id"]]
        video_shot = {
            "shot_id": "cutaway",
            "segment_id": "C1",
            "asset_id": asset["id"],
            "video": asset["repo_path"],
            "image": asset["repo_path"],
            "source": asset["repo_path"],
            "audio_mode": "dub",
            "roll": "B_ROLL",
            "visual_role": "context",
            "visual_focus": "Illustrative server rack context cutaway",
            "motion_mode": "SOURCE",
            "start": 1.0,
            "end": 2.5,
            "duration": 1.5,
            "duration_s": 1.5,
        }
        auth = mod.verify_selected_shot(project, root, video_shot)
        assert auth is not None
        assert auth["asset_sha256"] == asset["sha256"]


def test_verify_selected_shot_refuses_escape_orphan_alias_kind_and_window_violations():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, _ = _make_project(Path(raw), width=1080, height=1920)

        # Unregistered orphan file under assets/imported/stock via POSIX, Windows \, ./, //
        orphan = project / "assets" / "imported" / "stock" / "orphan.mp4"
        orphan.parent.mkdir(parents=True, exist_ok=True)
        orphan.write_bytes(b"unregistered-orphan")
        for label in (
            "project://assets/imported/stock/orphan.mp4",
            r"project://assets\imported\stock\orphan.mp4",
            "project://assets/imported/./stock/orphan.mp4",
            "project://assets/imported//stock/orphan.mp4",
        ):
            _expect_error(
                "STOCK_",
                mod.verify_selected_shot,
                project, root,
                {"video": label, "roll": "B_ROLL", "visual_role": "context", "motion_mode": "SOURCE"},
            )

        # Import & select a real video shot for boundary mutation tests.
        src_mp4 = _make_fake_mp4(Path(raw).resolve() / "cutaway.mp4")
        with mock.patch.object(mod, "ffprobe_json", return_value=_mock_video_probe(1080, 1920)), \
                mock.patch.object(mod, "video_timeline_check", return_value=_mock_timeline(2.0, frames=24)):
            imported = mod.import_local(project, root, src_mp4, **VIDEO_IDENTITY, shot_id="cutaway", seconds=1.5)
            review_ref = _approve_review(project, imported)
            mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.5, review_ref)
        _, rows = sm.load_manifest(project)
        asset = rows[imported["asset_id"]]
        valid_shot = {
            "shot_id": "cutaway",
            "segment_id": "C1",
            "asset_id": asset["id"],
            "video": asset["repo_path"],
            "image": asset["repo_path"],
            "source": asset["repo_path"],
            "audio_mode": "dub",
            "roll": "B_ROLL",
            "visual_role": "context",
            "visual_focus": "Illustrative server rack context cutaway",
            "motion_mode": "SOURCE",
            "start": 0.5,
            "end": 2.0,
            "duration": 1.5,
            "duration_s": 1.5,
        }
        assert mod.verify_selected_shot(project, root, valid_shot) is not None

        # Path escape / non-string / linklike path refused.
        _expect_error("STOCK_SELECTED_PATH_INVALID", mod.verify_selected_shot, project, root,
                      {**valid_shot, "video": "project://../escape.mp4", "image": None})
        _expect_error("STOCK_SELECTED_PATH_INVALID", mod.verify_selected_shot, project, root,
                      {**valid_shot, "video": None, "image": None})
        with mock.patch("contentops.easel.path_safety.is_linklike", return_value=True):
            _expect_error("STOCK_SELECTED_PATH_INVALID", mod.verify_selected_shot, project, root, valid_shot)

        # Alias copy of stock bytes under a non-stock path & non-stock asset_id refused.
        alias = project / "assets" / "disguised.mp4"
        alias.write_bytes((project / asset["repo_relative_path"]).read_bytes())
        _expect_error("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED", mod.verify_selected_shot, project, root, {
            "shot_id": "primary", "segment_id": "C1", "asset_id": "main",
            "video": "project://assets/disguised.mp4", "source": "project://assets/disguised.mp4",
            "roll": "A_ROLL", "visual_role": "explain", "motion_mode": "SOURCE",
            "duration": 1.0, "duration_s": 1.0,
        })

        # Non-illustrative role / roll / motion_mode / evidence_ref / audio_mode mutations refused.
        for bad_patch in (
            {"roll": "A_ROLL"},
            {"visual_role": "proof"},
            {"motion_mode": "ANIMATE"},
            {"evidence_ref": "C1"},
            {"audio_mode": "native"},
            {"source": "project://assets/main.png"},
        ):
            _expect_error("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED",
                          mod.verify_selected_shot, project, root, {**valid_shot, **bad_patch})

        # Stale placement metadata refused.
        _expect_error("STOCK_PLACEMENT_OR_SOURCE_STALE",
                      mod.verify_selected_shot, project, root, {**valid_shot, "visual_focus": "Wrong focus"})
        _expect_error("STOCK_PLACEMENT_OR_SOURCE_STALE",
                      mod.verify_selected_shot, project, root, {**valid_shot, "shot_id": "other-shot"})

        # Display kind mismatch (video asset rendered only as image) refused.
        _expect_error("STOCK_SELECTED_DISPLAY_KIND_MISMATCH",
                      mod.verify_selected_shot, project, root, {**valid_shot, "video": None, "audio_mode": None})

        # Composer duration / span mismatch refused.
        _expect_error("AB_ROLL_COMPOSER_DURATION_MISMATCH",
                      mod.verify_selected_shot, project, root, {**valid_shot, "duration": 60.0})
        _expect_error("AB_ROLL_COMPOSER_DURATION_MISMATCH",
                      mod.verify_selected_shot, project, root, {k: v for k, v in valid_shot.items() if k != "duration"})
        _expect_error("AB_ROLL_COMPOSER_SPAN_MISMATCH",
                      mod.verify_selected_shot, project, root, {**valid_shot, "end": 5.0})

        # Window exceeding reviewed max_seconds refused.
        _expect_error("STOCK_SELECTED_WINDOW_EXCEEDS_REVIEWED_CLIP",
                      mod.verify_selected_shot, project, root,
                      {**valid_shot, "start": 0.0, "end": 1.8, "duration": 1.8, "duration_s": 1.8})


def test_verify_board_and_verify_board_timing_boundaries():
    mod = _require_ss()
    with tempfile.TemporaryDirectory() as raw:
        root, project, script = _make_project(Path(raw), width=1080, height=1920)
        non_stock_board = {
            "shots": [{
                "shot_id": "primary",
                "segment_id": "C1",
                "asset_id": "main",
                "image": "project://assets/main.png",
                "source": "project://assets/main.png",
                "roll": "A_ROLL",
                "visual_role": "explain",
                "motion_mode": "SOURCE",
                "duration": 1.0,
                "duration_s": 1.0,
            }]
        }
        # No stock shots -> verify_board returns False and verify_board_timing is a no-op.
        assert mod.verify_board(project, root, non_stock_board) is False
        assert mod.verify_board_timing(project, script, non_stock_board) is None

        # Import and select a stock image shot.
        src_png = _make_png(Path(raw).resolve() / "cutaway.png", 1080, 1920, (70, 100, 130))
        imported = mod.import_local(project, root, src_png, **IMAGE_IDENTITY, shot_id="cutaway", seconds=1.0)
        review_ref = _approve_review(project, imported)
        mod.select_reviewed(project, root, imported["asset_id"], "cutaway", 1.0, review_ref)
        _, rows = sm.load_manifest(project)
        asset = rows[imported["asset_id"]]
        stock_shot = {
            "shot_id": "cutaway",
            "segment_id": "C1",
            "asset_id": asset["id"],
            "image": asset["repo_path"],
            "source": asset["repo_path"],
            "roll": "B_ROLL",
            "visual_role": "context",
            "visual_focus": "Illustrative server rack context cutaway",
            "motion_mode": "SOURCE",
            "start": 1.0,
            "end": 2.0,
            "duration": 1.0,
            "duration_s": 1.0,
        }
        stock_board = {"shots": [non_stock_board["shots"][0], stock_shot]}
        current_script = _read_json(project / mod.M5_SCRIPT)

        # Positive flow with mocked storyboard_adapter timing & roll authority.
        timing_calls = []
        authority_calls = []

        def ok_timing(proj, scr, brd):
            timing_calls.append((proj, scr, brd))
            return {"cutaway": {"segment_id": "C1", "start": 1.0, "end": 2.0, "duration": 1.0}}

        def ok_authority(proj, rt, scr):
            authority_calls.append((proj, rt, scr))
            return {"cutaway": {"selected": asset["id"]}}

        with mock.patch.object(sa, "verify_current_board_timing", side_effect=ok_timing, create=True), \
                mock.patch.object(sa, "current_roll_authority", side_effect=ok_authority, create=True):
            assert mod.verify_board(project, root, stock_board) is True
            assert len(timing_calls) == 1
            assert len(authority_calls) == 1

        # verify_board_timing translates AB_ROLL_CURRENT_* into STOCK_CURRENT_*.
        with mock.patch.object(
            sa,
            "verify_current_board_timing",
            side_effect=sa.StoryboardContractError("AB_ROLL_CURRENT_CUE_INTERVAL_CHANGED"),
            create=True,
        ):
            _expect_error("STOCK_CURRENT_CUE_INTERVAL_CHANGED",
                          mod.verify_board_timing, project, current_script, stock_board)

        # Falsy current_roll_authority fails closed with STOCK_CURRENT_STORYBOARD_REQUIRED.
        with mock.patch.object(sa, "verify_current_board_timing", side_effect=ok_timing, create=True), \
                mock.patch.object(sa, "current_roll_authority", return_value=None, create=True):
            _expect_error("STOCK_CURRENT_STORYBOARD_REQUIRED", mod.verify_board, project, root, stock_board)

        # StoryboardContractError from current_roll_authority translates to StockSelectionError.
        with mock.patch.object(sa, "verify_current_board_timing", side_effect=ok_timing, create=True), \
                mock.patch.object(
                    sa,
                    "current_roll_authority",
                    side_effect=sa.StoryboardContractError("AB_ROLL_STORYBOARD_STALE"),
                    create=True,
                ):
            _expect_error("AB_ROLL_STORYBOARD_STALE", mod.verify_board, project, root, stock_board)


TESTS = [
    test_stock_media_source_identity_and_official_page_validation,
    test_stock_media_rank_candidates_resets_state_and_enforces_hard_boundaries,
    test_stock_media_default_network_and_dns_disabled_fail_closed,
    test_stock_media_cache_rejects_corrupt_mismatched_or_linklike_entries,
    test_stock_media_registered_source_and_manifest_helpers,
    test_plan_cached_empty_cache_returns_needs_local_asset_without_network,
    test_plan_cached_reads_verified_local_cache_without_network,
    test_plan_cached_rejects_bad_keyword_kind_window_and_placement,
    test_target_and_root_policy_refusals,
    test_import_local_image_and_video_admits_silent_native_visual_with_review_template,
    test_import_local_refuses_bad_files_links_geometry_audio_duration_and_conflicts,
    test_select_reviewed_and_verify_registered_positive_and_idempotent,
    test_select_reviewed_refuses_missing_review_flags_attribution_and_assignment_violations,
    test_verify_registered_refuses_mutated_bytes_provenance_review_and_script_drift,
    test_selected_ids_stock_digests_and_production_manifest_bytes,
    test_validate_plan_positive_and_fail_closed_negatives,
    test_verify_selected_shot_positive_and_non_stock_passthrough,
    test_verify_selected_shot_refuses_escape_orphan_alias_kind_and_window_violations,
    test_verify_board_and_verify_board_timing_boundaries,
]


def main() -> int:
    discovered = sorted(
        name for name, value in globals().items()
        if name.startswith("test_") and callable(value)
    )
    listed = [fn.__name__ for fn in TESTS]
    if sorted(listed) != discovered:
        missing = sorted(set(discovered) - set(listed))
        extra = sorted(set(listed) - set(discovered))
        raise SystemExit(f"test registry mismatch: missing={missing} extra={extra}")
    failures = []
    for fn in TESTS:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            import traceback

            failures.append((fn.__name__, exc))
            print(f"FAIL {fn.__name__}: {type(exc).__name__}: {exc}")
            traceback.print_exc()
        else:
            print(f"PASS {fn.__name__}")
    print(f"\n{len(TESTS) - len(failures)} passed, {len(failures)} failed, {len(TESTS)} total")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
