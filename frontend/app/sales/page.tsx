"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Bars, HBars, Heatmap, TrendChart, NEG, SERIES } from "@/components/charts";
import { Async, Card, PageHeader, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num, pct } from "@/lib/format";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function Sales() {
  const monthly = useApi<any[]>("/sales/monthly");
  const regions = useApi<any[]>("/sales/regions");
  const wh = useApi<any[]>("/sales/weekday-hour");
  const holidays = useApi<any[]>("/sales/holidays");
  const payments = useApi<any[]>("/sales/payments");
  const delivery = useApi<any[]>("/sales/delivery");

  return (
    <>
      <PageHeader title="Sales analysis" subtitle="Revenue trends, growth, regions, seasonality, payments and delivery performance." />
      <div className="space-y-6">
        <Async state={monthly}>
          {(m) => (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Revenue & orders by month" subtitle="Aug 2018 incomplete (data ends 21 Aug)">
                <TrendChart data={m} x="year_month" yFormat={(v) => brl(v, true)} series={[{ key: "revenue", name: "Revenue" }]} />
              </Card>
              <Card title="Month-over-month growth" subtitle="Blue = growth · red = decline">
                <Bars data={m.filter((r) => r.revenue_mom_growth_pct != null)} x="year_month" y="revenue_mom_growth_pct" name="MoM growth"
                      yFormat={(v) => `${v.toFixed(0)}%`} colorFn={(r) => ((r.revenue_mom_growth_pct as number) >= 0 ? SERIES[0] : NEG)} />
              </Card>
            </div>
          )}
        </Async>

        <Async state={monthly}>
          {(m) => (
            <Card title="Monthly detail">
              <Table rows={[...m].reverse()} maxHeight={360} columns={[
                { key: "year_month", header: "Month", render: (r) => <>{r.year_month}{!r.is_complete_month && <span className="ml-1 text-xs text-ink-3">(partial)</span>}</> },
                { key: "revenue", header: "Revenue", align: "right", render: (r) => brl(r.revenue) },
                { key: "orders", header: "Orders", align: "right", render: (r) => num(r.orders) },
                { key: "avg_order_value", header: "AOV", align: "right", render: (r) => brl(r.avg_order_value) },
                { key: "new_customers", header: "New cust.", align: "right", render: (r) => num(r.new_customers) },
                { key: "returning_customers", header: "Returning", align: "right", render: (r) => num(r.returning_customers) },
                { key: "revenue_mom_growth_pct", header: "MoM", align: "right", render: (r) => pct(r.revenue_mom_growth_pct) },
                { key: "revenue_yoy_growth_pct", header: "YoY", align: "right", render: (r) => pct(r.revenue_yoy_growth_pct) },
              ]} />
            </Card>
          )}
        </Async>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Revenue by state" subtitle="Top 15 states · label = share of revenue">
            <Async state={regions}>
              {(r) => <HBars items={r.slice(0, 15).map((s) => ({ label: s.state_name, value: s.revenue, note: pct(s.revenue_share_pct) }))} format={(v) => brl(v, true)} />}
            </Async>
          </Card>
          <Card title="Delivery & satisfaction by state" subtitle="Slow, late deliveries go with lower reviews">
            <Async state={regions}>
              {(r) => (
                <Table rows={[...r].sort((a, b) => b.late_pct - a.late_pct)} maxHeight={420} columns={[
                  { key: "state_name", header: "State" },
                  { key: "region_name", header: "Region" },
                  { key: "avg_delivery_days", header: "Days", align: "right", render: (s) => num(s.avg_delivery_days, 1) },
                  { key: "late_pct", header: "Late", align: "right", render: (s) => <span className={s.late_pct > 12 ? "font-medium text-bad" : ""}>{pct(s.late_pct)}</span> },
                  { key: "avg_review_score", header: "Review", align: "right", render: (s) => num(s.avg_review_score, 2) },
                ]} />
              )}
            </Async>
          </Card>
        </div>

        <Card title="When do customers buy?" subtitle="Orders by weekday and hour of day (darker = more orders)">
          <Async state={wh}>
            {(rows) => {
              const map = new Map(rows.map((r) => [`${r.day_name}|${r.hour}`, r.orders]));
              return <Heatmap rows={DAYS} cols={Array.from({ length: 24 }, (_, i) => i)} value={(r, c) => map.get(`${r}|${c}`) ?? 0} format={(v) => num(v)} />;
            }}
          </Async>
        </Card>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="Holidays & events" subtitle="Revenue vs an average day">
            <Async state={holidays}>
              {(h) => (
                <Table rows={h} maxHeight={360} columns={[
                  { key: "date", header: "Date" },
                  { key: "holiday_name", header: "Event" },
                  { key: "orders", header: "Orders", align: "right", render: (r) => num(r.orders) },
                  { key: "revenue_vs_avg_day", header: "× avg day", align: "right", render: (r) => <span className={r.revenue_vs_avg_day > 2 ? "font-semibold text-brand-dark" : ""}>{num(r.revenue_vs_avg_day, 2)}×</span> },
                ]} />
              )}
            </Async>
          </Card>
          <Card title="Payment methods">
            <Async state={payments}>
              {(p) => (
                <Table rows={p} columns={[
                  { key: "payment_type", header: "Method", className: "whitespace-nowrap", render: (r) => label(r.payment_type) },
                  { key: "orders", header: "Orders", align: "right", render: (r) => num(r.orders) },
                  { key: "value_share_pct", header: "Share", align: "right", render: (r) => pct(r.value_share_pct) },
                  { key: "avg_payment", header: "Avg payment", align: "right", render: (r) => brl(r.avg_payment) },
                  { key: "avg_installments", header: "Instal.", align: "right", render: (r) => num(r.avg_installments, 1) },
                ]} />
              )}
            </Async>
          </Card>
        </div>

        <Card title="Delivery performance over time" subtitle="% of orders delivered after the promised date">
          <Async state={delivery}>
            {(d) => <TrendChart data={d} x="year_month" yFormat={(v) => `${v.toFixed(0)}%`} series={[{ key: "late_pct", name: "Late deliveries %", color: NEG }]} height={240} />}
          </Async>
        </Card>
      </div>
    </>
  );
}
