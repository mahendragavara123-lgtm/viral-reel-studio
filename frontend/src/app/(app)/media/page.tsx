"use client";
import clsx from "clsx";
import { Download, FileAudio, Film, ImageIcon, Images, Trash2 } from "lucide-react";
import { useState } from "react";
import useSWR from "swr";
import { Dropzone } from "@/components/dropzone";
import { useToast } from "@/components/toast";
import { Badge, Card, Empty, Modal, PageHeader, Spinner, fmtBytes, fmtTime, timeAgo } from "@/components/ui";
import { api, Asset } from "@/lib/api";

const KINDS = [
  { k: "video", label: "Videos", icon: Film, help: "Source footage (MP4, MOV, WebM, MKV · up to 1 GB, 20 min)" },
  { k: "logo", label: "Logos", icon: ImageIcon, help: "PNG with transparency works best (up to 10 MB)" },
  { k: "music", label: "Music", icon: FileAudio, help: "Tracks you own or have licensed (MP3, WAV, M4A · up to 50 MB)" },
  { k: "style_ref", label: "Style refs", icon: Images, help: "Your own reference images/videos for brand styles" },
  { k: "render", label: "Renders", icon: Film, help: "Finished reels (created by the renderer)" },
];

export default function MediaPage() {
  const toast = useToast();
  const [kind, setKind] = useState("video");
  const { data, mutate, isLoading } = useSWR<Asset[]>(`/api/media?kind=${kind}`, (p: string) => api<Asset[]>(p));
  const [preview, setPreview] = useState<Asset | null>(null);
  const cur = KINDS.find((x) => x.k === kind)!;

  const del = async (a: Asset) => {
    if (!confirm(`Delete ${a.filename}?`)) return;
    try { await api(`/api/media/${a.id}`, { method: "DELETE" }); toast("Deleted", "ok"); mutate(); } catch (e) { toast((e as Error).message, "bad"); }
  };

  return (
    <div className="space-y-6">
      <PageHeader kicker="Assets" title="Media Library" subtitle="Everything you've uploaded or rendered. Files are private and served through expiring signed links." />
      <div className="flex gap-1 overflow-x-auto rounded-xl bg-panel-2 p-1">
        {KINDS.map(({ k, label, icon: I }) => (
          <button key={k} onClick={() => setKind(k)} className={clsx("flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-sm", kind === k ? "bg-panel-3 text-text" : "text-muted hover:text-text")}><I className="size-4" />{label}</button>
        ))}
      </div>
      {kind !== "render" && <Dropzone kind={kind} compact label={`Upload ${cur.label.toLowerCase()} — ${cur.help}`} onUploaded={() => { toast("Uploaded", "ok"); mutate(); }} />}
      {isLoading ? <div className="grid h-40 place-items-center"><Spinner /></div> : !data?.length ? (
        <Empty icon={<cur.icon className="size-6" />} title={`No ${cur.label.toLowerCase()} yet`} text={cur.help} />
      ) : (
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-4">
          {data.map((a) => {
            const img = a.poster_url || (a.content_type.startsWith("image/") ? a.url : null);
            return (
              <Card key={a.id} className="group overflow-hidden">
                <button onClick={() => setPreview(a)} className="relative block aspect-video w-full bg-panel-3">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {img ? <img src={img} alt="" className={clsx("size-full", a.kind === "logo" ? "object-contain p-4" : "object-cover")} /> :
                    <div className="grid size-full place-items-center text-dim"><cur.icon className="size-7" /></div>}
                  {a.duration ? <span className="absolute bottom-2 right-2 rounded bg-black/70 px-1.5 text-[11px]">{fmtTime(a.duration)}</span> : null}
                </button>
                <div className="space-y-1 p-3">
                  <div className="truncate text-sm font-medium" title={a.filename}>{a.filename}</div>
                  <div className="flex items-center justify-between text-[11px] text-dim">
                    <span>{fmtBytes(a.size_bytes)}{a.width ? ` · ${a.width}×${a.height}` : ""} · {timeAgo(a.created_at)}</span>
                    <span className="flex gap-1">
                      <a href={a.download_url} className="rounded p-1 hover:bg-panel-3 hover:text-text" title="Download"><Download className="size-3.5" /></a>
                      <button onClick={() => del(a)} className="rounded p-1 hover:bg-bad/10 hover:text-bad" title="Delete"><Trash2 className="size-3.5" /></button>
                    </span>
                  </div>
                  {a.project_id && <Badge tone="violet">in a project</Badge>}
                </div>
              </Card>
            );
          })}
        </div>
      )}
      <Modal open={!!preview} onClose={() => setPreview(null)} title={preview?.filename ?? ""} wide>
        {preview && (preview.content_type.startsWith("video/") ? <video src={preview.preview_url || preview.url} controls autoPlay className="max-h-[70vh] w-full rounded-xl bg-black" /> :
          preview.content_type.startsWith("audio/") ? <audio src={preview.url} controls autoPlay className="w-full" /> :
            // eslint-disable-next-line @next/next/no-img-element
            <img src={preview.url} alt="" className="mx-auto max-h-[70vh] rounded-xl" />)}
      </Modal>
    </div>
  );
}
