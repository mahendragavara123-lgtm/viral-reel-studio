import Link from "next/link";
import { ArrowRight, AudioLines, Captions, ChevronsRight, Film, MessageSquareText, Palette, Sparkles, Wand2 } from "lucide-react";
import { Wordmark } from "@/components/logo";

const STEPS = [
  { n: "01", t: "Upload your footage", d: "Drop an MP4, MOV or WebM. We probe it, build a preview and keep the original safe." },
  { n: "02", t: "Say what you want", d: "“Make it a viral reel with bold captions, zooms and cinematic music.” Plain language." },
  { n: "03", t: "Review the AI storyboard", d: "Scenes, pauses, speech and key moments become an editable plan you approve." },
  { n: "04", t: "Generate your reel", d: "A real FFmpeg render: captions, transitions, effects, music, voice. Download the MP4." },
];
const ENGINES = [
  { name: "HyperFrames", role: "Motion graphics", icon: ChevronsRight, color: "text-ok" },
  { name: "FFmpeg", role: "Cuts & encoding", icon: Film, color: "text-neon" },
  { name: "Whisper", role: "AI captions", icon: AudioLines, color: "text-violet" },
  { name: "Edge TTS", role: "Voiceovers", icon: MessageSquareText, color: "text-hot" },
];

export default function Landing() {
  return (
    <div className="bg-grid min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <Wordmark />
        <div className="flex items-center gap-2">
          <Link href="/login" className="rounded-xl px-4 py-2 text-sm text-muted hover:text-text">Sign in</Link>
          <Link href="/signup" className="rounded-xl bg-gradient-to-r from-neon to-violet px-4 py-2 text-sm font-medium text-white">Get started</Link>
        </div>
      </header>
      <section className="mx-auto max-w-6xl px-6 pb-16 pt-14 text-center sm:pt-24">
        <div className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border border-line-2 bg-panel/70 px-4 py-1.5 text-xs text-muted">
          <Sparkles className="size-3.5 text-violet" /> AI video editing automation
        </div>
        <h1 className="mx-auto max-w-4xl font-display text-4xl font-bold leading-[1.05] tracking-tight sm:text-6xl">
          <span className="text-gradient">Stop editing reels manually.</span><br />
          <span className="text-text">Just tell the editor what you want.</span>
        </h1>
        <p className="mx-auto mt-6 max-w-2xl text-base text-muted sm:text-lg">
          Upload a video, describe the edit in plain language, and Viral Reel Studio analyses the footage, writes an editing plan,
          and renders a finished 9:16 reel with animated captions, transitions, zooms, music and sound effects.
        </p>
        <div className="mt-9 flex flex-wrap justify-center gap-3">
          <Link href="/signup" className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-hot to-violet px-6 py-3 text-[15px] font-semibold text-white shadow-[0_10px_40px_-10px] shadow-hot/70">
            Create your first reel <ArrowRight className="size-4" />
          </Link>
          <Link href="/login" className="rounded-xl border border-line-2 bg-panel/70 px-6 py-3 text-[15px] text-text hover:border-violet/60">Open the studio</Link>
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-6 pb-16">
        <div className="mb-6 text-center text-[11px] font-semibold uppercase tracking-[0.35em] text-dim">4-step reels automation</div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s) => (
            <div key={s.n} className="relative overflow-hidden rounded-2xl border border-line bg-panel/80 p-5">
              <div className="absolute -right-2 -top-4 font-display text-7xl font-black text-white/[0.04]">{s.n}</div>
              <div className="mb-3 inline-flex rounded-full bg-hot/15 px-2.5 py-0.5 text-[10px] font-bold tracking-widest text-hot">STEP {s.n}</div>
              <h3 className="font-display text-lg font-semibold">{s.t}</h3>
              <p className="mt-1.5 text-sm text-muted">{s.d}</p>
            </div>
          ))}
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-6 pb-20">
        <div className="mb-6 text-center text-[11px] font-semibold uppercase tracking-[0.35em] text-dim">Open-source video engine</div>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {ENGINES.map((e, i) => (
            <div key={e.name} className="rounded-2xl border border-line bg-panel-2/80 p-5 text-center">
              <div className="mb-1 text-left text-[10px] text-dim">0{i + 1}</div>
              <e.icon className={`mx-auto mb-3 size-10 ${e.color}`} />
              <div className="font-display font-semibold">{e.name}</div>
              <div className="text-xs text-muted">{e.role}</div>
            </div>
          ))}
        </div>
        <div className="mt-14 grid gap-4 sm:grid-cols-3">
          {[{ i: Captions, t: "Word-level animated captions", d: "Whisper timestamps drive pop, karaoke and word-by-word styles." },
            { i: Palette, t: "Reusable brand styles", d: "Fonts, colours, transitions, logo, intro/outro and music in one preset." },
            { i: Wand2, t: "Chat to re-edit", d: "“Make captions yellow”, “make it 30 seconds” — a new version renders, the old one stays." }].map((f) => (
            <div key={f.t} className="rounded-2xl border border-line bg-panel/60 p-5">
              <f.i className="mb-3 size-6 text-violet" />
              <div className="font-semibold">{f.t}</div>
              <p className="mt-1 text-sm text-muted">{f.d}</p>
            </div>
          ))}
        </div>
        <p className="mt-16 text-center font-display text-2xl font-semibold sm:text-3xl">No timelines, <span className="italic text-hot">no manual editing.</span></p>
      </section>
    </div>
  );
}
