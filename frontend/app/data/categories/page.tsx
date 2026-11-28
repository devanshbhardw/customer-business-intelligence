"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Eye, Search } from "lucide-react";
import { useState } from "react";
import { DataTable, Modal, NotesLine } from "@/components/DataTable";
import { PRODUCT_COLUMNS, ProductModal } from "@/components/ProductViews";
import { Async, Card, PageHeader, SyntheticBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, label, num } from "@/lib/format";

type SortKey = "category" | "products" | "units_sold" | "revenue" | "avg_price";

export default function Categories() {
  const s = useApi<any>("/data/categories");
  const [filter, setFilter] = useState("");
  const [sort, setSort] = useState<SortKey>("revenue");
  const [open, setOpen] = useState<any>(null);
  const [product, setProduct] = useState<string | null>(null);

  return (
    <>
      <PageHeader title="Categories" subtitle="All product categories with their number of products. Click View to list the products in a category.">
        <SyntheticBadge />
      </PageHeader>
      <Card>
        <Async state={s}>
          {(d) => {
            const rows = d.rows
              .filter((r: any) => !filter || label(r.category).toLowerCase().includes(filter.toLowerCase()) || (r.category_pt ?? "").includes(filter.toLowerCase()))
              .sort((a: any, b: any) => (sort === "category" ? a.category.localeCompare(b.category) : (b[sort] ?? 0) - (a[sort] ?? 0)));
            return (
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="relative min-w-[220px] flex-1">
                    <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-ink-3" />
                    <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter categories…" maxLength={60}
                           className="w-full rounded-md border border-line bg-panel py-2 pl-8 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40" />
                  </div>
                  <label className="flex items-center gap-2 text-sm text-ink-2">Sort by
                    <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)} className="rounded-md border border-line bg-panel px-2 py-1.5 text-sm text-ink">
                      <option value="revenue">Revenue</option><option value="products">Number of products</option>
                      <option value="units_sold">Quantity sold</option><option value="avg_price">Average price</option><option value="category">Name</option>
                    </select>
                  </label>
                  <span className="text-sm text-ink-2">{num(rows.length)} categories</span>
                </div>
                <Table rows={rows} maxHeight={640} columns={[
                  { key: "category", header: "Category", render: (r) => <div><div className="font-medium">{label(r.category)}</div><div className="text-xs text-ink-3">{label(r.category_pt)}</div></div> },
                  { key: "products", header: "Products", align: "right", render: (r) => <span className="font-semibold">{num(r.products)}</span> },
                  { key: "units_sold", header: "Qty sold", align: "right", render: (r) => num(r.units_sold) },
                  { key: "salable_qty", header: "Salable qty", align: "right", render: (r) => num(r.salable_qty) },
                  { key: "out_of_stock", header: "Out of stock", align: "right", render: (r) => num(r.out_of_stock) },
                  { key: "avg_price", header: "Avg price", align: "right", render: (r) => brl(r.avg_price) },
                  { key: "revenue", header: "Revenue", align: "right", render: (r) => brl(r.revenue) },
                  { key: "avg_review", header: "Avg review", align: "right", render: (r) => (r.avg_review ? `${r.avg_review.toFixed(2)}★` : "—") },
                  { key: "view", header: "", render: (r) => (
                    <button onClick={() => setOpen(r)} className="flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs font-medium hover:bg-surface">
                      <Eye className="h-3.5 w-3.5" /> View
                    </button>) },
                ]} />
                <NotesLine notes={d.notes ?? []} />
              </div>
            );
          }}
        </Async>
      </Card>

      {open && !product && (
        <Modal title={label(open.category)} subtitle={`${num(open.products)} products in this category`} onClose={() => setOpen(null)} wide>
          <DataTable endpoint="/data/products" defaultSort="units_sold" params={{ category: open.category }}
                     searchPlaceholder="Search SKU or name in this category…"
                     columns={PRODUCT_COLUMNS((r) => setProduct(r.product_id)).filter((c) => c.key !== "category")} />
        </Modal>
      )}
      {product && <ProductModal productId={product} onClose={() => setProduct(null)} />}
    </>
  );
}
