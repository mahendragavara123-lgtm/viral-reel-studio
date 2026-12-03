"use client";
import { Download, ExternalLink, Film, Play, RotateCcw, Square, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { useToast } from "@/components/toast";
import { Badge, Button, Card, Empty, Modal, PageHeader, Progress, Spinner, StatusBadge, fmtTime, timeAgo, inputCls } from "@/components/ui";
import { api, Job } from "@/lib/api";

export default function RendersPage() {
  const toast = useToast();
  const [status, setStatus] = useState("");
  const { data, mutate, isLoading } = useSWR<Job[]>(`/api/jobs?kind=render${status ? `&status=${status}` : ""}`, (p: string) => api<Job[]>(p), {
    refreshInterval: (d) => (d?.some((j) => j.status === "queued" || j.status === "running") ? 1500 : 8000),
  });
  const [playing, setPlaying] = useState<Job | null>(null);

  const act = async (j: Job, a: "cancel" | "retry" | "delete") => {
    if (a === "delete" && !confirm(`Delete render v${j.version} of ${j.project_name}?`)) return;
    try {
      await api(`/api/jobs/${j.id}${a === "delete" ? "" : "/" + a}`, { method: a === "delete" ? "DELETE" : "POST" });
      toast(a === "cancel" ? "Cancel requested" : a === "retry" ? "Queued again" : "Deleted", "ok");
      mutate();
    } catch (e) { toast((e as Error).message, "bad"); }
  };

  return (
    <div className="space-y-6">
      <PageHeader kicker="Jobs" title="Render History" subtitle="Every render job across your projects, with live progress from the worker."
        actions={<select className={inputCls + " w-44"} value={status} onChange={(e) => setStatus(e.target.value)}>
          {[["", "All statuses"], ["running", "Running"], ["queued", "Queued"], ["succeeded", "Succeeded"], ["failed", "Failed"], ["canceled", "Canceled"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>} />
      {isLoading ? <div className="grid h-40 place-items-center"><Spinner /></div> : !data?.length ? (
        <Empty icon={<Film className="size-6" />} title="No renders yet" text="Open a project and click Generate Reel." action={<Link href="/projects" className="text-sm text-violet hover:underline">Go to projects →</Link>} />
      ) : (
        <Card className="divide-y divide-line">
          {data.map((j) => {
            const live = j.status === "queued" || j.status === "running";
            return (
              <div key={j.id} className="flex flex-col gap-3 p-4 md:flex-row md:items-center">
                <button disabled={!j.output} onClick={() => setPlaying(j)} className="relative h-20 w-14 shrink-0 overflow-hidden rounded-lg bg-panel-3 disabled:cursor-default">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {j.output?.poster_url ? <img src={j.output.poster_url} alt="" className="size-full object-cover" /> : <Film className="m-auto mt-7 size-5 text-dim" />}
                  {j.output && <Play className="absolute inset-0 m-auto size-5 fill-white text-white opacity-80" />}
                </button>
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link href={`/editor/${j.project_id}`} className="truncate font-medium hover:text-violet">{j.project_name}</Link>
                    <Badge tone="violet">v{j.version}</Badge><StatusBadge status={j.status} />
                    {j.attempts > 1 && <Badge>attempt {j.attempts}</Badge>}
                  </div>
                  <div className="text-xs text-dim">
                    {timeAgo(j.created_at)}{j.plan_summary ? ` · ${j.plan_summary.preset.replace("_", " ")} · ${j.plan_summary.captions ? "captions" : "no captions"}${j.plan_summary.music ? ` · ${j.plan_summary.music} music` : ""}` : ""}
                    {j.output ? ` · ${fmtTime(j.output.duration)} · ${j.output.width}×${j.output.height}` : ""}
                  </div>
                  {live && <div className="max-w-md space-y-1"><Progress value={j.progress} active /><div className="text-[11px] text-muted">{Math.round(j.progress * 100)}% · {j.stage}</div></div>}
                  {j.status === "failed" && <div className="text-xs text-bad">{j.error}</div>}
                </div>
                <div className="flex shrink-0 gap-1.5">
                  {j.output && <a href={j.output.download_url} className="inline-flex h-8 items-center gap-1.5 rounded-xl bg-gradient-to-r from-neon to-violet px-3 text-xs font-medium text-white"><Download className="size-3.5" />MP4</a>}
                  {live && <Button size="sm" onClick={() => act(j, "cancel")}><Square className="size-3.5" />Cancel</Button>}
                  {(j.status === "failed" || j.status === "canceled") && <Button size="sm" onClick={() => act(j, "retry")}><RotateCcw className="size-3.5" />Retry</Button>}
                  <Link href={`/editor/${j.project_id}`} className="inline-flex size-8 items-center justify-center rounded-xl text-dim hover:bg-panel-3 hover:text-text" title="Open project"><ExternalLink className="size-3.5" /></Link>
                  {!live && <Button size="sm" variant="ghost" onClick={() => act(j, "delete")} title="Delete"><Trash2 className="size-3.5" /></Button>}
                </div>
              </div>
            );
          })}
        </Card>
      )}
      <Modal open={!!playing} onClose={() => setPlaying(null)} title={`${playing?.project_name} · v${playing?.version}`}>
        {playing?.output && <video src={playing.output.url} controls autoPlay playsInline className="mx-auto max-h-[70vh] rounded-xl bg-black" />}
      </Modal>
    </div>
  );
}
