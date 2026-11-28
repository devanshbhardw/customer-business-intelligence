"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Gift, ShoppingBag } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { DataTable, Modal, NotesLine } from "@/components/DataTable";
import { Async, Badge, Card, Note, PageHeader, SyntheticBadge } from "@/components/ui";
import { useApi } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { brl, date, label, num, shortKey } from "@/lib/format";

const TIER_TONE: Record<string, "brand" | "good" | "neutral" | "warn"> = { Platinum: "brand", Gold: "warn", Silver: "neutral", Bronze: "neutral" };

function Recommendations({ customer, onClose }: { customer: any; onClose: () => void }) {
  const s = useApi<any>(`/data/customers/${customer.customer_key}/recommendations`);
  return (
    <Modal title={`Recommended for ${customer.full_name}`} subtitle="3 products based on the customer's last purchase" onClose={onClose}>
      <Async state={s}>
        {(d) => (
          <div className="space-y-4">
            <div className="flex items-center gap-3 rounded-lg border border-line bg-surface p-3">
              <ShoppingBag className="h-5 w-5 shrink-0 text-ink-2" />
              <div className="min-w-0 text-sm">
                <div className="text-xs uppercase tracking-wide text-ink-3">Last purchase · {date(d.last_purchase.purchased_on)}</div>
                <div className="font-medium">{d.last_purchase.product_name} <span className="text-ink-2">({d.last_purchase.sku})</span></div>
                <div className="text-xs text-ink-2">{label(d.last_purchase.category)} · {brl(d.last_purchase.price)}</div>
              </div>
            </div>
            {d.recommendations.length === 0 && <Note>No recommendations for this customer yet.</Note>}
            <ol className="space-y-2">
              {d.recommendations.map((r: any, i: number) => (
                <li key={r.product_id} className="flex items-start gap-3 rounded-lg border border-line p-3">
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-soft text-sm font-semibold text-brand-dark">{i + 1}</div>
                  <div className="min-w-0 flex-1 text-sm">
                    <div className="font-medium">{r.product_name} <span className="text-ink-2">({r.sku})</span></div>
                    <div className="text-xs text-ink-2">{label(r.category)} · {brl(r.price)} · {r.salable_qty > 0 ? `${num(r.salable_qty)} in stock` : "out of stock"}</div>
                    <div className="mt-1 text-xs text-ink-3">{r.reason}</div>
                  </div>
                  {r.source === "last_purchase" ? <Badge tone="brand">Because you bought</Badge> : <Badge>{label(r.source)}</Badge>}
                </li>
              ))}
            </ol>
            <Link href={`/customer-360?key=${customer.customer_key}`} className="inline-block text-sm text-brand hover:underline">
              Open full Customer 360 →
            </Link>
          </div>
        )}
      </Async>
    </Modal>
  );
}

export default function Customers() {
  const { can } = useAuth();
  const [selected, setSelected] = useState<any>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const onNotes = useCallback((n: string[]) => setNotes(n), []);
  return (
    <>
      <PageHeader title="Customers" subtitle="Every customer with contact details, lifetime revenue and predicted CLV. Click Recommend to see 3 products based on their last purchase.">
        <SyntheticBadge />
      </PageHeader>
      {!can("view_customer_pii") && <div className="mb-4"><Note>Your role sees masked e-mail, phone and surname. Ask an admin for the Manager role if you need full contact details.</Note></div>}
      <Card>
        <DataTable endpoint="/data/customers" defaultSort="revenue" searchPlaceholder="Search name, e-mail or customer ID…" onNotes={onNotes}
          columns={[
            { key: "full_name", header: "Name", sortKey: "name", render: (r) => (
              <div><div className="font-medium">{r.full_name}</div><div className="text-xs text-ink-3">{shortKey(r.customer_key)}</div></div>) },
            { key: "first_name", header: "First name" },
            { key: "last_name", header: "Last name" },
            { key: "email", header: "E-mail", className: "text-xs" },
            { key: "phone", header: "Phone", className: "whitespace-nowrap text-xs" },
            { key: "state_code", header: "City / State", sortKey: "state", render: (r) => <span className="text-xs">{r.city} / {r.state_code}</span> },
            { key: "orders", header: "Orders", align: "right", sortKey: "orders", render: (r) => num(r.orders) },
            { key: "revenue", header: "Revenue", align: "right", sortKey: "revenue", render: (r) => brl(r.revenue) },
            { key: "clv_12m", header: "CLV (12m)", align: "right", sortKey: "clv", render: (r) => (
              <div>{brl(r.clv_12m)}{r.clv_tier && <div><Badge tone={TIER_TONE[r.clv_tier]}>{r.clv_tier}</Badge></div>}</div>) },
            { key: "last_order", header: "Last order", sortKey: "last_order", render: (r) => <span className="whitespace-nowrap text-xs">{date(r.last_order)}</span> },
            { key: "rec", header: "", render: (r) => (
              <button onClick={() => setSelected(r)} className="flex items-center gap-1 whitespace-nowrap rounded-md border border-brand/40 px-2 py-1 text-xs font-medium text-brand hover:bg-brand-soft">
                <Gift className="h-3.5 w-3.5" /> Recommend
              </button>) },
          ]} />
        <NotesLine notes={notes} />
      </Card>
      {selected && <Recommendations customer={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
