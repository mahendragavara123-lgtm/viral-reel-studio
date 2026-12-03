from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..ai import ops as O
from ..ai.planner import run_instruction
from ..ai.templates import BY_ID as TEMPLATES
from ..db import get_db
from ..deps import get_current_user
from ..engine.timeline import build_timeline
from ..jobs import enqueue, mark_stale, plan_context, request_cancel, save_plan
from ..models import BrandStyle, ChatMessage, Job, MediaAsset, PlanVersion, Project, User
from ..ratelimit import rate_limit
from ..schemas.api import ApplyBrandIn, ApplyTemplateIn, ChatIn, ProjectCreate, ProjectUpdate, RenderIn, RevertIn
from ..schemas.plan import PRESETS, EditPlan
from ..serializers import asset_out, file_url, job_out, message_out, project_brief
from ..storage import get_storage

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _own(db: Session, user: User, pid: str) -> Project:
    p = db.get(Project, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Project not found")
    return p


def _timeline_info(p: Project) -> dict | None:
    if not p.plan or not p.analysis:
        return None
    try:
        tl = build_timeline(EditPlan.model_validate(p.plan), p.analysis)
    except (ValueError, ValidationError) as e:
        return {"error": str(e)}
    plan = EditPlan.model_validate(p.plan)
    extra = (plan.intro.duration - 0.4 if plan.intro.enabled and plan.intro.title else 0) + \
            (plan.outro.duration - 0.4 if plan.outro.enabled and plan.outro.title else 0)
    return {"clips": [{"seg_id": c.seg_id, "src_start": c.src_start, "src_end": c.src_end, "out_start": c.out_start,
                       "out_len": round(c.out_len, 3), "effect": c.effect, "transition_in": c.transition_in} for c in tl.clips],
            "body_duration": tl.duration, "estimated_duration": round(tl.duration + extra, 2)}


def project_full(p: Project, db: Session) -> dict:
    jobs = db.query(Job).filter(Job.project_id == p.id).order_by(Job.created_at.desc()).all()
    mark_stale(db, jobs)
    src = db.get(MediaAsset, p.source_asset_id) if p.source_asset_id else None
    a = p.analysis or {}
    thumbs = {}
    for s in a.get("segments", []):
        if s.get("thumbnail_asset_id"):
            thumbs[s["id"]] = file_url(db.get(MediaAsset, s["thumbnail_asset_id"]))
    return {
        **project_brief(p, db),
        "initial_instruction": p.initial_instruction,
        "source_asset": asset_out(src, db),
        "analysis": {k: v for k, v in a.items() if k not in ("transcript", "silences_by_level")} | {
            "transcript_text": " ".join(s["text"] for s in (a.get("transcript") or {}).get("segments", [])),
            "transcript_segments": (a.get("transcript") or {}).get("segments", [])[:400],
        } if a else None,
        "thumbnails": thumbs,
        "plan": p.plan,
        "timeline": _timeline_info(p),
        "messages": [message_out(m) for m in p.messages[-200:]],
        "jobs": [job_out(j, db) for j in jobs[:50]],
        "presets": PRESETS,
    }


@router.get("")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ps = db.query(Project).filter(Project.user_id == user.id).order_by(Project.updated_at.desc()).all()
    return [project_brief(p, db) for p in ps]


@router.post("")
def create_project(body: ProjectCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rate_limit("project", user.id, 60, 3600)
    src = db.get(MediaAsset, body.source_asset_id)
    if not src or src.user_id != user.id or src.kind != "video":
        raise HTTPException(400, "Upload a video first")
    if body.brand_style_id:
        b = db.get(BrandStyle, body.brand_style_id)
        if not b or b.user_id != user.id:
            raise HTTPException(400, "Brand style not found")
    if body.template_id and body.template_id not in TEMPLATES:
        raise HTTPException(400, "Unknown template")
    name = body.name.strip() or src.filename.rsplit(".", 1)[0][:80] or "Untitled reel"
    p = Project(user_id=user.id, name=name, status="analyzing", source_asset_id=src.id, brand_style_id=body.brand_style_id,
                template_id=body.template_id, initial_instruction=body.instruction.strip(),
                plan={"output_preset": body.output_preset})
    db.add(p)
    db.flush()
    src.project_id = p.id
    if body.instruction.strip():
        db.add(ChatMessage(project_id=p.id, role="user", content=body.instruction.strip()))
    job = Job(user_id=user.id, project_id=p.id, kind="analyze", stage="Queued for analysis")
    db.add(job)
    db.flush()
    enqueue(job)
    db.commit()
    return project_full(p, db)


@router.get("/{pid}")
def get_project(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return project_full(_own(db, user, pid), db)


@router.patch("/{pid}")
def update_project(pid: str, body: ProjectUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    if body.name is not None:
        p.name = body.name.strip()
    if body.brand_style_id is not None:
        if body.brand_style_id:
            b = db.get(BrandStyle, body.brand_style_id)
            if not b or b.user_id != user.id:
                raise HTTPException(400, "Brand style not found")
        p.brand_style_id = body.brand_style_id or None
    db.commit()
    return project_brief(p, db)


@router.delete("/{pid}")
def delete_project(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    for j in db.query(Job).filter(Job.project_id == p.id, Job.status.in_(("queued", "running"))).all():
        request_cancel(j)
    st = get_storage()
    for a in db.query(MediaAsset).filter(MediaAsset.project_id == p.id).all():
        if a.kind in ("render", "preview", "thumbnail") or a.id == p.source_asset_id:
            st.delete(a.storage_key)
            db.delete(a)
    db.delete(p)
    db.commit()
    return {"ok": True}


def _require_ready(p: Project) -> EditPlan:
    if p.status != "ready" or not p.plan or not p.analysis:
        raise HTTPException(409, "The video is still being analysed" if p.status == "analyzing" else "Project is not ready (analysis failed — re-analyse it)")
    return EditPlan.model_validate(p.plan)


def _new_render(db: Session, p: Project, user: User) -> Job:
    _require_ready(p)
    try:
        build_timeline(EditPlan.model_validate(p.plan), p.analysis)
    except ValueError as e:
        raise HTTPException(422, str(e))
    active = db.query(Job).filter(Job.user_id == user.id, Job.kind == "render", Job.status.in_(("queued", "running"))).count()
    if active >= 3:
        raise HTTPException(429, "You already have 3 renders in progress. Wait for one to finish or cancel it.")
    version = (db.query(func.max(Job.version)).filter(Job.project_id == p.id).scalar() or 0) + 1
    job = Job(user_id=user.id, project_id=p.id, kind="render", version=version, plan_snapshot=p.plan, stage="Queued")
    db.add(job)
    db.flush()
    enqueue(job)
    return job


@router.post("/{pid}/chat")
def chat(pid: str, body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rate_limit("chat", user.id, 40, 600)
    p = _own(db, user, pid)
    plan = _require_ready(p)
    db.add(ChatMessage(project_id=p.id, role="user", content=body.message.strip()))
    result = run_instruction(plan, body.message, plan_context(db, p), first=False)
    changed = result.plan.model_dump() != plan.model_dump()
    job = None
    if changed:
        save_plan(db, p, result.plan, "ai", body.message)
        if body.render:
            try:
                job = _new_render(db, p, user)
            except HTTPException as e:
                result.reply += f"\n\n(Render not started: {e.detail})"
    msg = ChatMessage(project_id=p.id, role="assistant", content=result.reply,
                      data={"operations": result.operations, "provider": result.provider, "plan_version": p.plan_version,
                            "rejected": result.rejected, "render_job_id": job.id if job else None, "changed": changed})
    db.add(msg)
    db.commit()
    return {"message": message_out(msg), "plan": p.plan, "plan_version": p.plan_version, "job": job_out(job, db) if job else None,
            "timeline": _timeline_info(p)}


@router.put("/{pid}/plan")
def put_plan(pid: str, plan: EditPlan, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Direct edits from the storyboard / plan editor. Fully validated; segment ids must match the analysis."""
    p = _own(db, user, pid)
    _require_ready(p)
    known = {s["id"]: s for s in p.analysis.get("segments", [])}
    for s in plan.segments:
        if s.id not in known:
            raise HTTPException(422, f"Unknown scene {s.id}")
        s.start, s.end = known[s.id]["start"], known[s.id]["end"]  # scene boundaries come from analysis
        s.thumbnail_asset_id = known[s.id].get("thumbnail_asset_id")
    for aid, kinds in ((plan.logo.asset_id, ("logo", "image")), (plan.music.asset_id, ("music",))):
        if aid:
            a = db.get(MediaAsset, aid)
            if not a or a.user_id != user.id or a.kind not in kinds:
                raise HTTPException(422, "Referenced media not found")
    try:
        build_timeline(plan, p.analysis)
    except ValueError as e:
        raise HTTPException(422, str(e))
    save_plan(db, p, plan, "user", "Manual edit")
    db.commit()
    return {"plan": p.plan, "plan_version": p.plan_version, "timeline": _timeline_info(p)}


@router.post("/{pid}/render")
def start_render(pid: str, body: RenderIn | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rate_limit("render", user.id, 30, 3600)
    p = _own(db, user, pid)
    job = _new_render(db, p, user)
    db.commit()
    return job_out(job, db)


@router.post("/{pid}/reanalyze")
def reanalyze(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    if db.query(Job).filter(Job.project_id == p.id, Job.kind == "analyze", Job.status.in_(("queued", "running"))).count():
        raise HTTPException(409, "Analysis already running")
    p.status, p.error = "analyzing", None
    job = Job(user_id=user.id, project_id=p.id, kind="analyze", stage="Queued for analysis")
    db.add(job)
    db.flush()
    enqueue(job)
    db.commit()
    return project_full(p, db)


@router.get("/{pid}/plan-versions")
def plan_versions(pid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    vs = db.query(PlanVersion).filter(PlanVersion.project_id == p.id).order_by(PlanVersion.version.desc()).limit(100).all()
    return [{"version": v.version, "source": v.source, "note": v.note, "created_at": v.created_at.isoformat()} for v in vs]


@router.post("/{pid}/plan-versions/revert")
def revert_plan(pid: str, body: RevertIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    v = db.query(PlanVersion).filter(PlanVersion.project_id == p.id, PlanVersion.version == body.version).first()
    if not v:
        raise HTTPException(404, "Version not found")
    save_plan(db, p, EditPlan.model_validate(v.plan), "user", f"Reverted to v{body.version}")
    db.add(ChatMessage(project_id=p.id, role="system", content=f"Plan reverted to version {body.version}."))
    db.commit()
    return project_full(p, db)


@router.post("/{pid}/apply-template")
def apply_template(pid: str, body: ApplyTemplateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    plan = _require_ready(p)
    if body.template_id not in TEMPLATES:
        raise HTTPException(404, "Template not found")
    r = run_instruction(plan, "", plan_context(db, p), template_id=body.template_id)
    save_plan(db, p, r.plan, "template", TEMPLATES[body.template_id]["name"])
    p.template_id = body.template_id
    db.add(ChatMessage(project_id=p.id, role="assistant", content=f"Applied the “{TEMPLATES[body.template_id]['name']}” template.\n• " + "\n• ".join(r.notes),
                       data={"operations": r.operations, "plan_version": p.plan_version}))
    db.commit()
    return project_full(p, db)


@router.post("/{pid}/apply-brand")
def apply_brand(pid: str, body: ApplyBrandIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    p = _own(db, user, pid)
    plan = _require_ready(p)
    b = db.get(BrandStyle, body.brand_style_id)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Brand style not found")
    ctx = plan_context(db, p)
    try:
        new_plan, notes = O.apply_operations(plan, [("apply_brand_style", O.ApplyBrandStyle(brand_style_id=b.id))],
                                             source_duration=ctx.source_duration, brand_lookup=ctx.brand_lookup, default_logo_id=ctx.default_logo)
    except O.OperationError as e:
        raise HTTPException(422, str(e))
    p.brand_style_id = b.id
    save_plan(db, p, new_plan, "brand", f"Brand style: {b.name}")
    db.add(ChatMessage(project_id=p.id, role="assistant", content=f"Applied your brand style “{b.name}” (captions, transitions, colour, music, intro/outro).",
                       data={"plan_version": p.plan_version}))
    db.commit()
    return project_full(p, db)
