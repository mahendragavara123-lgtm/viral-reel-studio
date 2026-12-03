"use client";
import { LayoutTemplate, Sparkles, Wand2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { useToast } from "@/components/toast";
import { Badge, Button, Card, Field, Modal, PageHeader, Spinner, inputCls } from "@/components/ui";
import { api, ProjectBrief, Template } from "@/lib/api";

export default function TemplatesPage() {
  const router = useRouter();
  const toast = useToast();
  const { data } = useSWR<Template[]>("/api/templates", (p: string) => api<Template[]>(p));
  const { data: projects } = useSWR<ProjectBrief[]>("/api/projects", (p: string) => api<ProjectBrief[]>(p));
  const [applying, setApplying] = useState<Template | null>(null);
  const [pid, setPid] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = (projects ?? []).filter((p) => p.status === "ready");

  const apply = async () => {
    if (!applying || !pid) return;
    setBusy(true);
    try {
      await api(`/api/projects/${pid}/apply-template`, { method: "POST", json: { template_id: applying.id } });
      toast(`Applied “${applying.name}” — review and render`, "ok");
      router.push(`/editor/${pid}`);
    } catch (e) { toast((e as Error).message, "bad"); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <PageHeader kicker="Templates" title="Edit templates" subtitle="Each template is a validated set of edit operations — start a new reel with one, or apply it to an existing project's plan." />
      {!data ? <div className="grid h-40 place-items-center"><Spinner /></div> : (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {data.map((t) => (
            <Card key={t.id} className="flex flex-col overflow-hidden">
              <div className="relative h-28 overflow-hidden" style={{ background: `radial-gradient(circle at 20% 20%, ${t.accent}55, transparent 60%), linear-gradient(135deg, #0d1022, #05060a)` }}>
                <div className="absolute inset-0 bg-grid opacity-40" />
                <LayoutTemplate className="absolute bottom-4 left-5 size-8" style={{ color: t.accent }} />
              </div>
              <div className="flex flex-1 flex-col p-5">
                <h3 className="font-display text-lg font-semibold">{t.name}</h3>
                <p className="mt-1 flex-1 text-sm text-muted">{t.description}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">{t.tags.map((x) => <Badge key={x}>{x}</Badge>)}</div>
                <details className="mt-3 text-xs text-dim"><summary className="cursor-pointer hover:text-muted">{t.operations.length} operations</summary>
                  <ul className="mt-2 space-y-0.5 font-mono">{t.operations.map((o) => <li key={o}>• {o}</li>)}</ul></details>
                <div className="mt-4 flex gap-2">
                  <Button variant="primary" className="flex-1" onClick={() => router.push(`/new?template=${t.id}`)}><Sparkles className="size-4" />Use template</Button>
                  <Button onClick={() => { setApplying(t); setPid(ready[0]?.id ?? ""); }} disabled={!ready.length} title={ready.length ? "" : "No analysed projects yet"}><Wand2 className="size-4" />Apply</Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}
      <Modal open={!!applying} onClose={() => setApplying(null)} title={`Apply “${applying?.name}”`}>
        <div className="space-y-4">
          <Field label="Project" hint="Creates a new plan version; earlier versions and renders are kept.">
            <select className={inputCls} value={pid} onChange={(e) => setPid(e.target.value)}>{ready.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
          </Field>
          <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setApplying(null)}>Cancel</Button><Button variant="primary" loading={busy} onClick={apply}>Apply template</Button></div>
        </div>
      </Modal>
    </div>
  );
}
