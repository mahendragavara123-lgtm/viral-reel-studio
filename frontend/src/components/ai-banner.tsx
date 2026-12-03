"use client";
import { Cpu } from "lucide-react";

export function AiBanner({ ai }: { ai?: { active: string; model: string; note: string | null } }) {
  if (!ai) return null;
  if (ai.active !== "rules")
    return <div className="flex items-center gap-2 text-xs text-muted"><Cpu className="size-3.5 text-ok" /> AI provider: <span className="text-text">{ai.active}</span> · {ai.model}</div>;
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-warn/30 bg-warn/5 px-4 py-3 text-sm">
      <Cpu className="mt-0.5 size-4 shrink-0 text-warn" />
      <div><span className="font-medium text-warn">Built-in instruction parser active.</span> <span className="text-muted">{ai.note}</span></div>
    </div>
  );
}
