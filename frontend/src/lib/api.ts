// Minimal typed API client. All calls go to same-origin /api (proxied to FastAPI by Next rewrites).
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const BASE = process.env.NEXT_PUBLIC_API_URL || "";

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-VRS-Client", "web");
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, body, headers, credentials: "include", cache: "no-store" });
  } catch {
    throw new ApiError(0, "Network error — the server could not be reached.");
  }
  if (!res.ok) {
    let msg = res.statusText || "Request failed";
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      // Not our API's JSON: the proxy couldn't reach the backend (not deployed, sleeping, or down).
      if ([404, 500, 502, 503, 504].includes(res.status) && path.startsWith("/api/")) {
        msg = "Can't reach the Viral Reel Studio server right now. The video engine may not be connected yet or is starting up — please try again in a minute.";
      }
    }
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
      window.location.href = "/login?next=" + encodeURIComponent(window.location.pathname);
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const fetcher = (path: string) => api(path);

/** Upload with real progress events (fetch has no upload progress). Streams the File — never loads it into memory.
 *  The API first says where to send it: same-origin /api (single host) or straight to the API host with a
 *  short-lived upload-only token (frontend on Vercel, whose proxy can't carry large request bodies). */
export async function uploadFile(file: File, kind: string, onProgress: (p: number) => void, signal?: AbortSignal): Promise<Asset> {
  const target = await api<{ upload_url: string; token: string }>("/api/media/upload-token", { method: "POST", signal });
  const direct = /^https?:\/\//.test(target.upload_url);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", direct ? target.upload_url : BASE + target.upload_url);
    if (direct) xhr.setRequestHeader("Authorization", `Bearer ${target.token}`);
    else {
      xhr.withCredentials = true;
      xhr.setRequestHeader("X-VRS-Client", "web");
    }
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      let data: { detail?: string } & Asset;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        return reject(new ApiError(xhr.status, xhr.status === 413 ? "File too large" : "Upload failed"));
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new ApiError(xhr.status, data.detail || "Upload failed"));
    };
    xhr.onerror = () => reject(new ApiError(0, "Upload failed — network error"));
    xhr.onabort = () => reject(new ApiError(0, "Upload canceled"));
    signal?.addEventListener("abort", () => xhr.abort());
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file);
    xhr.send(fd);
  });
}

export type User = { id: string; email: string; name: string; settings: { default_preset?: string; auto_render?: boolean } };
export type Asset = {
  id: string; kind: string; filename: string; content_type: string; size_bytes: number; duration: number | null;
  width: number | null; height: number | null; created_at: string; url: string; download_url: string; project_id: string | null;
  preview_url?: string; poster_url?: string; meta: Record<string, unknown>;
};
export type Job = {
  id: string; project_id: string; project_name?: string; kind: "analyze" | "render"; status: "queued" | "running" | "succeeded" | "failed" | "canceled";
  progress: number; stage: string; error: string | null; version: number | null; attempts: number; log: string[];
  created_at: string; started_at: string | null; finished_at: string | null; output: Asset | null;
  plan_summary: { preset: string; captions: boolean; music: string | null; target_duration: number | null; color_grade: string } | null;
};
export type Segment = {
  id: string; start: number; end: number; keep: boolean; description: string; effect: string; transition_in: string;
  transition_duration: number; caption_text: string | null; speed: number; sfx: string | null; audio_suggestion: string;
  highlight: boolean; thumbnail_asset_id: string | null;
};
export type Plan = {
  output_preset: string; fit_mode: string; trim_start: number; trim_end: number | null; cut_ranges: [number, number][];
  target_duration: number | null; remove_silence: boolean; silence_threshold_db: number; min_silence: number; speed: number;
  segments: Segment[];
  captions: { enabled: boolean; font: string; size: number; primary_color: string; highlight_color: string; outline_color: string;
    outline_width: number; shadow: number; position: string; animation: string; uppercase: boolean; max_words: number; background_box: boolean };
  music: { enabled: boolean; track: string; asset_id: string | null; volume: number; ducking: boolean };
  sfx: { enabled: boolean; transition_sound: string; volume: number };
  voiceover: { enabled: boolean; text: string; voice: string; volume: number; start: number; duck_original: boolean };
  logo: { enabled: boolean; asset_id: string | null; position: string; scale: number; opacity: number };
  intro: Card; outro: Card; color_grade: string; progress_bar: boolean; accent_color: string; normalize_audio: boolean;
  brand_style_id: string | null; schema_version: number;
};
export type Card = { enabled: boolean; title: string; subtitle: string; duration: number; style: string };
export type Message = { id: string; role: "user" | "assistant" | "system"; content: string; created_at: string;
  data: { operations?: { op: string; args: Record<string, unknown> }[]; provider?: string; plan_version?: number; rejected?: string[]; render_job_id?: string | null; changed?: boolean } };
export type ProjectBrief = {
  id: string; name: string; status: "draft" | "analyzing" | "ready" | "failed"; error: string | null; plan_version: number;
  created_at: string; updated_at: string; poster_url: string | null; renders: number; template_id: string | null; brand_style_id: string | null;
  source: { id: string; filename: string; duration: number; width: number; height: number } | null;
  last_render: { id: string; status: string; progress: number; version: number } | null;
};
export type Timeline = { clips: { seg_id: string; src_start: number; src_end: number; out_start: number; out_len: number; effect: string; transition_in: string }[];
  body_duration: number; estimated_duration: number; error?: string } | null;
export type Project = ProjectBrief & {
  initial_instruction: string; source_asset: Asset | null; plan: Plan | null; timeline: Timeline; messages: Message[]; jobs: Job[];
  thumbnails: Record<string, string>;
  analysis: null | { duration: number; width: number; height: number; fps: number; has_speech: boolean; language: string | null;
    transcription_status: string; transcription_error?: string; scene_cuts: number[]; silences: [number, number][]; hook: string;
    segments: { id: string; start: number; end: number; text: string; highlight?: boolean; score?: number }[];
    moments: { segment_id: string; start: number; end: number; text: string }[]; transcript_text: string; speech_seconds: number };
  presets: Record<string, { label: string; width: number; height: number }>;
};
export type BrandConfig = {
  colors: string[]; caption_font: string; caption_animation: string; caption_position: string; caption_color: string;
  caption_highlight: string; caption_size: number; caption_uppercase: boolean; caption_box: boolean; transition: string;
  transition_duration: number; effects: string; color_grade: string; logo_asset_id: string | null; logo_position: string;
  intro_enabled: boolean; intro_style: string; intro_title: string; outro_enabled: boolean; outro_title: string; outro_subtitle: string;
  music_track: string; music_asset_id: string | null; music_volume: number; sfx_enabled: boolean; sfx_sound: string;
  pace: string; progress_bar: boolean; reference_asset_ids: string[]; notes: string;
};
export type Brand = { id: string; name: string; is_default: boolean; config: BrandConfig; logo: Asset | null };
export type Template = { id: string; name: string; description: string; tags: string[]; accent: string; instruction: string; operations: string[] };
