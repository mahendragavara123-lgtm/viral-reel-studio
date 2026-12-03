"use client";
import { FolderOpen, Pencil, PlusCircle, Search, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { ProjectCard } from "@/components/project-card";
import { useToast } from "@/components/toast";
import { Button, Empty, Modal, PageHeader, Spinner, inputCls } from "@/components/ui";
import { api, ProjectBrief } from "@/lib/api";

export default function ProjectsPage() {
  const toast = useToast();
  const { data, mutate, isLoading } = useSWR<ProjectBrief[]>("/api/projects", (p: string) => api<ProjectBrief[]>(p), { refreshInterval: 5000 });
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [renaming, setRenaming] = useState<ProjectBrief | null>(null);
  const [name, setName] = useState("");
  const [deleting, setDeleting] = useState<ProjectBrief | null>(null);
  const [busy, setBusy] = useState(false);

  const list = (data ?? []).filter((p) => (status === "all" || p.status === status) && p.name.toLowerCase().includes(q.toLowerCase()));

  const rename = async () => {
    if (!renaming) return;
    setBusy(true);
    try { await api(`/api/projects/${renaming.id}`, { method: "PATCH", json: { name } }); toast("Renamed", "ok"); setRenaming(null); mutate(); }
    catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };
  const remove = async () => {
    if (!deleting) return;
    setBusy(true);
    try { await api(`/api/projects/${deleting.id}`, { method: "DELETE" }); toast("Project deleted", "ok"); setDeleting(null); mutate(); }
    catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <PageHeader kicker="Library" title="My Projects" subtitle="Every upload, its edit plan, chat history and rendered versions."
        actions={<Link href="/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-r from-hot to-violet px-4 text-sm font-medium text-white"><PlusCircle className="size-4" />New project</Link>} />
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1"><Search className="absolute left-3 top-2.5 size-4 text-dim" /><input className={inputCls + " pl-9"} placeholder="Search projects" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select className={inputCls + " sm:w-48"} value={status} onChange={(e) => setStatus(e.target.value)}>
          {["all", "ready", "analyzing", "failed", "draft"].map((s) => <option key={s} value={s}>{s === "all" ? "All statuses" : s}</option>)}
        </select>
      </div>
      {isLoading ? <div className="grid h-40 place-items-center"><Spinner /></div> : list.length === 0 ? (
        <Empty icon={<FolderOpen className="size-6" />} title={data?.length ? "No matching projects" : "No projects yet"} text={data?.length ? "Try a different search or filter." : "Create your first reel from a raw video."}
          action={!data?.length ? <Link href="/new" className="text-sm text-violet hover:underline">Create a project →</Link> : undefined} />
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {list.map((p) => (
            <ProjectCard key={p.id} p={p} actions={
              <div className="flex shrink-0 gap-1">
                <button aria-label="Rename" title="Rename" onClick={() => { setRenaming(p); setName(p.name); }} className="rounded-lg p-1.5 text-dim hover:bg-panel-3 hover:text-text"><Pencil className="size-4" /></button>
                <button aria-label="Delete" title="Delete" onClick={() => setDeleting(p)} className="rounded-lg p-1.5 text-dim hover:bg-bad/10 hover:text-bad"><Trash2 className="size-4" /></button>
              </div>} />
          ))}
        </div>
      )}
      <Modal open={!!renaming} onClose={() => setRenaming(null)} title="Rename project">
        <form onSubmit={(e) => { e.preventDefault(); rename(); }} className="space-y-4">
          <input autoFocus className={inputCls} value={name} onChange={(e) => setName(e.target.value)} maxLength={200} required />
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setRenaming(null)}>Cancel</Button><Button type="submit" variant="primary" loading={busy}>Save</Button></div>
        </form>
      </Modal>
      <Modal open={!!deleting} onClose={() => setDeleting(null)} title="Delete project?">
        <p className="text-sm text-muted">“{deleting?.name}” and all its rendered versions will be permanently deleted.</p>
        <div className="mt-5 flex justify-end gap-2"><Button variant="ghost" onClick={() => setDeleting(null)}>Cancel</Button><Button variant="danger" loading={busy} onClick={remove}>Delete</Button></div>
      </Modal>
    </div>
  );
}
