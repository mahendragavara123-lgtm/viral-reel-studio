"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { Wordmark } from "./logo";
import { Button, Card, Field, inputCls } from "./ui";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    setLoading(true);
    try {
      await api(`/api/auth/${mode}`, { method: "POST", json: mode === "signup" ? { email, password, name } : { email, password } });
      const next = params.get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-grid grid min-h-screen place-items-center px-4">
      <div className="w-full max-w-md animate-rise">
        <div className="mb-8 flex justify-center"><Link href="/"><Wordmark /></Link></div>
        <Card className="p-7 glass ring-neon">
          <h1 className="font-display text-2xl font-semibold">{mode === "login" ? "Welcome back" : "Create your studio"}</h1>
          <p className="mt-1 text-sm text-muted">{mode === "login" ? "Sign in to keep editing your reels." : "Start turning raw footage into finished reels."}</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            {mode === "signup" && (
              <Field label="Name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" autoComplete="name" /></Field>
            )}
            <Field label="Email"><input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" /></Field>
            <Field label="Password" hint={mode === "signup" ? "At least 8 characters." : undefined}>
              <input className={inputCls} type="password" required minLength={mode === "signup" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} />
            </Field>
            {err && <div role="alert" className="rounded-xl border border-bad/30 bg-bad/10 px-3 py-2 text-sm text-bad">{err}</div>}
            <Button variant="primary" size="lg" className="w-full" loading={loading} type="submit">{mode === "login" ? "Sign in" : "Create account"}</Button>
          </form>
          <p className="mt-5 text-center text-sm text-muted">
            {mode === "login" ? <>New here? <Link className="text-violet hover:underline" href="/signup">Create an account</Link></> :
              <>Already have an account? <Link className="text-violet hover:underline" href="/login">Sign in</Link></>}
          </p>
        </Card>
      </div>
    </div>
  );
}
