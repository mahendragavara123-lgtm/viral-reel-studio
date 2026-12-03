from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..jobs import enqueue, mark_stale, request_cancel
from ..models import Job, MediaAsset, Project, User
from ..serializers import job_out
from ..storage import get_storage

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _own(db: Session, user: User, jid: str) -> Job:
    j = db.get(Job, jid)
    if not j or j.user_id != user.id:
        raise HTTPException(404, "Job not found")
    return j


@router.get("")
def list_jobs(kind: str | None = "render", status: str | None = None, project_id: str | None = None, limit: int = 100,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Job).filter(Job.user_id == user.id)
    if kind:
        q = q.filter(Job.kind == kind)
    if status:
        q = q.filter(Job.status == status)
    if project_id:
        q = q.filter(Job.project_id == project_id)
    jobs = q.order_by(Job.created_at.desc()).limit(min(limit, 300)).all()
    mark_stale(db, jobs)
    names = {p.id: p.name for p in db.query(Project).filter(Project.id.in_({j.project_id for j in jobs})).all()} if jobs else {}
    return [job_out(j, db) | {"project_name": names.get(j.project_id, "Deleted project")} for j in jobs]


@router.get("/{jid}")
def get_job(jid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = _own(db, user, jid)
    mark_stale(db, [j])
    return job_out(j, db)


@router.post("/{jid}/cancel")
def cancel_job(jid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = _own(db, user, jid)
    if j.status not in ("queued", "running"):
        raise HTTPException(409, f"Job is already {j.status}")
    request_cancel(j)
    if j.status == "queued":
        j.status, j.stage, j.finished_at = "canceled", "Canceled", datetime.now(timezone.utc)
        if j.kind == "analyze":
            p = db.get(Project, j.project_id)
            if p:
                p.status = "draft"
    else:
        j.stage = "Canceling…"
    db.commit()
    return job_out(j, db)


@router.post("/{jid}/retry")
def retry_job(jid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = _own(db, user, jid)
    mark_stale(db, [j])
    if j.status not in ("failed", "canceled"):
        raise HTTPException(409, "Only failed or canceled jobs can be retried")
    from ..ratelimit import get_redis
    from ..jobs import cancel_flag

    get_redis().delete(cancel_flag(j.id))
    j.status, j.progress, j.stage, j.error = "queued", 0.0, "Queued (retry)", None
    j.attempts = (j.attempts or 0) + 1
    j.started_at = j.finished_at = j.heartbeat_at = None
    j.log = (j.log or []) + [f"retry #{j.attempts}"]
    if j.kind == "analyze":
        p = db.get(Project, j.project_id)
        if p:
            p.status, p.error = "analyzing", None
    enqueue(j)
    db.commit()
    return job_out(j, db)


@router.delete("/{jid}")
def delete_job(jid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    j = _own(db, user, jid)
    if j.status in ("queued", "running"):
        raise HTTPException(409, "Cancel the job before deleting it")
    if j.output_asset_id:
        a = db.get(MediaAsset, j.output_asset_id)
        if a:
            st = get_storage()
            pid = (a.meta or {}).get("poster_asset_id")
            if pid and (pa := db.get(MediaAsset, pid)):
                st.delete(pa.storage_key)
                db.delete(pa)
            st.delete(a.storage_key)
            db.delete(a)
    db.delete(j)
    db.commit()
    return {"ok": True}
