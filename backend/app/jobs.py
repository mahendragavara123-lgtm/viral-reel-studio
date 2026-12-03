"""Background jobs (run by the RQ worker): video analysis and rendering.

Job state lives in PostgreSQL (`jobs` table) so status, progress, errors and history survive restarts.
Redis is only the queue + a fast cancellation flag.
"""
from __future__ import annotations

import logging
import mimetypes
import shutil
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rq import Queue
from sqlalchemy.orm import Session

from .ai.planner import PlanContext, base_plan, run_instruction
from .config import get_settings
from .db import SessionLocal
from .engine.analyze import analyze_video
from .engine.ff import CancelledError, FFmpegError
from .engine.render import RenderInputs, render
from .models import BrandStyle, ChatMessage, Job, MediaAsset, PlanVersion, Project
from .ratelimit import get_redis
from .schemas.plan import BrandStyleConfig, EditPlan
from .storage import get_storage

log = logging.getLogger("vrs.jobs")
QUEUE = "vrs"
STALE_AFTER = timedelta(seconds=150)


def _now():
    return datetime.now(timezone.utc)


def queue() -> Queue:
    return Queue(QUEUE, connection=get_redis(), default_timeout=get_settings().job_timeout_seconds)


def enqueue(job: Job) -> None:
    fn = run_analysis if job.kind == "analyze" else run_render
    rq_job = queue().enqueue(fn, job.id, job_timeout=get_settings().job_timeout_seconds, result_ttl=3600, failure_ttl=86400)
    job.rq_id = rq_job.id


def cancel_flag(job_id: str) -> str:
    return f"vrs:cancel:{job_id}"


def request_cancel(job: Job) -> None:
    r = get_redis()
    r.set(cancel_flag(job.id), "1", ex=3600)
    # Running jobs cancel cooperatively: the worker polls this flag, kills its ffmpeg child,
    # cleans up and records status=canceled itself. (Killing the RQ work-horse outright would
    # skip that bookkeeping and leave the row stuck in "running".)
    if job.rq_id and job.status != "running":
        try:
            from rq.job import Job as RQJob

            RQJob.fetch(job.rq_id, connection=r).cancel()
        except Exception:
            pass


CANCEL_GRACE = timedelta(seconds=45)


def _cancel_requested(jid: str) -> bool:
    try:
        return bool(get_redis().exists(cancel_flag(jid)))
    except Exception:
        return False


def mark_stale(db: Session, jobs: list[Job]) -> None:
    """A running job whose heartbeat stopped means the worker died (deploy, OOM, crash)."""
    changed = False
    for j in jobs:
        if j.status == "running" and j.heartbeat_at and _now() - j.heartbeat_at > CANCEL_GRACE and _cancel_requested(j.id):
            j.status, j.stage, j.finished_at = "canceled", "Canceled", _now()
            changed = True
            continue
        if j.status == "running" and j.heartbeat_at and _now() - j.heartbeat_at > STALE_AFTER:
            j.status = "failed"
            j.error = "Interrupted: the worker stopped while processing this job. Click Retry to run it again."
            j.finished_at = _now()
            changed = True
            if j.kind == "analyze":
                p = db.get(Project, j.project_id)
                if p and p.status == "analyzing":
                    p.status, p.error = "failed", j.error
    if changed:
        db.commit()


