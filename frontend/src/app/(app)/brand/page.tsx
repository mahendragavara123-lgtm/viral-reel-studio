"use client";
import { Copy, Palette, Plus, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import useSWR from "swr";
import { Dropzone } from "@/components/dropzone";
import { ANIMS, CARD_STYLES, FONTS, GRADES, LOGO_POS, SFX, TRACKS, TRANSITIONS } from "@/components/editor/options";
import { useToast } from "@/components/toast";
import { Badge, Button, Card, Empty, Field, Modal, PageHeader, Spinner, Toggle, inputCls } from "@/components/ui";
import { api, Asset, Brand, BrandConfig } from "@/lib/api";

const DEFAULT: BrandConfig = {
  colors: ["#FF2D6F", "#0B0D17", "#7C5CFF"], caption_font: "Montserrat", caption_animation: "pop", caption_position: "bottom",
  caption_color: "#FFFFFF", caption_highlight: "#FFE14D", caption_size: 78, caption_uppercase: true, caption_box: false,
  transition: "dissolve", transition_duration: 0.45, effects: "subtle", color_grade: "vibrant", logo_asset_id: null, logo_position: "top_right",
  intro_enabled: false, intro_style: "glow", intro_title: "", outro_enabled: true, outro_title: "Follow for more", outro_subtitle: "",
  music_track: "upbeat", music_asset_id: null, music_volume: 0.2, sfx_enabled: true, sfx_sound: "whoosh", pace: "fast",
  progress_bar: false, reference_asset_ids: [], notes: "",
};

const Sel = ({ v, opts, on }: { v: string; opts: (string[] | string)[]; on: (x: string) => void }) => (
  <select className={inputCls} value={v} onChange={(e) => on(e.target.value)}>
    {opts.map((o) => { const [val, l] = Array.isArray(o) ? o : [o, o]; return <option key={val} value={val}>{l}</option>; })}
  </select>
);

export default function BrandPage() {
  const toast = useToast();
  const { data, mutate, isLoading } = useSWR<Brand[]>("/api/brand-styles", (p: string) => api<Brand[]>(p));
  const [edit, setEdit] = useState<{ id?: string; name: string; is_default: boolean; config: BrandConfig } | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!edit) return;
    setBusy(true);
    try {
      const body = { name: edit.name, is_default: edit.is_default, config: edit.config };
      await api(edit.id ? `/api/brand-styles/${edit.id}` : "/api/brand-styles", { method: edit.id ? "PUT" : "POST", json: body });
      toast("Brand style saved", "ok"); setEdit(null); mutate();
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };
  const del = async (b: Brand) => {
    if (!confirm(`Delete brand style “${b.name}”?`)) return;
    try { await api(`/api/brand-styles/${b.id}`, { method: "DELETE" }); mutate(); } catch (e) { toast((e as Error).message, "bad"); }
  };
  const makeDefault = async (b: Brand) => {
    try { await api(`/api/brand-styles/${b.id}`, { method: "PUT", json: { name: b.name, is_default: true, config: b.config } }); mutate(); } catch (e) { toast((e as Error).message, "bad"); }
  };

  return (
    <div className="space-y-6">
      <PageHeader kicker="Brand" title="Brand Styles" subtitle="Save your own caption look, colours, logo, transitions, music and intro/outro. Your default style is applied to every new project."
        actions={<Button variant="primary" onClick={() => setEdit({ name: "My brand", is_default: !data?.length, config: DEFAULT })}><Plus className="size-4" />New brand style</Button>} />
      {isLoading ? <div className="grid h-40 place-items-center"><Spinner /></div> : !data?.length ? (
        <Empty icon={<Palette className="size-6" />} title="No brand styles yet" text="Create one so “use my brand style” in the editor chat knows what you mean."
          action={<Button variant="primary" onClick={() => setEdit({ name: "My brand", is_default: true, config: DEFAULT })}><Plus className="size-4" />Create brand style</Button>} />
      ) : (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {data.map((b) => (
            <Card key={b.id} className="overflow-hidden">
              <div className="relative grid h-36 place-items-center" style={{ background: `linear-gradient(135deg, ${b.config.colors[1] ?? "#0b0d17"}, ${b.config.colors[2] ?? "#222"})` }}>
                <span className="px-4 text-center font-bold" style={{ color: b.config.caption_color, fontSize: Math.round(b.config.caption_size / 3.4), textTransform: b.config.caption_uppercase ? "uppercase" : "none", textShadow: "0 2px 6px #000",
                  background: b.config.caption_box ? "#000a" : undefined, fontFamily: b.config.caption_font }}>
                  Your <span style={{ color: b.config.caption_highlight }}>caption</span> here
                </span>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {b.logo && <img src={b.logo.url} alt="" className="absolute right-3 top-3 h-8 object-contain" />}
                {b.is_default && <Badge tone="hot" className="absolute left-3 top-3"><Star className="size-3" />Default</Badge>}
              </div>
              <div className="space-y-3 p-4">
                <div className="flex items-center justify-between"><h3 className="font-semibold">{b.name}</h3>
                  <div className="flex gap-1">{b.config.colors.map((c) => <span key={c} className="size-4 rounded-full ring-1 ring-white/20" style={{ background: c }} />)}</div></div>
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  <Badge>{b.config.caption_animation} captions</Badge><Badge>{b.config.transition}</Badge><Badge>{b.config.color_grade}</Badge><Badge>{b.config.music_track} music</Badge><Badge>{b.config.pace} pace</Badge>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" className="flex-1" onClick={() => setEdit({ id: b.id, name: b.name, is_default: b.is_default, config: { ...DEFAULT, ...b.config } })}>Edit</Button>
                  {!b.is_default && <Button size="sm" variant="ghost" onClick={() => makeDefault(b)} title="Make default"><Star className="size-3.5" /></Button>}
                  <Button size="sm" variant="ghost" onClick={() => setEdit({ name: b.name + " copy", is_default: false, config: { ...DEFAULT, ...b.config } })} title="Duplicate"><Copy className="size-3.5" /></Button>
                  <Button size="sm" variant="ghost" onClick={() => del(b)} title="Delete"><Trash2 className="size-3.5" /></Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit brand style" : "New brand style"} wide>
        {edit && <BrandForm value={edit} onChange={setEdit} />}
        <div className="mt-6 flex justify-end gap-2"><Button variant="ghost" onClick={() => setEdit(null)}>Cancel</Button><Button variant="primary" loading={busy} onClick={save}>Save brand style</Button></div>
      </Modal>
    </div>
  );
}

type EditState = { id?: string; name: string; is_default: boolean; config: BrandConfig };
function BrandForm({ value, onChange }: { value: EditState; onChange: (v: EditState) => void }) {
  const c = value.config;
  const set = <K extends keyof BrandConfig>(k: K, v: BrandConfig[K]) => onChange({ ...value, config: { ...c, [k]: v } });
  const { data: logos, mutate: mLogos } = useSWR<Asset[]>("/api/media?kind=logo", (p: string) => api<Asset[]>(p));
  const { data: music, mutate: mMusic } = useSWR<Asset[]>("/api/media?kind=music", (p: string) => api<Asset[]>(p));
  const { data: refs, mutate: mRefs } = useSWR<Asset[]>("/api/media?kind=style_ref", (p: string) => api<Asset[]>(p));
  return (
    <div className="scroll-thin max-h-[65vh] space-y-6 overflow-y-auto pr-2">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name"><input className={inputCls} value={value.name} maxLength={120} onChange={(e) => onChange({ ...value, name: e.target.value })} /></Field>
        <div className="flex items-end pb-2"><Toggle checked={value.is_default} onChange={(v) => onChange({ ...value, is_default: v })} label="Default for new projects" /></div>
      </div>
      <section className="space-y-3"><h4 className="text-sm font-semibold">Colours</h4>
        <div className="flex flex-wrap gap-3">{c.colors.map((col, i) => (
          <div key={i} className="flex items-center gap-1.5"><input type="color" value={col} onChange={(e) => set("colors", c.colors.map((x, j) => (j === i ? e.target.value.toUpperCase() : x)))} className="size-9 cursor-pointer rounded-lg border border-line-2 bg-transparent" />
            {c.colors.length > 1 && <button className="text-xs text-dim hover:text-bad" onClick={() => set("colors", c.colors.filter((_, j) => j !== i))}>×</button>}</div>))}
          {c.colors.length < 8 && <Button size="sm" variant="ghost" onClick={() => set("colors", [...c.colors, "#3D8BFF"])}><Plus className="size-3.5" />Add</Button>}
        </div>
        <p className="text-[11px] text-dim">The first colour is used as the accent for progress bars and intro/outro cards.</p>
      </section>
      <section className="grid gap-4 sm:grid-cols-3"><h4 className="text-sm font-semibold sm:col-span-3">Captions</h4>
        <Field label="Font"><Sel v={c.caption_font} opts={FONTS} on={(x) => set("caption_font", x)} /></Field>
        <Field label="Animation"><Sel v={c.caption_animation} opts={ANIMS} on={(x) => set("caption_animation", x)} /></Field>
        <Field label="Position"><Sel v={c.caption_position} opts={[["bottom", "Bottom"], ["middle", "Middle"], ["top", "Top"]]} on={(x) => set("caption_position", x)} /></Field>
        <Field label="Text colour"><input type="color" className="h-10 w-full rounded-xl border border-line-2 bg-panel-2" value={c.caption_color} onChange={(e) => set("caption_color", e.target.value.toUpperCase())} /></Field>
        <Field label="Highlight colour"><input type="color" className="h-10 w-full rounded-xl border border-line-2 bg-panel-2" value={c.caption_highlight} onChange={(e) => set("caption_highlight", e.target.value.toUpperCase())} /></Field>
        <Field label={`Size · ${c.caption_size}px`}><input type="range" min={30} max={180} value={c.caption_size} onChange={(e) => set("caption_size", +e.target.value)} className="w-full accent-violet" /></Field>
        <Toggle checked={c.caption_uppercase} onChange={(v) => set("caption_uppercase", v)} label="UPPERCASE" />
        <Toggle checked={c.caption_box} onChange={(v) => set("caption_box", v)} label="Background box" />
      </section>
      <section className="grid gap-4 sm:grid-cols-3"><h4 className="text-sm font-semibold sm:col-span-3">Motion & look</h4>
        <Field label="Transition"><Sel v={c.transition} opts={TRANSITIONS} on={(x) => set("transition", x)} /></Field>
        <Field label={`Transition length · ${c.transition_duration.toFixed(2)}s`}><input type="range" min={0.15} max={1.5} step={0.05} value={c.transition_duration} onChange={(e) => set("transition_duration", +e.target.value)} className="w-full accent-violet" /></Field>
        <Field label="Camera effects"><Sel v={c.effects} opts={[["none", "None"], ["subtle", "Subtle zooms"], ["dynamic", "Dynamic (punch-ins, pans)"]]} on={(x) => set("effects", x as BrandConfig["effects"])} /></Field>
        <Field label="Colour grade"><Sel v={c.color_grade} opts={GRADES} on={(x) => set("color_grade", x)} /></Field>
        <Field label="Pace"><Sel v={c.pace} opts={[["relaxed", "Relaxed (keep pauses)"], ["normal", "Normal"], ["fast", "Fast (tight cuts)"]]} on={(x) => set("pace", x as BrandConfig["pace"])} /></Field>
        <div className="flex items-end pb-2"><Toggle checked={c.progress_bar} onChange={(v) => set("progress_bar", v)} label="Progress bar" /></div>
      </section>
      <section className="grid gap-4 sm:grid-cols-3"><h4 className="text-sm font-semibold sm:col-span-3">Logo</h4>
        <Field label="Logo" className="sm:col-span-2"><Sel v={c.logo_asset_id ?? ""} opts={[["", "No logo"], ...(logos ?? []).map((l) => [l.id, l.filename])]} on={(x) => set("logo_asset_id", x || null)} /></Field>
        <Field label="Position"><Sel v={c.logo_position} opts={LOGO_POS} on={(x) => set("logo_position", x)} /></Field>
        <div className="sm:col-span-3"><Dropzone kind="logo" compact label="Upload a logo (PNG/JPG/WebP)" onUploaded={(a) => { mLogos(); set("logo_asset_id", a.id); }} /></div>
      </section>
      <section className="grid gap-4 sm:grid-cols-3"><h4 className="text-sm font-semibold sm:col-span-3">Intro & outro</h4>
        <Toggle checked={c.intro_enabled} onChange={(v) => set("intro_enabled", v)} label="Intro card" />
        <Field label="Intro style"><Sel v={c.intro_style} opts={CARD_STYLES} on={(x) => set("intro_style", x)} /></Field>
        <Field label="Intro title" hint="Blank = use the project's hook"><input className={inputCls} value={c.intro_title} maxLength={80} onChange={(e) => set("intro_title", e.target.value)} /></Field>
        <Toggle checked={c.outro_enabled} onChange={(v) => set("outro_enabled", v)} label="Outro card" />
        <Field label="Outro title"><input className={inputCls} value={c.outro_title} maxLength={80} onChange={(e) => set("outro_title", e.target.value)} /></Field>
        <Field label="Outro subtitle" hint="e.g. your @handle"><input className={inputCls} value={c.outro_subtitle} maxLength={120} onChange={(e) => set("outro_subtitle", e.target.value)} /></Field>
      </section>
      <section className="grid gap-4 sm:grid-cols-3"><h4 className="text-sm font-semibold sm:col-span-3">Audio</h4>
        <Field label="Music"><Sel v={c.music_track} opts={TRACKS} on={(x) => set("music_track", x)} /></Field>
        {c.music_track === "custom" && <Field label="Your track"><Sel v={c.music_asset_id ?? ""} opts={[["", "Choose…"], ...(music ?? []).map((m) => [m.id, m.filename])]} on={(x) => set("music_asset_id", x || null)} /></Field>}
        <Field label={`Music volume · ${Math.round(c.music_volume * 100)}%`}><input type="range" min={0} max={1} step={0.05} value={c.music_volume} onChange={(e) => set("music_volume", +e.target.value)} className="w-full accent-violet" /></Field>
        <Toggle checked={c.sfx_enabled} onChange={(v) => set("sfx_enabled", v)} label="Transition sound effects" />
        <Field label="Sound"><Sel v={c.sfx_sound} opts={SFX.filter(([v]) => v)} on={(x) => set("sfx_sound", x)} /></Field>
        {c.music_track === "custom" && <div className="sm:col-span-3"><Dropzone kind="music" compact label="Upload music you own or have licensed" onUploaded={(a) => { mMusic(); set("music_asset_id", a.id); }} /></div>}
      </section>
      <section className="space-y-3"><h4 className="text-sm font-semibold">Reference material (your own content)</h4>
        <p className="text-[11px] text-dim">Keep your own example frames or clips alongside this style for reference. The studio does not copy other creators&rsquo; styles; it applies the settings above.</p>
        <div className="flex flex-wrap gap-2">{(refs ?? []).map((r) => {
          const on = c.reference_asset_ids.includes(r.id);
          return <button key={r.id} onClick={() => set("reference_asset_ids", on ? c.reference_asset_ids.filter((x) => x !== r.id) : [...c.reference_asset_ids, r.id].slice(0, 10))}
            className={"rounded-lg border px-2 py-1 text-xs " + (on ? "border-violet bg-violet/10 text-text" : "border-line-2 text-muted")}>{r.filename}</button>;
        })}</div>
        <Dropzone kind="style_ref" compact label="Upload a reference image or clip" onUploaded={(a) => { mRefs(); set("reference_asset_ids", [...c.reference_asset_ids, a.id].slice(0, 10)); }} />
        <Field label="Notes"><textarea className={inputCls} rows={2} maxLength={1000} value={c.notes} onChange={(e) => set("notes", e.target.value)} placeholder="Tone of voice, do's and don'ts…" /></Field>
      </section>
    </div>
  );
}
