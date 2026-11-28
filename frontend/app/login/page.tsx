"use client";
import { Loader2, Lock } from "lucide-react";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AuthCard, Input } from "@/components/AuthUI";
import { apiSend } from "@/lib/api";

/** Only allow redirects inside this app (never to another site). */
function safeNext(next: string | null) {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/login") ? next : "/";
}

function LoginForm() {
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiSend("POST", "/auth/login", { email, password });
      window.location.href = safeNext(params.get("next"));
    } catch (err: any) {  // eslint-disable-line @typescript-eslint/no-explicit-any
      setError(err.message ?? "Login failed");
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Log in" subtitle="Customer & Business Intelligence Platform">
      <form onSubmit={submit} className="space-y-4">
        <Input label="E-mail" type="email" value={email} onChange={setEmail} autoComplete="username" autoFocus />
        <Input label="Password" type="password" value={password} onChange={setPassword} autoComplete="current-password" />
        {error && <div className="rounded-md border border-bad/30 bg-bad/5 px-3 py-2 text-sm text-bad">{error}</div>}
        <button type="submit" disabled={busy || !email || !password}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Lock className="h-4 w-4" />} Log in
        </button>
      </form>
      <p className="mt-6 text-xs text-ink-3">No account? Ask an admin to invite you. Admins create the first account with
        <code className="mx-1 rounded bg-surface px-1">python -m backend.app.create_admin</code>.</p>
    </AuthCard>
  );
}

export default function LoginPage() {
  return <Suspense><LoginForm /></Suspense>;
}
