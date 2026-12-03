import { useId } from "react";

export function LogoMark({ className = "size-8" }: { className?: string }) {
  // unique per instance: a duplicate id inside a display:none sidebar would blank the gradient elsewhere
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#3d8bff" /><stop offset=".55" stopColor="#8b5cff" /><stop offset="1" stopColor="#ff2d6f" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="36" height="36" rx="11" fill={`url(#${id})`} />
      <path d="M15 12.5v15l12-7.5z" fill="#fff" />
      <path d="M10 30.5h6" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" opacity=".85" />
    </svg>
  );
}
export function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      <div className="leading-tight">
        <div className="font-display text-[15px] font-bold tracking-tight">Viral Reel Studio</div>
        <div className="text-[10px] font-medium uppercase tracking-[0.22em] text-dim">AI video automation</div>
      </div>
    </div>
  );
}
