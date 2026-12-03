"use client";
import clsx from "clsx";
import { CheckCircle2, AlertTriangle, Info } from "lucide-react";
import { createContext, ReactNode, useCallback, useContext, useState } from "react";

type Toast = { id: number; tone: "ok" | "bad" | "info"; text: string };
const Ctx = createContext<(text: string, tone?: Toast["tone"]) => void>(() => {});
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((text: string, tone: Toast["tone"] = "info") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, tone, text }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), tone === "bad" ? 7000 : 4000);
  }, []);
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[min(92vw,380px)] flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} role="status" className={clsx("animate-rise pointer-events-auto flex items-start gap-2 rounded-xl border px-4 py-3 text-sm shadow-xl glass",
            t.tone === "ok" && "border-ok/30", t.tone === "bad" && "border-bad/40", t.tone === "info" && "border-line-2")}>
            {t.tone === "ok" ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-ok" /> : t.tone === "bad" ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-bad" /> : <Info className="mt-0.5 size-4 shrink-0 text-neon" />}
            <span>{t.text}</span>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
