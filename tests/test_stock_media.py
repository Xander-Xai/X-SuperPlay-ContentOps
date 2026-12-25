"""Offline contract tests for the Pexels/Pixabay B-roll layer.

CI runs this file directly: ``python tests/test_stock_media.py``. No API key,
no network, no paid call. Every provider response is injected through the
transport so parsing, ranking, 429 handling, cache reuse, URL refusal and the
rights gate are all exercised for real.
"""

from __future__ import annotations

import json
import socket
import sys
import tempfile
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contentops.media import stock_media as sm  # noqa: E402

PEXELS_PHOTO = {
    "photos": [{
        "id": 101, "width": 1080, "height": 1920,
        "url": "https://www.pexels.com/photo/101/",
        "photographer": "Ada", "alt": "server rack network cables",
        "src": {"original": "https://images.pexels.com/photos/101/photo.jpeg",
                "portrait": "https://images.pexels.com/photos/101/photo.jpeg?w=400"},
    }],
}
PEXELS_VIDEO = {
    "videos": [{
        "id": 202, "url": "https://www.pexels.com/video/202/",
        "image": "https://images.pexels.com/videos/202/preview.jpg",
        "duration": 12, "user": {"name": "Bo"},
        "video_files": [{"file_type": "video/mp4", "width": 1080, "height": 1920,
                         "link": "https://videos.pexels.com/video-files/202/202-hd.mp4"}],
    }],
}
PIXABAY_PHOTO = {
    "hits": [{
        "id": 303, "pageURL": "https://pixabay.com/images/303/", "user": "Cy",
        "tags": "server,rack,network", "imageWidth": 1080, "imageHeight": 1920,
        "largeImageURL": "https://cdn.pixabay.com/photo/303.jpg",
        "previewURL": "https://cdn.pixabay.com/photo/303-150.jpg",
    }],
}
PIXABAY_VIDEO = {
    "hits": [{
        "id": 404, "pageURL": "https://pixabay.com/videos/404/", "user": "Di",
        "tags": "network,datacenter", "duration": 9,
        "videos": {"large": {"url": "https://cdn.pixabay.com/video/404/large.mp4",
                             "width": 1080, "height": 1920}},
    }],
}

GRANT = sm.StockAuthorization(granted_by="founder", granted_at="2026-11-09",
                             scope="search_only")
DOWNLOAD_GRANT = sm.StockAuthorization(granted_by="founder", granted_at="2026-11-09",
                                      scope="search_and_download", max_downloads=1)


def _payload_for(url: str):
    if "v1/videos/search" in url:
        return PEXELS_VIDEO
    if "v1/search" in url:
        return PEXELS_PHOTO
    if "/api/videos/" in url:
        return PIXABAY_VIDEO
    if "/api/" in url:
        return PIXABAY_PHOTO
    return {}


def _ok_transport(calls=None):
    def transport(request):
        if calls is not None:
            calls.append(request.full_url)
        return 200, {}, json.dumps(_payload_for(request.full_url)).encode("utf-8")
    return transport


