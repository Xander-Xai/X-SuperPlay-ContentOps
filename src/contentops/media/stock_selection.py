"""Offline B-roll placement adapter for the existing stock_media and M5 contracts.

Metadata candidates may be planned from a verified local cache; the only
material admission is an explicitly supplied local, silent visual. The existing
asset map, source provenance, rights review and authored visual_shots remain the
authorities. This module never contacts a media provider.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

from contentops.easel.path_safety import is_linklike
from contentops.evidence._common import fingerprint
from contentops.media import stock_media as sm
from contentops.media.media_paths import checked_asset_path
from contentops.media.recording_intake import account_policy, local_video_input_args
from contentops.media.rights_gate import RIGHTS_SCHEMA, validate_declared_asset
from contentops.media.transport import ffprobe_json
from contentops.media.video_qc import primary_video_stream, video_timeline_check
from contentops.paths import trusted_project_root
from contentops.workflow.m5_transaction import _atomic_json, _dir, _safe, motion_import, packaging

REVIEW_FLAGS=(
    "complete_visual_reviewed",
    "source_and_third_party_rights_confirmed",
    "no_false_endorsement_or_misleading_context",
    "meaningful_combined_work_confirmed",
    "relevant_to_current_placement",
)
ASSET_MAP=Path("script/asset-map.json")
AUTHORED_LINES=Path("script/lines.json")
M5_SCRIPT=Path("script/script.json")
STOCK_ID=re.compile(r"stock-[a-f0-9]{16}")


class StockSelectionError(ValueError):
    pass


def _fail(code: str) -> None:
    raise StockSelectionError(code)


def _roots(project: Path, root: Path) -> tuple[Path,Path]:
    project,root=project.resolve(strict=True),root.resolve()
    if trusted_project_root(project,root) is None:
        _fail("STOCK_PROJECT_OUTSIDE_ROOT")
    return project,root


def _read(path: Path) -> dict:
    value=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value,dict):
        _fail("STOCK_JSON_INVALID")
    return value


def _target(project: Path, root: Path) -> dict:
    import yaml
    account=account_policy(project,repo_root=root)
    text=_safe(project,"project.yaml").read_text(encoding="utf-8")
    node=yaml.compose(text,Loader=yaml.SafeLoader)
    # Do not select against a different target than the eventual producer.
    if not isinstance(node,yaml.MappingNode) or sum(getattr(k,"value",None)=="target" for k,_ in node.value)!=1:
        _fail("STOCK_TARGET_REQUIRED")
    config=yaml.safe_load(text)
    if not account.get("declared"):
        _fail("STOCK_ACCOUNT_REQUIRED")
    target=config.get("target")
    if not isinstance(target,dict) or not isinstance(target.get("resolution"),str):
        _fail("STOCK_TARGET_REQUIRED")
    try:
        w,h=(int(v) for v in target["resolution"].lower().split("x"))
    except (TypeError,ValueError):
        _fail("STOCK_TARGET_REQUIRED")
    if min(w,h)<=0 or not (w*16==h*9 or w*9==h*16):
        _fail("STOCK_NATIVE_TARGET_REQUIRED")
    return {"project_slug":project.name,"account":account["slug"],
            "account_dna_sha256":account["dna_sha256"],
            "platform":str(target.get("platform") or target.get("platform_primary") or ""),
            "width":w,"height":h,"orientation":"portrait" if h>w else "landscape"}


def _author(project: Path) -> tuple[Path,dict,list]:
    relative=AUTHORED_LINES if _safe(project,AUTHORED_LINES).is_file() else M5_SCRIPT
    doc=_read(_safe(project,relative))
    shots=doc.get("visual_shots")
    if (not isinstance(shots,list) or not shots or any(not isinstance(row,dict) for row in shots)):
        _fail("STOCK_EXPLICIT_BROLL_PLAN_REQUIRED")
    ids=[row.get("shot_id") for row in shots]
    if any(not isinstance(i,str) or not i for i in ids) or len(ids)!=len(set(ids)):
        _fail("STOCK_PLACEMENT_ID_INVALID")
    return relative,doc,shots


def _placement(project: Path, root: Path, shot_id: str, seconds: float) -> tuple[dict,Path,dict,dict]:
    if (type(seconds) not in (float,int) or not math.isfinite(seconds)
            or not .1<=seconds<=sm.MAX_VIDEO_DURATION_S):
        _fail("STOCK_REVIEWED_WINDOW_REQUIRED")
    relative,doc,shots=_author(project)
    row=next((s for s in shots if s["shot_id"]==shot_id),None)
    if (not row or row.get("roll")!="B_ROLL" or row.get("visual_role") not in sm.BROLL_ROLES
            or row.get("motion_mode")!="SOURCE" or row.get("evidence_ref")
            or not isinstance(row.get("visual_focus"),str) or not row["visual_focus"].strip()):
        _fail("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED")
    if not any(s.get("roll")=="A_ROLL" and s.get("visual_role") not in sm.BROLL_ROLES for s in shots):
        _fail("STOCK_NOT_STANDALONE_WORK")
    # Same authoring model already used by bridge. The asset assignment itself
    # is excluded until selected; changes to cue, role or purpose revoke review.
    cues=doc.get("beats") if relative==AUTHORED_LINES else doc.get("lines")
    key="placement_id" if relative==AUTHORED_LINES else "id"
    if not isinstance(cues,list):
        _fail("STOCK_CUE_REQUIRED")
    matching=[cue for cue in cues if isinstance(cue,dict) and cue.get(key)==row.get("segment_id")]
    if len(matching)!=1:
        _fail("STOCK_CUE_REQUIRED")
    purpose={k:v for k,v in row.items() if k!="asset_id"}
    context={"authoritative_script":relative.as_posix(),"shot_id":shot_id,
             "segment_id":row["segment_id"],"role":row["visual_role"],
             "visual_focus":row["visual_focus"],"cue_and_purpose_sha256":fingerprint(
                 {"cue":matching[0],"placement":purpose}),
             "target":_target(project,root),"max_seconds":round(float(seconds),3)}
    return context,relative,doc,row


def _map(project: Path) -> dict:
    doc=_read(_safe(project,ASSET_MAP))
    if doc.get("schema")!="contentops.asset-map/v1" or not isinstance(doc.get("mapping"),dict):
        _fail("STOCK_ASSET_MAP_INVALID")
    return doc


def selected_ids(project: Path) -> set[str]:
    """IDs from current authoring authority, never obsolete projection/inventory."""
    out=set()
    current=((AUTHORED_LINES,"beats"),) if _safe(project,AUTHORED_LINES).is_file() else ((M5_SCRIPT,"lines"),)
    for relative,key in current:
        path=_safe(project,relative)
        if not path.is_file():
            continue
        payload=_read(path)
        for row in (payload.get("visual_shots") or [])+(payload.get(key) or []):
            if isinstance(row,dict) and row.get("asset_id"):
                out.add(str(row["asset_id"]))
        if relative==AUTHORED_LINES and _safe(project,ASSET_MAP).is_file():
            mapping=_map(project)["mapping"]
            for row in payload.get("visual_shots") or []:
                if isinstance(row,dict) and row.get("shot_id") in mapping:
                    out.add(str(mapping[row["shot_id"]]))
            for row in payload.get("beats") or []:
                if isinstance(row,dict) and row.get("placement_id") in mapping:
                    out.add(str(mapping[row["placement_id"]]))
    return out


def production_manifest_bytes(project: Path, manifest: dict) -> bytes | None:
    """Exclude unused stock inventory from the current render/approval identity.

    Typed authoring gets the same projection before and after importing an
    unused candidate. Keep untouched legacy projects' original byte identity.
    """
    rows=manifest.get("assets")
    if not isinstance(rows,list):
        return None
    path=_safe(project,AUTHORED_LINES)
    if not path.is_file():
        path=_safe(project,M5_SCRIPT)
    typed=path.is_file() and bool(_read(path).get("visual_shots"))
    if not typed and not any(isinstance(row,dict) and sm.is_stock(row) for row in rows):
        return None
    current=selected_ids(project)
    projected={**manifest,"assets":[row for row in rows if not isinstance(row,dict)
              or not sm.is_stock(row) or row.get("id") in current]}
    return (json.dumps(projected,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")


def _measure(path: Path, kind: str) -> dict:
    """Measure actual display bytes; advertised dimensions never clear a gate."""
    if kind=="image":
        from PIL import Image
        if path.suffix.lower() not in sm.IMAGE_SUFFIXES:
            _fail("STOCK_LOCAL_IMAGE_FORMAT_INVALID")
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            format_name=image.format
            expected={".jpg":"JPEG",".jpeg":"JPEG",".png":"PNG",".webp":"WEBP"}[path.suffix.lower()]
            if (format_name!=expected or getattr(image,"n_frames",1)!=1
                    or image.getexif().get(274,1)!=1):
                _fail("STOCK_IMAGE_REQUIRES_SINGLE_NORMALIZED_DISPLAY")
            width,height=image.size
            if width*height>40_000_000:
                _fail("STOCK_MEDIA_PIXEL_LIMIT")
            image.load()
        if width<=0 or height<=0:
            _fail("STOCK_MEDIA_GEOMETRY_INVALID")
        return {"kind":"image","width":width,"height":height,"format":format_name,
                "audio_streams":0,"duration_s":None,"decoded_frames":1}
    if kind!="video" or path.suffix.lower() not in sm.VIDEO_SUFFIXES:
        _fail("STOCK_LOCAL_FORMAT_INVALID")
    args=local_video_input_args(path)
    payload=ffprobe_json(path,input_args=args)
    stream=primary_video_stream(payload)
    streams=payload.get("streams") or []
    if (stream is None or len(streams)!=1
            or str(stream.get("sample_aspect_ratio") or "1:1") not in {"1:1","N/A"}
            or any("rotation" in row or row.get("side_data_type")=="Display Matrix" for row in stream.get("side_data_list") or [])
            or "rotate" in (stream.get("tags") or {})):
        _fail("STOCK_SILENT_SINGLE_NORMALIZED_DISPLAY_REQUIRED")
    w,h=stream.get("width"),stream.get("height")
    if type(w) is not int or type(h) is not int or min(w,h)<=0 or w*h>40_000_000:
        _fail("STOCK_MEDIA_PIXEL_LIMIT")
    timeline=video_timeline_check(path,payload,input_args=args)
    duration=timeline.get("video_end_s",0)-timeline.get("video_start_s",0)
    if (not timeline.get("ok") or abs(timeline.get("video_start_s",0))>.001
            or type(w) is not int or type(h) is not int or min(w,h)<=0
            or not math.isfinite(duration) or not 0<duration<=sm.MAX_VIDEO_DURATION_S):
        _fail("STOCK_DISPLAY_TIMELINE_UNVERIFIED")
    return {"kind":"video","width":w,"height":h,"format":str(stream.get("codec_name")),
            "audio_streams":0,"duration_s":round(duration,6),"decoded_frames":timeline["decoded_frames"]}


def _fit(measured: dict, context: dict) -> None:
    w,h=measured["width"],measured["height"]
    target=context["target"]
    if (w<target["width"] or h<target["height"] or
            abs(w*target["height"]-h*target["width"])>max(target["width"],target["height"])*2):
        _fail("STOCK_ACTUAL_NATIVE_GEOMETRY_MISMATCH")
    if measured.get("audio_streams")!=0:
        _fail("STOCK_SILENT_SOURCE_REQUIRED")
    if (measured["kind"]=="video" and
            measured["duration_s"]+.001<context["max_seconds"]):
        _fail("STOCK_ACTUAL_VIDEO_TOO_SHORT")


def _binding(project: Path, root: Path, asset: dict, shot_id: str, seconds: float,
             *, inspect: bool, previous: dict | None=None) -> tuple[dict,dict]:
    path,source,sidecar=sm.registered_source(project,root,asset)
    context,_,_,_= _placement(project,root,shot_id,seconds)
    measured=_measure(path,source["kind"]) if inspect else previous
    if not isinstance(measured,dict) or measured.get("kind")!=source["kind"]:
        _fail("STOCK_REVIEW_MEASUREMENT_REQUIRED")
    _fit(measured,context)
    return {"asset_id":asset["id"],"asset_sha256":asset["sha256"],
            "source_provenance_sha256":sm.sha_file(sidecar),
            "source":sm.source_identity(source["provider"],source["provider_id"],source["source_url"],
                                         source["author"],source["license_id"],source["kind"]),
            "placement":context,"measured_display":measured},context


def _template(asset: dict,binding: dict) -> dict:
    return {"schema":RIGHTS_SCHEMA,"state":"PENDING_HUMAN_REVIEW",
            "license_id":asset["license"],"source_url":asset["source_url"],
            "reviewed_by":"","reviewed_at":"","attribution":asset["author"],"synthetic":False,
            "stock_clip":{**binding,**{flag:False for flag in REVIEW_FLAGS}}}


def plan_cached(project: Path,root: Path,shot_id: str,seconds: float,keyword: str,
                *,kind: str="video",cache_root: Path | None=None) -> dict:
    """No network, no env/key, no automatic selection; only current cache metadata."""
    project,root=_roots(project,root)
    with packaging(project,write=False):
        context,_,_,_=_placement(project,root,shot_id,seconds)
        keyword=keyword.strip()
        if not keyword or len(keyword)>100 or any(ord(ch)<32 for ch in keyword) or kind not in {"video","image"}:
            _fail("STOCK_PUBLIC_NEUTRAL_KEYWORD_REQUIRED")
        target=context["target"]
        query=sm.StockQuery(keyword=keyword,kind=kind,orientation=target["orientation"],
                            min_duration_s=seconds if kind=="video" else 0.,
                            min_width=target["width"],min_height=target["height"])
        cache=sm.SearchCache(cache_root or sm.cache_dir())
        candidates=[]; hits=0
        for provider in query.active_providers():
            response=cache.get(provider,query)
            if response is not None:
                hits+=1;candidates.extend(sm.parse_response(provider,response))
        ranked=sm.rank_candidates(candidates,query)
        return {"state":"CACHE_PREVIEW_ONLY" if hits else "NEEDS_LOCAL_ASSET",
                "placement":context,"candidates":sm.preview_candidates(sm.SearchResult("PREVIEW",ranked)),
                "cache_hits":hits,"requests":0,"network_enabled":False,
                "production_ready":False,"publish_authorized":False}


def inventory(project: Path,root: Path) -> dict:
    project,root=_roots(project,root)
    with packaging(project,write=False):
        _,rows=sm.load_manifest(project)
        return {"state":"LOCAL_STOCK_INVENTORY","assets":[
                {"asset_id":row["id"],"source_url":row.get("source_url"),"author":row.get("author"),
                 "license":row.get("license"),"kind":row.get("type"),
                 "state":"RIGHTS_REVIEW_REQUIRED" if sm.is_pending_stock(row) else "RECHECK_CURRENT_SELECTION"}
                for row in rows.values() if sm.is_stock(row)],
                "requests":0,"publish_authorized":False}


def review_candidate(project: Path,root: Path,asset_id: str,shot_id: str,seconds: float) -> dict:
    project,root=_roots(project,root)
    with packaging(project,write=False):
        _,rows=sm.load_manifest(project)
        asset=rows.get(asset_id)
        if not asset:
            _fail("STOCK_CANDIDATE_NOT_REGISTERED")
        binding,_=_binding(project,root,asset,shot_id,seconds,inspect=True)
        return {"state":"NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW","asset_id":asset_id,
                "preview_path":asset["repo_path"],"measured_display":binding["measured_display"],
                "unapproved_review_template":_template(asset,binding),
                "suggested_review_path":f"assets/{asset_id}-{shot_id}.rights.json",
                "publish_authorized":False,"requests":0}


def import_local(project: Path,root: Path,source_file: Path, *,provider: str,provider_id: str,
                 source_url: str,author: str,license_id: str,shot_id: str,seconds: float) -> dict:
    """Import owner-selected local silent visual, no external download."""
    project,root=_roots(project,root)
    source_file=Path(source_file).expanduser()
    if (not source_file.is_file() or is_linklike(source_file)
            or not 0<source_file.stat().st_size<=sm.MAX_DOWNLOAD_BYTES):
        _fail("STOCK_LOCAL_FILE_INVALID")
    kind=sm.PROVIDERS.get(provider,{}).get("kind")
    identity=sm.source_identity(provider,provider_id,source_url,author,license_id,kind)
    with motion_import(project):
        context,_,_,_=_placement(project,root,shot_id,seconds)
        digest=sm.sha_file(source_file)
        measured=_measure(source_file,kind)
        if sm.sha_file(source_file)!=digest:
            _fail("STOCK_LOCAL_SOURCE_CHANGED")
        _fit(measured,context)
        _,existing_rows=sm.load_manifest(project)
        existing=existing_rows.get("stock-"+digest[:16])
        if existing:
            path,provenance,_=sm.registered_source(project,root,existing)
            if (existing["sha256"]!=digest or sm._source_from_row(provenance)!=identity):
                _fail("STOCK_PROVENANCE_CONFLICT")
            binding,_=_binding(project,root,existing,shot_id,seconds,inspect=False,previous=measured)
            return {"state":"NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW","asset_id":existing["id"],
                    "preview_path":existing["repo_path"],"measured_display":measured,
                    "unapproved_review_template":_template(existing,binding),
                    "suggested_review_path":f"assets/{existing['id']}-{shot_id}.rights.json",
                    "reused":True,"requests":0,"publish_authorized":False}
        folder=_dir(project,sm.STOCK_DIR)
        relative=sm.STOCK_DIR/(digest[:16]+"-"+provider_id+source_file.suffix.lower())
        target=_safe(project,relative)
        if target.exists():
            if sm.sha_file(target)!=digest:
                _fail("STOCK_LOCAL_ID_COLLISION")
        else:
            with tempfile.NamedTemporaryFile(prefix=".stock-",dir=folder,delete=False) as fp:
                staged=Path(fp.name)
            try:
                shutil.copyfile(source_file,staged)
                if sm.sha_file(staged)!=digest or sm.sha_file(source_file)!=digest or target.exists():
                    _fail("STOCK_LOCAL_SOURCE_CHANGED")
                os.replace(staged,target)
            finally:
                staged.unlink(missing_ok=True)
        registered=sm.register_unlocked({"state":"LOCAL_SUPPLIED",**identity,"sha256":digest,
                                         "path":relative.as_posix()},project=project,root=root)
        _,rows=sm.load_manifest(project);asset=rows[registered["asset_id"]]
        binding,_=_binding(project,root,asset,shot_id,seconds,inspect=False,previous=measured)
        return {"state":"NEEDS_HUMAN_STOCK_PLACEMENT_REVIEW","asset_id":asset["id"],
                "preview_path":asset["repo_path"],"measured_display":measured,
                "unapproved_review_template":_template(asset,binding),
                "suggested_review_path":f"assets/{asset['id']}-{shot_id}.rights.json",
                "reused":registered["reused"],"requests":0,"publish_authorized":False}


def _approved_review(project: Path,asset: dict,binding: dict,review_ref: str) -> dict:
    review_path=_safe(project,review_ref)
    review=_read(review_path)
    clip=review.get("stock_clip")
    if (review.get("schema")!=RIGHTS_SCHEMA or review.get("state")!="APPROVED"
            or review.get("license_id")!=asset["license"] or review.get("source_url")!=asset["source_url"]
            or review.get("synthetic") is not False or not isinstance(clip,dict)
            or any(clip.get(key)!=value for key,value in binding.items())
            or any(clip.get(flag) is not True for flag in REVIEW_FLAGS)):
        _fail("STOCK_NAMED_RIGHTS_AND_PLACEMENT_REVIEW_REQUIRED")
    # Provider's known contributor attribution is retained; no untraceable
    # blank identity or invented exemption is accepted.
    if review.get("attribution")!=asset["author"]:
        _fail("STOCK_SOURCE_ATTRIBUTION_CHANGED")
    rights={key:review[key] for key in ("license_id","source_url","reviewed_by","reviewed_at","attribution","synthetic") if key in review}
    rights.update({"schema":"contentops.media-rights/v1","review_evidence":review_ref,
                   "review_evidence_sha256":sm.sha_file(review_path)})
    normalized=validate_declared_asset({"permission":"LICENSED","license":asset["license"],"rights":rights},project)
    if normalized.get("review_evidence_sha256")!=rights["review_evidence_sha256"]:
        _fail("STOCK_RIGHTS_REVIEW_CHANGED")
    return rights


def _assert_assignment(project: Path,relative: Path,doc: dict,asset_id: str,shot_id: str,
                       *,require_selected: bool) -> tuple[dict|None,dict]:
    stock_shot=next(row for row in doc["visual_shots"] if row["shot_id"]==shot_id)
    mapper=_map(project) if relative==AUTHORED_LINES else None
    for row in doc["visual_shots"]:
        mapped=mapper["mapping"].get(row["shot_id"]) if mapper else row.get("asset_id")
        if row["shot_id"]!=shot_id and asset_id in {row.get("asset_id"),mapped}:
            _fail("STOCK_REPEAT_REQUIRES_DISTINCT_REVIEWED_CLIP")
    # The stock clip cannot be the legacy compatibility/main visual of a cue.
    for cue in doc.get("beats" if relative==AUTHORED_LINES else "lines") or []:
        mapped=mapper["mapping"].get(cue.get("placement_id")) if mapper else cue.get("asset_id")
        if asset_id in {cue.get("asset_id"),mapped}:
            _fail("STOCK_CANNOT_BE_PRIMARY_CUE")
    if require_selected and (stock_shot.get("asset_id")!=asset_id or
                             (mapper and mapper["mapping"].get(shot_id)!=asset_id)):
        _fail("STOCK_CURRENT_PLACEMENT_NOT_SELECTED")
    return mapper,stock_shot


def select_reviewed(project: Path,root: Path,asset_id: str,shot_id: str,seconds: float,review_ref: str) -> dict:
    """Apply a named current visual-rights review to the existing author/map."""
    project,root=_roots(project,root)
    with motion_import(project):
        manifest,rows=sm.load_manifest(project)
        asset=rows.get(asset_id)
        if not asset:
            _fail("STOCK_CANDIDATE_NOT_REGISTERED")
        binding,_=_binding(project,root,asset,shot_id,seconds,inspect=True)
        rights=_approved_review(project,asset,binding,review_ref)
        _,relative,doc,_=_placement(project,root,shot_id,seconds)
        mapper,shot=_assert_assignment(project,relative,doc,asset_id,shot_id,require_selected=False)
        reviewed={**asset,"permission":"LICENSED","usage_scope":sm.STOCK_SCOPE,
                  "rights":rights,"stock_selection":binding,"visual_use_authorized":True,
                  "distribution_authorized":False}
        current=shot.get("asset_id")==asset_id and (not mapper or mapper["mapping"].get(shot_id)==asset_id)
        if asset!=reviewed or not current:
            manifest["assets"]=[reviewed if row["id"]==asset_id else row for row in manifest["assets"]]
            _atomic_json(_safe(project,sm.MANIFEST),manifest)
            if mapper is not None:
                mapper["mapping"][shot_id]=asset_id
                _atomic_json(_safe(project,ASSET_MAP),mapper)
            # Explicit asset_id is the author identity, not an unsigned map-only
            # switch. The ordinary copy fingerprint becomes stale on this edit.
            shot["asset_id"]=asset_id
            _atomic_json(_safe(project,relative),doc)
        verify_registered(project,root,reviewed)
        return {"state":"REVIEWED_BROLL_SELECTED","asset_id":asset_id,"shot_id":shot_id,
                "review_sha256":rights["review_evidence_sha256"],
                "next_step":"REVIEW_CURRENT_COPY_BEFORE_PRODUCTION","reused":asset==reviewed and current,
                "production_ready":False,"publish_authorized":False,"requests":0}


def verify_registered(project: Path,root: Path,asset: dict) -> dict:
    project,root=_roots(project,root)
    if (not sm.is_stock(asset) or asset.get("permission")!="LICENSED" or asset.get("usage_scope")!=sm.STOCK_SCOPE
            or asset.get("visual_use_authorized") is not True or asset.get("distribution_authorized") is not False
            or not isinstance(asset.get("stock_selection"),dict)):
        _fail("STOCK_RIGHTS_REVIEW_REQUIRED")
    stored=asset["stock_selection"];p=stored["placement"]
    binding,_=_binding(project,root,asset,p["shot_id"],p["max_seconds"],inspect=False,
                       previous=stored["measured_display"])
    _,registered=sm.load_manifest(project)
    if binding!=stored or asset["id"] not in registered or any(registered[asset["id"]].get(key)!=value for key,value in asset.items() if key!="verified_sha256"):
        _fail("STOCK_PLACEMENT_OR_SOURCE_STALE")
    rights=_approved_review(project,asset,binding,asset["rights"]["review_evidence"])
    if rights!=asset["rights"]:
        _fail("STOCK_RIGHTS_REVIEW_CHANGED")
    _,relative,doc,_=_placement(project,root,p["shot_id"],p["max_seconds"])
    _assert_assignment(project,relative,doc,asset["id"],p["shot_id"],require_selected=True)
    return {"asset_sha256":asset["sha256"],"provenance_sha256":stored["source_provenance_sha256"],
            "rights_review_sha256":rights["review_evidence_sha256"],
            "placement_sha256":fingerprint(stored)}


def stock_digests(rows) -> set[str]:
    return {str(row["sha256"]) for row in rows if isinstance(row,dict) and sm.is_stock(row)
            and isinstance(row.get("sha256"),str)}


def validate_plan(project: Path,root: Path,script: dict) -> None:
    """Pre-provider: pending/missing/stale or repeated stock never enters M5."""
    manifest=_safe(project,sm.MANIFEST)
    rows=_read(manifest).get("assets",[]) if manifest.is_file() else []
    by_id={row.get("id"):row for row in rows if isinstance(row,dict)}
    seen=set()
    hashes=stock_digests(rows)
    def refuse_alias(asset):
        if not asset:
            return
        ref=str(asset.get("repo_path") or "")
        if sm.stock_reference(ref):
            _fail("STOCK_ALIAS_REVIEW_REQUIRED")
        if hashes:
            try:
                path=checked_asset_path(ref,repo_root=root,project_root=project)
            except (ValueError,OSError):
                return  # generic existing asset gate reports its path
            if sm.sha_file(path) in hashes:
                _fail("STOCK_ALIAS_REVIEW_REQUIRED")
    for line in script.get("lines") or []:
        asset_id=str(line.get("asset_id") or "")
        if STOCK_ID.fullmatch(asset_id) or sm.is_stock(by_id.get(asset_id,{})):
            _fail("STOCK_CANNOT_BE_PRIMARY_CUE")
        refuse_alias(by_id.get(asset_id,{}))
    for shot in script.get("visual_shots") or []:
        aid=str(shot.get("asset_id") or "")
        asset=by_id.get(aid) or {}
        if not (STOCK_ID.fullmatch(aid) or sm.is_stock(asset)):
            refuse_alias(asset)
            continue
        if (aid in seen or shot.get("roll")!="B_ROLL" or shot.get("visual_role") not in sm.BROLL_ROLES
                or shot.get("motion_mode")!="SOURCE" or shot.get("evidence_ref")):
            _fail("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED")
        seen.add(aid)
        verify_registered(project,root,asset)
        expected=asset["stock_selection"]["placement"]
        _,relative,authored,planned=_placement(project,root,expected["shot_id"],expected["max_seconds"])
        if (shot.get("shot_id")!=expected["shot_id"] or shot.get("segment_id")!=expected["segment_id"]
                or any(shot.get(key)!=value for key,value in planned.items())):
            _fail("STOCK_PLACEMENT_OR_SOURCE_STALE")
        if relative==AUTHORED_LINES:
            source_cue=next(line for line in authored["beats"] if line["placement_id"]==expected["segment_id"])
            actual=[line for line in script["lines"] if line.get("id")==expected["segment_id"]]
            if len(actual)!=1 or actual[0].get("narration")!=source_cue.get("text"):
                _fail("STOCK_PROJECTED_CUE_STALE")


def verify_selected_shot(project: Path,root: Path,shot: dict) -> dict|None:
    """Actual media boundary for storyboard, composer, QC and delivery."""
    manifest=_safe(project,sm.MANIFEST)
    rows=_read(manifest).get("assets",[]) if manifest.is_file() else []
    aid=str(shot.get("asset_id") or "")
    row=next((a for a in rows if isinstance(a,dict) and a.get("id")==aid),{})
    label=shot.get("video") or shot.get("image")
    known=bool(STOCK_ID.fullmatch(aid) or sm.is_stock(row) or sm.stock_reference(label))
    hashes=stock_digests(rows)
    if not isinstance(label,str):
        if known:
            _fail("STOCK_SELECTED_PATH_INVALID")
        return None
    try:
        path=checked_asset_path(label,repo_root=root,project_root=project)
    except (ValueError,OSError,TypeError):
        if known or hashes:
            _fail("STOCK_SELECTED_PATH_INVALID")
        return None
    # Do not skip path detection simply because the stock manifest is missing.
    known = known or sm.stock_path(path)
    if not known and not hashes:
        return None
    actual=sm.sha_file(path)
    if not (known or actual in hashes or sm.stock_path(path)):
        return None
    if (not sm.is_stock(row) or row.get("repo_path")!=label or actual!=row.get("sha256")
            or shot.get("source")!=label or (shot.get("video") and shot.get("image") not in (None,label))
            or shot.get("roll")!="B_ROLL" or shot.get("visual_role") not in sm.BROLL_ROLES
            or shot.get("motion_mode")!="SOURCE" or shot.get("evidence_ref")
            or (shot.get("video") and shot.get("audio_mode")!="dub")):
        _fail("STOCK_ILLUSTRATIVE_BROLL_PLACEMENT_REQUIRED")
    authority=verify_registered(project,root,row)
    binding=row["stock_selection"];p=binding["placement"]
    if (shot.get("shot_id")!=p["shot_id"] or shot.get("segment_id")!=p["segment_id"]
            or shot.get("visual_role")!=p["role"] or shot.get("visual_focus")!=p["visual_focus"]):
        _fail("STOCK_PLACEMENT_OR_SOURCE_STALE")
    kind=binding["measured_display"]["kind"]
    if (kind=="video" and shot.get("video")!=label) or (kind=="image" and (shot.get("video") or shot.get("image")!=label)):
        _fail("STOCK_SELECTED_DISPLAY_KIND_MISMATCH")
    from contentops.media.storyboard_adapter import composer_duration, StoryboardContractError
    try:
        duration=composer_duration(shot)
    except StoryboardContractError as exc:
        _fail(str(exc))
    if (duration>p["max_seconds"]+.001
            or (kind=="video" and duration>binding["measured_display"]["duration_s"]+.001)):
        _fail("STOCK_SELECTED_WINDOW_EXCEEDS_REVIEWED_CLIP")
    return authority


def verify_board_timing(project: Path,script: dict,board: dict) -> None:
    """A reviewed stock placement cannot move to another narration interval."""
    shots=board.get("shots") or []
    if not any(shot.get("stock_review") or STOCK_ID.fullmatch(str(shot.get("asset_id") or ""))
               for shot in shots):
        return
    from contentops.workflow.m5_subtitles_stage import validate_timings
    from contentops.workflow.m5_storyboard_stage import align_shots_to_narration
    from contentops.media.storyboard_adapter import composer_duration, StoryboardContractError
    narration=_read(_safe(project,"receipts/narration.json"))
    if narration.get("schema")!="contentops.m5-narration/v1":
        _fail("STOCK_CURRENT_NARRATION_TIMING_REQUIRED")
    validate_timings(script,narration,blocked_error=StockSelectionError,require_ids=True)
    expected=[{"shot_id":row["shot_id"],"segment_id":row["segment_id"],
               "duration_weight":row.get("duration_weight",1.)} for row in script["visual_shots"]]
    align_shots_to_narration(expected,narration["lines"],blocked_error=StockSelectionError)
    if [s.get("shot_id") for s in shots]!=[s["shot_id"] for s in expected]:
        _fail("STOCK_CURRENT_SHOT_ORDER_CHANGED")
    for actual,planned in zip(shots,expected):
        try:
            duration=composer_duration(actual)
        except StoryboardContractError as exc:
            _fail(str(exc))
        if (actual.get("segment_id")!=planned["segment_id"]
                or abs(duration-planned["duration"])>.001
                or actual.get("start")!=planned["start"] or actual.get("end")!=planned["end"]):
            _fail("STOCK_CURRENT_CUE_INTERVAL_CHANGED")


def verify_board(project: Path,root: Path,board: dict) -> bool:
    """Final local render/QC must still see the exact same authored sequence."""
    scopes=[verify_selected_shot(project,root,shot) for shot in board.get("shots") or []]
    has_stock=any(scope is not None for scope in scopes)
    if not has_stock:
        return False
    from contentops.media.storyboard_adapter import current_roll_authority, StoryboardContractError
    try:
        script=_read(_safe(project,M5_SCRIPT))
        verify_board_timing(project,script,board)
        if not current_roll_authority(project,root,script):
            _fail("STOCK_CURRENT_STORYBOARD_REQUIRED")
    except StoryboardContractError as exc:
        _fail(str(exc))
    return True
