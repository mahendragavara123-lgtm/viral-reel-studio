"use client";
import { CheckCircle2, Sparkles, Wand2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import useSWR from "swr";
import { useUser } from "@/components/auth";
import { Dropzone } from "@/components/dropzone";
import { useToast } from "@/components/toast";
import { Button, Card, Field, PageHeader, fmtBytes, fmtTime, inputCls } from "@/components/ui";
import { api, Asset, Brand, Project, Template } from "@/lib/api";

const PRESETS = [
  ["instagram_reel", "Instagram Reel · 9:16"], ["youtube_shorts", "YouTube Shorts · 9:16"], ["tiktok", "TikTok · 9:16"],
  ["youtube_landscape", "YouTube · 16:9"], ["square", "Square · 1:1"],
];
const SUGGESTIONS = [
  "Make this video into a professional Instagram Reel. Add animated captions, cinematic transitions, background music, sound effects, zoom effects, remove unnecessary pauses, improve pacing, and make the final result engaging.",
  "Make it a fast-paced 30 second reel with bold yellow karaoke captions, punch-in zooms and upbeat music.",
  "Keep it clean and minimal: simple fades, natural colours, small lowercase captions and soft ambient music.",
  "Use my brand style, add my logo top right and a call-to-action outro saying \"Follow for more\".",
];

function NewProject() {
  const router = useRouter();
  const params = useSearchParams();
  const toast = useToast();
  const { user } = useUser();
  const [asset, setAsset] = useState<Asset | null>(null);
  const [localUrl, setLocalUrl] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [instruction, setInstruction] = useState(SUGGESTIONS[0]);
  const [preset, setPreset] = useState("instagram_reel");
  const [brandId, setBrandId] = useState("");
  const [templateId, setTemplateId] = useState(params.get("template") || "");
  const [busy, setBusy] = useState(false);
  const { data: brands } = useSWR<Brand[]>("/api/brand-styles", (p: string) => api<Brand[]>(p));
  const { data: templates } = useSWR<Template[]>("/api/templates", (p: string) => api<Template[]>(p));

  useEffect(() => { if (user?.settings?.default_preset) setPreset(user.settings.default_preset); }, [user]);
  useEffect(() => { const d = brands?.find((b) => b.is_default); if (d) setBrandId(d.id); }, [brands]);
  useEffect(() => {
    const t = templates?.find((x) => x.id === templateId);
    if (t) setInstruction(t.instruction);
  }, [templateId, templates]);
  useEffect(() => () => { if (localUrl) URL.revokeObjectURL(localUrl); }, [localUrl]);

  const create = async () => {
    if (!asset) return;
    setBusy(true);
    try {
      const p = await api<Project>("/api/projects", { method: "POST", json: { source_asset_id: asset.id, name, instruction, output_preset: preset, brand_style_id: brandId || null, template_id: templateId || null } });
      toast("Project created — analysing your video", "ok");
      router.push(`/editor/${p.id}`);
    } catch (e) {
      toast((e as Error).message, "bad");
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader kicker="New project" title="Create a new reel" subtitle="Upload a video, tell the AI how to edit it, then review the storyboard before rendering." />
      <div className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold"><span className="grid size-6 place-items-center rounded-full bg-hot/20 text-[11px] text-hot">1</span>Upload video</div>
          {!asset ? (
            <Dropzone kind="video" onUploaded={(a, f) => { setAsset(a); setLocalUrl(URL.createObjectURL(f)); if (!name) setName(f.name.replace(/\.[^.]+$/, "")); toast("Upload complete", "ok"); }} />
          ) : (
            <div className="space-y-3">
              <video src={localUrl || asset.url} controls className="max-h-[420px] w-full rounded-xl bg-black" preload="metadata" />
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                <span className="flex items-center gap-1 text-ok"><CheckCircle2 className="size-3.5" />Uploaded</span>
                <span>{asset.filename}</span><span>{fmtBytes(asset.size_bytes)}</span><span>{fmtTime(asset.duration)}</span>
                <span>{asset.width}×{asset.height}</span>{asset.meta?.fps ? <span>{String(asset.meta.fps)} fps</span> : null}
              </div>
              <Button size="sm" variant="ghost" onClick={() => { setAsset(null); setLocalUrl(null); }}>Replace video</Button>
            </div>
          )}
        </Card>
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2 text-sm font-semibold"><span className="grid size-6 place-items-center rounded-full bg-hot/20 text-[11px] text-hot">2</span>Describe the edit</div>
          <div className="space-y-4">
            <Field label="Project name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="My viral reel" maxLength={200} /></Field>
            <Field label="Editing instruction" hint="Write it like you'd brief a human editor.">
              <textarea className={inputCls + " min-h-36 resize-y"} value={instruction} onChange={(e) => setInstruction(e.target.value)} maxLength={4000} />
            </Field>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.slice(1).map((s) => (
                <button key={s} onClick={() => setInstruction(s)} className="rounded-full border border-line-2 bg-panel-2 px-3 py-1 text-left text-[11px] text-muted hover:border-violet/50 hover:text-text">
                  <Wand2 className="mr-1 inline size-3 text-violet" />{s.slice(0, 52)}…
                </button>
              ))}
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Output format">
                <select className={inputCls} value={preset} onChange={(e) => setPreset(e.target.value)}>{PRESETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
              </Field>
              <Field label="Brand style">
                <select className={inputCls} value={brandId} onChange={(e) => setBrandId(e.target.value)}>
                  <option value="">None</option>{brands?.map((b) => <option key={b.id} value={b.id}>{b.name}{b.is_default ? " (default)" : ""}</option>)}
                </select>
              </Field>
            </div>
            <Field label="Template (optional)">
              <select className={inputCls} value={templateId} onChange={(e) => setTemplateId(e.target.value)}>
                <option value="">No template</option>{templates?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
            </Field>
            <Button variant="hot" size="lg" className="w-full" disabled={!asset} loading={busy} onClick={create}>
              <Sparkles className="size-4" />Analyse & generate editing plan
            </Button>
            {!asset && <p className="text-center text-xs text-dim">Upload a video to continue.</p>}
          </div>
        </Card>
      </div>
    </div>
  );
}

export default function Page() { return <Suspense><NewProject /></Suspense>; }
