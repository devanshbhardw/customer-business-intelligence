"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useMemo, useState } from "react";
import { TrendChart } from "@/components/charts";
import { Async, Card, Note, PageHeader, Select, SyntheticBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num, pct } from "@/lib/format";

const SORTS = [
  { value: "revenue", label: "Revenue" }, { value: "profit", label: "Gross profit" }, { value: "units", label: "Units sold" },
  { value: "review", label: "Review score" }, { value: "returns", label: "Return rate" },
];

export default function Products() {
  const cats = useApi<any[]>("/products/categories");
  const pareto = useApi<any>("/products/pareto");
  const [sort, setSort] = useState("revenue");
  const [order, setOrder] = useState("desc");
  const [category, setCategory] = useState("");
  const [catSort, setCatSort] = useState<{ key: string; desc: boolean }>({ key: "revenue", desc: true });
  const top = useApi<any[]>(`/products/top?sort=${sort}&order=${order}&limit=25${category ? `&category=${category}` : ""}`);

  const sortedCats = useMemo(() => {
    if (!cats.data) return [];
    return [...cats.data].sort((a, b) => ((a[catSort.key] ?? -1e18) - (b[catSort.key] ?? -1e18)) * (catSort.desc ? -1 : 1));
  }, [cats.data, catSort]);

  return (
    <>
      <PageHeader title="Products" subtitle="Most and least profitable products and categories. Margin and returns use synthetic cost/return data." />
      <div className="space-y-6">
        <Card title="Category performance" subtitle="Highest first for the chosen measure"
              right={<Select label="Sort by" value={catSort.key} onChange={(k) => setCatSort({ key: k, desc: true })}
                             options={[{ value: "revenue", label: "Revenue" }, { value: "gross_profit", label: "Profit" }, { value: "margin_pct", label: "Margin" },
                                       { value: "avg_review_score", label: "Review" }, { value: "return_rate_pct", label: "Returns" }, { value: "units_sold", label: "Units" }]} />}>
          <Async state={cats}>
            {() => (
              <Table rows={sortedCats} maxHeight={440} columns={[
                { key: "category", header: "Category", render: (r) => label(r.category) },
                { key: "products", header: "Products", align: "right", render: (r) => num(r.products) },
                { key: "units_sold", header: "Units", align: "right", render: (r) => num(r.units_sold) },
                { key: "revenue", header: "Revenue", align: "right", render: (r) => brl(r.revenue) },
                { key: "revenue_share_pct", header: "Share", align: "right", render: (r) => pct(r.revenue_share_pct) },
                { key: "gross_profit", header: "Profit*", align: "right", render: (r) => brl(r.gross_profit) },
                { key: "margin_pct", header: "Margin*", align: "right", render: (r) => pct(r.margin_pct) },
                { key: "avg_review_score", header: "Review", align: "right", render: (r) => <span className={r.avg_review_score < 3.9 ? "text-bad" : ""}>{num(r.avg_review_score, 2)}</span> },
                { key: "return_rate_pct", header: "Returns*", align: "right", render: (r) => pct(r.return_rate_pct) },
              ]} />
            )}
          </Async>
          <div className="mt-2 flex items-center gap-2 text-xs text-ink-3">* <SyntheticBadge /> cost ratios and returns are generated</div>
        </Card>

        <Card title="Products" subtitle="Products with at least 5 units sold"
              right={
                <div className="flex flex-wrap gap-3">
                  <Select label="Sort" value={sort} onChange={setSort} options={SORTS} />
                  <Select value={order} onChange={setOrder} options={[{ value: "desc", label: "Highest first" }, { value: "asc", label: "Lowest first" }]} />
                  <Select label="Category" value={category} onChange={setCategory}
                          options={[{ value: "", label: "All" }, ...(cats.data ?? []).map((c) => ({ value: c.category, label: label(c.category) }))]} />
                </div>
              }>
          <Async state={top}>
            {(rows) => (
              <Table rows={rows} maxHeight={520} columns={[
                { key: "product_name", header: "Product" },
                { key: "category", header: "Category", render: (r) => label(r.category) },
                { key: "units_sold", header: "Units", align: "right", render: (r) => num(r.units_sold) },
                { key: "revenue", header: "Revenue", align: "right", render: (r) => brl(r.revenue) },
                { key: "gross_profit", header: "Profit*", align: "right", render: (r) => brl(r.gross_profit) },
                { key: "avg_review_score", header: "Review", align: "right", render: (r) => num(r.avg_review_score, 2) },
                { key: "return_rate_pct", header: "Returns*", align: "right", render: (r) => pct(r.return_rate_pct) },
              ]} />
            )}
          </Async>
        </Card>

        <Card title="Revenue concentration (Pareto)" subtitle="What share of products earns what share of revenue">
          <Async state={pareto}>
            {(p) => (
              <>
                <Note>
                  <b>{num(p.products_for_80pct)}</b> of {num(p.products)} products (<b>{pct((100 * p.products_for_80pct) / p.products)}</b>) generate 80% of revenue —
                  focus stock, photos and seller quality on these.
                </Note>
                <div className="mt-4">
                  <TrendChart data={p.curve} x="pct_products" yFormat={(v) => `${v.toFixed(0)}%`} series={[{ key: "pct_revenue", name: "% of revenue" }]} height={260} />
                </div>
                <div className="text-center text-xs text-ink-3">% of products (sorted by revenue)</div>
              </>
            )}
          </Async>
        </Card>
      </div>
    </>
  );
}
