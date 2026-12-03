"use client";
import { ArrowRight, Clapperboard, Film, Layers, Palette, PlusCircle, Timer } from "lucide-react";
import Link from "next/link";
import useSWR from "swr";
import { AiBanner } from "@/components/ai-banner";
import { useUser } from "@/components/auth";
import { ProjectCard } from "@/components/project-card";
import { Card, Empty, PageHeader, Spinner } from "@/components/ui";
import { api, ProjectBrief } from "@/lib/api";

type Dash = { stats: Record<string, number>; recent_projects: ProjectBrief[]; ai: { active: string; model: string; note: string | null } };

export default function Dashboard() {
  const { user } = useUser();
  const { data, isLoading } = useSWR<Dash>("/api/dashboard", (p: string) => api<Dash>(p), { refreshInterval: 5000 });
  const s = data?.stats;
  const stats = [
    { label: "Projects", value: s?.projects, icon: Layers, href: "/projects" },
    { label: "Reels rendered", value: s?.renders_done, icon: Film, href: "/renders" },
    { label: "Minutes rendered", value: s?.minutes_rendered, icon: Timer, href: "/renders" },
    { label: "Brand styles", value: s?.brand_styles, icon: Palette, href: "/brand" },
  ];
  return (
    <div className="space-y-8">
      <PageHeader kicker="Home" title={`Hey ${user?.name?.split(" ")[0] || "creator"} 👋`} subtitle="Upload raw footage, describe the edit, and let the studio do the cutting."
        actions={<Link href="/new" className="inline-flex h-11 items-center gap-2 rounded-xl bg-gradient-to-r from-hot to-violet px-5 text-sm font-semibold text-white shadow-[0_8px_30px_-8px] shadow-hot/60 hover:brightness-110"><PlusCircle className="size-4" />Create New Reel</Link>} />
      <AiBanner ai={data?.ai} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((x) => (
          <Link key={x.label} href={x.href}>
            <Card className="p-5 transition hover:border-violet/40">
              <x.icon className="mb-3 size-5 text-violet" />
              <div className="font-display text-3xl font-semibold tabular-nums">{x.value ?? "–"}</div>
              <div className="text-xs text-muted">{x.label}</div>
            </Card>
          </Link>
        ))}
      </div>
      {!!s?.renders_active && (
        <Link href="/renders" className="flex items-center justify-between rounded-2xl border border-neon/30 bg-neon/5 px-5 py-3 text-sm">
          <span><span className="mr-2 inline-block size-2 animate-pulse rounded-full bg-neon" />{s.renders_active} job{s.renders_active > 1 ? "s" : ""} processing</span>
          <ArrowRight className="size-4 text-neon" />
        </Link>
      )}
      <section>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-display text-lg font-semibold">Recent projects</h2>
          <Link href="/projects" className="text-sm text-violet hover:underline">View all</Link>
        </div>
        {isLoading ? <Spinner /> : data?.recent_projects.length ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{data.recent_projects.map((p) => <ProjectCard key={p.id} p={p} />)}</div>
        ) : (
          <Empty icon={<Clapperboard className="size-6" />} title="No reels yet" text="Upload your first video and tell the AI editor how you want it cut."
            action={<Link href="/new" className="rounded-xl bg-gradient-to-r from-neon to-violet px-5 py-2.5 text-sm font-medium text-white">Create New Reel</Link>} />
        )}
      </section>
    </div>
  );
}