class JobContext:
    def __init__(self, db: Session, job: Job):
        self.db, self.job = db, job
        self._last = 0.0
        self.workdir = get_settings().work_dir / job.id
        shutil.rmtree(self.workdir, ignore_errors=True)
        self.workdir.mkdir(parents=True)
        self._stop = threading.Event()
        self._hb = threading.Thread(target=self._heartbeat, daemon=True)
        self._hb.start()

    def _heartbeat(self) -> None:
        while not self._stop.wait(15):
            hdb = SessionLocal()
            try:
                j = hdb.get(Job, self.job.id)
                if j and j.status == "running":
                    j.heartbeat_at = _now()
                    hdb.commit()
            except Exception:
                hdb.rollback()
            finally:
                hdb.close()

    def log(self, msg: str) -> None:
        self.job.log = (self.job.log or []) + [f"{_now().strftime('%H:%M:%S')} {msg}"]
        self.db.commit()

    def progress(self, p: float, stage: str) -> None:
        now = time.monotonic()
        if now - self._last < 0.5 and stage == self.job.stage:
            return
        self._last = now
        if stage != self.job.stage:
            self.job.log = (self.job.log or []) + [f"{_now().strftime('%H:%M:%S')} {stage}"]
        self.job.progress = round(max(self.job.progress if stage == self.job.stage else 0, p), 4)
        self.job.stage = stage
        self.job.heartbeat_at = _now()
        self.db.commit()

    def cancelled(self) -> bool:
        try:
            return bool(get_redis().exists(cancel_flag(self.job.id)))
        except Exception:
            return False

    def cleanup(self) -> None:
        self._stop.set()
        shutil.rmtree(self.workdir, ignore_errors=True)


def _store(db: Session, user_id: str, project_id: str | None, kind: str, path: Path, filename: str, **extra) -> MediaAsset:
    asset = MediaAsset(user_id=user_id, project_id=project_id, kind=kind, filename=filename, storage_key="",
                       content_type=mimetypes.guess_type(filename)[0] or "application/octet-stream", size_bytes=path.stat().st_size, **extra)
    db.add(asset)
    db.flush()
    asset.storage_key = f"u/{user_id}/{kind}/{asset.id}{path.suffix.lower()}"
    get_storage().put_file(path, asset.storage_key, asset.content_type)
    return asset


def _fetch_source(ctx: JobContext, asset: MediaAsset) -> Path:
    st = get_storage()
    local = st.local_path(asset.storage_key)
    if local and local.exists():
        return local
    dest = ctx.workdir / ("source" + Path(asset.filename).suffix.lower())
    return st.get_to_path(asset.storage_key, dest)


def plan_context(db: Session, project: Project) -> PlanContext:
    a = project.analysis or {}
    brands = db.query(BrandStyle).filter(BrandStyle.user_id == project.user_id).order_by(BrandStyle.created_at).all()
    logos = db.query(MediaAsset).filter(MediaAsset.user_id == project.user_id, MediaAsset.kind == "logo").order_by(MediaAsset.created_at.desc()).all()
    music = db.query(MediaAsset).filter(MediaAsset.user_id == project.user_id, MediaAsset.kind == "music").order_by(MediaAsset.created_at.desc()).all()
    brand_list = []
    for b in brands:
        try:
            brand_list.append((b.id, b.name, BrandStyleConfig.model_validate(b.config or {})))
        except Exception:
            continue
    return PlanContext(source_duration=float(a.get("duration") or 0), analysis=a, project_name=project.name,
                       brand_styles=brand_list, logo_assets=[(x.id, x.filename) for x in logos],
                       music_assets=[(x.id, x.filename) for x in music], default_brand_id=project.brand_style_id)


def save_plan(db: Session, project: Project, plan: EditPlan, source: str, note: str = "") -> None:
    project.plan_version = (project.plan_version or 0) + 1
    project.plan = plan.model_dump()
    db.add(PlanVersion(project_id=project.id, version=project.plan_version, plan=project.plan, source=source, note=note[:500]))


def _start(db: Session, job_id: str) -> Job | None:
    job = db.get(Job, job_id)
    if job is None or job.status == "canceled":
        return None
    job.status, job.started_at, job.heartbeat_at = "running", _now(), _now()
    job.attempts = (job.attempts or 0) + (0 if job.attempts else 1)
    job.progress, job.error = 0.0, None
    db.commit()
    return job


