"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Search, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { ErrorBox, Loading } from "@/components/ui";
import { useApi } from "@/lib/api";
import { num } from "@/lib/format";

export type DTColumn = {
  key: string; header: string; render?: (row: any) => ReactNode; align?: "left" | "right";
  sortKey?: string;            // API sort value; omit = not sortable
  className?: string;
};

/** Server-side table: search, sort, pagination done by the API (works for 100K+ rows). */
export function DataTable({ endpoint, columns, params = {}, defaultSort, defaultDir = "desc", searchPlaceholder, toolbar, onNotes }: {
  endpoint: string; columns: DTColumn[]; params?: Record<string, string | undefined>;
  defaultSort: string; defaultDir?: "asc" | "desc"; searchPlaceholder?: string; toolbar?: ReactNode;
  onNotes?: (notes: string[]) => void;
}) {
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [sort, setSort] = useState(defaultSort);
  const [dir, setDir] = useState<"asc" | "desc">(defaultDir);

  // debounce typing: search 300 ms after the last key
  useEffect(() => {
    const t = setTimeout(() => { setQ(input.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [input]);
  const paramKey = JSON.stringify(params);
  useEffect(() => setPage(1), [paramKey]);

  const qs = new URLSearchParams({ page: String(page), page_size: String(size), sort, dir });
  if (q) qs.set("q", q);
  Object.entries(params).forEach(([k, v]) => v && qs.set(k, v));
  const s = useApi<any>(`${endpoint}?${qs}`);
  useEffect(() => { if (s.data?.notes && onNotes) onNotes(s.data.notes); }, [s.data, onNotes]);

  const toggleSort = (key: string) => {
    if (sort === key) setDir(dir === "asc" ? "desc" : "asc");
    else { setSort(key); setDir("desc"); }
    setPage(1);
  };
  const d = s.data;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-3" />
          <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={searchPlaceholder ?? "Search…"} maxLength={80}
                 className="w-full rounded-md border border-line bg-panel py-2 pl-8 pr-8 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40" />
          {input && <button onClick={() => setInput("")} className="absolute right-2 top-2.5 text-ink-3 hover:text-ink" aria-label="Clear search"><X className="h-4 w-4" /></button>}
        </div>
        {toolbar}
      </div>

      <div className="overflow-auto rounded-lg border border-line">
        <table className="w-full text-sm">
          <thead className="sticky top-0 z-10 bg-surface">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className={`whitespace-nowrap border-b border-line px-3 py-2 text-xs font-semibold uppercase tracking-wide text-ink-2 ${c.align === "right" ? "text-right" : "text-left"}`}>
                  {c.sortKey ? (
                    <button onClick={() => toggleSort(c.sortKey!)} className={`inline-flex items-center gap-1 hover:text-ink ${sort === c.sortKey ? "text-brand" : ""}`}>
                      {c.header}
                      {sort === c.sortKey && (dir === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                    </button>
                  ) : c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className={s.loading && d ? "opacity-50" : ""}>
            {!d && s.loading && <tr><td colSpan={columns.length}><Loading /></td></tr>}
            {d?.rows?.length === 0 && <tr><td colSpan={columns.length} className="px-3 py-8 text-center text-ink-3">No results</td></tr>}
            {d?.rows?.map((r: any, i: number) => (
              <tr key={i} className="border-b border-line/60 last:border-0 hover:bg-surface">
                {columns.map((c) => (
                  <td key={c.key} className={`px-3 py-2 align-middle ${c.align === "right" ? "text-right tabular-nums" : ""} ${c.className ?? ""}`}>
                    {c.render ? c.render(r) : String(r[c.key] ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {s.error && <ErrorBox error={s.error} />}

      {d && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-ink-2">
          <div>
            {d.total === 0 ? "0 results" : `${num((d.page - 1) * d.page_size + 1)}–${num(Math.min(d.page * d.page_size, d.total))} of ${num(d.total)}`}
          </div>
          <div className="flex items-center gap-2">
            <select value={size} onChange={(e) => { setSize(Number(e.target.value)); setPage(1); }}
                    className="rounded-md border border-line bg-panel px-2 py-1 text-sm" aria-label="Rows per page">
              {[25, 50, 100].map((n) => <option key={n} value={n}>{n} / page</option>)}
            </select>
            <button disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label="Previous page"
                    className="rounded-md border border-line p-1.5 hover:bg-surface disabled:opacity-40"><ChevronLeft className="h-4 w-4" /></button>
            <span className="tabular-nums">Page {num(d.page)} / {num(d.pages)}</span>
            <button disabled={page >= d.pages} onClick={() => setPage(page + 1)} aria-label="Next page"
                    className="rounded-md border border-line p-1.5 hover:bg-surface disabled:opacity-40"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Centered dialog; closes on Esc or backdrop click. */
export function Modal({ title, subtitle, onClose, children, wide, actions }: {
  title: string; subtitle?: string; onClose: () => void; children: ReactNode; wide?: boolean; actions?: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 sm:p-8 print:static print:bg-white print:p-0"
         onClick={onClose} role="dialog" aria-modal="true">
      <div className={`w-full ${wide ? "max-w-4xl" : "max-w-2xl"} rounded-xl bg-panel shadow-xl print:max-w-none print:shadow-none`} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4 print:hidden">
          <div>
            <h2 className="text-lg font-semibold text-ink">{title}</h2>
            {subtitle && <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>}
          </div>
          <div className="flex items-center gap-2">
            {actions}
            <button onClick={onClose} className="rounded-md p-1 text-ink-3 hover:bg-surface hover:text-ink" aria-label="Close"><X className="h-5 w-5" /></button>
          </div>
        </div>
        <div className="px-5 py-4">{children}</div>
      </div>
    </div>
  );
}

export function NotesLine({ notes }: { notes: string[] }) {
  if (!notes.length) return null;
  return <p className="mt-3 text-xs text-ink-3">{notes.join(" · ")}</p>;
}

export function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] font-medium uppercase tracking-wide text-ink-3">{label}</div>
      <div className="truncate text-sm text-ink">{value ?? "—"}</div>
    </div>
  );
}