def _public_resolver(*_args, **_kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


class ParseTests(unittest.TestCase):
    def test_all_four_provider_responses_parse(self):
        cases = [("pexels_photos", PEXELS_PHOTO, "image", "Ada", "Pexels-License"),
                 ("pexels_videos", PEXELS_VIDEO, "video", "Bo", "Pexels-License"),
                 ("pixabay_photos", PIXABAY_PHOTO, "image", "Cy", "Pixabay-Content-License"),
                 ("pixabay_videos", PIXABAY_VIDEO, "video", "Di", "Pixabay-Content-License")]
        for provider, payload, kind, author, license_id in cases:
            with self.subTest(provider=provider):
                rows = sm.parse_response(provider, payload)
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual(row.kind, kind)
                self.assertEqual(row.author, author)
                self.assertEqual(row.license_id, license_id)
                self.assertTrue(row.download_url.startswith("https://"))
                self.assertFalse(row.as_dict()["evidence_capable"])
                self.assertEqual(row.as_dict()["visual_role_allowlist"], ["context", "transition"])

    def test_malformed_payload_is_skipped_not_fatal(self):
        self.assertEqual(sm.parse_response("pexels_photos", {"photos": [None, 3, {}]}), [])
        with self.assertRaises(sm.StockMediaError):
            sm.parse_response("unknown-provider", {})


class RankTests(unittest.TestCase):
    def test_portrait_relevant_candidate_accepted(self):
        query = sm.StockQuery(keyword="server rack", kind="image")
        rows = sm.rank_candidates(sm.parse_response("pexels_photos", PEXELS_PHOTO), query)
        self.assertTrue(rows[0].accepted, rows[0].reasons)
        self.assertGreater(rows[0].score, 0)

    def test_wrong_ratio_duration_and_bad_url_are_rejected_with_reasons(self):
        bad_ratio = {"photos": [{"id": 9, "width": 1920, "height": 1080,
                                 "photographer": "E", "alt": "server rack",
                                 "src": {"original": "https://images.pexels.com/x.jpg"}}]}
        rows = sm.rank_candidates(sm.parse_response("pexels_photos", bad_ratio),
                                  sm.StockQuery(keyword="server rack", kind="image"))
        self.assertFalse(rows[0].accepted)
        self.assertTrue(any("aspect ratio" in r for r in rows[0].reasons))
        too_short = {"hits": [{"id": 8, "pageURL": "https://pixabay.com/videos/8/",
                               "user": "F", "tags": "network", "duration": 120,
                               "videos": {"large": {"url": "https://cdn.pixabay.com/v/8.mp4",
                                                    "width": 1080, "height": 1920}}}]}
        rows = sm.rank_candidates(sm.parse_response("pixabay_videos", too_short),
                                  sm.StockQuery(keyword="network", kind="video"))
        self.assertFalse(rows[0].accepted)
        self.assertTrue(any("duration" in r for r in rows[0].reasons))
        evil = sm.Candidate("pexels_photos", "image", "x", "http://127.0.0.1/a.jpg",
                            "", "", "Pexels-License", 1080, 1920,
                            description="server rack")
        rows = sm.rank_candidates([evil], sm.StockQuery(keyword="server rack"))
        self.assertFalse(rows[0].accepted)


class SearchPolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name) / "cache"

    def test_no_explicit_authorization_means_no_network(self):
        calls = []
        result = sm.search(sm.StockQuery(keyword="server rack"), authorization=None,
                           cache_root=self.cache, transport=_ok_transport(calls),
                           env={"PEXELS_API_KEY": "k"})
        self.assertEqual(result.state, sm.STATE_NOT_AUTHORIZED)
        self.assertEqual(calls, [])
        self.assertEqual(result.requests, 0)

    def test_missing_key_is_a_normal_state_and_main_flow_can_continue_locally(self):
        calls = []
        result = sm.search(sm.StockQuery(keyword="server rack"), authorization=GRANT,
                           cache_root=self.cache, transport=_ok_transport(calls), env={})
        self.assertEqual(result.state, sm.STATE_NO_CREDENTIALS)
        self.assertEqual(calls, [])
        self.assertIn("PEXELS_API_KEY", result.errors[0]["missing_env"])

    def test_429_reports_retry_after_without_resubmitting(self):
        calls = []
        def limited(request):
            calls.append(request.full_url)
            return 429, {"Retry-After": "120"}, b""
        result = sm.search(sm.StockQuery(keyword="server rack"), authorization=GRANT,
                           cache_root=self.cache, transport=limited,
                           env={"PEXELS_API_KEY": "k"})
        self.assertEqual(result.state, sm.STATE_RATE_LIMITED)
        self.assertEqual(result.retry_after_s, 120)
        self.assertEqual(len(calls), 1)
        self.assertIn("no automatic re-submit", result.errors[0]["reason"])

    def test_search_response_is_cached_for_at_least_24h_and_then_expires(self):
        clock = {"now": datetime(2026, 11, 9, tzinfo=timezone.utc)}
        now = lambda: clock["now"]
        calls = []
        args = dict(authorization=GRANT, cache_root=self.cache,
                    transport=_ok_transport(calls), env={"PEXELS_API_KEY": "k"}, clock=now)
        first = sm.search(sm.StockQuery(keyword="server rack"), **args)
        self.assertEqual(first.state, sm.STATE_READY)
        self.assertEqual(first.requests, 1)
        clock["now"] = clock["now"] + timedelta(hours=23, minutes=59)
        second = sm.search(sm.StockQuery(keyword="server rack"), **args)
        self.assertEqual(second.cache_hits, 1)
        self.assertEqual(second.requests, 0)
        self.assertEqual(len(calls), 1)
        clock["now"] = clock["now"] + timedelta(hours=1)
        third = sm.search(sm.StockQuery(keyword="server rack"), **args)
        self.assertEqual(third.cache_hits, 0)
        self.assertEqual(third.requests, 1)
        self.assertEqual(len(calls), 2)

    def test_bad_provider_response_is_not_cached_as_success(self):
        def broken(_request):
            return 200, {}, b"<html>not json</html>"
        result = sm.search(sm.StockQuery(keyword="server rack"), authorization=GRANT,
                           cache_root=self.cache, transport=broken,
                           env={"PEXELS_API_KEY": "k"})
        self.assertEqual(result.state, sm.STATE_PROVIDER_ERROR)
        self.assertIn("unparseable", result.errors[0]["reason"])
        self.assertEqual(list(self.cache.glob("*.json")), [],
                         "a failed response must never be cached as a success")

    def test_preview_rows_keep_accept_and_reject_reasons(self):
        result = sm.search(sm.StockQuery(keyword="server rack"), authorization=GRANT,
                           cache_root=self.cache, transport=_ok_transport(),
                           env={"PEXELS_API_KEY": "k"})
        rows = sm.preview_candidates(result)
        self.assertTrue(rows)
        self.assertTrue(all("reasons" in row for row in rows))


class DownloadAndRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / "repo" / "projects" / "p1"
        self.project.mkdir(parents=True)
        self.candidate = sm.parse_response("pexels_photos", PEXELS_PHOTO)[0]
        self.candidate.accepted = True

    def test_download_requires_a_separate_download_grant(self):
        row = sm.download(self.candidate, authorization=GRANT, project_dir=self.project,
                          transport=_ok_transport(), resolver=_public_resolver)
        self.assertEqual(row["state"], "BLOCKED")

    def test_private_dns_answer_and_non_https_are_refused(self):
        def private(*_a, **_k):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))]
        row = sm.download(self.candidate, authorization=DOWNLOAD_GRANT,
                          project_dir=self.project, transport=_ok_transport(),
                          resolver=private)
        self.assertEqual(row["state"], "INVALID_ASSET")
        self.assertIn("non-public", row["reason"])

    def test_wrong_magic_bytes_and_oversize_are_refused(self):
        def wrong_bytes(_request):
            return 200, {}, b"MZ\x90\x00not-an-image"
        row = sm.download(self.candidate, authorization=DOWNLOAD_GRANT,
                          project_dir=self.project, transport=wrong_bytes,
                          resolver=_public_resolver)
        self.assertEqual(row["state"], "INVALID_ASSET")
        def oversized(_request):
            return 200, {"Content-Length": str(sm.MAX_DOWNLOAD_BYTES + 1)}, b"\xff\xd8\xff"
        row = sm.download(self.candidate, authorization=DOWNLOAD_GRANT,
                          project_dir=self.project, transport=oversized,
                          resolver=_public_resolver)
        self.assertEqual(row["state"], "INVALID_ASSET")

    def test_register_never_fabricates_a_human_rights_review(self):
        jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 64
        def serve(_request):
            return 200, {}, jpeg
        row = sm.download(self.candidate, authorization=DOWNLOAD_GRANT,
                          project_dir=self.project, transport=serve,
                          resolver=_public_resolver)
        self.assertIn(row["state"], ("DOWNLOADED", "REUSED"))
        result = sm.register(row, project_dir=self.project, downloaded_at="2026-11-09")
        self.assertEqual(result["state"], "RIGHTS_REVIEW_REQUIRED")
        self.assertEqual(result["human_rights_review"], "PENDING")
        self.assertFalse(result["distribution_authorized"])
        self.assertFalse(result["evidence_capable"])
        review = json.loads((self.project / result["rights_review"]).read_text(encoding="utf-8"))
        self.assertEqual(review["reviewed_by"], "")
        self.assertEqual(review["state"], "PENDING_HUMAN_REVIEW")
        manifest = json.loads((self.project / "sources" / "assets.json").read_text(encoding="utf-8"))
        asset = manifest["assets"][0]
        self.assertFalse(asset["evidence_capable"])
        self.assertFalse(asset["distribution_authorized"])
        self.assertEqual(asset["usage_scope"], "LOCAL_PREVIEW_ONLY")
        provenance = json.loads((self.project / asset["source_provenance"]).read_text(encoding="utf-8"))
        self.assertEqual(provenance["sha256"], row["sha256"])
        self.assertEqual(provenance["downloaded_at"], "2026-11-09")

    def test_reuse_avoids_a_second_download(self):
        jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF" + b"\x00" * 64
        row = sm.download(self.candidate, authorization=DOWNLOAD_GRANT,
                          project_dir=self.project,
                          transport=lambda _r: (200, {}, jpeg),
                          resolver=_public_resolver)
        sm.register(row, project_dir=self.project, downloaded_at="2026-11-09")
        reused = sm.find_reusable(row, self.project)
        self.assertIsNotNone(reused)
        self.assertEqual(reused["state"], "REUSED")
        self.assertEqual(reused["sha256"], row["sha256"])

    def test_registration_refuses_when_bytes_were_tampered_with(self):
        result = sm.register({"state": "DOWNLOADED", "sha256": "0" * 64,
                              "path": "missing.jpg", "kind": "image"},
                             project_dir=self.project)
        self.assertEqual(result["state"], "REGISTRATION_REFUSED")


