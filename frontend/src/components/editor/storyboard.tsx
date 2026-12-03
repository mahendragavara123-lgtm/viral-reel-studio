"use client";
import clsx from "clsx";
import { Eye, EyeOff, Flame, Music2 } from "lucide-react";
import { Plan, Project, Segment } from "@/lib/api";
import { Badge, fmtTime, inputCls } from "../ui";
import { EFFECTS, SFX, TRANSITIONS } from "./options";

export function Storyboard({ project, plan, onChange }: { project: Project; plan: Plan; onChange: (p: Plan) => void }) {
  const textFor = (id: string) => project.analysis?.segments.find((s) => s.id === id)?.text || "";
  const upd = (i: number, patch: Partial<Segment>) => onChange({ ...plan, segments: plan.segments.map((s, k) => (k === i ? { ...s, ...patch } : s)) });
  const clipFor = (id: string) => project.timeline?.clips.filter((c) => c.seg_id === id) ?? [];
  return (
    <div className="space-y-3">
      {plan.segments.map((s, i) => {
        const clips = clipFor(s.id);
        const outLen = clips.reduce((a, c) => a + c.out_len, 0);
        const speech = textFor(s.id);
        return (
          <div key={s.id} className={clsx("grid gap-4 rounded-2xl border p-3 transition sm:grid-cols-[150px_1fr]", s.keep ? "border-line bg-panel-2/60" : "border-line/60 bg-panel/40 opacity-60")}>
            <div className="relative">
              {project.thumbnails[s.id] ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={project.thumbnails[s.id]} alt={`Scene ${i + 1}`} className="aspect-video w-full rounded-xl bg-black object-cover sm:aspect-[9/12]" />
              ) : <div className="aspect-video w-full rounded-xl bg-panel-3 sm:aspect-[9/12]" />}
              <div className="absolute left-1.5 top-1.5 rounded-md bg-black/70 px-1.5 py-0.5 text-[10px] font-semibold">#{i + 1}</div>
              {s.highlight && <div className="absolute right-1.5 top-1.5 rounded-md bg-hot/90 p-1" title="Key moment"><Flame className="size-3" /></div>}
            </div>
            <div className="min-w-0 space-y-2.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-muted">{fmtTime(s.start)} → {fmtTime(s.end)}</span>
                <Badge>{(s.end - s.start).toFixed(1)}s source</Badge>
                {s.keep && clips.length > 0 && <Badge tone="neon">{outLen.toFixed(1)}s in reel{clips.length > 1 ? ` · ${clips.length} cuts` : ""}</Badge>}
                {s.keep && clips.length === 0 && <Badge tone="warn">trimmed out</Badge>}
                <button onClick={() => upd(i, { keep: !s.keep })} className="ml-auto inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-muted hover:bg-panel-3 hover:text-text">
                  {s.keep ? <><Eye className="size-3.5" />Included</> : <><EyeOff className="size-3.5" />Removed</>}
                </button>
              </div>
              <input className={inputCls + " py-1.5"} value={s.description} onChange={(e) => upd(i, { description: e.target.value })} aria-label="Scene description" maxLength={300} />
              {speech && <p className="line-clamp-2 text-xs text-muted">🎙 “{speech}”</p>}
              <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <label className="text-[11px] text-dim">Effect<select className={inputCls + " mt-1 py-1.5"} value={s.effect} onChange={(e) => upd(i, { effect: e.target.value })}>{EFFECTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
                <label className="text-[11px] text-dim">Transition in<select className={inputCls + " mt-1 py-1.5"} value={s.transition_in} disabled={i === 0} onChange={(e) => upd(i, { transition_in: e.target.value })}>{TRANSITIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
                <label className="text-[11px] text-dim">Sound effect<select className={inputCls + " mt-1 py-1.5"} value={s.sfx || ""} onChange={(e) => upd(i, { sfx: e.target.value || null })}>{SFX.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
                <label className="text-[11px] text-dim">Speed · {s.speed.toFixed(2)}x<input type="range" min={0.5} max={2} step={0.05} value={s.speed} onChange={(e) => upd(i, { speed: +e.target.value })} className="mt-2.5 w-full" /></label>
              </div>
              <input className={inputCls + " py-1.5"} placeholder={speech ? "Caption override (optional — speech captions are automatic)" : "On-screen caption for this scene (no speech detected)"}
                value={s.caption_text || ""} onChange={(e) => upd(i, { caption_text: e.target.value || null })} maxLength={200} aria-label="Caption text" />
              <div className="flex items-center gap-1.5 text-[11px] text-dim"><Music2 className="size-3" />{s.audio_suggestion}</div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
