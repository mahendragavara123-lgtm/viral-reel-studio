"use client";
import clsx from "clsx";
import { Clapperboard, FolderKanban, Home, Image as ImageIcon, LayoutTemplate, LogOut, Menu, Palette, PlusCircle, Settings, Sparkles, History, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useUser } from "./auth";
import { Wordmark } from "./logo";
import { Spinner } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Home", icon: Home },
  { href: "/new", label: "New Project", icon: PlusCircle },
  { href: "/projects", label: "My Projects", icon: FolderKanban },
  { href: "/editor", label: "AI Reel Editor", icon: Sparkles },
  { href: "/brand", label: "Brand Style", icon: Palette },
  { href: "/templates", label: "Templates", icon: LayoutTemplate },
  { href: "/media", label: "Media Library", icon: ImageIcon },
  { href: "/renders", label: "Render History", icon: History },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, isLoading, error } = useUser();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (!isLoading && (error || !user)) router.replace("/login?next=" + encodeURIComponent(path));
  }, [isLoading, error, user, router, path]);

  if (isLoading || !user)
    return <div className="grid min-h-screen place-items-center"><Spinner className="size-7" /></div>;

  const logout = async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
  };

  const nav = (
    <nav className="flex h-full flex-col gap-1 p-4">
      <Link href="/dashboard" className="mb-6 px-2 pt-1"><Wordmark /></Link>
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = path === href || (href !== "/dashboard" && path.startsWith(href));
        return (
          <Link key={href} href={href}
            className={clsx("group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition",
              active ? "bg-gradient-to-r from-violet/20 to-neon/5 text-text ring-1 ring-violet/30" : "text-muted hover:bg-panel-3 hover:text-text")}>
            <Icon className={clsx("size-[18px]", active ? "text-violet" : "text-dim group-hover:text-muted")} />
            {label}
          </Link>
        );
      })}
      <div className="mt-auto rounded-2xl border border-line bg-panel-2 p-3">
        <div className="flex items-center gap-3">
          <div className="grid size-9 place-items-center rounded-full bg-gradient-to-br from-violet to-hot text-sm font-bold">{(user.name || user.email)[0]?.toUpperCase()}</div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium">{user.name}</div>
            <div className="truncate text-[11px] text-dim">{user.email}</div>
          </div>
          <button onClick={logout} title="Sign out" className="rounded-lg p-1.5 text-dim hover:bg-panel-3 hover:text-text"><LogOut className="size-4" /></button>
        </div>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen bg-ink">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-line bg-panel/70 backdrop-blur lg:block">{nav}</aside>
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line px-4 py-3 glass lg:hidden">
        <Wordmark />
        <button onClick={() => setOpen(true)} className="rounded-lg p-2 text-muted hover:bg-panel-3" aria-label="Open menu"><Menu className="size-5" /></button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 bg-black/60 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="h-full w-72 border-r border-line bg-panel" onClick={(e) => e.stopPropagation()}>
            <button onClick={() => setOpen(false)} className="absolute right-3 top-3 rounded-lg p-2 text-muted" aria-label="Close menu"><X className="size-5" /></button>
            {nav}
          </aside>
        </div>
      )}
      <main className="bg-grid min-h-screen lg:pl-64">
        <div className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6 lg:px-10 lg:py-10">{children}</div>
      </main>
    </div>
  );
}

export { Clapperboard };
