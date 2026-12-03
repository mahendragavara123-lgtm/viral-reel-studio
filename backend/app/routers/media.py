import mimetypes
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, get_upload_user
from ..engine.ff import FFmpegError, probe
from ..models import BrandStyle, MediaAsset, Project, User
from ..ratelimit import rate_limit
from ..security import UPLOAD_TOKEN_MINUTES, create_upload_token
from ..serializers import asset_out
from ..storage import copy_stream_limited, get_storage

router = APIRouter(prefix="/api/media", tags=["media"])

ALLOWED = {
    "video": {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi", ".3gp"},
    "logo": {".png", ".jpg", ".jpeg", ".webp"},
    "image": {".png", ".jpg", ".jpeg", ".webp"},
    "style_ref": {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"},
    "music": {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"},
}
LIBRARY_KINDS = ("video", "logo", "music", "style_ref", "image", "render")


def _limit_bytes(kind: str, suffix: str) -> int:
    s = get_settings()
    if kind == "video" or (kind == "style_ref" and suffix in ALLOWED["video"]):
        return s.max_upload_mb * 1024 * 1024
    if kind == "music":
        return s.max_audio_mb * 1024 * 1024
    return s.max_image_mb * 1024 * 1024


@router.post("/upload-token")
def upload_token(user: User = Depends(get_current_user)):
    """Where and how the browser should send an upload. When PUBLIC_API_BASE is set (frontend on another host,
    e.g. Vercel), files go straight to the API with an upload-only token instead of through the frontend proxy."""
    base = get_settings().public_api_base.rstrip("/")
    return {"upload_url": f"{base}/api/media/upload", "token": create_upload_token(user.id), "expires_in": UPLOAD_TOKEN_MINUTES * 60}


@router.post("/upload")
def upload(request: Request, file: UploadFile = File(...), kind: str = Form("video"), user: User = Depends(get_upload_user),
           db: Session = Depends(get_db)):
    rate_limit("upload", user.id, 60, 3600)
    if kind not in ALLOWED:
        raise HTTPException(400, f"Unknown media type '{kind}'")
    name = Path(file.filename or "upload").name[:200]
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED[kind]:
        raise HTTPException(415, f"Unsupported file type '{suffix or '?'}' for {kind}. Allowed: {', '.join(sorted(ALLOWED[kind]))}")
    limit = _limit_bytes(kind, suffix)
    clen = request.headers.get("content-length")
    if clen and clen.isdigit() and int(clen) > limit + 1024 * 1024:
        raise HTTPException(413, f"File too large (max {limit // (1024 * 1024)} MB)")
    tmpdir = Path(tempfile.mkdtemp(prefix="vrs_up_", dir=get_settings().work_dir))
    try:
        tmp = tmpdir / ("upload" + suffix)
        try:
            size = copy_stream_limited(file.file, tmp, limit)
        except OverflowError:
            raise HTTPException(413, f"File too large (max {limit // (1024 * 1024)} MB)")
        if size == 0:
            raise HTTPException(400, "The uploaded file is empty")
        meta: dict = {}
        duration = width = height = None
        if kind in ("video", "music") or suffix in ALLOWED["video"]:
            try:
                info = probe(tmp)
            except FFmpegError:
                raise HTTPException(422, "This file is corrupted or is not a valid media file.")
            if kind == "video" or suffix in ALLOWED["video"]:
                if not info.get("has_video") or not info.get("width"):
                    raise HTTPException(422, "No video stream found in this file.")
                if info["duration"] > get_settings().max_video_seconds:
                    raise HTTPException(413, f"Video is too long (max {get_settings().max_video_seconds // 60} minutes).")
                if info["duration"] < 1:
                    raise HTTPException(422, "Video is shorter than 1 second.")
            elif not info.get("has_audio"):
                raise HTTPException(422, "No audio stream found in this file.")
            duration, width, height = info.get("duration"), info.get("width"), info.get("height")
            meta = {k: info.get(k) for k in ("fps", "has_audio", "vcodec", "acodec", "format")}
        else:
            # validate images by decoding them with ffprobe (rejects renamed/non-image files)
            try:
                info = probe(tmp)
                if not info.get("has_video"):
                    raise FFmpegError("not an image")
                width, height = info.get("width"), info.get("height")
            except FFmpegError:
                raise HTTPException(422, "This file is not a valid image.")
        asset = MediaAsset(user_id=user.id, kind=kind, filename=name, storage_key="",
                           content_type=mimetypes.guess_type(name)[0] or "application/octet-stream", size_bytes=size,
                           duration=duration, width=width, height=height, meta=meta)
        db.add(asset)
        db.flush()
        asset.storage_key = f"u/{user.id}/{kind}/{asset.id}{suffix}"
        get_storage().put_file(tmp, asset.storage_key, asset.content_type)
        db.commit()
        return asset_out(asset, db)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


@router.get("")
def list_media(kind: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(MediaAsset).filter(MediaAsset.user_id == user.id)
    q = q.filter(MediaAsset.kind == kind) if kind else q.filter(MediaAsset.kind.in_(LIBRARY_KINDS))
    return [asset_out(a, db) for a in q.order_by(MediaAsset.created_at.desc()).limit(500).all()]


@router.get("/{asset_id}")
def get_media(asset_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.get(MediaAsset, asset_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Not found")
    return asset_out(a, db)


@router.delete("/{asset_id}")
def delete_media(asset_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a = db.get(MediaAsset, asset_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Not found")
    in_use = db.query(Project).filter(Project.source_asset_id == a.id).first()
    if in_use:
        raise HTTPException(409, f"This video is the source of project “{in_use.name}”. Delete the project first.")
    for b in db.query(BrandStyle).filter(BrandStyle.user_id == user.id).all():
        cfg = dict(b.config or {})
        if cfg.get("logo_asset_id") == a.id or cfg.get("music_asset_id") == a.id or a.id in (cfg.get("reference_asset_ids") or []):
            cfg["logo_asset_id"] = None if cfg.get("logo_asset_id") == a.id else cfg.get("logo_asset_id")
            cfg["music_asset_id"] = None if cfg.get("music_asset_id") == a.id else cfg.get("music_asset_id")
            cfg["reference_asset_ids"] = [x for x in cfg.get("reference_asset_ids") or [] if x != a.id]
            b.config = cfg
    st = get_storage()
    for ref in ("preview_asset_id", "poster_asset_id"):
        rid = (a.meta or {}).get(ref)
        r = db.get(MediaAsset, rid) if rid else None
        if r:
            st.delete(r.storage_key)
            db.delete(r)
    st.delete(a.storage_key)
    db.delete(a)
    db.commit()
    return {"ok": True}
