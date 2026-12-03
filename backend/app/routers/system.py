import shutil
import subprocess

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai.providers import provider_status
from ..ai.templates import public_templates
from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user
from ..engine.motion import hyperframes_available
from ..engine.transcribe import whisper_status
from ..engine.tts import tts_status
from ..models import BrandStyle, Job, MediaAsset, Project, User
from ..ratelimit import get_redis
from ..schemas.plan import PRESETS
from ..serializers import project_brief

router = APIRouter(prefix="/api", tags=["system"])


def _workers() -> int:
    try:
        from rq import Worker

        return len(Worker.all(connection=get_redis()))
    except Exception:
        return -1


@router.get("/health")
def health(db: Session = Depends(get_db)):
    out = {"status": "ok", "db": False, "redis": False, "workers": 0}
    try:
        db.execute(text("select 1"))
        out["db"] = True
    except Exception:
        out["status"] = "degraded"
    try:
        out["redis"] = bool(get_redis().ping())
    except Exception:
        out["status"] = "degraded"
    out["workers"] = _workers()
    if out["workers"] == 0:
        out["status"] = "degraded"
    return out


@router.get("/capabilities")
def capabilities(user: User = Depends(get_current_user)):
    s = get_settings()
    ff = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.split("\n")[0]
    return {
        "ai": provider_status(),
        "ffmpeg": ff,
        "whisper": whisper_status() | {"note": "Loaded inside the worker process; transcription status is reported per project."},
        "tts": tts_status(),
        "hyperframes": hyperframes_available(),
        "workers": _workers(),
        "storage": s.storage_backend,
        "limits": {"max_upload_mb": s.max_upload_mb, "max_video_minutes": s.max_video_seconds // 60, "max_audio_mb": s.max_audio_mb, "max_image_mb": s.max_image_mb},
        "presets": PRESETS,
    }


@router.get("/templates")
def templates():
    return public_templates()


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    projects = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc()).limit(6).all()
    renders = db.query(Job).filter(Job.user_id == user.id, Job.kind == "render")
    out_secs = db.query(MediaAsset).filter(MediaAsset.user_id == user.id, MediaAsset.kind == "render").with_entities(MediaAsset.duration).all()
    return {
        "stats": {
            "projects": db.query(Project).filter(Project.user_id == user.id).count(),
            "renders_done": renders.filter(Job.status == "succeeded").count(),
            "renders_active": db.query(Job).filter(Job.user_id == user.id, Job.status.in_(("queued", "running"))).count(),
            "minutes_rendered": round(sum(d or 0 for (d,) in out_secs) / 60, 1),
            "brand_styles": db.query(BrandStyle).filter(BrandStyle.user_id == user.id).count(),
            "media": db.query(MediaAsset).filter(MediaAsset.user_id == user.id, MediaAsset.kind.in_(("video", "logo", "music", "style_ref", "image"))).count(),
        },
        "recent_projects": [project_brief(p, db) for p in projects],
        "ai": provider_status(),
        "disk_free_gb": round(shutil.disk_usage(get_settings().work_dir).free / 1e9, 1),
    }