class CurrentStockContractTests(unittest.TestCase):
    def test_metadata_candidate_resets_stale_state_and_never_autoselects_irrelevant(self):
        old=sm.parse_response("pexels_photos",PEXELS_PHOTO)[0]
        old.accepted=True; old.score=999
        result=sm.rank_candidates([old],sm.StockQuery(keyword="unrelated ocean mountain"))
        self.assertFalse(result[0].accepted)
        self.assertIn("relevance unverified",result[0].reasons[0])
        old.width=0
        self.assertFalse(sm.rank_candidates([old],sm.StockQuery(keyword="server"))[0].accepted)
        invalid=sm.StockAuthorization("Fixture","9999-01-01","wrong")
        self.assertFalse(invalid.valid())
        self.assertEqual(sm.search(sm.StockQuery(keyword="server"),authorization=GRANT,cache_root=Path(".")).state,sm.STATE_NOT_AUTHORIZED)
        self.assertEqual(sm.download(old,authorization=DOWNLOAD_GRANT,project_dir=Path(".")).get("state"),"BLOCKED")

    def test_public_transport_dns_and_ambient_credentials_are_not_called(self):
        from unittest.mock import patch
        candidate=sm.parse_response("pexels_photos",PEXELS_PHOTO)[0]
        candidate.accepted=True
        with patch("urllib.request.build_opener",side_effect=AssertionError("network")), \
             patch("socket.getaddrinfo",side_effect=AssertionError("DNS")), \
             patch("os.environ",{}):
            with self.assertRaises(sm.StockMediaError):
                sm.default_transport(urllib.request.Request("https://www.pexels.com/"))
            deny=lambda *_a,**_k: self.fail("unexpected transport")
            result=sm.search(sm.StockQuery(keyword="server"),authorization=GRANT,
                             cache_root=Path("."),transport=deny)
            self.assertEqual(result.state,sm.STATE_NOT_AUTHORIZED)
            self.assertEqual(sm.download(candidate,authorization=DOWNLOAD_GRANT,project_dir=Path("."),
                                         transport=deny)["state"],"BLOCKED")
            self.assertEqual(sm.download(candidate,authorization=DOWNLOAD_GRANT,project_dir=Path("."),
                                         transport=sm.default_transport,resolver=deny)["state"],"BLOCKED")

    def test_orphan_stock_route_and_windows_alias_rejected(self):
        from contentops.media import stock_selection as ss
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw)/"repo"; project=root/"projects/demo"
            _fixture_project(root,project,1080,1920)
            orphan=project/"assets/imported/stock/orphan.mp4"
            orphan.parent.mkdir(parents=True); orphan.write_bytes(b"unregistered fixture")
            for label in ("project://assets/imported/stock/orphan.mp4",
                          r"project://assets\imported\stock\orphan.mp4",
                          "project://assets/imported/./stock/orphan.mp4",
                          "project://assets/imported//stock/orphan.mp4"):
                with self.subTest(label=label):
                    with self.assertRaises((ValueError,RuntimeError,OSError)):
                        ss.verify_selected_shot(project,root,{"video":label,
                            "roll":"B_ROLL","visual_role":"context","motion_mode":"SOURCE"})

    def test_official_parameter_and_variant_choices(self):
        query=sm.StockQuery("network",kind="video",orientation="landscape",min_duration_s=2)
        p=sm._request_for("pexels_videos",query,"FAKE").full_url
        x=sm._request_for("pixabay_videos",query,"FAKE").full_url
        self.assertNotIn("min_duration",p)
        self.assertNotIn("orientation=",x)
        y=sm._request_for("pixabay_photos",sm.StockQuery("network",orientation="portrait"),"FAKE").full_url
        self.assertIn("orientation=vertical",y)
        import copy
        response=copy.deepcopy(PEXELS_VIDEO)
        response["videos"][0]["title"]="network"
        response["videos"][0]["video_files"].append(
            {"file_type":"video/mp4","width":1920,"height":1080,
             "link":"https://videos.pexels.com/video-files/202/landscape.mp4"})
        rows=sm.rank_candidates(sm.parse_response("pexels_videos",response),query)
        self.assertTrue(rows[0].accepted,rows[0].reasons)
        self.assertEqual((rows[0].width,rows[0].height),(1920,1080))
        self.assertFalse(rows[-1].accepted)
        photo=sm.parse_response("pixabay_photos",PIXABAY_PHOTO)[0]
        self.assertLessEqual(max(photo.width,photo.height),1280)


def _write(path:Path,payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding="utf-8")


def _fixture_visual(path:Path,w:int,h:int):
    from process_utils import hidden_run
    path.parent.mkdir(parents=True,exist_ok=True)
    # Self-created SILENT geometric diagnostic, not a stock download or real creator work.
    proc=hidden_run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",f"color=c=green:s={w}x{h}:r=12:d=1.5",
                     "-vf","drawbox=x=0:y=0:w=iw/2:h=ih/2:color=blue:t=fill:enable='gte(t,0.5)'",
                     "-an","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",str(path)],timeout=90)
    assert proc.returncode==0,proc.stderr


