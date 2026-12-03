"use client";
import { Clapperboard, PlusCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR from "swr";
import { Empty, PageHeader, Spinner } from "@/components/ui";
import { api, ProjectBrief } from "@/lib/api";

/** /editor with no id: open the most recently updated project, or point the user at New Project. */
export default function EditorIndex() {
  const router = useRouter();
  const { data } = useSWR<ProjectBrief[]>("/api/projects", (p: string) => api<ProjectBrief[]>(p));
  useEffect(() => { if (data?.length) router.replace(`/editor/${data[0].id}`); }, [data, router]);
  if (!data || data.length) return <div className="grid h-[60vh] place-items-center"><Spinner className="size-7" /></div>;
  return (
    <div className="space-y-6">
      <PageHeader kicker="AI Reel Editor" title="Nothing to edit yet" />
      <Empty icon={<Clapperboard className="size-6" />} title="Start with a video" text="Upload footage and describe the edit — the editor opens as soon as analysis finishes."
        action={<Link href="/new" className="inline-flex h-10 items-center gap-2 rounded-xl bg-gradient-to-r from-hot to-violet px-4 text-sm font-medium text-white"><PlusCircle className="size-4" />New project</Link>} />
    </div>
  );
}
