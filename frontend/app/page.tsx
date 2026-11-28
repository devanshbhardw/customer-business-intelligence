"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import Link from "next/link";
import { HBars, TrendChart } from "@/components/charts";
import { AiBadge, Async, Card, Kpi, Note, PageHeader, SyntheticBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num, pct } from "@/lib/format";

export default function Overview() {
  const state = useApi<any>("/overview");
  return (
    <>
      <PageHeader title="Business overview"
                  subtitle="How the business is doing, Jan 2017 – Aug 2018 (completed orders, BRL). Answers: current revenue, trends, best categories and regions." />
      <Async state={state}>
        {(d) => {
          const k = d.kpis;
          // actual monthly revenue + 3 forecast months on one timeline
          const series = [
            ...d.monthly.map((m: any) => ({ month: m.year_month, actual: m.is_complete_month ? m.revenue : null, partial: m.is_complete_month ? null : m.revenue })),
            ...d.next_months.map((m: any) => ({ month: m.month, forecast: m.forecast })),
          ];
          // connect the forecast line to the last complete month
          const lastComplete = [...d.monthly].reverse().find((m: any) => m.is_complete_month);
          const idx = series.findIndex((s: any) => s.month === lastComplete?.year_month);
          if (idx >= 0) (series[idx] as any).forecast = lastComplete.revenue;
          const next = d.next_months[0];
          return (
            <div className="space-y-6">
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Kpi label="Revenue" value={brl(k.revenue, true)} hint={`${num(k.orders)} orders`} />
                <Kpi label="Customers" value={num(k.customers)} hint={`only ${pct(k.repeat_customer_pct)} bought more than once`} />
                <Kpi label="Avg order value" value={brl(k.avg_order_value)} hint={`${num(k.items_sold)} items sold`} />
                <Kpi label="Next month forecast" value={brl(next?.forecast, true)} hint={`${next?.month} · range ${brl(next?.lower, true)}–${brl(next?.upper, true)}`} />
                <Kpi label="Avg review" value={`${num(k.avg_review_score, 2)} ★`} hint="1–5 stars" />
                <Kpi label="Late deliveries" value={pct(k.late_delivery_pct)} hint={`avg ${num(k.avg_delivery_days, 1)} days to deliver`} tone="bad" />
                <Kpi label="Gross margin" value={pct(k.gross_margin_pct)} hint={<SyntheticBadge />} />
                <Kpi label="Return rate" value={pct(k.return_rate_pct)} hint={<SyntheticBadge />} />
              </div>

              <Card title="Monthly revenue" subtitle="Solid = actual · dashed = forecast (back-tested ensemble, incl. Black Friday) · Aug 2018 is incomplete (data extract ends 21 Aug)">
                <TrendChart data={series} x="month" yFormat={(v) => brl(v, true)} height={300}
                            series={[{ key: "actual", name: "Actual" }, { key: "forecast", name: "Forecast", dashed: true }, { key: "partial", name: "Incomplete month", color: "#c3c2b7" }]} />
              </Card>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="Top categories" subtitle="Share of product revenue" right={<Link href="/products" className="text-sm text-brand hover:underline">All products →</Link>}>
                  <HBars items={d.top_categories.map((c: any) => ({ label: label(c.category), value: c.revenue, note: pct(c.revenue_share_pct) }))}
                         format={(v) => brl(v, true)} />
                </Card>
                <Card title="Regions" subtitle="Revenue, delivery and satisfaction by Brazilian region" right={<Link href="/sales" className="text-sm text-brand hover:underline">Sales detail →</Link>}>
                  <Table rows={d.regions} columns={[
                    { key: "region_name", header: "Region" },
                    { key: "revenue", header: "Revenue", align: "right", render: (r) => brl(r.revenue, true) },
                    { key: "share_pct", header: "Share", align: "right", render: (r) => pct(r.share_pct) },
                    { key: "late_pct", header: "Late", align: "right", render: (r) => <span className={r.late_pct > 10 ? "font-medium text-bad" : ""}>{pct(r.late_pct)}</span> },
                    { key: "avg_review", header: "Review", align: "right", render: (r) => num(r.avg_review, 2) },
                  ]} />
                </Card>
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <Card title="Where revenue comes from (RFM segments)" right={<Link href="/customers" className="text-sm text-brand hover:underline">Segments →</Link>}>
                  <HBars items={d.segments.map((s: any) => ({ label: s.segment, value: s.revenue_pct, note: `${num(s.customers)} customers` }))}
                         format={(v) => pct(v)} />
                </Card>
                <Card title="What customers say" right={<AiBadge />}>
                  <p className="text-sm leading-relaxed text-ink">{d.review_headline?.headline ?? "Run the review pipeline to generate this summary."}</p>
                  <div className="mt-4 space-y-2">
                    <Note kind="warn">Late orders average <b>2.56★</b> vs <b>4.29★</b> on time — delivery is the #1 driver of bad reviews.</Note>
                    <Note>Only <b>{pct(k.repeat_customer_pct)}</b> of customers ever bought twice — retention is the biggest untapped lever.</Note>
                  </div>
                  <Link href="/reviews" className="mt-3 inline-block text-sm text-brand hover:underline">Review insights →</Link>
                </Card>
              </div>
            </div>
          );
        }}
      </Async>
    </>
  );
}
