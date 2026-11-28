"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { FileText, Printer } from "lucide-react";
import { useCallback, useState } from "react";
import { DataTable, Modal, NotesLine } from "@/components/DataTable";
import { Async, Badge, Card, PageHeader, Select } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, date, label, num, shortKey } from "@/lib/format";

const STATUS_TONE: Record<string, "good" | "bad" | "warn" | "brand" | "neutral"> = {
  delivered: "good", shipped: "brand", canceled: "bad", unavailable: "bad", invoiced: "warn", processing: "warn",
};
const money2 = (v: number) => `R$ ${Number(v ?? 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function Invoice({ orderId, onClose }: { orderId: string; onClose: () => void }) {
  const s = useApi<any>(`/data/orders/${orderId}/invoice`);
  return (
    <Modal title="Invoice" subtitle={`Order ${orderId}`} onClose={onClose} wide
           actions={<button onClick={() => window.print()} className="flex items-center gap-1 rounded-md border border-line px-2 py-1 text-xs hover:bg-surface"><Printer className="h-3.5 w-3.5" /> Print</button>}>
      <Async state={s}>
        {(v) => (
          <div className="space-y-6 text-sm print:text-xs">
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line pb-4">
              <div>
                <div className="text-2xl font-semibold tracking-tight">INVOICE</div>
                <div className="font-mono text-ink-2">{v.invoice_number}</div>
                <div className="mt-2 text-ink-2">Order date: {date(v.purchase_ts)}</div>
                <div className="text-ink-2">Status: <Badge tone={STATUS_TONE[v.status] ?? "neutral"}>{v.status}</Badge></div>
              </div>
              <div className="text-right">
                <div className="font-semibold">Olist Marketplace (demo)</div>
                <div className="text-ink-2">Order ID</div>
                <div className="font-mono text-xs">{v.order_id}</div>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Bill to</div>
                <div className="font-medium">{v.customer_name}</div>
                <div className="text-ink-2">{v.email}</div>
                <div className="text-ink-2">{v.phone}</div>
                <div className="text-ink-2">{v.city} / {v.state_code} · ZIP {v.zip_code_prefix}-xxx</div>
                <div className="mt-1 font-mono text-xs text-ink-3">Customer {v.customer_key}</div>
              </div>
              <div className="sm:text-right">
                <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Delivery</div>
                <div className="text-ink-2">Estimated: {date(v.estimated_delivery_date)}</div>
                <div className="text-ink-2">Delivered: {date(v.delivered_customer_ts)}</div>
              </div>
            </div>

            <table className="w-full">
              <thead>
                <tr className="border-b border-line text-left text-xs uppercase tracking-wide text-ink-2">
                  <th className="py-2">SKU</th><th className="py-2">Product</th><th className="py-2 text-right">Qty</th>
                  <th className="py-2 text-right">Unit price</th><th className="py-2 text-right">Freight</th><th className="py-2 text-right">Amount</th>
                </tr>
              </thead>
              <tbody>
                {v.lines.length === 0 && <tr><td colSpan={6} className="py-4 text-center text-ink-3">No items (order was not fulfilled)</td></tr>}
                {v.lines.map((l: any) => (
                  <tr key={l.sku} className="border-b border-line/60">
                    <td className="py-2 font-mono text-xs">{l.sku}</td>
                    <td className="py-2"><div>{l.product_name}</div><div className="text-xs text-ink-3">{label(l.category)} · seller {l.seller}</div></td>
                    <td className="py-2 text-right tabular-nums">{num(l.quantity)}</td>
                    <td className="py-2 text-right tabular-nums">{money2(l.unit_price)}</td>
                    <td className="py-2 text-right tabular-nums">{money2(l.freight)}</td>
                    <td className="py-2 text-right tabular-nums">{money2(l.line_total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="flex flex-wrap justify-between gap-6">
              <div className="min-w-[220px]">
                <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-3">Payments</div>
                {v.payments.map((p: any) => (
                  <div key={p.seq} className="flex justify-between gap-6 text-ink-2">
                    <span>{label(p.method)}{p.installments > 1 ? ` · ${p.installments} instalments` : ""}</span>
                    <span className="tabular-nums">{money2(p.amount)}</span>
                  </div>
                ))}
              </div>
              <div className="ml-auto w-full max-w-xs space-y-1">
                <Row label="Subtotal (items)" value={money2(v.subtotal)} />
                <Row label="Freight" value={money2(v.freight)} />
                <Row label="Discount (voucher)" value={`− ${money2(v.discount)}`} />
                <div className="flex justify-between border-t border-line pt-2 text-base font-semibold">
                  <span>Total</span><span className="tabular-nums">{money2(v.total)}</span>
                </div>
                <Row label="Paid with other methods" value={money2(v.paid - v.discount)} />
                <Row label={`incl. tax, est. ICMS ${Math.round(v.tax_rate * 100)}%`} value={money2(v.tax_estimated)} muted />
              </div>
            </div>
            <NotesLine notes={v.notes ?? []} />
          </div>
        )}
      </Async>
    </Modal>
  );
}

function Row({ label: l, value, muted }: { label: string; value: string; muted?: boolean }) {
  return <div className={`flex justify-between ${muted ? "text-xs text-ink-3" : "text-ink-2"}`}><span>{l}</span><span className="tabular-nums">{value}</span></div>;
}

export default function Orders() {
  const [status, setStatus] = useState("all");
  const [invoice, setInvoice] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const onNotes = useCallback((n: string[]) => setNotes(n), []);
  return (
    <>
      <PageHeader title="Orders" subtitle="All orders with customer, product SKUs, quantity, amount, tax and discount. Click View for the invoice." />
      <Card>
        <DataTable endpoint="/data/orders" defaultSort="date" searchPlaceholder="Search order ID, customer ID or customer name…" onNotes={onNotes}
          params={{ status }}
          toolbar={<Select label="Status" value={status} onChange={setStatus} options={
            ["all", "delivered", "shipped", "invoiced", "processing", "canceled", "unavailable", "approved", "created"].map((s) => ({ value: s, label: s === "all" ? "All" : label(s) }))} />}
          columns={[
            { key: "order_id", header: "Order ID", render: (r) => <span className="font-mono text-xs">{shortKey(r.order_id)}</span> },
            { key: "purchase_ts", header: "Date", sortKey: "date", render: (r) => <span className="whitespace-nowrap text-xs">{date(r.purchase_ts)}</span> },
            { key: "customer", header: "Customer", render: (r) => <div><div className="text-sm">{r.customer_name}</div><div className="font-mono text-xs text-ink-3">{shortKey(r.customer_key)}</div></div> },
            { key: "skus", header: "Product SKU", render: (r) => <span className="font-mono text-xs">{r.skus ?? "—"}</span> },
            { key: "quantity", header: "Qty", align: "right", sortKey: "items", render: (r) => num(r.quantity) },
            { key: "amount", header: "Amount", align: "right", sortKey: "amount", render: (r) => brl(r.amount) },
            { key: "tax", header: "Tax (est.)", align: "right", sortKey: "tax", render: (r) => brl(r.tax) },
            { key: "discount", header: "Discount", align: "right", sortKey: "discount", render: (r) => (r.discount > 0 ? <span className="text-good">−{brl(r.discount)}</span> : "—") },
            { key: "status", header: "Status", sortKey: "status", render: (r) => <Badge tone={STATUS_TONE[r.status] ?? "neutral"}>{r.status}</Badge> },
            { key: "view", header: "", render: (r) => (
              <button onClick={() => setInvoice(r.order_id)} className="flex items-center gap-1 whitespace-nowrap rounded-md border border-line px-2 py-1 text-xs font-medium hover:bg-surface">
                <FileText className="h-3.5 w-3.5" /> View
              </button>) },
          ]} />
        <NotesLine notes={notes} />
      </Card>
      {invoice && <Invoice orderId={invoice} onClose={() => setInvoice(null)} />}
    </>
  );
}
