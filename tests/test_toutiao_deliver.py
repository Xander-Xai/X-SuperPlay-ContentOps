"""Unit tests for the unified Toutiao (1024) delivery pipeline."""

from __future__ import annotations

import json
import struct
import sys
import zlib
from pathlib import Path

from workflow_fixtures import legacy_transport_unit_authority  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT, ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from contentops.graphic.toutiao_theme import (
    audit_toutiao_article,
    inspect_raster_image,
    render_markdown_to_toutiao_html,
)
from contentops.publish import x_image
import scripts.toutiao_deliver as toutiao_deliver


def _make_png(path: Path, width: int, height: int) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\xff\xff" * width for _ in range(height))
    idat = zlib.compress(raw)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _sample_md() -> str:
    p1 = "我今天在本地仓库实际跑通了整套命令行脚本，耗时 12 秒，生成了 3 张配图并核验了回执。把规则写成脚本门禁，比口头提示词稳定得多。" * 3
    p2 = "AI编程最怕每次都靠临时Prompt兜底，一旦换行或换人就翻车。把字数、配图尺寸和外链检查全部写进确定性门禁，才能交接给自动化。" * 3
    return (
        "# 忽略的H1标题\n\n"
        f"## 第一部分：真实问题\n\n{p1}\n\n"
        "![图1：真实架构](assets/fig1.png)\n\n"
        "> [!TIP] 先跑通单条链路，再做多平台扩展。\n\n"
        f"## 第二部分：实测结果\n\n{p2}\n\n"
        f"## 第三部分：落地结论\n\n{p1}\n\n"
        "参考项目文档 [Wechatsync](https://github.com/wechatsync/Wechatsync) 的桥接设计。\n"
    )


def test_render_toutiao_html_converts_links_and_callouts() -> None:
    html_out = render_markdown_to_toutiao_html(_sample_md())
    assert "<h1>" not in html_out
    assert "<h2>第一部分：真实问题</h2>" in html_out
    assert "<strong>【实践建议】</strong>" in html_out
    assert "<a " not in html_out
    assert "Wechatsync[1]" in html_out
    assert "<h3>参考资料</h3>" in html_out


def test_audit_blocks_clickbait_and_ai_slop(tmp_path: Path) -> None:
    cover = tmp_path / "assets" / "cover-16x9.png"
    fig1 = tmp_path / "assets" / "fig1.png"
    _make_png(cover, 1600, 900)
    _make_png(fig1, 1600, 900)

    bad_md = "## 小结\n\n值得注意的是，综上所述，不可否认，赋能抓手闭环。" + ("测试正文内容。" * 60)
    html_out = render_markdown_to_toutiao_html(bad_md)
    res = audit_toutiao_article(
        title="震惊！99%的人不知道的秘密",
        md_text=bad_md,
        html_text=html_out,
        project_dir=tmp_path,
        cover_path=cover,
    )
    assert not res["ok"]
    assert any(b.startswith("TITLE_CLICKBAIT") for b in res["blockers"])
    assert any(w.startswith("AI_CLICHE_EXCESS") for w in res["warnings"])
    assert "INLINE_IMAGES_ABSENT" in res["blockers"]


