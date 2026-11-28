"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Search } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import RecommendationList from "@/components/RecommendationList";
import { Async, Badge, Card, Kpi, Loading, Note, PageHeader, RiskBadge, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, date, label, num, pct, ratio } from "@/lib/format";

export default function Page() {
  return (
    <Suspense fallback={<Loading />}>
      <Customer360 />
    </Suspense>
  );
}

function Customer360() {
  const params = useSearchParams();
  const router = useRouter();
  const key = params.get("key");
  const [q, setQ] = useState(key ?? "");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim().toLowerCase()), 250);
    return () => clearTimeout(t);
  }, [q]);
  const search = useApi<any[]>(debounced.length >= 3 && debounced !== key ? `/customers/search?q=${encodeURIComponent(debounced)}` : null);
  const examples = useApi<any[]>("/customers/examples");
  const open = (k: string) => { setQ(k); router.push(`/customer-360?key=${k}`); };

  return (
    <>
      <PageHeader title="Customer 360" subtitle="Everything about one customer: value, segment, lifetime value, churn risk with reasons, orders and reviews." />
      <Card>
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-3" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type the first characters of a customer ID (e.g. 0a0a9)…"
                 className="w-full rounded-lg border border-line bg-surface py-2 pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40" />
        </div>
        {search.data && search.data.length > 0 && (
          <div className="mt-3">
            <Table rows={search.data} onRowClick={(r) => open(r.customer_key)} columns={[
              { key: "customer_key", header: "Customer", className: "font-mono text-xs" },
              { key: "state_code", header: "State" },
              { key: "orders", header: "Orders", align: "right" },
              { key: "monetary", header: "Spent", align: "right", render: (r) => brl(r.monetary) },
              { key: "segment", header: "Segment" },
            ]} />
          </div>
        )}
        {search.data && search.data.length === 0 && <p className="mt-3 text-sm text-ink-3">No customer IDs start with “{debounced}”.</p>}
        {!key && examples.data && (
          <div className="mt-4">
            <div className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-2">Try one of these</div>
            <div className="flex flex-wrap gap-2">
              {examples.data.map((e) => (
                <button key={e.customer_key + e.why} onClick={() => open(e.customer_key)}
                        className="rounded-lg border border-line px-3 py-1.5 text-left text-xs hover:border-brand hover:bg-brand-soft">
                  <div className="font-medium text-ink">{e.why}</div>
                  <div className="font-mono text-ink-3">{e.customer_key.slice(0, 12)}… · {brl(e.monetary)}</div>
                </button>
              ))}
            </div>
          </div>
        )}
      </Card>
      {key && <Profile customerKey={key} />}
    </>
  );
}

function Recs({ customerKey }: { customerKey: string }) {
  const r = useApi<any>(`/recommendations/customer/${customerKey}`);
  return <Async state={r}>{(d) => <RecommendationList recs={d.recommendations} />}</Async>;
}

