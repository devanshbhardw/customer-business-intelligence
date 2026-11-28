"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Download } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Bars, HBars, SERIES } from "@/components/charts";
import { Async, Card, Kpi, Note, PageHeader, RiskBadge, Select, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num, ratio } from "@/lib/format";

const PAGE = 50;

export default function Churn() {
  const summary = useApi<any>("/churn/summary");
  const router = useRouter();
  const [band, setBand] = useState("High");
  const [action, setAction] = useState("");
  const [minValue, setMinValue] = useState("0");
  const [page, setPage] = useState(0);
  const qs = `band=${band}${action ? `&action=${encodeURIComponent(action)}` : ""}&min_value=${minValue}`;
  const list = useApi<any>(`/churn/customers?${qs}&limit=${PAGE}&offset=${page * PAGE}`);
  const reset = (f: (v: string) => void) => (v: string) => { f(v); setPage(0); };

  return (
    <>
      <PageHeader title="Churn risk" subtitle="Which customers are likely to stop buying — and what to do about it. Churn = no order in the next 180 days." />
      <Async state={summary}>
        {(s) => {
          const best = s.models.find((m: any) => m.selected) ?? {};
          const rule = s.models.find((m: any) => String(m.model).startsWith("Rule")) ?? {};
          return (
            <div className="space-y-6">
              <Note kind="warn">
                <b>Read this first.</b> Only <b>{ratio(s.run?.metrics?.base_rate, 1)}</b> of customers buy again within 6 months, so almost everyone "churns".
                The model is a <b>ranking tool</b>: ROC-AUC <b>{num(best.roc_auc, 2)}</b> (0.5 = random) — its top 10% contains <b>{ratio(best.capture_top10pct, 0)}</b> of
                customers who come back ({num(best.lift_top10pct, 1)}× random). A simple rule (most orders, then most recent) scores {num(rule.roc_auc, 2)}.
                Use it to prioritise campaigns, not to predict individuals with certainty.
              </Note>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                {s.bands.map((b: any) => (
                  <Kpi key={b.risk_band} label={`${b.risk_band} risk`} value={num(b.customers)}
                       hint={`${num(b.avg_buy_again_pct, 2)}% chance to buy again · ${brl(b.historical_revenue, true)} spent so far`}
                       tone={b.risk_band === "High" ? "bad" : b.risk_band === "Low" ? "good" : "warn"} />
                ))}
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="Does the ranking work?" subtitle="Actual % who bought again, by predicted decile (1 = most likely), test period Mar–Aug 2018">
                  <Bars data={s.deciles.map((d: any) => ({ ...d, rate: d.actual_repurchase_rate * 100 }))} x="decile" y="rate" name="% bought again"
                        yFormat={(v) => `${v.toFixed(1)}%`} height={240} />
                </Card>
                <Card title="What drives the prediction" subtitle="Average contribution of each signal">
                  <HBars items={s.drivers.slice(0, 10).map((d: any) => ({ label: label(d.feature), value: d.mean_abs_contribution, note: d.direction.replace("higher -> ", "↑ ") }))}
                         format={(v) => v.toFixed(3)} color={SERIES[6]} />
                </Card>
              </div>

              <Card title="Customers by recommended action">
                <Table rows={s.actions} columns={[
                  { key: "recommended_action", header: "Action", className: "font-medium" },
                  { key: "customers", header: "Customers", align: "right", render: (r) => num(r.customers) },
                  { key: "historical_revenue", header: "Spent so far", align: "right", render: (r) => brl(r.historical_revenue, true) },
                ]} />
              </Card>

              <Card title="Customer list" subtitle="Sorted by money spent so far · click a row for Customer 360"
                    right={
                      <a href={`/api/churn/customers.csv?${qs}`} className="flex items-center gap-1 rounded-md border border-line px-3 py-1.5 text-sm text-ink hover:border-brand">
                        <Download className="h-4 w-4" /> Export CSV
                      </a>
                    }>
                <div className="mb-3 flex flex-wrap gap-3">
                  <Select label="Risk" value={band} onChange={reset(setBand)} options={["High", "Medium", "Low"].map((b) => ({ value: b, label: b }))} />
                  <Select label="Action" value={action} onChange={reset(setAction)}
                          options={[{ value: "", label: "All" }, ...s.actions.map((a: any) => ({ value: a.recommended_action, label: a.recommended_action }))]} />
                  <Select label="Min. spent" value={minValue} onChange={reset(setMinValue)}
                          options={["0", "100", "500", "1000"].map((v) => ({ value: v, label: v === "0" ? "Any" : `R$${v}+` }))} />
                </div>
                <Async state={list}>
                  {(l) => (
                    <>
                      <Table rows={l.rows} onRowClick={(r) => router.push(`/customer-360?key=${r.customer_key}`)} columns={[
                        { key: "customer_key", header: "Customer", render: (r) => <span className="font-mono text-xs">{r.customer_key.slice(0, 10)}…</span> },
                        { key: "risk_band", header: "Risk", render: (r) => <RiskBadge band={r.risk_band} /> },
                        { key: "historical_revenue", header: "Spent", align: "right", render: (r) => brl(r.historical_revenue) },
                        { key: "repurchase_probability", header: "Buy again", align: "right", render: (r) => ratio(r.repurchase_probability, 1) },
                        { key: "segment", header: "Segment" },
                        { key: "reason_1", header: "Top reasons", className: "text-xs text-ink-2", render: (r) => [r.reason_1, r.reason_2, r.reason_3].filter(Boolean).join(" · ") },
                        { key: "recommended_action", header: "Action", className: "text-xs" },
                      ]} />
                      <div className="mt-3 flex items-center justify-between text-sm text-ink-2">
                        <span>{num(l.total)} customers · showing {page * PAGE + 1}–{Math.min((page + 1) * PAGE, l.total)}</span>
                        <div className="flex gap-2">
                          <button disabled={page === 0} onClick={() => setPage(page - 1)} className="rounded border border-line px-3 py-1 disabled:opacity-40">Previous</button>
                          <button disabled={(page + 1) * PAGE >= l.total} onClick={() => setPage(page + 1)} className="rounded border border-line px-3 py-1 disabled:opacity-40">Next</button>
                        </div>
                      </div>
                    </>
                  )}
                </Async>
              </Card>
            </div>
          );
        }}
      </Async>
    </>
  );
}