def _fixture_project(root:Path,project:Path,w:int,h:int,*,account="demo"):
    from PIL import Image
    if account=="demo":
        _write(root/"config/accounts/demo.json",{"schema":"contentops.account-dna/v2","slug":"demo",
              "evidence":{"manual_recording":"ALLOWED_CROPPED"}})
    project.mkdir(parents=True,exist_ok=True)
    (project/"project.yaml").write_text(f"schema: contentops.project/v1\naccount_slug: {account}\ntarget:\n  resolution: {w}x{h}\n  platform: bilibili\n",encoding="utf-8")
    main=project/"assets/main.png";main.parent.mkdir(parents=True,exist_ok=True)
    Image.new("RGB",(w,h),(12,70,160)).save(main)
    _write(project/"sources/assets.json",{"schema":sm.MANIFEST_SCHEMA,"assets":[{"id":"main",
           "repo_path":"project://assets/main.png","sha256":sm.sha_file(main),
           "permission":"CREATED_BY_OWNER","type":"diagram","generated":True,"evidence_capable":False}]})
    script={"schema":"contentops.m5-script/v1","lines":[{"id":"C1","asset_id":"main","narration":"Synthetic helper explanation",
             "caption":"Explanation","claim":None}],"visual_shots":[
             {"shot_id":"primary","segment_id":"C1","asset_id":"main","roll":"A_ROLL","visual_role":"explain",
              "motion_mode":"SOURCE","visual_focus":"Primary explanation","duration_weight":1},
             {"shot_id":"cutaway","segment_id":"C1","roll":"B_ROLL","visual_role":"context",
              "motion_mode":"SOURCE","visual_focus":"Secondary diagnostic color example","duration_weight":1}]}
    _write(project/"script/script.json",script)
    _write(project/"script/claims.json",{"schema":"contentops.claim-ledger/v1","claims":[]})
    return script


def _rights_fixture(project:Path,result:dict):
    from contentops.media.stock_selection import REVIEW_FLAGS
    value=result["unapproved_review_template"]
    # Explicit test-only attestation; the self-created diagnostic did NOT come
    # from Pexels and no real rights or author is being represented.
    value.update(state="APPROVED",reviewed_by="TEST_FIXTURE_NOT_OWNER",reviewed_at="2026-12-24")
    value["stock_clip"].update({flag:True for flag in REVIEW_FLAGS})
    relative=result["suggested_review_path"]
    _write(project/relative,value)
    return relative


def _stage_assets(project:Path,root:Path):
    from contentops.media.rights_gate import validate_declared_asset,RightsError
    from contentops.workflow.m5_asset_stage import stage_assets
    return stage_assets(project,repo_root=root,blocked_error=ValueError,file_sha=sm.sha_file,
                        validate_rights=validate_declared_asset,rights_error_type=RightsError,write_json=_write)


def _raises(code, fn, *args, **kwargs):
    try:
        fn(*args,**kwargs)
    except (ValueError,RuntimeError,OSError,KeyError) as exc:
        assert code in str(exc),str(exc)
    else:
        raise AssertionError("expected "+code)


