"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
/** Product table columns + the product "View" dialog, shared by the Products and Categories pages. */
import { Eye } from "lucide-react";
import { Field, Modal, NotesLine } from "@/components/DataTable";
import { Async, Badge } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, date, label, num, pct } from "@/lib/format";

export function StockBadge({ qty }: { qty: number }) {
  if (qty <= 0) return <Badge tone="bad">out of stock</Badge>;
  if (qty < 5) return <Badge tone="warn">{num(qty)} left</Badge>;
  return <span className="tabular-nums">{num(qty)}</span>;
}

export const PRODUCT_COLUMNS = (onView: (r: any) => void) => [
  { key: "sku", header: "SKU", sortKey: "sku", render: (r: any) => <span className="whitespace-nowrap font-mono text-xs">{r.sku}</span> },
  { key: "product_name", header: "Product", sortKey: "name", render: (r: any) => <span className="font-medium">{r.product_name}</span> },
  { key: "category", header: "Category", sortKey: "category", render: (r: any) => <span className="text-xs">{label(r.category)}</span> },
  { key: "price", header: "Price", align: "right" as const, sortKey: "price", render: (r: any) => brl(r.price) },
  { key: "units_sold", header: "Qty sold", align: "right" as const, sortKey: "units_sold", render: (r: any) => num(r.units_sold) },
  { key: "salable_qty", header: "Salable qty", align: "right" as const, sortKey: "salable", render: (r: any) => <StockBadge qty={r.salable_qty} /> },
  { key: "total_qty", header: "Overall qty", align: "right" as const, sortKey: "total", render: (r: any) => num(r.total_qty) },
  { key: "revenue", header: "Revenue", align: "right" as const, sortKey: "revenue", render: (r: any) => brl(r.revenue) },
  { key: "view", header: "", render: (r: any) => (
    <button onClick={() => onView(r)} className="flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs font-medium hover:bg-surface">
      <Eye className="h-3.5 w-3.5" /> View
    </button>) },
];

export function ProductModal({ productId, onClose }: { productId: string; onClose: () => void }) {
  const s = useApi<any>(`/data/products/${productId}`);
  return (
    <Modal title={s.data?.product_name ?? "Product"} subtitle={s.data ? `SKU ${s.data.sku} · ${label(s.data.category)}` : undefined} onClose={onClose} wide>
      <Async state={s}>
        {(p) => (
          <div className="space-y-5">
            <Section title="Identity">
              <Field label="SKU" value={<span className="font-mono">{p.sku}</span>} />
              <Field label="Product ID" value={<span className="font-mono text-xs">{p.product_id}</span>} />
              <Field label="Category" value={label(p.category)} />
              <Field label="Category (Portuguese)" value={label(p.category_pt)} />
            </Section>
            <Section title="Stock & price">
              <Field label="Quantity sold" value={num(p.units_sold)} />
              <Field label="Salable quantity (synthetic)" value={<StockBadge qty={p.salable_qty} />} />
              <Field label="Overall quantity" value={num(p.total_qty)} />
              <Field label="Median price" value={brl(p.median_price)} />
              <Field label="Last price" value={brl(p.last_price)} />
              <Field label="Price range" value={`${brl(p.min_price)} – ${brl(p.max_price)}`} />
            </Section>
            <Section title="Performance">
              <Field label="Revenue" value={brl(p.revenue)} />
              <Field label="Revenue rank" value={p.revenue_rank ? `#${num(p.revenue_rank)}` : "—"} />
              <Field label="Orders / customers" value={`${num(p.orders)} / ${num(p.customers)}`} />
              <Field label="Avg review" value={p.avg_review_score ? `${p.avg_review_score.toFixed(2)}★ (${num(p.reviews)} reviews)` : "—"} />
              <Field label="Margin (synthetic cost)" value={pct(p.margin_pct)} />
              <Field label="Returns (synthetic)" value={`${num(p.returns)} (${pct(p.return_rate_pct)})`} />
              <Field label="First sold" value={date(p.first_sold)} />
              <Field label="Last sold" value={date(p.last_sold)} />
            </Section>
            <Section title="Physical & listing details">
              <Field label="Weight" value={p.weight_g ? `${num(p.weight_g)} g` : "—"} />
              <Field label="Size (L × W × H)" value={p.length_cm ? `${num(p.length_cm)} × ${num(p.width_cm)} × ${num(p.height_cm)} cm` : "—"} />
              <Field label="Photos" value={num(p.photos_qty)} />
              <Field label="Description length" value={p.description_length ? `${num(p.description_length)} characters` : "—"} />
              <Field label="Sellers" value={num(p.sellers)} />
              <Field label="Cost ratio (synthetic)" value={p.cost_ratio ? `${(p.cost_ratio * 100).toFixed(0)}%` : "—"} />
            </Section>
            {p.top_sellers?.length > 0 && (
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-2">Top sellers</h3>
                <ul className="space-y-1 text-sm">
                  {p.top_sellers.map((s: any) => (
                    <li key={s.seller_id} className="flex justify-between gap-2"><span className="truncate font-mono text-xs">{s.seller_id.slice(0, 12)}… · {s.city} / {s.state_code}</span><span className="tabular-nums">{num(s.units)} units</span></li>
                  ))}
                </ul>
              </div>
            )}
            <NotesLine notes={p.notes ?? []} />
          </div>
        )}
      </Async>
    </Modal>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-2">{title}</h3>
      <div className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-4">{children}</div>
    </div>
  );
}
