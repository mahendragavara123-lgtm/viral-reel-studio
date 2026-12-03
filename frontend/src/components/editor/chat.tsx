"use client";
import clsx from "clsx";
import { Bot, Send, Sparkles, User as UserIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Message } from "@/lib/api";
import { Toggle } from "../ui";

const QUICK = ["Make the captions bigger", "Change caption colour to yellow", "Add zoom-in effects", "Remove the first 5 seconds",
  "Make transitions smoother", "Add cinematic background music", "Make it 30 seconds", "Add my logo", "Use my saved brand style",
  "Make it more engaging", "Add a cinematic intro", "Remove all transitions"];

export function ChatPanel({ messages, onSend, disabled, autoRender, setAutoRender, sending }: {
  messages: Message[]; onSend: (text: string) => Promise<void>; disabled?: boolean; autoRender: boolean; setAutoRender: (v: boolean) => void; sending: boolean;
}) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // block body: newer Chromium returns a Promise from scrollIntoView, which React would treat as a cleanup fn
    end.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages.length, sending]);
  const send = async (t: string) => {
    if (!t.trim() || sending || disabled) return;
    setText("");
    await onSend(t.trim());
  };
  return (
    <div className="flex h-full min-h-[520px] flex-col rounded-2xl border border-line bg-panel/80">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <div className="flex items-center gap-2"><div className="grid size-7 place-items-center rounded-lg bg-gradient-to-br from-violet to-hot"><Sparkles className="size-4" /></div>
          <div><div className="text-sm font-semibold">AI Editor</div><div className="text-[11px] text-dim">Describe changes in plain language</div></div></div>
        <Toggle checked={autoRender} onChange={setAutoRender} label="Auto-render" />
      </div>
      <div className="scroll-thin flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
        {messages.length === 0 && <div className="py-10 text-center text-sm text-dim">The editing conversation will appear here.</div>}
        {messages.map((m) => (
          <div key={m.id} className={clsx("flex gap-2.5 animate-rise", m.role === "user" && "flex-row-reverse")}>
            <div className={clsx("mt-0.5 grid size-7 shrink-0 place-items-center rounded-full", m.role === "user" ? "bg-panel-3" : "bg-violet/20 text-violet")}>
              {m.role === "user" ? <UserIcon className="size-3.5" /> : <Bot className="size-3.5" />}
            </div>
            <div className={clsx("max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm",
              m.role === "user" ? "rounded-tr-sm bg-gradient-to-br from-neon/25 to-violet/25 ring-1 ring-violet/30" : m.role === "system" ? "bg-panel-3 text-muted italic" : "rounded-tl-sm bg-panel-2 ring-1 ring-line")}>
              <div className="whitespace-pre-wrap leading-relaxed">{m.content}</div>
              {m.role === "assistant" && (m.data?.operations?.length || m.data?.provider) ? (
                <div className="mt-2 flex flex-wrap gap-1">
                  {m.data.operations?.slice(0, 12).map((o, i) => <span key={i} className="rounded-md bg-panel-3 px-1.5 py-0.5 font-mono text-[10px] text-muted">{o.op}</span>)}
                  {m.data.plan_version ? <span className="rounded-md bg-violet/15 px-1.5 py-0.5 text-[10px] text-violet">plan v{m.data.plan_version}</span> : null}
                  {m.data.render_job_id ? <span className="rounded-md bg-neon/15 px-1.5 py-0.5 text-[10px] text-neon">render started</span> : null}
                  {m.data.provider ? <span className="rounded-md bg-panel-3 px-1.5 py-0.5 text-[10px] text-dim">via {m.data.provider}</span> : null}
                </div>
              ) : null}
            </div>
          </div>
        ))}
        {sending && <div className="typing flex gap-1 pl-10 text-violet"><span>●</span><span>●</span><span>●</span></div>}
        <div ref={end} />
      </div>
      <div className="border-t border-line p-3">
        <div className="scroll-thin mb-2 flex gap-1.5 overflow-x-auto pb-1">
          {QUICK.map((q) => (
            <button key={q} disabled={disabled || sending} onClick={() => send(q)} className="shrink-0 rounded-full border border-line-2 bg-panel-2 px-2.5 py-1 text-[11px] text-muted hover:border-violet/50 hover:text-text disabled:opacity-40">{q}</button>
          ))}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="flex items-end gap-2">
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={4000} disabled={disabled}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }}
            placeholder={disabled ? "Waiting for analysis…" : "e.g. Make the captions more attractive and add a cinematic intro"}
            className="scroll-thin min-h-[44px] flex-1 resize-none rounded-xl border border-line-2 bg-panel-2 px-3 py-2.5 text-sm outline-none placeholder:text-dim focus:border-violet/70" />
          <button type="submit" disabled={!text.trim() || sending || disabled} aria-label="Send"
            className="grid size-11 place-items-center rounded-xl bg-gradient-to-br from-neon to-violet text-white disabled:opacity-40"><Send className="size-4" /></button>
        </form>
      </div>
    </div>
  );
}
