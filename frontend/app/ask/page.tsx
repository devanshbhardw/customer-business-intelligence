"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { ChevronDown, ChevronRight, Database, Loader2, Send, ShieldAlert, Sparkles, Trash2 } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { AiBadge, Card, Note, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/api";

type Msg = { role: "user" | "assistant"; text: string; queries?: any[]; model?: string; error?: boolean; seconds?: number; refused?: boolean; cached?: boolean };

const SUGGESTIONS = [
  "What is our current revenue and how has it grown?",
  "Which product categories generate the most revenue?",
  "Which regions perform best, and where are deliveries late?",
  "Who are our most valuable customers?",
  "Which customers are at risk of churning?",
  "What will sales look like next month?",
  "Which products are likely to have high demand?",
  "What are the most common customer complaints?",
];
const STORE = "cbi-ask-history";

/** Tiny, safe markdown: **bold**, bullet lists, paragraphs (no HTML injection). */
function Markdown({ text }: { text: string }) {
  const inline = (s: string): ReactNode[] =>
    s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith("**") && part.endsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : <Fragment key={i}>{part}</Fragment>);
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];
  const flush = () => {
    if (bullets.length) blocks.push(<ul key={blocks.length} className="ml-5 list-disc space-y-1">{bullets.map((b, i) => <li key={i}>{inline(b)}</li>)}</ul>);
    bullets = [];
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const m = line.match(/^[*\-•]\s+(.*)$/) || line.match(/^\d+\.\s+(.*)$/);
    if (m) { bullets.push(m[1]); continue; }
    flush();
    if (line) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s*/, ""))}</p>);
  }
  flush();
  return <div className="space-y-2 leading-relaxed">{blocks}</div>;
}

