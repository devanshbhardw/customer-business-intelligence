"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Check, Copy, Loader2, Send, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Async, Badge, Card, Note, PageHeader, Table } from "@/components/ui";
import { apiSend, useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { date } from "@/lib/format";

const ROLES = [
  { value: "analyst", label: "Analyst", desc: "Dashboards, listings and Ask AI. Customer e-mail, phone and surname are masked. No exports." },
  { value: "manager", label: "Manager", desc: "Everything an analyst can, plus full customer contact details and CSV exports." },
  { value: "admin", label: "Admin", desc: "Everything, plus inviting people, changing roles and deactivating accounts." },
];

export default function Team() {
  const { user, can } = useAuth();
  const [tick, setTick] = useState(0);
  const users = useApi<any[]>(can("manage_team") ? "/team/users" : null, tick);
  const invites = useApi<any[]>(can("manage_team") ? "/team/invitations" : null, tick);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("analyst");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string; url?: string } | null>(null);
  const [copied, setCopied] = useState(false);

  if (user && !can("manage_team")) return <Note kind="warn">Only admins can manage the team.</Note>;

  async function invite(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r: any = await apiSend("POST", "/team/invitations", { email, role });
      setMsg({ ok: true, text: `Invitation created for ${r.email} (${role}). Send them this link — it works once and expires in ${r.expires_in_days} days:`, url: r.invite_url });
      setEmail("");
      setTick((t) => t + 1);
    } catch (err: any) {
      setMsg({ ok: false, text: err.message });
    } finally {
      setBusy(false);
    }
  }

  async function act(fn: () => Promise<unknown>) {
    try { await fn(); setTick((t) => t + 1); } catch (err: any) { alert(err.message); }
  }

  return (
    <>
      <PageHeader title="Team & access" subtitle="Invite team members and choose what each person can see and do (role-based access control)." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Invite a team member" className="lg:col-span-1">
          <form onSubmit={invite} className="space-y-3">
            <label className="block text-sm">
              <span className="mb-1 block font-medium">E-mail</span>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required maxLength={200}
                     className="w-full rounded-md border border-line px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40" />
            </label>
            <div className="space-y-2 text-sm">
              <span className="block font-medium">Role</span>
              {ROLES.map((r) => (
                <label key={r.value} className={`flex cursor-pointer gap-2 rounded-lg border p-2 ${role === r.value ? "border-brand bg-brand-soft" : "border-line"}`}>
                  <input type="radio" name="role" value={r.value} checked={role === r.value} onChange={() => setRole(r.value)} className="mt-1" />
                  <span><span className="font-medium">{r.label}</span><span className="block text-xs text-ink-2">{r.desc}</span></span>
                </label>
              ))}
            </div>
            <button disabled={busy || !email} className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50">
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Create invitation
            </button>
          </form>
          {msg && (
            <div className={`mt-4 rounded-lg border p-3 text-sm ${msg.ok ? "border-good/30 bg-good/5" : "border-bad/30 bg-bad/5 text-bad"}`}>
              {msg.text}
              {msg.url && (
                <div className="mt-2 flex items-center gap-2">
                  <code className="min-w-0 flex-1 truncate rounded bg-panel px-2 py-1 text-xs">{msg.url}</code>
                  <button type="button" onClick={() => { navigator.clipboard.writeText(msg.url!); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
                          className="flex items-center gap-1 rounded-md border border-line bg-panel px-2 py-1 text-xs">
                    {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />} {copied ? "Copied" : "Copy"}
                  </button>
                </div>
              )}
            </div>
          )}
          <p className="mt-4 text-xs text-ink-3">No e-mail server is configured, so copy the link and send it yourself (e-mail, chat).</p>
        </Card>

        <div className="space-y-6 lg:col-span-2">
          <Card title="Team members">
            <Async state={users}>
              {(rows) => (
                <Table rows={rows} columns={[
                  { key: "full_name", header: "Name", render: (r) => <div><div className="font-medium">{r.full_name}</div><div className="text-xs text-ink-2">{r.email}</div></div> },
                  { key: "role", header: "Role", render: (r) => r.user_id === user?.user_id
                      ? <Badge tone="brand"><ShieldCheck className="h-3 w-3" /> {r.role} (you)</Badge>
                      : <select value={r.role} disabled={!r.is_active} onChange={(e) => act(() => apiSend("PATCH", `/team/users/${r.user_id}`, { role: e.target.value }))}
                                className="rounded-md border border-line bg-panel px-2 py-1 text-sm disabled:opacity-50">
                          {ROLES.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                        </select> },
                  { key: "status", header: "Status", render: (r) => r.is_active ? <Badge tone="good">active</Badge> : <Badge tone="bad">deactivated</Badge> },
                  { key: "last_login_at", header: "Last login", render: (r) => date(r.last_login_at) },
                  { key: "invited_by", header: "Invited by", render: (r) => r.invited_by ?? "— (command line)" },
                  { key: "actions", header: "", render: (r) => r.user_id === user?.user_id ? null : (
                      <button onClick={() => act(() => apiSend("PATCH", `/team/users/${r.user_id}`, { is_active: !r.is_active }))}
                              className={`rounded-md border px-2 py-1 text-xs ${r.is_active ? "border-bad/40 text-bad hover:bg-bad/5" : "border-line hover:bg-surface"}`}>
                        {r.is_active ? "Deactivate" : "Reactivate"}
                      </button>) },
                ]} />
              )}
            </Async>
            <p className="mt-3 text-xs text-ink-3">Role changes and deactivation take effect immediately (the person is logged out). There must always be at least one active admin.</p>
          </Card>

          <Card title="Invitations">
            <Async state={invites}>
              {(rows) => (
                <Table rows={rows} empty="No invitations yet" columns={[
                  { key: "email", header: "E-mail" },
                  { key: "role", header: "Role" },
                  { key: "status", header: "Status", render: (r) => <Badge tone={r.status === "accepted" ? "good" : r.status === "pending" ? "brand" : "neutral"}>{r.status}</Badge> },
                  { key: "created_at", header: "Sent", render: (r) => date(r.created_at) },
                  { key: "expires_at", header: "Expires", render: (r) => date(r.expires_at) },
                  { key: "invited_by", header: "By" },
                  { key: "x", header: "", render: (r) => r.status === "pending" && (
                      <button onClick={() => act(() => apiSend("DELETE", `/team/invitations/${r.invitation_id}`))}
                              className="rounded-md border border-line px-2 py-1 text-xs hover:bg-surface">Revoke</button>) },
                ]} />
              )}
            </Async>
          </Card>
        </div>
      </div>
    </>
  );
}
