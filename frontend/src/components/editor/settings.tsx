"use client";
import { ReactNode } from "react";
import useSWR from "swr";
import { api, Asset, Plan } from "@/lib/api";
import { Field, Toggle, inputCls } from "../ui";
import { ANIMS, CARD_STYLES, FIT, FONTS, GRADES, LOGO_POS, PRESET_OPTS, TRACKS, VOICES } from "./options";

function Section({ title, right, children }: { title: string; right?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-panel-2/60 p-4">
      <div className="mb-3 flex items-center justify-between"><h4 className="text-sm font-semibold">{title}</h4>{right}</div>
      <div className="grid gap-3 sm:grid-cols-2">{children}</div>
    </section>
  );
}
const Sel = ({ value, onChange, opts }: { value: string; onChange: (v: string) => void; opts: string[][] }) => (
  <select className={inputCls} value={value} onChange={(e) => onChange(e.target.value)}>{opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
);
const Color = ({ value, onChange }: { value: string; onChange: (v: string) => void }) => (
  <div className="flex items-center gap-2"><input type="color" value={value} onChange={(e) => onChange(e.target.value.toUpperCase())} className="h-9 w-12 cursor-pointer rounded-lg border border-line-2 bg-panel-2" />
    <input className={inputCls} value={value} onChange={(e) => /^#[0-9a-fA-F]{0,6}$/.test(e.target.value) && onChange(e.target.value.toUpperCase())} /></div>
);

export function PlanSettings({ plan, onChange, sourceDuration }: { plan: Plan; onChange: (p: Plan) => void; sourceDuration: number }) {
  const { data: logos } = useSWR<Asset[]>("/api/media?kind=logo", (p: string) => api<Asset[]>(p));
  const { data: music } = useSWR<Asset[]>("/api/media?kind=music", (p: string) => api<Asset[]>(p));
  const set = <K extends keyof Plan>(k: K, v: Plan[K]) => onChange({ ...plan, [k]: v });
  const sub = <K extends "captions" | "music" | "sfx" | "voiceover" | "logo" | "intro" | "outro">(k: K, patch: Partial<Plan[K]>) => onChange({ ...plan, [k]: { ...plan[k], ...patch } });
  const c = plan.captions;
  return (
    <div className="space-y-4">
      <Section title="Output">
        <Field label="Format"><Sel value={plan.output_preset} onChange={(v) => set("output_preset", v)} opts={PRESET_OPTS} /></Field>
        <Field label="Framing" hint="How the source is fitted into the new aspect ratio (never stretched)."><Sel value={plan.fit_mode} onChange={(v) => set("fit_mode", v)} opts={FIT} /></Field>
      </Section>
      <Section title="Pacing & length" right={<Toggle checked={plan.remove_silence} onChange={(v) => set("remove_silence", v)} label="Remove pauses" />}>
        <Field label={`Minimum pause to cut · ${plan.min_silence.toFixed(2)}s`}><input type="range" min={0.25} max={3} step={0.05} value={plan.min_silence} onChange={(e) => set("min_silence", +e.target.value)} className="w-full" /></Field>
        <Field label={`Silence threshold · ${plan.silence_threshold_db} dB`}><input type="range" min={-60} max={-15} step={5} value={plan.silence_threshold_db} onChange={(e) => set("silence_threshold_db", +e.target.value)} className="w-full" /></Field>
        <Field label="Target length (seconds)" hint="Leave empty for no limit.">
          <input type="number" min={3} max={600} className={inputCls} value={plan.target_duration ?? ""} onChange={(e) => set("target_duration", e.target.value ? Math.max(3, +e.target.value) : null)} />
        </Field>
        <Field label={`Overall speed · ${plan.speed.toFixed(2)}x`}><input type="range" min={0.5} max={2} step={0.05} value={plan.speed} onChange={(e) => set("speed", +e.target.value)} className="w-full" /></Field>
        <Field label="Start at (s)"><input type="number" min={0} step={0.1} max={sourceDuration} className={inputCls} value={plan.trim_start} onChange={(e) => set("trim_start", Math.max(0, +e.target.value))} /></Field>
        <Field label="End at (s)" hint={`Source is ${sourceDuration.toFixed(1)}s`}><input type="number" min={0} step={0.1} max={sourceDuration} className={inputCls} value={plan.trim_end ?? ""} placeholder="end" onChange={(e) => set("trim_end", e.target.value ? +e.target.value : null)} /></Field>
        {plan.cut_ranges.length > 0 && (
          <div className="sm:col-span-2 text-xs text-muted">Cut sections: {plan.cut_ranges.map(([a, b]) => `${a.toFixed(1)}–${b.toFixed(1)}s`).join(", ")} <button className="ml-2 text-violet hover:underline" onClick={() => set("cut_ranges", [])}>restore</button></div>
        )}
      </Section>
      <Section title="Captions" right={<Toggle checked={c.enabled} onChange={(v) => sub("captions", { enabled: v })} />}>
        <Field label="Font"><Sel value={c.font} onChange={(v) => sub("captions", { font: v })} opts={FONTS.map((f) => [f, f])} /></Field>
        <Field label="Animation"><Sel value={c.animation} onChange={(v) => sub("captions", { animation: v })} opts={ANIMS} /></Field>
        <Field label={`Size · ${c.size}px`}><input type="range" min={30} max={180} value={c.size} onChange={(e) => sub("captions", { size: +e.target.value })} className="w-full" /></Field>
        <Field label="Position"><Sel value={c.position} onChange={(v) => sub("captions", { position: v })} opts={[["top", "Top"], ["middle", "Middle"], ["bottom", "Bottom"]]} /></Field>
        <Field label="Text colour"><Color value={c.primary_color} onChange={(v) => v.length === 7 && sub("captions", { primary_color: v })} /></Field>
        <Field label="Highlight colour"><Color value={c.highlight_color} onChange={(v) => v.length === 7 && sub("captions", { highlight_color: v })} /></Field>
        <Field label={`Words per line · ${c.max_words}`}><input type="range" min={1} max={10} value={c.max_words} onChange={(e) => sub("captions", { max_words: +e.target.value })} className="w-full" /></Field>
        <Field label={`Outline · ${c.outline_width}`}><input type="range" min={0} max={14} step={0.5} value={c.outline_width} onChange={(e) => sub("captions", { outline_width: +e.target.value })} className="w-full" /></Field>
        <div className="flex flex-wrap gap-4 sm:col-span-2"><Toggle checked={c.uppercase} onChange={(v) => sub("captions", { uppercase: v })} label="UPPERCASE" /><Toggle checked={c.background_box} onChange={(v) => sub("captions", { background_box: v })} label="Background box" /></div>
      </Section>
      <Section title="Background music" right={<Toggle checked={plan.music.enabled} onChange={(v) => sub("music", { enabled: v })} />}>
        <Field label="Track" hint="Generated royalty-free scores, or your own upload."><Sel value={plan.music.track} onChange={(v) => sub("music", { track: v, asset_id: v === "custom" ? plan.music.asset_id || music?.[0]?.id || null : plan.music.asset_id })} opts={TRACKS} /></Field>
        {plan.music.track === "custom" ? (
          <Field label="Uploaded track">{music?.length ? <Sel value={plan.music.asset_id || ""} onChange={(v) => sub("music", { asset_id: v })} opts={music.map((m) => [m.id, m.filename])} /> : <div className="text-xs text-warn">Upload music in Media Library first.</div>}</Field>
        ) : <div />}
        <Field label={`Volume · ${Math.round(plan.music.volume * 100)}%`}><input type="range" min={0} max={1} step={0.02} value={plan.music.volume} onChange={(e) => sub("music", { volume: +e.target.value })} className="w-full" /></Field>
        <div className="flex items-end pb-2"><Toggle checked={plan.music.ducking} onChange={(v) => sub("music", { ducking: v })} label="Duck under speech" /></div>
      </Section>
      <Section title="Sound effects" right={<Toggle checked={plan.sfx.enabled} onChange={(v) => sub("sfx", { enabled: v })} />}>
        <Field label="Transition sound"><Sel value={plan.sfx.transition_sound} onChange={(v) => sub("sfx", { transition_sound: v })} opts={[["whoosh", "Whoosh"], ["swoosh", "Swoosh"], ["pop", "Pop"], ["impact", "Impact"], ["riser", "Riser"], ["click", "Click"]]} /></Field>
        <Field label={`Volume · ${Math.round(plan.sfx.volume * 100)}%`}><input type="range" min={0} max={1} step={0.05} value={plan.sfx.volume} onChange={(e) => sub("sfx", { volume: +e.target.value })} className="w-full" /></Field>
      </Section>
      <Section title="AI voiceover" right={<Toggle checked={plan.voiceover.enabled} onChange={(v) => sub("voiceover", { enabled: v })} />}>
        <Field label="Script" className="sm:col-span-2"><textarea className={inputCls + " min-h-20"} maxLength={2000} value={plan.voiceover.text} onChange={(e) => sub("voiceover", { text: e.target.value })} placeholder="What should the voice say?" /></Field>
        <Field label="Voice"><Sel value={plan.voiceover.voice} onChange={(v) => sub("voiceover", { voice: v })} opts={VOICES} /></Field>
        <Field label="Start at (s, in the reel)"><input type="number" min={0} step={0.1} className={inputCls} value={plan.voiceover.start} onChange={(e) => sub("voiceover", { start: Math.max(0, +e.target.value) })} /></Field>
      </Section>
      <Section title="Logo" right={<Toggle checked={plan.logo.enabled} onChange={(v) => sub("logo", { enabled: v, asset_id: plan.logo.asset_id || logos?.[0]?.id || null })} />}>
        <Field label="Logo file">{logos?.length ? <Sel value={plan.logo.asset_id || ""} onChange={(v) => sub("logo", { asset_id: v })} opts={[["", "Select…"], ...logos.map((m) => [m.id, m.filename])]} /> : <div className="text-xs text-warn">Upload a logo in Media Library.</div>}</Field>
        <Field label="Position"><Sel value={plan.logo.position} onChange={(v) => sub("logo", { position: v })} opts={LOGO_POS} /></Field>
        <Field label={`Size · ${Math.round(plan.logo.scale * 100)}% width`}><input type="range" min={0.05} max={0.5} step={0.01} value={plan.logo.scale} onChange={(e) => sub("logo", { scale: +e.target.value })} className="w-full" /></Field>
        <Field label={`Opacity · ${Math.round(plan.logo.opacity * 100)}%`}><input type="range" min={0.1} max={1} step={0.05} value={plan.logo.opacity} onChange={(e) => sub("logo", { opacity: +e.target.value })} className="w-full" /></Field>
      </Section>
      {(["intro", "outro"] as const).map((k) => (
        <Section key={k} title={k === "intro" ? "Intro card (HyperFrames)" : "Outro / call-to-action card"} right={<Toggle checked={plan[k].enabled} onChange={(v) => sub(k, { enabled: v })} />}>
          <Field label="Title"><input className={inputCls} maxLength={80} value={plan[k].title} onChange={(e) => sub(k, { title: e.target.value })} /></Field>
          <Field label="Subtitle"><input className={inputCls} maxLength={120} value={plan[k].subtitle} onChange={(e) => sub(k, { subtitle: e.target.value })} /></Field>
          <Field label="Style"><Sel value={plan[k].style} onChange={(v) => sub(k, { style: v })} opts={CARD_STYLES} /></Field>
          <Field label={`Duration · ${plan[k].duration.toFixed(1)}s`}><input type="range" min={1} max={6} step={0.5} value={plan[k].duration} onChange={(e) => sub(k, { duration: +e.target.value })} className="w-full" /></Field>
        </Section>
      ))}
      <Section title="Look">
        <Field label="Colour grade"><Sel value={plan.color_grade} onChange={(v) => set("color_grade", v)} opts={GRADES} /></Field>
        <Field label="Accent colour"><Color value={plan.accent_color} onChange={(v) => v.length === 7 && set("accent_color", v)} /></Field>
        <div className="flex flex-wrap gap-4 sm:col-span-2"><Toggle checked={plan.progress_bar} onChange={(v) => set("progress_bar", v)} label="Progress bar" /><Toggle checked={plan.normalize_audio} onChange={(v) => set("normalize_audio", v)} label="Loudness normalise (−14 LUFS)" /></div>
      </Section>
    </div>
  );
}
