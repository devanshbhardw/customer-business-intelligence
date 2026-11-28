"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { Bars, Heatmap } from "@/components/charts";
import { Async, Card, Kpi, Note, PageHeader, Table, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, num, pct, ratio } from "@/lib/format";

export default function Customers() {
  const [tab, setTab] = useState("rfm");
  return (
    <>
      <PageHeader title="Customer segments & lifetime value"
                  subtitle="Who are our most valuable, loyal and at-risk customers? RFM groups customers by value; K-Means by behaviour; CLV predicts future value.">
        <Tabs value={tab} onChange={setTab} tabs={[
          { value: "rfm", label: "RFM segments" }, { value: "clusters", label: "Behaviour clusters" },
          { value: "clv", label: "Lifetime value" }, { value: "cohorts", label: "Retention cohorts" },
        ]} />
      </PageHeader>
      {tab === "rfm" && <Rfm />}
      {tab === "clusters" && <Clusters />}
      {tab === "clv" && <Clv />}
      {tab === "cohorts" && <Cohorts />}
    </>
  );
}

function Rfm() {
  const s = useApi<any[]>("/customers/segments");
  return (
    <Async state={s}>
      {(rows) => (
        <div className="space-y-6">
          <Card title="Share of customers vs share of revenue" subtitle="R = how recently, F = how often, M = how much they bought">
            <Bars data={rows} x="segment" yFormat={(v) => `${v.toFixed(0)}%`}
                  series={[{ key: "customers_pct", name: "% of customers" }, { key: "revenue_pct", name: "% of revenue" }]} height={300} />
          </Card>
          <Note kind="warn"><b>"At Risk"</b> = high spenders who have gone quiet. They hold the largest share of revenue — the priority win-back group.</Note>
          <Card title="Segments and recommended actions">
            <Table rows={rows} columns={[
              { key: "segment", header: "Segment", className: "font-medium" },
              { key: "customers", header: "Customers", align: "right", render: (r) => num(r.customers) },
              { key: "revenue_pct", header: "Revenue share", align: "right", render: (r) => pct(r.revenue_pct) },
              { key: "avg_recency_days", header: "Days since order", align: "right", render: (r) => num(r.avg_recency_days) },
              { key: "avg_orders", header: "Orders", align: "right", render: (r) => num(r.avg_orders, 2) },
              { key: "avg_monetary", header: "Avg spend", align: "right", render: (r) => brl(r.avg_monetary) },
              { key: "recommended_action", header: "Recommended action", className: "text-ink-2" },
            ]} />
          </Card>
        </div>
      )}
    </Async>
  );
}

function Clusters() {
  const s = useApi<any[]>("/customers/clusters");
  return (
    <Async state={s}>
      {(rows) => (
        <div className="space-y-6">
          <Note>K-Means on 9 behaviour features (recency, spend, orders, basket size, reviews, late deliveries, delivery days, instalments, shipping share).
            7 clusters, named automatically from their most distinctive traits. Groups overlap (silhouette ≈ 0.2) — normal for customer behaviour.</Note>
          <Card title="Behaviour clusters">
            <Table rows={rows} columns={[
              { key: "cluster_name", header: "Cluster", className: "font-medium" },
              { key: "customers_pct", header: "Customers", align: "right", render: (r) => pct(r.customers_pct) },
              { key: "revenue_pct", header: "Revenue", align: "right", render: (r) => pct(r.revenue_pct) },
              { key: "avg_monetary", header: "Avg spend", align: "right", render: (r) => brl(r.avg_monetary) },
              { key: "avg_review_score", header: "Review", align: "right", render: (r) => <span className={r.avg_review_score < 3.5 ? "font-medium text-bad" : ""}>{num(r.avg_review_score, 2)}</span> },
              { key: "late_ratio", header: "Late", align: "right", render: (r) => ratio(r.late_ratio, 0) },
              { key: "avg_delivery_days", header: "Delivery days", align: "right", render: (r) => num(r.avg_delivery_days, 1) },
              { key: "avg_installments", header: "Instalments", align: "right", render: (r) => num(r.avg_installments, 1) },
              { key: "recommended_action", header: "Action", className: "text-ink-2" },
            ]} />
          </Card>
        </div>
      )}
    </Async>
  );
}

function Clv() {
  const s = useApi<any>("/customers/clv-tiers");
  return (
    <Async state={s}>
      {(d) => {
        const m = d.validation?.metrics ?? {};
        const share = d.total.clv_12m / d.total.last_12m_revenue;
        return (
          <div className="space-y-6">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Kpi label="Expected revenue from existing customers (12 mo)" value={brl(d.total.clv_12m, true)} hint={`${ratio(share)} of last year's revenue`} tone="bad" />
              <Kpi label="Last 12 months revenue" value={brl(d.total.last_12m_revenue, true)} />
              <Kpi label="Backtest: revenue error" value={pct(m.revenue_error_pct)} hint="predicted vs actual, Mar–Aug 2018" />
              <Kpi label="Backtest: ranking AUC" value={num(m.auc_repeat_in_holdout, 2)} hint="who buys again (0.5 = random)" />
            </div>
            <Note kind="warn">Existing customers are expected to bring only <b>{ratio(share)}</b> of a year's revenue — the business runs on new-customer
              acquisition. Raising the repeat rate is the biggest growth lever.</Note>
            <Card title="CLV tiers" subtitle="BG/NBD (future purchases) × Gamma-Gamma (spend per purchase), next 12 months, 1%/month discount">
              <Table rows={d.tiers} columns={[
                { key: "clv_tier", header: "Tier", className: "font-medium" },
                { key: "customers", header: "Customers", align: "right", render: (r) => num(r.customers) },
                { key: "avg_clv_12m", header: "Avg CLV 12m", align: "right", render: (r) => brl(r.avg_clv_12m) },
                { key: "total_clv_12m", header: "Total CLV 12m", align: "right", render: (r) => brl(r.total_clv_12m) },
                { key: "avg_historical", header: "Avg spent so far", align: "right", render: (r) => brl(r.avg_historical) },
                { key: "avg_repeat_purchases", header: "Avg repeat purchases", align: "right", render: (r) => num(r.avg_repeat_purchases, 2) },
              ]} />
              <p className="mt-3 text-xs text-ink-3">Tiers: Platinum = top 10% by 12-month CLV, Gold = next 20%, Silver = next 30%, Bronze = rest.</p>
            </Card>
          </div>
        );
      }}
    </Async>
  );
}

function Cohorts() {
  const s = useApi<any[]>("/customers/cohorts?max_months=12");
  return (
    <Async state={s}>
      {(rows) => {
        const cohorts = Array.from(new Set(rows.map((r) => r.cohort)));
        const map = new Map(rows.map((r) => [`${r.cohort}|${r.months_since_first}`, r.retention_pct]));
        return (
          <Card title="Cohort retention" subtitle="% of customers from each first-purchase month who ordered again N months later">
            <Heatmap rows={cohorts} cols={Array.from({ length: 12 }, (_, i) => i + 1)} value={(r, c) => map.get(`${r}|${c}`) ?? null}
                     format={(v) => `${v.toFixed(1)}%`} showValues />
            <p className="mt-3 text-sm text-ink-2">Retention never exceeds ~0.7% in any month — almost all customers buy once.</p>
          </Card>
        );
      }}
    </Async>
  );
}