def test_toutiao_deliver_dry_run_passes(tmp_path: Path) -> None:
    cover = tmp_path / "assets" / "cover-16x9.png"
    fig1 = tmp_path / "assets" / "fig1.png"
    _make_png(cover, 1600, 900)
    _make_png(fig1, 1600, 900)

    (tmp_path / "brief.json").write_text(
        json.dumps(
            {
                "account_slug": "x-superplay-1024",
                "account_name": "X超玩·1024",
                "title": "AI编程别再堆Prompt：把规则写成脚本门禁",
                "tags": ["AI编程", "自动化", "工程实践"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (tmp_path / "article.md").write_text(_sample_md(), encoding="utf-8")

    rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png"])
    assert rc == 0
    receipt = json.loads((tmp_path / "toutiao-delivery-receipt-preview.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "DRY_RUN_READY"
    assert receipt["published"] is False
    assert (tmp_path / "article.html").is_file()
    assert (tmp_path / "preview.html").is_file()


@legacy_transport_unit_authority("toutiao")
def test_toutiao_execute_routes_through_draft_attempt_and_blocks_replay(tmp_path: Path) -> None:
    import contextlib
    import io
    import types
    from contentops.platforms import draft_attempts

    cover = tmp_path / "assets" / "cover-16x9.png"
    fig1 = tmp_path / "assets" / "fig1.png"
    _make_png(cover, 1600, 900)
    _make_png(fig1, 1600, 900)
    (tmp_path / "brief.json").write_text(json.dumps({
        "account_slug": "x-superplay-1024",
        "account_name": "X超玩·1024",
        "title": "AI编程别再堆Prompt：把规则写成脚本门禁",
        "tags": ["AI编程", "自动化", "工程实践"],
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "article.md").write_text(_sample_md(), encoding="utf-8")

    calls: list[list[str]] = []
    uploads: list[Path] = []

    class _Sync:
        def __enter__(self):
            return object()

        def __exit__(self, *_exc):
            return False

    class _Context:
        pages = [object()]

    fake_api = types.ModuleType("playwright.sync_api")
    fake_api.sync_playwright = lambda: _Sync()

    @contextlib.contextmanager
    def _fake_bridge(_pw, open_url="", profile_dir=None):
        yield {"token": "t", "context": _Context()}

    def _fake_auth(_context):
        return {"logged_in": True}

    def _fake_upload(_page, img_file):
        uploads.append(img_file)
        return "https://cdn.example/fig1.png"

    def _fake_run_cli(args, *, timeout_ms=0, token=""):
        calls.append(list(args))
        return {"returncode": 1, "stdout": "✗ toutiao\n推送失败\n", "stderr": "", "bridge_connected": True}

    saved = {
        "api": sys.modules.get("playwright.sync_api"),
        "mod": sys.modules.get("playwright"),
        "bridge": toutiao_deliver.bridge_session,
        "auth": toutiao_deliver._probe_toutiao_auth,
        "upload": toutiao_deliver._upload_image_to_toutiao,
        "run": toutiao_deliver.run_cli,
        "root": draft_attempts.ATTEMPT_ROOT,
    }
    try:
        sys.modules["playwright"] = types.ModuleType("playwright")
        sys.modules["playwright.sync_api"] = fake_api
        toutiao_deliver.bridge_session = _fake_bridge
        toutiao_deliver._probe_toutiao_auth = _fake_auth
        toutiao_deliver._upload_image_to_toutiao = _fake_upload
        toutiao_deliver.run_cli = _fake_run_cli
        draft_attempts.ATTEMPT_ROOT = tmp_path / "attempts"
        with contextlib.redirect_stdout(io.StringIO()):
            first_rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png", "--execute"])
            first = json.loads((tmp_path / "toutiao-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
            second_rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png", "--execute"])
            second = json.loads((tmp_path / "toutiao-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    finally:
        if saved["api"] is None:
            sys.modules.pop("playwright.sync_api", None)
        else:
            sys.modules["playwright.sync_api"] = saved["api"]
        if saved["mod"] is None:
            sys.modules.pop("playwright", None)
        else:
            sys.modules["playwright"] = saved["mod"]
        toutiao_deliver.bridge_session = saved["bridge"]
        toutiao_deliver._probe_toutiao_auth = saved["auth"]
        toutiao_deliver._upload_image_to_toutiao = saved["upload"]
        toutiao_deliver.run_cli = saved["run"]
        draft_attempts.ATTEMPT_ROOT = saved["root"]

    assert first_rc == 2, first_rc
    assert first["failed_stage"] == "draft_attempt", first
    assert first["attempt"]["status"] == "unknown_outcome", first["attempt"]
    assert second_rc == 2, second_rc
    assert second["failed_stage"] == "draft_attempt", second
    assert second["attempt"]["status"] == "reconciliation_required", second["attempt"]
    assert len(calls) == 1, calls
    assert len(uploads) == 1, uploads
    assert any((tmp_path / "attempts").iterdir())


def test_toutiao_blocks_legacy_x_account_and_publish_claim(tmp_path: Path) -> None:
    import contextlib
    import io

    _make_png(tmp_path / "assets" / "cover-16x9.png", 1600, 900)
    _make_png(tmp_path / "assets" / "fig1.png", 1600, 900)
    (tmp_path / "article.md").write_text(_sample_md(), encoding="utf-8")
    base = {
        "account_slug": "x-superplay-1024",
        "account_name": "X超玩·1024",
        "title": "AI编程别再堆Prompt：把规则写成脚本门禁",
        "tags": ["AI编程", "自动化", "工程实践"],
    }

    (tmp_path / "brief.json").write_text(json.dumps(
        {**base, "account_slug": "x-superplay-future-intelligence"}, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png"])
    assert rc == 0

    (tmp_path / "brief.json").write_text(json.dumps(
        {**base, "account_slug": "x-superplay-english"}, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png"])
    assert rc == 2
    receipt = json.loads((tmp_path / "toutiao-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "BLOCKED"
    assert receipt["failed_stage"] == "brief_check"
    assert any(b.startswith("ACCOUNT_NOT_ALLOWED") for b in receipt["blockers"])

    (tmp_path / "brief.json").write_text(json.dumps(
        {**base, "publish_authorized": True}, ensure_ascii=False), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        rc = toutiao_deliver.main(["--project", str(tmp_path), "--skip-preview-png"])
    assert rc == 2
    receipt = json.loads((tmp_path / "toutiao-delivery-receipt-attempt.json").read_text(encoding="utf-8"))
    assert any(b.startswith("PUBLISH_AUTHORIZED_CLAIM_REFUSED") for b in receipt["blockers"])
    assert receipt["published"] is False
    assert receipt["publish_authorized"] is False
    assert receipt["production_ready"] is False


def test_inspect_raster_image_reads_once_with_exact_facts_parity(tmp_path: Path) -> None:
    import hashlib

    cover_png = tmp_path / "assets" / "cover.png"
    _make_png(cover_png, 1600, 900)
    png_raw = cover_png.read_bytes()
    png_sha = hashlib.sha256(png_raw).hexdigest()

    # Minimal valid JPEG with SOI + SOF0 (1200x675) + EOI
    sof0_payload = struct.pack(">BHHB", 8, 675, 1200, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    jpeg_raw = b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload + b"\xff\xd9"
    inline_jpg = tmp_path / "assets" / "inline.jpg"
    inline_jpg.write_bytes(jpeg_raw)
    jpg_sha = hashlib.sha256(jpeg_raw).hexdigest()

    # Verify x_image.image_facts_from_bytes exact parity with image_facts(path)
    png_facts_path = x_image.image_facts(cover_png)
    png_facts_mem = x_image.image_facts_from_bytes(png_raw, cover_png.name)
    assert png_facts_mem == png_facts_path
    assert (png_facts_mem.format, png_facts_mem.width, png_facts_mem.height) == ("png", 1600, 900)

    jpg_facts_path = x_image.image_facts(inline_jpg)
    jpg_facts_mem = x_image.image_facts_from_bytes(jpeg_raw, inline_jpg.name)
    assert jpg_facts_mem == jpg_facts_path
    assert (jpg_facts_mem.format, jpg_facts_mem.width, jpg_facts_mem.height) == ("jpeg", 1200, 675)

    # Spy on Path.read_bytes to assert inspect_raster_image reads each file exactly ONCE.
    read_counts: dict[Path, int] = {}
    orig_read_bytes = Path.read_bytes

    def counting_read_bytes(self: Path) -> bytes:
        resolved = self.resolve()
        read_counts[resolved] = read_counts.get(resolved, 0) + 1
        return orig_read_bytes(self)

    Path.read_bytes = counting_read_bytes  # type: ignore[method-assign]
    try:
        png_info = inspect_raster_image(cover_png, min_width=800, require_16_9=True)
        jpg_info = inspect_raster_image(inline_jpg, min_width=600, require_16_9=False)
    finally:
        Path.read_bytes = orig_read_bytes  # type: ignore[method-assign]

    assert read_counts.get(cover_png.resolve(), 0) == 1, f"expected 1 read_bytes on PNG, got {read_counts}"
    assert read_counts.get(inline_jpg.resolve(), 0) == 1, f"expected 1 read_bytes on JPEG, got {read_counts}"
    assert png_info == {"ok": True, "format": "png", "width": 1600, "height": 900, "bytes": len(png_raw)}
    assert jpg_info == {"ok": True, "format": "jpeg", "width": 1200, "height": 675, "bytes": len(jpeg_raw)}
    assert hashlib.sha256(cover_png.read_bytes()).hexdigest() == png_sha
    assert hashlib.sha256(inline_jpg.read_bytes()).hexdigest() == jpg_sha


if __name__ == "__main__":
    import tempfile

    for name, fn, needs_tmp in [
        ("test_render_toutiao_html_converts_links_and_callouts", test_render_toutiao_html_converts_links_and_callouts, False),
        ("test_audit_blocks_clickbait_and_ai_slop", test_audit_blocks_clickbait_and_ai_slop, True),
        ("test_toutiao_deliver_dry_run_passes", test_toutiao_deliver_dry_run_passes, True),
        ("test_toutiao_execute_routes_through_draft_attempt_and_blocks_replay", test_toutiao_execute_routes_through_draft_attempt_and_blocks_replay, True),
        ("test_toutiao_blocks_legacy_x_account_and_publish_claim", test_toutiao_blocks_legacy_x_account_and_publish_claim, True),
        ("test_inspect_raster_image_reads_once_with_exact_facts_parity", test_inspect_raster_image_reads_once_with_exact_facts_parity, True),
    ]:
        if needs_tmp:
            with tempfile.TemporaryDirectory() as td:
                fn(Path(td))
        else:
            fn()
        print(f"[ OK ] {name}")
    print("All 6 toutiao_deliver tests passed.")
