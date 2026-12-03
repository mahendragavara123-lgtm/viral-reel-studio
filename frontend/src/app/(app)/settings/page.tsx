"use client";
import { Bot, Cpu, KeyRound, Server, ShieldAlert, User as UserIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import useSWR from "swr";
import { useUser } from "@/components/auth";
import { PRESET_OPTS } from "@/components/editor/options";
import { useToast } from "@/components/toast";
import { Badge, Button, Card, Field, Modal, PageHeader, Toggle, inputCls } from "@/components/ui";
import { api } from "@/lib/api";

type Caps = {
  ai: { configured: string; active: string; model: string; missing: string | null; note: string | null };
  ffmpeg: string; whisper: { model: string; note: string }; tts: { edge_tts: boolean; espeak_ng: boolean };
  hyperframes: boolean; workers: number; storage: string;
  limits: { max_upload_mb: number; max_video_minutes: number; max_audio_mb: number; max_image_mb: number };
};

export default function SettingsPage() {
  const router = useRouter();
  const toast = useToast();
  const { user, mutate } = useUser();
  const { data: caps } = useSWR<Caps>("/api/capabilities", (p: string) => api<Caps>(p));
  const [name, setName] = useState("");
  const [preset, setPreset] = useState("instagram_reel");
  const [autoRender, setAutoRender] = useState(true);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [busy, setBusy] = useState("");
  const [confirmDel, setConfirmDel] = useState(false);
  const [delText, setDelText] = useState("");

  useEffect(() => {
    if (!user) return;
    setName(user.name); setPreset(user.settings.default_preset || "instagram_reel"); setAutoRender(user.settings.auto_render ?? true);
  }, [user]);

  const saveProfile = async () => {
    setBusy("profile");
    try { await api("/api/auth/me", { method: "PATCH", json: { name, default_preset: preset, auto_render: autoRender } }); mutate(); toast("Settings saved", "ok"); }
    catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(""); }
  };
  const changePw = async () => {
    setBusy("pw");
    try { await api("/api/auth/password", { method: "POST", json: pw }); setPw({ current_password: "", new_password: "" }); toast("Password changed", "ok"); }
    catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(""); }
  };
  const deleteAccount = async () => {
    setBusy("del");
    try { await api("/api/auth/me", { method: "DELETE" }); router.replace("/"); } catch (e) { toast((e as Error).message, "bad"); setBusy(""); }
  };

  const row = (label: string, value: React.ReactNode) => <div className="flex items-start justify-between gap-4 py-2 text-sm"><span className="text-muted">{label}</span><span className="text-right">{value}</span></div>;

  return (
    <div className="space-y-6">
      <PageHeader kicker="Account" title="Settings" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="space-y-4 p-5">
          <h3 className="flex items-center gap-2 font-semibold"><UserIcon className="size-4 text-violet" />Profile & defaults</h3>
          <Field label="Email"><input className={inputCls + " opacity-60"} value={user?.email ?? ""} disabled /></Field>
          <Field label="Name"><input className={inputCls} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Default output format" hint="Used for new projects unless you pick another.">
            <select className={inputCls} value={preset} onChange={(e) => setPreset(e.target.value)}>{PRESET_OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </Field>
          <Toggle checked={autoRender} onChange={setAutoRender} label="Render a new version automatically after each chat change" />
          <div className="flex justify-end"><Button variant="primary" loading={busy === "profile"} onClick={saveProfile}>Save</Button></div>
        </Card>
        <Card className="space-y-4 p-5">
          <h3 className="flex items-center gap-2 font-semibold"><KeyRound className="size-4 text-violet" />Change password</h3>
          <form onSubmit={(e) => { e.preventDefault(); changePw(); }} className="space-y-4">
            <Field label="Current password"><input type="password" autoComplete="current-password" className={inputCls} value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
            <Field label="New password" hint="At least 8 characters."><input type="password" autoComplete="new-password" minLength={8} className={inputCls} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required /></Field>
            <div className="flex justify-end"><Button type="submit" loading={busy === "pw"}>Update password</Button></div>
          </form>
        </Card>
        <Card className="p-5 lg:col-span-2">
          <h3 className="mb-2 flex items-center gap-2 font-semibold"><Server className="size-4 text-violet" />Engine status <span className="text-xs font-normal text-dim">(live from the server)</span></h3>
          {!caps ? <p className="text-sm text-dim">Loading…</p> : (
            <div className="grid gap-x-10 md:grid-cols-2">
              <div className="divide-y divide-line">
                {row(<span className="flex items-center gap-1.5"><Bot className="size-3.5" />AI planner</span> as unknown as string,
                  caps.ai.active === "rules" ? <Badge tone="warn">rule engine (no LLM key)</Badge> : <Badge tone="ok">{caps.ai.active} · {caps.ai.model}</Badge>)}
                {row("Transcription", <span className="font-mono text-xs">{caps.whisper.model}</span>)}
                {row("Voiceover", <span className="space-x-1">{caps.tts.edge_tts && <Badge>edge-tts</Badge>}{caps.tts.espeak_ng && <Badge>espeak-ng fallback</Badge>}</span>)}
                {row("Motion cards", caps.hyperframes ? <Badge tone="ok">HyperFrames</Badge> : <Badge tone="warn">ffmpeg fallback</Badge>)}
              </div>
              <div className="divide-y divide-line">
                {row(<span className="flex items-center gap-1.5"><Cpu className="size-3.5" />Render workers</span> as unknown as string, caps.workers > 0 ? <Badge tone="ok">{caps.workers} online</Badge> : <Badge tone="bad">none online — jobs will wait</Badge>)}
                {row("FFmpeg", <span className="font-mono text-xs">{caps.ffmpeg.replace("ffmpeg version ", "").split(" ")[0]}</span>)}
                {row("Storage", caps.storage)}
                {row("Limits", <span className="text-xs">{caps.limits.max_upload_mb} MB · {caps.limits.max_video_minutes} min per video</span>)}
              </div>
            </div>
          )}
          {caps?.ai.note && <p className="mt-3 rounded-xl border border-warn/30 bg-warn/5 px-3 py-2 text-xs text-warn">{caps.ai.note}</p>}
        </Card>
        <Card className="flex flex-col gap-3 border-bad/30 p-5 sm:flex-row sm:items-center sm:justify-between lg:col-span-2">
          <div><h3 className="flex items-center gap-2 font-semibold text-bad"><ShieldAlert className="size-4" />Delete account</h3>
            <p className="text-sm text-muted">Permanently deletes your account, projects, uploads and renders.</p></div>
          <Button variant="danger" onClick={() => setConfirmDel(true)}>Delete account</Button>
        </Card>
      </div>
      <Modal open={confirmDel} onClose={() => setConfirmDel(false)} title="Delete your account?">
        <p className="text-sm text-muted">Type <b className="text-text">DELETE</b> to confirm. This cannot be undone.</p>
        <input className={inputCls + " mt-3"} value={delText} onChange={(e) => setDelText(e.target.value)} />
        <div className="mt-5 flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirmDel(false)}>Cancel</Button>
          <Button variant="danger" disabled={delText !== "DELETE"} loading={busy === "del"} onClick={deleteAccount}>Delete everything</Button></div>
      </Modal>
    </div>
  );
}