function Profile({ customerKey }: { customerKey: string }) {
  const s = useApi<any>(`/customers/${customerKey}`);
  return (
    <div className="mt-6">
      <Async state={s}>
        {({ profile: p, orders, reviews }) => (
          <div className="space-y-6">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm text-ink-2">{p.customer_key}</span>
              <Badge tone="brand">{p.segment}</Badge>
              {p.cluster_name && <Badge>{p.cluster_name}</Badge>}
              {p.clv_tier && <Badge tone="good">{p.clv_tier} CLV</Badge>}
              {p.risk_band && <RiskBadge band={p.risk_band} />}
              <span className="text-sm text-ink-2">{label(p.city)}, {p.state_code} · {p.region_name}</span>
            </div>

            <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-6">
              <Kpi label="Total spent" value={brl(p.monetary)} hint={`${p.orders} order${p.orders > 1 ? "s" : ""}`} />
              <Kpi label="Last order" value={`${num(p.recency_days)} days`} hint={date(p.last_order_ts)} />
              <Kpi label="Avg review" value={p.avg_review_score != null ? `${num(p.avg_review_score, 1)} ★` : "—"} hint={p.late_orders ? `${p.late_orders} late order(s)` : "no late orders"} tone={p.late_orders ? "bad" : undefined} />
              <Kpi label="CLV next 12 mo" value={brl(p.clv_12m)} hint={`${num(p.expected_purchases_12m, 2)} expected purchases`} />
              <Kpi label="Buy again (6 mo)" value={ratio(p.repurchase_probability, 1)} hint={`more likely than ${pct(100 * (p.propensity_percentile ?? 0), 0)} of customers`} />
              <Kpi label="RFM score" value={`${p.r_score}-${p.f_score}-${p.m_score}`} hint="Recency-Frequency-Money (5 = best)" />
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Why might this customer churn?" subtitle="Top 3 model reasons (feature contributions, not proven causes)">
                <ul className="space-y-2 text-sm">
                  {[p.reason_1, p.reason_2, p.reason_3].filter(Boolean).map((r: string) => (
                    <li key={r} className="flex items-start gap-2"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-bad" />{r}</li>
                  ))}
                </ul>
                <div className="mt-4"><Note>Next best action: <b>{p.churn_action}</b></Note></div>
              </Card>
              <Card title="Profile">
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  <dt className="text-ink-2">First order</dt><dd>{date(p.first_order_ts)}</dd>
                  <dt className="text-ink-2">Average order</dt><dd>{brl(p.avg_order_value)}</dd>
                  <dt className="text-ink-2">Favourite category</dt><dd>{label(p.favourite_category)}</dd>
                  <dt className="text-ink-2">Main payment</dt><dd>{label(p.main_payment_type)} · {num(p.avg_installments, 1)} instalments</dd>
                  <dt className="text-ink-2">Avg delivery</dt><dd>{num(p.avg_delivery_days, 1)} days</dd>
                  <dt className="text-ink-2">Segment action</dt><dd className="text-ink-2">{p.segment_action}</dd>
                  <dt className="text-ink-2">Cluster action</dt><dd className="text-ink-2">{p.cluster_action ?? "—"}</dd>
                </dl>
              </Card>
            </div>

            <Card title="Orders">
              <Table rows={orders} columns={[
                { key: "purchase_ts", header: "Date", render: (r) => date(r.purchase_ts) },
                { key: "order_status", header: "Status" },
                { key: "categories", header: "Categories", render: (r) => label(r.categories) },
                { key: "items_count", header: "Items", align: "right" },
                { key: "order_value", header: "Value", align: "right", render: (r) => brl(r.order_value) },
                { key: "delivery_days", header: "Delivery", align: "right", render: (r) => (r.delivery_days != null ? `${num(r.delivery_days, 0)} d` : "—") },
                { key: "is_late", header: "On time?", render: (r) => (r.is_late == null ? "—" : r.is_late ? <Badge tone="bad">late {num(r.delay_days, 0)} d</Badge> : <Badge tone="good">on time</Badge>) },
                { key: "review_score", header: "Review", align: "right", render: (r) => (r.review_score ? `${r.review_score} ★` : "—") },
              ]} />
            </Card>

            {reviews.length > 0 && (
              <Card title="Reviews">
                <div className="space-y-3">
                  {reviews.map((r: any, i: number) => (
                    <div key={i} className="rounded-lg border border-line p-3 text-sm">
                      <div className="mb-1 flex flex-wrap items-center gap-2">
                        <span className="font-medium">{r.review_score} ★</span>
                        {r.sentiment && <Badge tone={r.sentiment === "negative" ? "bad" : r.sentiment === "positive" ? "good" : "neutral"}>{r.sentiment}</Badge>}
                        {r.topic && <Badge>{r.topic}</Badge>}
                        {r.mismatch && <Badge tone="warn">text ≠ stars</Badge>}
                        <span className="text-xs text-ink-3">{date(r.created_ts)}</span>
                      </div>
                      <p className="text-ink-2">{[r.comment_title, r.comment_message].filter(Boolean).join(" — ") || <i>No comment</i>}</p>
                    </div>
                  ))}
                </div>
              </Card>
            )}

            <Card title="Recommended products" subtitle="Top 10 for this customer, with the reason for each">
              <Recs customerKey={p.customer_key} />
            </Card>
          </div>
        )}
      </Async>
    </div>
  );
}
