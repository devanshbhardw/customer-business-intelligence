"use client";
import { AlertTriangle, Info, Loader2, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

export function PageHeader({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-ink-2">{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

export function Card({ title, subtitle, children, className = "", right }: {
  title?: string; subtitle?: string; children: ReactNode; className?: string; right?: ReactNode;
}) {
  return (
    <section className={`min-w-0 rounded-xl border border-line bg-panel p-4 shadow-sm sm:p-5 ${className}`}>
      {(title || right) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-base font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, hint, tone }: { label: string; value: string; hint?: ReactNode; tone?: "good" | "bad" | "warn" }) {
  const toneCls = tone === "good" ? "text-good" : tone === "bad" ? "text-bad" : tone === "warn" ? "text-[#b07800]" : "text-ink";
  return (
    <div className="rounded-xl border border-line bg-panel p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-ink-2">{label}</div>
      <div className={`mt-1 text-2xl font-semibold tabular-nums ${toneCls}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-ink-3">{hint}</div>}
    </div>
  );
}

export function Loading({ text = "Loading…" }: { text?: string }) {
  return (
    <div className="flex items-center gap-2 py-10 text-sm text-ink-2">
      <Loader2 className="h-4 w-4 animate-spin" /> {text}
    </div>
  );
}

export function ErrorBox({ error }: { error: string }) {
  return (
    <div className="flex items-start gap-2 rounded-lg border border-bad/30 bg-bad/5 p-4 text-sm text-bad">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <div className="font-medium">Could not load data</div>
        <div className="text-ink-2">
          {error}. Is the API running? (<code>uvicorn backend.app.main:app --port 8000</code>)
        </div>
      </div>
    </div>
  );
}

/** Wraps a useApi result: shows loading / error, otherwise renders children with the data. */
export function Async<T>({ state, children }: {
  state: { data: T | null; error: string | null; loading: boolean }; children: (d: T) => ReactNode;
}) {
  if (state.error) return <ErrorBox error={state.error} />;
  if (state.loading || !state.data) return <Loading />;
  return <>{children(state.data)}</>;
}

export function Note({ children, kind = "info" }: { children: ReactNode; kind?: "info" | "warn" | "ai" }) {
  const styles = {
    info: "border-brand/25 bg-brand-soft",
    warn: "border-warn/40 bg-warn/10",
    ai: "border-[#6250d6]/25 bg-[#6250d6]/5",
  }[kind];
  const Icon = kind === "warn" ? AlertTriangle : kind === "ai" ? Sparkles : Info;
  return (
    <div className={`flex gap-2 rounded-lg border p-3 text-sm text-ink ${styles}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-ink-2" />
      <div className="leading-relaxed">{children}</div>
    </div>
  );
}

type Tone = "neutral" | "good" | "bad" | "warn" | "brand" | "ai";
export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  const styles: Record<Tone, string> = {
    neutral: "bg-line/60 text-ink-2",
    good: "bg-good/10 text-[#006300]",
    bad: "bg-bad/10 text-bad",
    warn: "bg-warn/15 text-[#8a5d00]",
    brand: "bg-brand-soft text-brand-dark",
    ai: "bg-[#6250d6]/10 text-[#4a3aa7]",
  };
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${styles[tone]}`}>{children}</span>;
}

export const AiBadge = () => <Badge tone="ai"><Sparkles className="h-3 w-3" /> AI-generated</Badge>;
export const SyntheticBadge = () => <Badge tone="warn">synthetic data</Badge>;

export function RiskBadge({ band }: { band: string }) {
  const tone = band === "High" ? "bad" : band === "Medium" ? "warn" : "good";
  return <Badge tone={tone}>{band} risk</Badge>;
}

export type Column<T> = { key: string; header: string; render?: (row: T) => ReactNode; align?: "left" | "right"; className?: string };

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function Table<T extends Record<string, any>>({ columns, rows, onRowClick, maxHeight, empty = "No rows" }: {
  columns: Column<T>[]; rows: T[]; onRowClick?: (r: T) => void; maxHeight?: number; empty?: string;
}) {
  return (
    <div className="overflow-auto rounded-lg border border-line" style={maxHeight ? { maxHeight } : undefined}>
      <table className="w-full text-sm">
        <thead className="sticky top-0 z-10 bg-surface">
          <tr>
            {columns.map((c) => (
              <th key={c.key}
                  className={`whitespace-nowrap border-b border-line px-3 py-2 text-xs font-semibold uppercase tracking-wide text-ink-2 ${c.align === "right" ? "text-right" : "text-left"}`}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr><td colSpan={columns.length} className="px-3 py-6 text-center text-ink-3">{empty}</td></tr>
          )}
          {rows.map((r, i) => (
            <tr key={i} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={`border-b border-line/60 last:border-0 ${onRowClick ? "cursor-pointer hover:bg-brand-soft/60" : "hover:bg-surface"}`}>
              {columns.map((c) => (
                <td key={c.key} className={`px-3 py-2 align-top ${c.align === "right" ? "text-right tabular-nums" : ""} ${c.className ?? ""}`}>
                  {c.render ? c.render(r) : String(r[c.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Select({ value, onChange, options, label }: {
  value: string; onChange: (v: string) => void; options: { value: string; label: string }[]; label?: string;
}) {
  return (
    <label className="flex items-center gap-2 text-sm text-ink-2">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}
              className="rounded-md border border-line bg-panel px-2 py-1.5 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-brand/40">
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </label>
  );
}

export function Tabs({ tabs, value, onChange }: { tabs: { value: string; label: string }[]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="inline-flex rounded-lg border border-line bg-panel p-0.5">
      {tabs.map((t) => (
        <button key={t.value} onClick={() => onChange(t.value)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${value === t.value ? "bg-brand text-white" : "text-ink-2 hover:text-ink"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}