def _finish_error(db: Session, job: Job, err: Exception) -> None:
    db.rollback()
    job = db.get(Job, job.id)
    if isinstance(err, CancelledError):
        job.status, job.stage, job.error = "canceled", "Canceled", None
    else:
        job.status = "failed"
        msg = str(err) or type(err).__name__
        job.error = msg[:1500]
        job.stage = "Failed"
        log.error("job %s failed: %s\n%s", job.id, msg, traceback.format_exc())
    job.finished_at = _now()
    db.commit()


def run_analysis(job_id: str) -> None:
    db = SessionLocal()
    job = _start(db, job_id)
    if job is None:
        db.close()
        return
    ctx = JobContext(db, job)
    project = db.get(Project, job.project_id)
    try:
        project.status, project.error = "analyzing", None
        db.commit()
        src_asset = db.get(MediaAsset, project.source_asset_id)
        if src_asset is None:
            raise FFmpegError("The source video was deleted. Upload it again.")
        src = _fetch_source(ctx, src_asset)
        res = analyze_video(src, ctx.workdir, on_progress=ctx.progress, should_cancel=ctx.cancelled)
        a = res["analysis"]
        files = res["files"]
        ctx.progress(0.95, "Saving storyboard")
        meta = dict(src_asset.meta or {})
        prev = _store(db, project.user_id, project.id, "preview", files["preview"], f"preview_{src_asset.id}.mp4")
        poster = _store(db, project.user_id, project.id, "thumbnail", files["poster"], f"poster_{src_asset.id}.jpg")
        meta.update({"preview_asset_id": prev.id, "poster_asset_id": poster.id})
        src_asset.meta = meta
        thumb_ids = {}
        for sid, path in files["thumbs"]:
            t = _store(db, project.user_id, project.id, "thumbnail", path, f"thumb_{project.id}_{sid}.jpg")
            thumb_ids[sid] = t.id
        for s in a["segments"]:
            s["thumbnail_asset_id"] = thumb_ids.get(s["id"])
        project.analysis = a
        db.commit()

        ctx.progress(0.97, "Generating AI editing plan")
        plan = base_plan(a, (project.plan or {}).get("output_preset", "instagram_reel"))
        pctx = plan_context(db, project)
        result = run_instruction(plan, project.initial_instruction or "", pctx, first=True, template_id=project.template_id)
        save_plan(db, project, result.plan, "ai", project.initial_instruction or "Initial plan")
        summary = (f"I analysed your video: {a['duration']:.1f}s, {len(a['segments'])} scenes, "
                   f"{len(a['scene_cuts'])} visual cuts, {len(a['silences'])} pauses, "
                   + (f"{len(a['transcript']['words'])} spoken words ({a.get('language') or '?'}). " if a["has_speech"] else
                      ("no speech detected. " if a["transcription_status"] != "unavailable" else "speech transcription unavailable on this server. "))
                   + (f"Strongest moments: {', '.join(m['segment_id'] for m in a['moments'][:4])}. " if a.get("moments") else ""))
        db.add(ChatMessage(project_id=project.id, role="assistant", content=summary + "\n\n" + result.reply,
                           data={"operations": result.operations, "provider": result.provider, "plan_version": project.plan_version,
                                 "rejected": result.rejected}))
        if a.get("transcription_status") == "unavailable":
            ctx.log("Whisper unavailable: " + str(a.get("transcription_error")))
        project.status = "ready"
        job.status, job.progress, job.stage, job.finished_at = "succeeded", 1.0, "Analysis complete", _now()
        db.commit()
    except Exception as e:  # noqa: BLE001 - every failure must be reported on the job
        _finish_error(db, job, e)
        project = db.get(Project, job.project_id)
        if project:
            project.status = "failed" if not isinstance(e, CancelledError) else "draft"
            project.error = None if isinstance(e, CancelledError) else (str(e)[:1000] or "Analysis failed")
            db.commit()
    finally:
        ctx.cleanup()
        db.close()


