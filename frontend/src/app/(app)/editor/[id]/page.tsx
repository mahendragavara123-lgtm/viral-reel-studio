"use client";
import clsx from "clsx";
import { AlertTriangle, Check, Clapperboard, Download, FileText, History, LayoutList, Pencil, RefreshCw, Rocket, Save, SlidersHorizontal, Trash2, Undo2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import useSWR from "swr";
import { ChatPanel } from "@/components/editor/chat";
import { JobProgress, VersionList } from "@/components/editor/renders";
import { PlanSettings } from "@/components/editor/settings";
import { Storyboard } from "@/components/editor/storyboard";
import { useUser } from "@/components/auth";
import { useToast } from "@/components/toast";
import { Badge, Button, Card, Modal, Spinner, StatusBadge, fmtTime, inputCls, timeAgo } from "@/components/ui";
import { api, Job, Plan, Project, Timeline } from "@/lib/api";

type Tab = "storyboard" | "settings" | "transcript" | "versions";

export default function EditorPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const toast = useToast();
  const { user, mutate: mutateUser } = useUser();
  const [active, setActive] = useState(true);
  const { data: project, error, mutate } = useSWR<Project>(`/api/projects/${id}`, (p: string) => api<Project>(p), {
    refreshInterval: active ? 2000 : 0, revalidateOnFocus: true,
  });
  const [draft, setDraft] = useState<Plan | null>(null);
  const [dirty, setDirty] = useState(false);
  const [draftVersion, setDraftVersion] = useState(0);
  const [tab, setTab] = useState<Tab>("storyboard");
  const [view, setView] = useState<"output" | "source">("output");
  const [selectedJob, setSelectedJob] = useState<string | undefined>();
  const [sending, setSending] = useState(false);
  const [saving, setSaving] = useState(false);
  const [renaming, setRenaming] = useState(false);
  const [newName, setNewName] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const autoRender = user?.settings?.auto_render ?? true;

  const busyJobs = project?.jobs.filter((j) => j.status === "queued" || j.status === "running") ?? [];
  useEffect(() => { setActive(!project || project.status === "analyzing" || busyJobs.length > 0); }, [project, busyJobs.length]);

  useEffect(() => {
    if (project?.plan && (!dirty && project.plan_version !== draftVersion)) {
      setDraft(project.plan);
      setDraftVersion(project.plan_version);
    }
  }, [project, dirty, draftVersion]);

  const renders = useMemo(() => project?.jobs.filter((j) => j.kind === "render") ?? [], [project]);
  const done = renders.filter((j) => j.status === "succeeded" && j.output);
  const shown: Job | undefined = renders.find((j) => j.id === selectedJob && j.output) ?? done[0];
  const latestRender = renders[0];
  const analyzeJob = project?.jobs.find((j) => j.kind === "analyze");

  const editPlan = (p: Plan) => { setDraft(p); setDirty(true); };

  const savePlan = useCallback(async (andRender: boolean) => {
    if (!draft) return;
    setSaving(true);
    try {
      if (dirty) {
        await api<{ plan: Plan; plan_version: number; timeline: Timeline }>(`/api/projects/${id}/plan`, { method: "PUT", json: draft });
        setDirty(false);
      }
      if (andRender) {
        const j = await api<Job>(`/api/projects/${id}/render`, { method: "POST", json: {} });
        setSelectedJob(undefined);
        toast(`Rendering version ${j.version}…`, "ok");
      } else toast("Plan saved", "ok");
      await mutate();
    } catch (e) {
      toast((e as Error).message, "bad");
    } finally {
      setSaving(false);
    }
  }, [draft, dirty, id, mutate, toast]);

  const send = async (text: string) => {
    if (dirty) {
      try { await api(`/api/projects/${id}/plan`, { method: "PUT", json: draft }); setDirty(false); } catch (e) { toast((e as Error).message, "bad"); return; }
    }
    setSending(true);
    const optimistic = { id: "tmp" + Date.now(), role: "user" as const, content: text, created_at: new Date().toISOString(), data: {} };
    mutate((p) => (p ? { ...p, messages: [...p.messages, optimistic] } : p), { revalidate: false });
    try {
      await api(`/api/projects/${id}/chat`, { method: "POST", json: { message: text, render: autoRender } });
      setSelectedJob(undefined);
    } catch (e) {
      toast((e as Error).message, "bad");
    } finally {
      setSending(false);
      await mutate();
    }
  };

  const jobAction = async (j: Job, action: "cancel" | "retry" | "delete") => {
    try {
      await api(`/api/jobs/${j.id}${action === "delete" ? "" : "/" + action}`, { method: action === "delete" ? "DELETE" : "POST" });
      toast(action === "cancel" ? "Cancel requested" : action === "retry" ? "Retrying…" : "Version deleted", "ok");
      mutate();
    } catch (e) { toast((e as Error).message, "bad"); }
  };

  const rename = async () => {
    try { await api(`/api/projects/${id}`, { method: "PATCH", json: { name: newName } }); setRenaming(false); mutate(); } catch (e) { toast((e as Error).message, "bad"); }
  };
  const remove = async () => {
    try { await api(`/api/projects/${id}`, { method: "DELETE" }); toast("Project deleted", "ok"); router.push("/projects"); } catch (e) { toast((e as Error).message, "bad"); }
  };
  const reanalyze = async () => {
    try { await api(`/api/projects/${id}/reanalyze`, { method: "POST" }); mutate(); } catch (e) { toast((e as Error).message, "bad"); }
  };

  if (error) return <Card className="p-8 text-center"><p className="text-bad">{error.message}</p><Link href="/projects" className="mt-3 inline-block text-violet">Back to projects</Link></Card>;
  if (!project) return <div className="grid h-[60vh] place-items-center"><Spinner className="size-7" /></div>;

  const est = project.timeline?.estimated_duration;
  const videoSrc = view === "output" && shown?.output ? shown.output.url : project.source_asset?.preview_url || project.source_asset?.url;

  return (
    <div className="space-y-5">
      {/* header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0">
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-[0.3em] text-hot">AI Reel Editor</div>
          {renaming ? (
            <form onSubmit={(e) => { e.preventDefault(); rename(); }} className="flex gap-2">
              <input autoFocus className={inputCls + " max-w-md"} value={newName} onChange={(e) => setNewName(e.target.value)} maxLength={200} />
              <Button size="sm" variant="primary" type="submit"><Check className="size-4" /></Button>
              <Button size="sm" variant="ghost" type="button" onClick={() => setRenaming(false)}>Cancel</Button>
            </form>
          ) : (
            <div className="flex items-center gap-3">
              <h1 className="truncate font-display text-2xl font-semibold">{project.name}</h1>
              <button onClick={() => { setNewName(project.name); setRenaming(true); }} className="rounded-lg p-1.5 text-dim hover:bg-panel-3 hover:text-text" title="Rename"><Pencil className="size-4" /></button>
              <StatusBadge status={project.status} />
            </div>
          )}
          <div className="mt-1 text-xs text-dim">Plan v{project.plan_version} · {project.source?.width}×{project.source?.height} · {fmtTime(project.source?.duration)} source{est ? ` · ≈${fmtTime(est)} reel` : ""}</div>
        </div>
        <div className="flex flex-wrap gap-2">
          {dirty && <Button onClick={() => { setDraft(project.plan); setDirty(false); }} variant="ghost"><Undo2 className="size-4" />Discard</Button>}
          {dirty && <Button onClick={() => savePlan(false)} loading={saving}><Save className="size-4" />Save plan</Button>}
          <Button variant="hot" size="lg" onClick={() => savePlan(true)} loading={saving} disabled={project.status !== "ready"}><Rocket className="size-4" />Generate Reel</Button>
          <Button variant="ghost" onClick={() => setConfirmDelete(true)} title="Delete project"><Trash2 className="size-4" /></Button>
        </div>
      </div>

      {project.status === "analyzing" && analyzeJob && (
        <Card className="p-5 ring-neon">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold"><Spinner className="size-4" />Analysing your video — detecting scenes, pauses, speech and key moments</div>
          <JobProgress job={analyzeJob} onCancel={() => jobAction(analyzeJob, "cancel")} />
        </Card>
      )}
      {project.status === "failed" && (
        <Card className="flex flex-col gap-3 border-bad/30 p-5 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2 text-sm"><AlertTriangle className="mt-0.5 size-4 shrink-0 text-bad" /><div><div className="font-medium text-bad">Analysis failed</div><div className="text-muted">{project.error}</div></div></div>
          <Button onClick={reanalyze}><RefreshCw className="size-4" />Re-analyse</Button>
        </Card>
      )}
      {project.status === "draft" && (
        <Card className="flex items-center justify-between p-5"><span className="text-sm text-muted">Analysis was canceled.</span><Button onClick={reanalyze}><RefreshCw className="size-4" />Analyse video</Button></Card>
      )}
      {project.analysis?.transcription_status === "unavailable" && (
        <div className="rounded-xl border border-warn/30 bg-warn/5 px-4 py-2.5 text-xs text-warn">Speech transcription is unavailable on this server ({project.analysis.transcription_error || "Whisper model not loaded"}). Speech captions are disabled; you can still add per-scene caption text.</div>
      )}
      {project.timeline?.error && <div className="rounded-xl border border-bad/30 bg-bad/10 px-4 py-2.5 text-sm text-bad">{project.timeline.error}</div>}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="min-w-0 space-y-5">
          {/* preview */}
          <Card className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
              <div className="flex gap-1 rounded-xl bg-panel-2 p-1">
                {(["output", "source"] as const).map((v) => (
                  <button key={v} onClick={() => setView(v)} className={clsx("rounded-lg px-3 py-1 text-xs font-medium", view === v ? "bg-panel-3 text-text" : "text-muted hover:text-text")}>
                    {v === "output" ? `Rendered reel${shown ? ` · v${shown.version}` : ""}` : "Original"}
                  </button>
                ))}
              </div>
              {view === "output" && shown?.output && (
                <a href={shown.output.download_url} className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-neon to-violet px-3 py-1.5 text-xs font-medium text-white"><Download className="size-3.5" />Download MP4</a>
              )}
            </div>
            <div className="grid min-h-[300px] place-items-center bg-[radial-gradient(ellipse_at_center,#151a30,#05060a_70%)] p-4">
              {view === "output" && !shown ? (
                latestRender && latestRender.status !== "succeeded" ? (
                  <div className="w-full max-w-md py-10">
                    <div className="mb-4 text-center"><Clapperboard className="mx-auto mb-2 size-8 text-violet" /><div className="font-display text-lg font-semibold">Editing your reel…</div></div>
                    <JobProgress job={latestRender} onCancel={() => jobAction(latestRender, "cancel")} onRetry={() => jobAction(latestRender, "retry")} />
                  </div>
                ) : (
                  <div className="py-16 text-center text-sm text-muted"><Clapperboard className="mx-auto mb-3 size-8 text-dim" />Review the storyboard, then click <span className="text-hot">Generate Reel</span>.</div>
                )
              ) : videoSrc ? (
                <video key={videoSrc} src={videoSrc} controls playsInline preload="metadata" poster={view === "output" ? shown?.output?.preview_url ?? shown?.output?.poster_url : project.source_asset?.poster_url}
                  className={clsx("max-h-[70vh] rounded-xl bg-black shadow-2xl", (view === "output" ? (shown?.output?.height ?? 1) > (shown?.output?.width ?? 1) : (project.source?.height ?? 1) > (project.source?.width ?? 1)) ? "w-auto" : "w-full")} />
              ) : <Spinner />}
            </div>
            {view === "output" && shown && latestRender && latestRender.id !== shown.id && latestRender.status !== "succeeded" && (
              <div className="border-t border-line px-4 py-3"><div className="mb-2 text-xs text-muted">New version v{latestRender.version} in progress</div>
                <JobProgress job={latestRender} onCancel={() => jobAction(latestRender, "cancel")} onRetry={() => jobAction(latestRender, "retry")} /></div>
            )}
            {view === "output" && shown?.output?.meta?.engines ? (
              <div className="flex flex-wrap gap-1.5 border-t border-line px-4 py-2.5">
                {Object.entries(shown.output.meta.engines as Record<string, string>).map(([k, v]) => <Badge key={k}>{k}: {v}</Badge>)}
                {((shown.output.meta.notes as string[]) || []).map((n, i) => <Badge key={i} tone="warn">{n}</Badge>)}
              </div>
            ) : null}
          </Card>

          {/* plan tabs */}
          {draft && project.status === "ready" && (
            <Card className="p-4">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div className="flex gap-1 overflow-x-auto rounded-xl bg-panel-2 p-1">
                  {([["storyboard", "Storyboard", LayoutList], ["settings", "Edit settings", SlidersHorizontal], ["transcript", "Transcript", FileText], ["versions", "Versions", History]] as const).map(([k, l, I]) => (
                    <button key={k} onClick={() => setTab(k)} className={clsx("flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium whitespace-nowrap", tab === k ? "bg-panel-3 text-text" : "text-muted hover:text-text")}><I className="size-3.5" />{l}</button>
                  ))}
                </div>
                {dirty && <Badge tone="warn">Unsaved changes</Badge>}
              </div>
              {tab === "storyboard" && <Storyboard project={project} plan={draft} onChange={editPlan} />}
              {tab === "settings" && <PlanSettings plan={draft} onChange={editPlan} sourceDuration={project.analysis?.duration ?? 0} />}
              {tab === "transcript" && <Transcript project={project} />}
              {tab === "versions" && (
                <div className="grid gap-5 lg:grid-cols-2">
                  <div><h4 className="mb-2 text-sm font-semibold">Rendered versions</h4>
                    <VersionList jobs={project.jobs} selected={shown?.id} onSelect={(j) => { setSelectedJob(j.id); setView("output"); }}
                      onCancel={(j) => jobAction(j, "cancel")} onRetry={(j) => jobAction(j, "retry")} onDelete={(j) => jobAction(j, "delete")} /></div>
                  <PlanHistory projectId={project.id} current={project.plan_version} onReverted={() => { setDirty(false); mutate(); }} />
                </div>
              )}
            </Card>
          )}
        </div>
        <div className="space-y-5 xl:sticky xl:top-6 xl:h-[calc(100vh-3rem)]">
          <ChatPanel messages={project.messages} onSend={send} disabled={project.status !== "ready"} sending={sending} autoRender={autoRender}
            setAutoRender={async (v) => { await api("/api/auth/me", { method: "PATCH", json: { auto_render: v } }); mutateUser(); }} />
        </div>
      </div>

      {done.length > 0 && tab !== "versions" && (
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between"><h4 className="text-sm font-semibold">Versions</h4><button className="text-xs text-violet hover:underline" onClick={() => setTab("versions")}>Manage</button></div>
          <div className="scroll-thin flex gap-3 overflow-x-auto pb-1">
            {done.map((j) => (
              <button key={j.id} onClick={() => { setSelectedJob(j.id); setView("output"); window.scrollTo({ top: 0, behavior: "smooth" }); }}
                className={clsx("w-36 shrink-0 overflow-hidden rounded-xl border text-left", shown?.id === j.id ? "border-violet" : "border-line")}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {j.output?.poster_url ? <img src={j.output.poster_url} alt="" className="aspect-[9/12] w-full object-cover" /> : <div className="aspect-[9/12] bg-panel-3" />}
                <div className="px-2 py-1.5 text-[11px]"><span className="font-semibold">v{j.version}</span> · {fmtTime(j.output?.duration)} · {timeAgo(j.created_at)}</div>
              </button>
            ))}
          </div>
        </Card>
      )}

      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete project?">
        <p className="text-sm text-muted">This deletes “{project.name}”, its source video, plan history and all rendered versions. This cannot be undone.</p>
        <div className="mt-5 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirmDelete(false)}>Cancel</Button><Button variant="danger" onClick={remove}>Delete project</Button></div>
      </Modal>
    </div>
  );
}