class ActualStockPlacementTests(unittest.TestCase):
    def test_two_native_silent_clips_current_m5_and_no_reapproval_overwrite(self):
        from contentops.media import stock_selection as ss
        from contentops.media.storyboard_adapter import current_roll_authority
        from contentops.workflow import copy_review,m5_storyboard_stage
        from contentops.media.real_source_duration import check as duration_check
        import m5_production
        from PIL import Image
        for w,h in ((1080,1920),(1920,1080)):
            with tempfile.TemporaryDirectory() as raw:
                root=Path(raw)/"repo";project=root/"projects/demo"
                script=_fixture_project(root,project,w,h)
                first_fingerprint=copy_review.copy_fingerprint(project)
                cache=Path(raw)/"cache"
                plan=ss.plan_cached(project,root,"cutaway",1.0,"server rack",kind="video",cache_root=cache)
                self.assertEqual(plan["state"],"NEEDS_LOCAL_ASSET")
                self.assertEqual(plan["requests"],0)
                candidate_file=Path(raw)/"local.mp4";_fixture_visual(candidate_file,w,h)
                identity={"provider":"pexels_videos","provider_id":"202","source_url":"https://www.pexels.com/video/202/",
                          "author":"TEST_FIXTURE_SYNTHETIC_SOURCE","license_id":"Pexels-License"}
                result=ss.import_local(project,root,candidate_file,**identity,shot_id="cutaway",seconds=1.0)
                self.assertEqual(result["measured_display"]["decoded_frames"],18)
                self.assertEqual(result["measured_display"]["audio_streams"],0)
                self.assertEqual(list(_stage_assets(project,root)),["main"])
                old_rights=project/result["suggested_review_path"]
                _write(old_rights,result["unapproved_review_template"])
                _raises("NAMED_RIGHTS_AND_PLACEMENT",ss.select_reviewed,project,root,result["asset_id"],"cutaway",1.0,result["suggested_review_path"])
                review_ref=_rights_fixture(project,result)
                selected=ss.select_reviewed(project,root,result["asset_id"],"cutaway",1.0,review_ref)
                self.assertEqual(selected["state"],"REVIEWED_BROLL_SELECTED")
                self.assertNotEqual(copy_review.copy_fingerprint(project),first_fingerprint)
                review_bytes=(project/review_ref).read_bytes();manifest=(project/sm.MANIFEST).read_bytes()
                self.assertTrue(ss.import_local(project,root,candidate_file,**identity,shot_id="cutaway",seconds=1.0)["reused"])
                self.assertEqual((project/review_ref).read_bytes(),review_bytes)
                self.assertEqual((project/sm.MANIFEST).read_bytes(),manifest)
                _raises("PROVENANCE_CONFLICT",ss.import_local,project,root,candidate_file,
                        **{**identity,"provider_id":"203","source_url":"https://www.pexels.com/video/203/"},shot_id="cutaway",seconds=1.0)
                # Real pending candidate unrelated to selected asset must not block.
                another=Path(raw)/"other.png";Image.new("RGB",(w,h),(99,120,0)).save(another)
                pending=ss.import_local(project,root,another,provider="pexels_photos",provider_id="101",
                       source_url="https://www.pexels.com/photo/101/",author="TEST_FIXTURE_SYNTHETIC_SOURCE",
                       license_id="Pexels-License",shot_id="cutaway",seconds=1.0)
                assets=_stage_assets(project,root)
                self.assertEqual(set(assets),{"main",result["asset_id"]})
                self.assertNotIn(pending["asset_id"],assets)
                script=json.loads((project/"script/script.json").read_text())
                script_bytes=(project/"script/script.json").read_bytes()
                wrong=json.loads(script_bytes)
                wrong["visual_shots"][1]["asset_id"]=pending["asset_id"]
                _write(project/"script/script.json",wrong)
                _raises("STOCK_RIGHTS_REVIEW_REQUIRED",_stage_assets,project,root)
                (project/"script/script.json").write_bytes(script_bytes)
                doc=json.loads((project/sm.MANIFEST).read_text()); manifest_bytes=(project/sm.MANIFEST).read_bytes()
                source=project/str(assets[result["asset_id"]]["repo_path"]).removeprefix("project://")
                alias=project/"assets/alias.mp4";alias.write_bytes(source.read_bytes())
                doc["assets"].append({"id":"alias","repo_path":"project://assets/alias.mp4","sha256":sm.sha_file(alias),
                                      "permission":"OWNED","type":"video"})
                _write(project/sm.MANIFEST,doc)
                _raises("STOCK_ALIAS_REVIEW_REQUIRED",_stage_assets,project,root)
                (project/sm.MANIFEST).write_bytes(manifest_bytes)
                ss.validate_plan(project,root,script)
                cfg={"target":{"resolution":f"{w}x{h}"},"account_slug":"demo"}
                narration={"duration_s":2.0,"lines":[{"line_id":"C1","start":0.0,"duration":2.0}],"voice_provider":"existing"}
                _write(project/"receipts/narration.json",{"schema":"contentops.m5-narration/v1",**narration})
                m5_production.stage_motion(project,cfg,script,require_copy_review=False,narration=narration)
                board=m5_storyboard_stage.stage_storyboard(project,cfg,script,narration,{},assets,
                    repo_root=root,blocked_error=ValueError,payload_sha256=m5_production._payload_sha256,
                    relative_label=lambda path:path.relative_to(root).as_posix(),write_json=_write,
                    align=lambda shots,rows:m5_storyboard_stage.align_shots_to_narration(shots,rows,blocked_error=ValueError))["storyboard"]
                self.assertEqual([s["asset_id"] for s in board["shots"]],["main",result["asset_id"]])
                shot=board["shots"][1]
                self.assertEqual(shot["duration_s"],1.0);self.assertEqual(shot["roll"],"B_ROLL")
                self.assertEqual(shot["stock_review"]["asset_sha256"],result["unapproved_review_template"]["stock_clip"]["asset_sha256"])
                self.assertTrue(current_roll_authority(project,root,script)["cutaway"]["stock_review"])
                self.assertEqual(duration_check(project,repo_root=root,output_duration_s=2)["real_source_duration_ratio"],0)
                _raises("WINDOW_EXCEEDS",ss.verify_selected_shot,project,root,{**shot,"duration_s":1.6,"duration":1.6,"end":2.6})
                _raises("COMPOSER_DURATION_MISMATCH",ss.verify_selected_shot,project,root,{**shot,"duration":60.0})
                _raises("COMPOSER_DURATION_MISMATCH",ss.verify_selected_shot,project,root,{k:v for k,v in shot.items() if k!="duration"})
                _raises("DISPLAY_KIND_MISMATCH",ss.verify_selected_shot,project,root,{**shot,"video":None,"audio_mode":None})
                _raises("ILLUSTRATIVE",ss.verify_selected_shot,project,root,{**shot,"visual_role":"proof"})
                _raises("ILLUSTRATIVE",ss.verify_selected_shot,project,root,{**shot,"roll":"A_ROLL"})
                duplicated={**script,"visual_shots":[*script["visual_shots"],{**script["visual_shots"][1],"shot_id":"duplicate"}]}
                _write(project/"script/script.json",duplicated)
                _raises("REPEAT_REQUIRES",ss.verify_registered,project,root,assets[result["asset_id"]])
                _write(project/"script/script.json",script)
                # Source and review changes can never preserve handoff authority.
                changed=json.loads(review_bytes);changed["stock_clip"]["relevant_to_current_placement"]=False
                _write(project/review_ref,changed)
                _raises("NAMED_RIGHTS_AND_PLACEMENT",_stage_assets,project,root)
                (project/review_ref).write_bytes(review_bytes)
                altered={**script,"visual_shots":[*script["visual_shots"][:1],{**script["visual_shots"][1],"visual_focus":"Different meaning"}]}
                _write(project/"script/script.json",altered)
                _raises("PLACEMENT_OR_SOURCE_STALE",ss.verify_registered,project,root,assets[result["asset_id"]])
                _write(project/"script/script.json",script)
                self.assertIn(result["asset_id"],_stage_assets(project,root))

    def test_actual_make_content_cli_and_compose_selected_silent_broll(self):
        from process_utils import hidden_run
        from contentops.media import stock_selection as ss
        from contentops.media.transport import ffprobe_json
        from contentops.workflow import m5_storyboard_stage
        from unittest.mock import patch
        import assemble_easel,m5_production
        local=ROOT/"projects/_local";local.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=local) as raw:
            project=Path(raw)
            _fixture_project(ROOT,project,1080,1920,account="x-superplay-1024")
            fixture=project/"fixture.mp4";_fixture_visual(fixture,1080,1920)
            def cli(*args):
                proc=hidden_run([sys.executable,str(ROOT/"scripts/make_content.py"),"broll","--project",str(project),*map(str,args)],timeout=120)
                self.assertEqual(proc.returncode,0,(proc.stdout,proc.stderr))
                return json.loads(proc.stdout)
            planned=cli("--action","plan","--shot-id","cutaway","--seconds","1","--keyword","fixture visual")
            self.assertEqual(planned["requests"],0)
            result=cli("--action","import","--file",fixture,"--provider","pexels_videos","--provider-id","202",
                       "--source-url","https://www.pexels.com/video/202/","--author","TEST_FIXTURE_SYNTHETIC_SOURCE",
                       "--license","Pexels-License","--shot-id","cutaway","--seconds","1")
            review_ref=_rights_fixture(project,result)
            picked=cli("--action","select","--asset-id",result["asset_id"],"--shot-id","cutaway","--seconds","1",
                       "--review-evidence",review_ref)
            self.assertEqual(picked["requests"],0)
            self.assertEqual(picked["state"],"REVIEWED_BROLL_SELECTED")
            stock=cli("--action","inventory")
            self.assertEqual(len(stock["assets"]),1)
            script=json.loads((project/"script/script.json").read_text())
            assets=m5_production.stage_assets(project)
            cfg={"account_slug":"x-superplay-1024","target":{"resolution":"1080x1920"}}
            narration={"duration_s":2.0,"lines":[{"line_id":"C1","start":0.,"duration":2.}],"voice_provider":"existing"}
            _write(project/"receipts/narration.json",{"schema":"contentops.m5-narration/v1",**narration})
            m5_production.stage_motion(project,cfg,script,require_copy_review=False,narration=narration)
            board=m5_production.stage_storyboard(project,cfg,script,narration,{},assets)["storyboard"]
            # This intentionally silent adapter diagnostic cannot represent a
            # completed spoken production. Runtime input selection is real;
            # the stand-in upstream concatenates the two actual selected visuals.
            board.pop("narration",None);board.pop("subtitle",None)
            for shot in board["shots"]:
                shot.pop("caption",None)
            _write(project/"script/storyboard.json",board)
            fake=project/"fixture-runtime/a/b/c/d/assemble.py";called=[]
            def upstream(argv,**kwargs):
                if "assemble" in argv:
                    actual=json.loads(Path(argv[argv.index("--storyboard")+1]).read_text())
                    shots=actual["shots"];self.assertEqual([x["asset_id"] for x in shots],["main",result["asset_id"]])
                    self.assertTrue(Path(shots[1]["video"]).is_absolute())
                    called.append(True)
                    return hidden_run(["ffmpeg","-nostdin","-v","error","-loop","1","-framerate","12","-i",shots[0]["image"],
                           "-i",shots[1]["video"],"-filter_complex","[0:v]trim=duration=1,setpts=PTS-STARTPTS[a];[1:v]trim=duration=1,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0[out]",
                           "-map","[out]","-an","-c:v","libx264","-pix_fmt","yuv420p","-threads","1",str(argv[-1])],timeout=60)
                return hidden_run(argv,**kwargs)
            with patch.object(assemble_easel,"_upstream_assemble",return_value=fake),patch.object(
                    assemble_easel,"hidden_run",side_effect=upstream):
                rendered=assemble_easel.run(project,"diagnostic")
                self.assertEqual(rendered["status"],"OK",rendered)
                self.assertEqual(rendered["compose_attempt"]["audio_scope"],"SILENT_DIAGNOSTIC_ONLY")
                final=project/"final/diagnostic.mp4";before=sm.sha_file(final)
                self.assertEqual(len(ffprobe_json(final)["streams"]),1)
                from contentops.workflow.m5_review_stage import delivery_context
                from produce_video import _input_digest
                from PIL import Image
                context_before=delivery_context(project,ROOT)
                self.assertIsNotNone(context_before)
                digest_before=_input_digest(project)
                candidate_image=project/"new-pending.png"
                Image.new("RGB",(1080,1920),(100,25,0)).save(candidate_image)
                unused=ss.import_local(project,ROOT,candidate_image,provider="pexels_photos",
                       provider_id="101",source_url="https://www.pexels.com/photo/101/",
                       author="TEST_FIXTURE_SYNTHETIC_SOURCE",license_id="Pexels-License",
                       shot_id="cutaway",seconds=1)
                self.assertNotEqual(unused["asset_id"],result["asset_id"])
                self.assertEqual(delivery_context(project,ROOT),context_before)
                self.assertEqual(_input_digest(project),digest_before)

                reverse={**board,"shots":list(reversed(board["shots"]))}
                _write(project/"script/storyboard.json",reverse)
                self.assertEqual(assemble_easel.run(project,"diagnostic")["status"],"BLOCKED")
                shifted=json.loads(json.dumps(board));shifted["shots"][1].update(start=.8,end=1.8)
                _write(project/"script/storyboard.json",shifted)
                self.assertEqual(assemble_easel.run(project,"diagnostic")["status"],"BLOCKED")
                _write(project/"script/storyboard.json",{**board,"narration":"project://assets/elsewhere.wav"})
                self.assertEqual(assemble_easel.run(project,"diagnostic")["status"],"BLOCKED")
                native_mode=json.loads(json.dumps(board));native_mode["shots"][0]["audio_mode"]="native"
                _write(project/"script/storyboard.json",native_mode)
                self.assertEqual(assemble_easel.run(project,"diagnostic")["status"],"BLOCKED")
                _write(project/"script/storyboard.json",board)
                config_file=project/"project.yaml";cfg_bytes=config_file.read_bytes()
                config_file.write_bytes(cfg_bytes+b"\naudio_strategy: KEEP\n")
                self.assertEqual(assemble_easel.run(project,"diagnostic")["status"],"BLOCKED")
                config_file.write_bytes(cfg_bytes)
                review=json.loads((project/review_ref).read_text())
                review["stock_clip"]["meaningful_combined_work_confirmed"]=False;_write(project/review_ref,review)
                refused=assemble_easel.run(project,"diagnostic")
                self.assertEqual(refused["status"],"BLOCKED",refused)
                self.assertEqual(len(called),1)
                self.assertEqual(sm.sha_file(final),before)

    def test_native_wrong_size_and_same_provider_provenance_conflict(self):
        from contentops.media import stock_selection as ss
        from PIL import Image
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw)/"repo";project=root/"projects/demo"
            _fixture_project(root,project,1080,1920)
            f=Path(raw)/"small.png";Image.new("RGB",(640,360),(0,0,255)).save(f)
            _raises("NATIVE_GEOMETRY_MISMATCH",ss.import_local,project,root,f,provider="pexels_photos",
                    provider_id="101",source_url="https://www.pexels.com/photo/101/",
                    author="TEST_FIXTURE_SYNTHETIC_SOURCE",license_id="Pexels-License",shot_id="cutaway",seconds=1)
            self.assertEqual(len(json.loads((project/sm.MANIFEST).read_text())["assets"]),1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
