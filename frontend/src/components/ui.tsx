"use client";
import clsx from "clsx";
import { Loader2, X } from "lucide-react";
import { ButtonHTMLAttributes, ReactNode, useEffect } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "hot";
export function Button({ variant = "secondary", size = "md", loading, className, children, disabled, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" | "lg"; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={clsx(
        "inline-flex items-center justify-center gap-2 rounded-xl font-medium transition-all select-none whitespace-nowrap",
        "disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-violet/70",
        size === "sm" && "h-8 px-3 text-xs", size === "md" && "h-10 px-4 text-sm", size === "lg" && "h-12 px-6 text-[15px]",
        variant === "primary" && "bg-gradient-to-r from-neon to-violet text-white shadow-[0_8px_30px_-8px] shadow-violet/60 hover:brightness-110",
        variant === "hot" && "bg-gradient-to-r from-hot to-violet text-white shadow-[0_8px_30px_-8px] shadow-hot/60 hover:brightness-110",
        variant === "secondary" && "bg-panel-3 text-text border border-line-2 hover:border-violet/60 hover:bg-panel-3/80",
        variant === "ghost" && "text-muted hover:text-text hover:bg-panel-3",
        variant === "danger" && "bg-bad/10 text-bad border border-bad/30 hover:bg-bad/20",
        className,
      )}
    >
      {loading && <Loader2 className="size-4 animate-spin" />}
      {children}
    </button>
  );
}

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return <div {...rest} className={clsx("rounded-2xl border border-line bg-panel/80", className)}>{children}</div>;
}

export function Badge({ tone = "default", children, className }: { tone?: "default" | "ok" | "warn" | "bad" | "neon" | "violet" | "hot"; children: ReactNode; className?: string }) {
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium border", {
      "bg-panel-3 border-line-2 text-muted": tone === "default",
      "bg-ok/10 border-ok/30 text-ok": tone === "ok",
      "bg-warn/10 border-warn/30 text-warn": tone === "warn",
      "bg-bad/10 border-bad/30 text-bad": tone === "bad",
      "bg-neon/10 border-neon/30 text-neon": tone === "neon",
      "bg-violet/10 border-violet/30 text-violet": tone === "violet",
      "bg-hot/10 border-hot/30 text-hot": tone === "hot",
    }, className)}>{children}</span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const tone = ({ succeeded: "ok", ready: "ok", running: "neon", analyzing: "neon", queued: "violet", failed: "bad", canceled: "warn", draft: "default" } as const)[status] ?? "default";
  return <Badge tone={tone}>{(status === "running" || status === "analyzing") && <span className="size-1.5 rounded-full bg-current animate-pulse" />}{status}</Badge>;
}

export function Progress({ value, active }: { value: number; active?: boolean }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-panel-3">
      <div className={clsx("h-full rounded-full transition-[width] duration-500", active ? "progress-shimmer" : "bg-gradient-to-r from-neon to-violet")}
        style={{ width: `${Math.max(2, Math.min(100, value * 100))}%` }} />
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("animate-spin text-violet", className ?? "size-5")} />;
}

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <label className={clsx("block space-y-1.5", className)}>
      <span className="text-xs font-medium text-muted">{label}</span>
      {children}
      {hint && <span className="block text-[11px] text-dim">{hint}</span>}
    </label>
  );
}

export const inputCls = "w-full rounded-xl border border-line-2 bg-panel-2 px-3 py-2 text-sm text-text placeholder:text-dim outline-none focus:border-violet/70 focus:ring-2 focus:ring-violet/20 transition";

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)} className="inline-flex items-center gap-2 text-sm">
      <span className={clsx("relative h-5 w-9 rounded-full transition", checked ? "bg-gradient-to-r from-neon to-violet" : "bg-panel-3 border border-line-2")}>
        <span className={clsx("absolute top-0.5 size-4 rounded-full bg-white transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </span>
      {label && <span className="text-text/90">{label}</span>}
    </button>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    if (open) window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div onMouseDown={(e) => e.stopPropagation()} className={clsx("animate-rise max-h-[90vh] w-full overflow-auto scroll-thin rounded-2xl border border-line-2 bg-panel p-6 shadow-2xl", wide ? "max-w-3xl" : "max-w-md")}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="font-display text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="rounded-lg p-1 text-muted hover:bg-panel-3 hover:text-text" aria-label="Close"><X className="size-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Empty({ icon, title, text, action }: { icon: ReactNode; title: string; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-line-2 px-6 py-14 text-center">
      <div className="mb-4 grid size-14 place-items-center rounded-2xl bg-panel-3 text-violet">{icon}</div>
      <h3 className="font-display text-lg font-semibold">{title}</h3>
      <p className="mt-1 max-w-sm text-sm text-muted">{text}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions, kicker }: { title: string; subtitle?: string; actions?: ReactNode; kicker?: string }) {
  return (
    <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        {kicker && <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.3em] text-hot">{kicker}</div>}
        <h1 className="font-display text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function fmtTime(s: number | null | undefined) {
  if (s == null || isNaN(s)) return "–";
  const m = Math.floor(s / 60);
  const sec = s - m * 60;
  return `${m}:${sec.toFixed(1).padStart(4, "0")}`;
}
export function fmtBytes(b: number) {
  if (b < 1024) return `${b} B`;
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(0)} KB`;
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`;
  return `${(b / 1024 ** 3).toFixed(2)} GB`;
}
export function timeAgo(iso: string) {
  const d = (Date.now() - new Date(iso).getTime()) / 1000;
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.floor(d / 60)}m ago`;
  if (d < 86400) return `${Math.floor(d / 3600)}h ago`;
  return `${Math.floor(d / 86400)}d ago`;
}
