"use client";
import { Loader2, UserPlus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { AuthCard, Input } from "@/components/AuthUI";
import { apiSend } from "@/lib/api";

type Invite = { email: string; role: string; role_label: string; expires_at: string };

function AcceptForm() {
  const token = useSearchParams().get("token") ?? "";
  const [invite, setInvite] = useState<Invite | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) { setLoadError("This link has no invitation token."); return; }
    fetch(`/api/auth/invitation/${encodeURIComponent(token)}`)
      .then(async (r) => (r.ok ? setInvite(await r.json()) : setLoadError((await r.json().catch(() => null))?.detail ?? "Invalid invitation")))
      .catch(() => setLoadError("Could not reach the server."));
  }, [token]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (pw !== pw2) { setError("The two passwords don't match."); return; }
    setBusy(true);
    setError(null);
    try {
      await apiSend("POST", "/auth/accept-invite", { token, full_name: name, password: pw });
      window.location.href = "/";
    } catch (err: any) {  // eslint-disable-line @typescript-eslint/no-explicit-any
      setError(err.message);
      setBusy(false);
    }
  }

  if (loadError) return <AuthCard title="Invitation"><p className="text-sm text-bad">{loadError}</p>
    <a href="/login" className="mt-4 inline-block text-sm text-brand hover:underline">Go to log in</a></AuthCard>;
  if (!invite) return <AuthCard title="Invitation"><div className="flex items-center gap-2 text-sm text-ink-2"><Loader2 className="h-4 w-4 animate-spin" /> Checking invitation…</div></AuthCard>;
  return (
    <AuthCard title="Join the team" subtitle={`You have been invited as ${invite.role_label}. Choose your name and a password.`}>
      <form onSubmit={submit} className="space-y-4">
        <Input label="E-mail" value={invite.email} onChange={() => {}} disabled />
        <Input label="Full name" value={name} onChange={setName} autoComplete="name" autoFocus />
        <Input label="Password (min. 10 characters, letters + numbers/symbols)" type="password" value={pw} onChange={setPw} autoComplete="new-password" />
        <Input label="Repeat password" type="password" value={pw2} onChange={setPw2} autoComplete="new-password" />
        {error && <div className="rounded-md border border-bad/30 bg-bad/5 px-3 py-2 text-sm text-bad">{error}</div>}
        <button type="submit" disabled={busy || name.length < 2 || !pw}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />} Create account
        </button>
      </form>
    </AuthCard>
  );
}

export default function AcceptInvitePage() {
  return <Suspense><AcceptForm /></Suspense>;
}
