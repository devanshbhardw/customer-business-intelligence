"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useState } from "react";
import { ForecastChart } from "@/components/charts";
import { Async, Badge, Card, Note, PageHeader, Select, Table, Tabs } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num, pct } from "@/lib/format";

export default function Forecasts() {
  const [metric, setMetric] = useState("revenue");
  const sales = useApi<any>(`/forecast/sales?metric=${metric}`);
  const demand = useApi<any>("/forecast/demand");
  const [cat, setCat] = useState("health_beauty");
  const catSeries = useApi<any[]>(`/forecast/demand/${cat}`);
  const fmt = (v: number) => (metric === "revenue" ? brl(v, true) : num(v));

  return (
    <>
      <PageHeader title="Forecasts" subtitle="What will sales look like next month? Which products will be in demand? Models were chosen by back-testing on past months.">
        <Tabs value={metric} onChange={setMetric} tabs={[{ value: "revenue", label: "Revenue" }, { value: "orders", label: "Orders" }]} />
      </PageHeader>
      <div className="space-y-6">
        <Async state={sales}>
          {(s) => {
            // weekly; drop the partial weeks around the data cut-off
            const weekly = s.weekly.filter((w: any) => !(w.week >= "2018-08-20" && w.week < "2018-09-03" && w.actual == null && w.forecast == null))
              .map((w: any) => ({ ...w, actual: w.week >= "2018-08-20" ? null : w.actual, week: w.week.slice(0, 10) }));
            return (
              <>
                <Card title={`Weekly ${metric}: actual and forecast to end of November 2018`}
                      subtitle={`Model: ${s.monthly[0]?.model} · shaded = 90% range from back-test errors · data complete until ${s.data_complete_until}`}>
                  <ForecastChart data={weekly} x="week" yFormat={fmt} />
                </Card>
                <div className="grid gap-6 lg:grid-cols-5">
                  <Card title="Monthly forecast" className="lg:col-span-3">
                    <Table rows={s.monthly} columns={[
                      { key: "month", header: "Month", className: "whitespace-nowrap font-medium" },
                      { key: "forecast", header: "Forecast", align: "right", render: (r) => fmt(r.forecast) },
                      { key: "lower", header: "90% range", align: "right", className: "whitespace-nowrap", render: (r) => `${fmt(r.lower)} – ${fmt(r.upper)}` },
                      { key: "yoy_growth_pct", header: "vs last year", align: "right", render: (r) => pct(r.yoy_growth_pct, 0) },
                      { key: "recent_runrate_scenario", header: "Run-rate scenario", align: "right", render: (r) => fmt(r.recent_runrate_scenario) },
                    ]} />
                    <div className="mt-3">
                      <Note>Two readings: the model expects a return to the 2018 average; the <b>run-rate scenario</b> assumes Aug 2018's ~30% jump continues.
                        Plan on the forecast, keep the gap as upside / safety stock. November includes <b>Black Friday (23 Nov, ≈7× a normal day)</b>.</Note>
                    </div>
                  </Card>
                  <Card title="Back-test (5 past periods, 90 days each)" className="lg:col-span-2">
                    <Table rows={s.backtest} columns={[
                      { key: "model", header: "Model", render: (r) => <>{r.model} {r.model === s.monthly[0]?.model && <Badge tone="good">selected</Badge>}</> },
                      { key: "mape_weekly", header: "Weekly error", align: "right", render: (r) => pct(r.mape_weekly) },
                      { key: "total_error_pct", header: "Total error", align: "right", render: (r) => pct(r.total_error_pct) },
                    ]} />
                  </Card>
                </div>
              </>
            );
          }}
        </Async>

        <Async state={demand}>
          {(d) => (
            <>
              <Card title="Product demand by category (next 13 weeks)"
                    subtitle={`Model: ${d.backtest[0]?.model} (back-test error ${pct(d.backtest[0]?.wape)} — simpler models beat Holt and LightGBM on noisy weekly data)`}>
                <Table rows={d.summary} maxHeight={460} onRowClick={(r) => setCat(r.category)} columns={[
                  { key: "category", header: "Category", render: (r) => <span className={r.category === cat ? "font-semibold text-brand" : ""}>{label(r.category)}</span> },
                  { key: "last_13w_units", header: "Last 13 wks", align: "right", render: (r) => num(r.last_13w_units) },
                  { key: "next_13w_units_forecast", header: "Next 13 wks", align: "right", render: (r) => num(r.next_13w_units_forecast) },
                  { key: "change_pct", header: "Change", align: "right", render: (r) => pct(r.change_pct) },
                  { key: "trend", header: "Trend", render: (r) => <Badge tone={r.trend === "Rising" ? "good" : r.trend === "Falling" ? "bad" : "neutral"}>{r.trend}</Badge> },
                  { key: "black_friday_week_units", header: "Black Friday week", align: "right", render: (r) => num(r.black_friday_week_units) },
                  { key: "backtest_wape", header: "Reliability", align: "right",
                    render: (r) => <span className={r.backtest_wape > 45 ? "text-bad" : r.backtest_wape < 25 ? "text-good" : ""}>±{pct(r.backtest_wape, 0)}</span> },
                ]} />
                <p className="mt-2 text-xs text-ink-3">Click a category to see its weekly chart. Reliability = average back-test error; red = plan with extra safety stock.</p>
              </Card>
              <div className="grid gap-6 lg:grid-cols-5">
                <Card title={`Weekly units: ${label(cat)}`} className="lg:col-span-3"
                      right={<Select value={cat} onChange={setCat} options={d.summary.map((c: any) => ({ value: c.category, label: label(c.category) }))} />}>
                  <Async state={catSeries}>
                    {(rows) => (
                      <ForecastChart x="week" yFormat={(v) => num(v)} height={280}
                                     data={rows.map((r) => ({ week: r.week_start.slice(0, 10), actual: r.units_actual, forecast: r.units_forecast, lower: r.lower, upper: r.upper }))} />
                    )}
                  </Async>
                </Card>
                <Card title="Products likely to be in high demand" subtitle="Next 13 weeks (category forecast × product share)" className="lg:col-span-2">
                  <Table rows={d.products.slice(0, 12)} maxHeight={320} columns={[
                    { key: "product_name", header: "Product" },
                    { key: "last_13w_units", header: "Last 13w", align: "right", render: (r) => num(r.last_13w_units) },
                    { key: "next_13w_units_forecast", header: "Next 13w", align: "right", render: (r) => num(r.next_13w_units_forecast) },
                  ]} />
                </Card>
              </div>
            </>
          )}
        </Async>
      </div>
    </>
  );
}