def run_render(job_id: str) -> None:
    db = SessionLocal()
    job = _start(db, job_id)
    if job is None:
        db.close()
        return
    ctx = JobContext(db, job)
    try:
        project = db.get(Project, job.project_id)
        if not project or not project.analysis:
            raise RuntimeError("Project has not been analysed yet.")
        plan = EditPlan.model_validate(job.plan_snapshot)
        src_asset = db.get(MediaAsset, project.source_asset_id)
        if src_asset is None:
            raise RuntimeError("The source video was deleted.")
        ctx.progress(0.005, "Fetching source video")
        src = _fetch_source(ctx, src_asset)
        st = get_storage()

        def fetch_asset(aid: str | None, kinds: tuple[str, ...]) -> Path | None:
            if not aid:
                return None
            a = db.get(MediaAsset, aid)
            if a is None or a.user_id != job.user_id or a.kind not in kinds:
                return None
            local = st.local_path(a.storage_key)
            if local and local.exists():
                return local
            return st.get_to_path(a.storage_key, ctx.workdir / f"asset_{a.id}{Path(a.filename).suffix.lower()}")

        logo = fetch_asset(plan.logo.asset_id, ("logo", "image")) if plan.logo.enabled else None
        music = fetch_asset(plan.music.asset_id, ("music",)) if plan.music.enabled and plan.music.track == "custom" else None
        result = render(RenderInputs(source=src, analysis=project.analysis, plan=plan, workdir=ctx.workdir, on_progress=ctx.progress,
                                     should_cancel=ctx.cancelled, logo_path=logo, music_path=music, project_name=project.name))
        ctx.progress(0.997, "Uploading result")
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in project.name)[:40] or "reel"
        out = _store(db, job.user_id, project.id, "render", result.path, f"{safe}_v{job.version}.mp4", duration=result.duration,
                     width=result.width, height=result.height,
                     meta={"engines": result.engines, "notes": result.notes, "version": job.version, "job_id": job.id})
        if result.poster:
            poster = _store(db, job.user_id, project.id, "thumbnail", result.poster, f"render_{out.id}.jpg")
            out.meta = {**out.meta, "poster_asset_id": poster.id}
        job.output_asset_id = out.id
        for n in result.notes:
            job.log = (job.log or []) + [f"note: {n}"]
        job.log = (job.log or []) + [f"engines: {result.engines}"]
        job.status, job.progress, job.stage, job.finished_at = "succeeded", 1.0, f"Done — {result.duration:.1f}s {result.width}×{result.height}", _now()
        db.commit()
    except Exception as e:  # noqa: BLE001
        _finish_error(db, job, e)
    finally:
        ctx.cleanup()
        db.close()


def recover_interrupted() -> int:
    """Called at worker start: jobs left 'running' by a dead worker become failed (retryable)."""
    db = SessionLocal()
    try:
        jobs = db.query(Job).filter(Job.status == "running").all()
        for j in jobs:
            if not j.heartbeat_at or _now() - j.heartbeat_at > timedelta(seconds=20):
                j.heartbeat_at = _now() - STALE_AFTER - timedelta(seconds=1)
        db.commit()
        mark_stale(db, jobs)
        return sum(1 for j in jobs if j.status == "failed")
    finally:
        db.close()


def requeue_orphans() -> int:
    """Called at worker start: jobs the database still calls 'queued' but whose queue entry is gone
    (e.g. Redis restarted with the container) are put back on the queue so they are not stuck forever."""
    from rq.job import Job as RQJob
    from rq.exceptions import NoSuchJobError

    r = get_redis()
    db = SessionLocal()
    n = 0
    try:
        for j in db.query(Job).filter(Job.status == "queued").all():
            alive = False
            if j.rq_id:
                try:
                    alive = RQJob.fetch(j.rq_id, connection=r).get_status() in ("queued", "started", "scheduled", "deferred")
                except NoSuchJobError:
                    alive = False
            if not alive:
                enqueue(j)
                n += 1
        db.commit()
        return n
    finally:
        db.close()
