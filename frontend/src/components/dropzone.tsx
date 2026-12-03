"use client";
import clsx from "clsx";
import { UploadCloud, X } from "lucide-react";
import { useRef, useState } from "react";
import { ApiError, Asset, uploadFile } from "@/lib/api";
import { Button, Progress, fmtBytes } from "./ui";

const ACCEPT: Record<string, string> = {
  video: ".mp4,.mov,.webm,.mkv,.m4v,.avi,.3gp,video/*",
  logo: ".png,.jpg,.jpeg,.webp",
  image: ".png,.jpg,.jpeg,.webp",
  style_ref: ".png,.jpg,.jpeg,.webp,.mp4,.mov,.webm",
  music: ".mp3,.wav,.m4a,.aac,.ogg,.flac",
};
const MAX_MB: Record<string, number> = { video: 1024, music: 50, logo: 10, image: 10, style_ref: 1024 };

export function Dropzone({ kind, onUploaded, compact, label }: { kind: string; onUploaded: (a: Asset, file: File) => void; compact?: boolean; label?: string }) {
  const input = useRef<HTMLInputElement>(null);
  const abort = useRef<AbortController | null>(null);
  const [drag, setDrag] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState(0);
  const [err, setErr] = useState("");

  const start = async (f: File) => {
    setErr("");
    const ext = "." + (f.name.split(".").pop() || "").toLowerCase();
    if (!ACCEPT[kind].split(",").some((a) => a === ext || (a.endsWith("/*") && f.type.startsWith(a.slice(0, -1))))) {
      setErr(`Unsupported file type (${ext}).`);
      return;
    }
    if (f.size > MAX_MB[kind] * 1024 * 1024) {
      setErr(`File is too large (max ${MAX_MB[kind]} MB).`);
      return;
    }
    setFile(f);
    setProgress(0);
    abort.current = new AbortController();
    try {
      const asset = await uploadFile(f, kind, setProgress, abort.current.signal);
      onUploaded(asset, f);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setFile(null);
    }
  };

  return (
    <div>
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); const f = e.dataTransfer.files[0]; if (f && !file) start(f); }}
        onClick={() => !file && input.current?.click()}
        role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        className={clsx("relative cursor-pointer rounded-2xl border-2 border-dashed text-center transition",
          compact ? "px-4 py-5" : "px-6 py-14",
          drag ? "border-violet bg-violet/10" : "border-line-2 bg-panel-2/60 hover:border-violet/60 hover:bg-panel-2")}>
        <input ref={input} type="file" accept={ACCEPT[kind]} className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) start(f); e.target.value = ""; }} />
        {file ? (
          <div className="mx-auto max-w-md space-y-3" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between text-sm"><span className="truncate">{file.name}</span><span className="text-muted tabular-nums">{Math.round(progress * 100)}%</span></div>
            <Progress value={progress} active />
            <div className="flex items-center justify-between text-xs text-dim">
              <span>{fmtBytes(file.size * progress)} / {fmtBytes(file.size)}{progress >= 1 ? " · validating…" : ""}</span>
              <Button size="sm" variant="ghost" onClick={() => abort.current?.abort()}><X className="size-3.5" />Cancel</Button>
            </div>
          </div>
        ) : (
          <>
            <UploadCloud className={clsx("mx-auto text-violet", compact ? "mb-1 size-6" : "mb-3 size-10")} />
            <div className={clsx("font-medium", compact && "text-sm")}>{label || "Drag & drop your video here"}</div>
            <div className="mt-1 text-xs text-muted">or click to browse · {ACCEPT[kind].split(",").filter((x) => x.startsWith(".")).join(" ").toUpperCase()} · up to {MAX_MB[kind] >= 1024 ? "1 GB" : `${MAX_MB[kind]} MB`}</div>
          </>
        )}
      </div>
      {err && <div role="alert" className="mt-2 rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad">{err}</div>}
    </div>
  );
}
