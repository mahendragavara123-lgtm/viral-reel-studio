"use client";
import clsx from "clsx";
import { Download, RotateCcw, Square, Trash2 } from "lucide-react";
import { Job } from "@/lib/api";
import { Badge, Button, Progress, StatusBadge, fmtTime, timeAgo } from "../ui";

export function JobProgress({ job, onCancel, onRetry }: { job: Job; onCancel?: () => void; onRetry?: () => void }) {
  const active = job.status === "running" || job.status === "queued";
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 text-sm">
        <div className="flex min-w-0 items-center gap-2"><StatusBadge status={job.status} /><span className="truncate text-muted">{job.stage}</span></div>
        <span className="tabular-nums text-muted">{Math.round(job.progress * 100)}%</span>
      </div>
      <Progress value={job.progress} active={job.status === "running"} />
      {job.error && <div className="rounded-lg border border-bad/30 bg-bad/10 px-3 py-2 text-xs text-bad">{job.error}</div>}
      <div className="flex gap-2">
        {active && onCancel && <Button size="sm" variant="danger" onClick={onCancel}><Square className="size-3" />Cancel</Button>}
        {(job.status === "failed" || job.status === "canceled") && onRetry && <Button size="sm" onClick={onRetry}><RotateCcw className="size-3.5" />Retry</Button>}
      </div>
    </div>
  );
}

export function VersionList({ jobs, selected, onSelect, onCancel, onRetry, onDelete }: {
  jobs: Job[]; selected?: string; onSelect: (j: Job) => void; onCancel: (j: Job) => void; onRetry: (j: Job) => void; onDelete: (j: Job) => void;
}) {
  const renders = jobs.filter((j) => j.kind === "render");
  if (!renders.length) return <div className="py-6 text-center text-sm text-dim">No renders yet. Approve the plan and click “Generate Reel”.</div>;
  return (
    <div className="space-y-2">
      {renders.map((j) => (
        <div key={j.id} className={clsx("rounded-xl border p-3 transition", selected === j.id ? "border-violet/60 bg-violet/5" : "border-line bg-panel-2/60")}>
          <div className="flex items-center justify-between gap-2">
            <button className="flex min-w-0 items-center gap-2 text-left" onClick={() => j.output && onSelect(j)} disabled={!j.output}>
              <Badge tone="violet">v{j.version}</Badge>
              <span className="truncate text-sm">{j.output ? `${fmtTime(j.output.duration)} · ${j.output.width}×${j.output.height}` : j.stage}</span>
            </button>
            <div className="flex shrink-0 items-center gap-1">
              <span className="mr-1 text-[11px] text-dim">{timeAgo(j.created_at)}</span>
              {j.output && <a href={j.output.download_url} className="rounded-lg p-1.5 text-muted hover:bg-panel-3 hover:text-text" title="Download MP4"><Download className="size-4" /></a>}
              {!(j.status === "running" || j.status === "queued") && <button onClick={() => onDelete(j)} className="rounded-lg p-1.5 text-dim hover:bg-panel-3 hover:text-bad" title="Delete version"><Trash2 className="size-4" /></button>}
            </div>
          </div>
          {j.status !== "succeeded" && <div className="mt-2"><JobProgress job={j} onCancel={() => onCancel(j)} onRetry={() => onRetry(j)} /></div>}
        </div>
      ))}
    </div>
  );
}