function QueryDetails({ q, i }: { q: any; i: number }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-line bg-surface">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-xs text-ink-2 hover:text-ink">
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
        <Database className="h-3.5 w-3.5" />
        <span className="flex-1">Query {i + 1}{q.purpose ? `: ${q.purpose}` : ""}</span>
        {q.error ? <span className="text-bad">error (fixed by retrying)</span> : <span>{q.rows?.length ?? 0} rows{q.truncated ? "+" : ""}</span>}
      </button>
      {open && (
        <div className="space-y-2 border-t border-line p-3">
          <pre className="overflow-x-auto whitespace-pre-wrap rounded bg-ink/[0.03] p-2 text-[11px] leading-snug text-ink">{q.sql}</pre>
          {q.error && <div className="text-xs text-bad">{q.error}</div>}
          {q.rows?.length > 0 && (
            <div className="max-h-64 overflow-auto rounded border border-line">
              <table className="w-full text-[11px]">
                <thead className="sticky top-0 bg-surface"><tr>{q.columns.map((c: string) => <th key={c} className="border-b border-line px-2 py-1 text-left font-semibold text-ink-2">{c}</th>)}</tr></thead>
                <tbody>
                  {q.rows.slice(0, 50).map((r: any[], j: number) => (
                    <tr key={j} className="border-b border-line/50">
                      {r.map((v, k) => <td key={k} className="whitespace-nowrap px-2 py-1 tabular-nums">{v === null ? "—" : typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(2)) : String(v)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function Ask() {
  const status = useApi<any>("/ask/status");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { try { const s = localStorage.getItem(STORE); if (s) setMsgs(JSON.parse(s)); } catch { /* storage unavailable */ } }, []);
  useEffect(() => { try { localStorage.setItem(STORE, JSON.stringify(msgs.slice(-30))); } catch { /* ignore */ } endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs]);
  useEffect(() => {
    if (!busy) return;
    setElapsed(0);
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [busy]);

  async function send(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    const history = msgs.filter((m) => !m.error && !m.refused).slice(-6).map((m) => ({ role: m.role, text: m.text }));
    setMsgs((m) => [...m, { role: "user", text: q }]);
    setInput("");
    setBusy(true);
    const start = Date.now();
    try {
      const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "cbi" }, body: JSON.stringify({ question: q, history }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail ?? `HTTP ${r.status}`);
      setMsgs((m) => [...m, { role: "assistant", text: d.answer, queries: d.queries, model: d.model, refused: !!d.refused, cached: !!d.cached, seconds: Math.round((Date.now() - start) / 1000) }]);
    } catch (e: any) {
      setMsgs((m) => [...m, { role: "assistant", text: String(e.message ?? e), error: true }]);
    } finally {
      setBusy(false);
    }
  }

  const disabled = status.data && !status.data.enabled;
  return (
    <>
      <PageHeader title="Ask AI" subtitle="Ask a business question in plain English. Gemini writes SQL, runs it on the database (read-only) and explains the answer — every query and its data are shown so you can check the numbers.">
        {msgs.length > 0 && (
          <button onClick={() => setMsgs([])} className="flex items-center gap-1 rounded-md border border-line px-3 py-1.5 text-sm text-ink-2 hover:text-ink">
            <Trash2 className="h-4 w-4" /> Clear chat
          </button>
        )}
      </PageHeader>
      {disabled && <div className="mb-4"><Note kind="warn">Ask AI is disabled: add <code>GEMINI_API_KEY</code> to <code>.env</code> and restart the API.</Note></div>}

      <Card className="flex min-h-[60vh] flex-col">
        <div className="flex-1 space-y-5">
          {msgs.length === 0 && (
            <div className="py-6 text-center">
              <Sparkles className="mx-auto h-8 w-8 text-[#6250d6]" />
              <p className="mt-2 text-sm text-ink-2">Try one of the business questions from the problem statement:</p>
              <div className="mx-auto mt-4 grid max-w-3xl gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => send(s)} disabled={!!disabled}
                          className="rounded-lg border border-line px-3 py-2 text-left text-sm text-ink hover:border-brand hover:bg-brand-soft disabled:opacity-50">{s}</button>
                ))}
              </div>
            </div>
          )}
          {msgs.map((m, i) => m.role === "user" ? (
            <div key={i} className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-brand px-4 py-2 text-sm text-white">{m.text}</div>
            </div>
          ) : (
            <div key={i} className="flex gap-3">
              <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#6250d6]/10"><Sparkles className="h-4 w-4 text-[#6250d6]" /></div>
              <div className="min-w-0 flex-1 space-y-3">
                <div className={`rounded-2xl rounded-tl-sm border px-4 py-3 text-sm ${m.error ? "border-bad/30 bg-bad/5 text-bad" : m.refused ? "border-warn/40 bg-warn/10 text-ink" : "border-line bg-panel text-ink"}`}>
                  {m.refused && <div className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[#8a5d00]"><ShieldAlert className="h-3.5 w-3.5" /> Outside this platform&apos;s scope</div>}
                  {m.error ? m.text : <Markdown text={m.text} />}
                </div>
                {!m.error && !m.refused && (
                  <div className="space-y-1.5">
                    {m.queries?.map((q, j) => <QueryDetails key={j} q={q} i={j} />)}
                    <div className="flex items-center gap-2 text-[11px] text-ink-3"><AiBadge /> {m.model} · {m.seconds}s{m.cached ? " · cached answer" : ""} · check the numbers in the queries above</div>
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && (
            <div className="flex items-center gap-2 text-sm text-ink-2">
              <Loader2 className="h-4 w-4 animate-spin" />
              {elapsed < 8 ? "Thinking…" : elapsed < 25 ? "Querying the database…" : `Still working (${elapsed}s) — Gemini can be slow on the free tier…`}
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="mt-6 flex gap-2 border-t border-line pt-4">
          <input value={input} onChange={(e) => setInput(e.target.value)} maxLength={500} disabled={busy || !!disabled}
                 placeholder="e.g. Which categories have the worst reviews, and why?"
                 className="flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40 disabled:opacity-60" />
          <button type="submit" disabled={busy || !input.trim() || !!disabled}
                  className="flex items-center gap-1 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50">
            <Send className="h-4 w-4" /> Ask
          </button>
        </form>
      </Card>
      <p className="mt-3 text-xs text-ink-3">
        Ask AI only answers questions about this platform&apos;s data and dashboards; other requests are refused. Queries run as a read-only user (SELECT only, analytics/ML/core tables, 8-second limit, 200 rows). Query results are sent to Google Gemini to write the
        answer — the data is the public Olist dataset with anonymised customer IDs. Answers are AI-generated; verify important numbers in the queries.
      </p>
    </>
  );
}