function Transcript({ project }: { project: Project }) {
  const a = project.analysis;
  if (!a) return null;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[["Duration", fmtTime(a.duration)], ["Scenes", a.segments.length], ["Visual cuts", a.scene_cuts.length], ["Pauses", a.silences.length]].map(([l, v]) => (
          <div key={l as string} className="rounded-xl border border-line bg-panel-2/60 p-3"><div className="font-display text-xl font-semibold">{v}</div><div className="text-[11px] text-dim">{l}</div></div>
        ))}
      </div>
      {a.moments.length > 0 && (
        <div><h4 className="mb-2 text-sm font-semibold">Important moments</h4>
          <div className="space-y-1.5">{a.moments.map((m) => <div key={m.segment_id} className="rounded-lg bg-hot/5 px-3 py-2 text-xs ring-1 ring-hot/20"><span className="mr-2 font-mono text-hot">{fmtTime(m.start)}</span>{m.text || "(visual moment)"}</div>)}</div></div>
      )}
      <div><h4 className="mb-2 text-sm font-semibold">Transcript {a.language ? <Badge>{a.language}</Badge> : null}</h4>
        {a.has_speech ? <p className="whitespace-pre-wrap rounded-xl bg-panel-2/60 p-4 text-sm leading-relaxed text-muted">{a.transcript_text}</p> :
          <p className="text-sm text-dim">{a.transcription_status === "unavailable" ? "Transcription unavailable on this server." : "No speech detected in this video."}</p>}</div>
    </div>
  );
}

function PlanHistory({ projectId, current, onReverted }: { projectId: string; current: number; onReverted: () => void }) {
  const toast = useToast();
  const { data } = useSWR(`/api/projects/${projectId}/plan-versions?c=${current}`, (p: string) => api<{ version: number; source: string; note: string; created_at: string }[]>(p));
  return (
    <div><h4 className="mb-2 text-sm font-semibold">Plan history</h4>
      <div className="space-y-1.5">
        {data?.map((v) => (
          <div key={v.version} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-panel-2/60 px-3 py-2 text-xs">
            <div className="min-w-0"><Badge tone={v.version === current ? "violet" : "default"}>v{v.version}</Badge> <span className="text-dim">{v.source}</span> <span className="truncate text-muted">· {v.note.slice(0, 60)}</span></div>
            {v.version !== current && <Button size="sm" variant="ghost" onClick={async () => { await api(`/api/projects/${projectId}/plan-versions/revert`, { method: "POST", json: { version: v.version } }); toast(`Reverted to plan v${v.version}`, "ok"); onReverted(); }}>Restore</Button>}
          </div>
        ))}
      </div>
    </div>
  );
}
