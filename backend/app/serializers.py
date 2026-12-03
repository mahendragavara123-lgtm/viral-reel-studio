"""Response shaping, including signed media URLs."""
from .config import get_settings
from .models import BrandStyle, ChatMessage, Job, MediaAsset, Project
from .security import sign_file
from .storage import get_storage


def file_url(asset: MediaAsset | None, disposition: str = "inline") -> str | None:
    if asset is None:
        return None
    st = get_storage()
    presigned = st.presigned_get(asset.storage_key, asset.filename, disposition, asset.content_type)
    if presigned:
        return presigned
    exp, sig = sign_file(asset.id, disposition)
    base = get_settings().public_api_base.rstrip("/")
    return f"{base}/api/files/{asset.id}?exp={exp}&d={disposition[0]}&sig={sig}"


def asset_out(a: MediaAsset | None, db=None) -> dict | None:
    if a is None:
        return None
    out = {
        "id": a.id, "kind": a.kind, "filename": a.filename, "content_type": a.content_type, "size_bytes": a.size_bytes,
        "duration": a.duration, "width": a.width, "height": a.height, "project_id": a.project_id,
        "created_at": a.created_at.isoformat(), "url": file_url(a), "download_url": file_url(a, "attachment"),
        "meta": {k: v for k, v in (a.meta or {}).items() if k in ("fps", "has_audio", "vcodec", "format", "engines", "notes", "version")},
    }
    if db is not None:
        for key in ("preview_asset_id", "poster_asset_id"):
            aid = (a.meta or {}).get(key)
            if aid:
                ref = db.get(MediaAsset, aid)
                out[key.replace("_asset_id", "_url")] = file_url(ref)
    return out


def job_out(j: Job, db) -> dict:
    out_asset = db.get(MediaAsset, j.output_asset_id) if j.output_asset_id else None
    return {
        "id": j.id, "project_id": j.project_id, "kind": j.kind, "status": j.status, "progress": round(j.progress, 4),
        "stage": j.stage, "error": j.error, "version": j.version, "attempts": j.attempts,
        "log": (j.log or [])[-30:], "created_at": j.created_at.isoformat(),
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "finished_at": j.finished_at.isoformat() if j.finished_at else None,
        "output": asset_out(out_asset, db),
        "plan_summary": _plan_summary(j.plan_snapshot) if j.plan_snapshot else None,
    }


def _plan_summary(p: dict) -> dict:
    return {"preset": p.get("output_preset"), "captions": (p.get("captions") or {}).get("enabled"),
            "music": (p.get("music") or {}).get("track") if (p.get("music") or {}).get("enabled") else None,
            "target_duration": p.get("target_duration"), "color_grade": p.get("color_grade")}


def message_out(m: ChatMessage) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "data": m.data or {}, "created_at": m.created_at.isoformat()}


def brand_out(b: BrandStyle, db) -> dict:
    cfg = b.config or {}
    logo = db.get(MediaAsset, cfg.get("logo_asset_id")) if cfg.get("logo_asset_id") else None
    return {"id": b.id, "name": b.name, "is_default": b.is_default, "config": cfg, "logo": asset_out(logo),
            "created_at": b.created_at.isoformat(), "updated_at": b.updated_at.isoformat() if b.updated_at else None}


def project_brief(p: Project, db) -> dict:
    src = db.get(MediaAsset, p.source_asset_id) if p.source_asset_id else None
    poster = db.get(MediaAsset, (src.meta or {}).get("poster_asset_id")) if src and (src.meta or {}).get("poster_asset_id") else None
    last = db.query(Job).filter(Job.project_id == p.id, Job.kind == "render").order_by(Job.created_at.desc()).first()
    return {
        "id": p.id, "name": p.name, "status": p.status, "error": p.error, "plan_version": p.plan_version,
        "template_id": p.template_id, "brand_style_id": p.brand_style_id,
        "created_at": p.created_at.isoformat(), "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        "source": {"id": src.id, "filename": src.filename, "duration": src.duration, "width": src.width, "height": src.height} if src else None,
        "poster_url": file_url(poster),
        "renders": db.query(Job).filter(Job.project_id == p.id, Job.kind == "render", Job.status == "succeeded").count(),
        "last_render": {"id": last.id, "status": last.status, "progress": last.progress, "version": last.version} if last else None,
    }
