"use client";
import { Film } from "lucide-react";
import Link from "next/link";
import { ProjectBrief } from "@/lib/api";
import { StatusBadge, fmtTime, timeAgo } from "./ui";

export function ProjectCard({ p, actions }: { p: ProjectBrief; actions?: React.ReactNode }) {
  return (
    <div className="group overflow-hidden rounded-2xl border border-line bg-panel/80 transition hover:border-violet/50 hover:shadow-[0_10px_40px_-15px] hover:shadow-violet/40">
      <Link href={`/editor/${p.id}`} className="block">
        <div className="relative aspect-video overflow-hidden bg-panel-3">
          {p.poster_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={p.poster_url} alt="" className="size-full object-cover opacity-90 transition group-hover:scale-[1.03] group-hover:opacity-100" />
          ) : (
            <div className="grid size-full place-items-center text-dim"><Film className="size-8" /></div>
          )}
          <div className="absolute left-3 top-3"><StatusBadge status={p.status} /></div>
          {p.source && <div className="absolute bottom-2 right-2 rounded-md bg-black/70 px-1.5 py-0.5 text-[11px] tabular-nums">{fmtTime(p.source.duration)}</div>}
        </div>
      </Link>
      <div className="flex items-start justify-between gap-2 p-4">
        <Link href={`/editor/${p.id}`} className="min-w-0">
          <div className="truncate font-medium">{p.name}</div>
          <div className="mt-0.5 text-xs text-dim">{p.renders} render{p.renders === 1 ? "" : "s"} · plan v{p.plan_version} · {timeAgo(p.updated_at)}</div>
        </Link>
        {actions}
      </div>
    </div>
  );
}
