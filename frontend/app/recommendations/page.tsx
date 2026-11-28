"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Search } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { HBars } from "@/components/charts";
import RecommendationList from "@/components/RecommendationList";
import { Async, Card, Kpi, Note, PageHeader, Select, Table } from "@/components/ui";
import { useApi } from "@/lib/api";
import { brl, date, label, num, pct, ratio } from "@/lib/format";

export default function Recommendations() {
  const summary = useApi<any>("/recommendations/summary");
  const examples = useApi<any[]>("/customers/examples");
  const [key, setKey] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim().toLowerCase()), 250);
    return () => clearTimeout(t);
  }, [q]);
  const search = useApi<any[]>(debounced.length >= 3 && debounced !== key ? `/customers/search?q=${encodeURIComponent(debounced)}` : null);
  const recs = useApi<any>(key ? `/recommendations/customer/${key}` : null);
  useEffect(() => {
    if (!key && examples.data?.length) setKey(examples.data[2]?.customer_key ?? examples.data[0].customer_key);
  }, [examples.data, key]);

  const [cat, setCat] = useState("bed_bath_table");
  const aff = useApi<any[]>(`/recommendations/category-affinity?category=${cat}`);
  const allCats = useApi<any>("/products/categories");

  return (
    <>
      <PageHeader title="Product recommendations"
                  subtitle="Which products should we recommend to each customer? Top 10 per customer, each with a reason — for emails, the website and the CRM team." />
      <div className="space-y-6">
        <Async state={summary}>
          {(s) => {
            const m = s.run?.metrics ?? {};
            return (
              <>
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Kpi label="Right product in top 10" value={ratio(m.hit_rate_at_10)} hint={`trending baseline: ${ratio(m.baseline_hit_rate_at_10)}`} tone="good" />
                  <Kpi label="Right category in top 3" value={ratio(m.category_hit_rate_at_3)} hint={`trending baseline: ${ratio(m.baseline_category_hit_rate_at_3)}`} tone="good" />
                  <Kpi label="Customers with recommendations" value={num(m.customers_with_recs)} hint="new visitors get trending products" />
                  <Kpi label="Different products recommended" value={num(m.catalog_coverage_products)} hint="catalogue coverage" />
                </div>
                <Note>
                  <b>How good is it?</b> Tested on the {num(m.customers_evaluated)} customers who came back in Mar–Aug 2018 (the model only saw data before March):
                  the recommender's top 10 contained a product they actually bought <b>{ratio(m.hit_rate_at_10)}</b> of the time — {num(m.hit_rate_at_10 / m.baseline_hit_rate_at_10, 1)}× better
                  than recommending trending products — and its top-3 categories matched their next purchase <b>{ratio(m.category_hit_rate_at_3)}</b> of the time.
                  Exact products are hard to predict (55% of products sold only once), so category-level targeting is where it is most useful.
                </Note>
              </>
            );
          }}
        </Async>

        <Card title="Try it for a customer">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-ink-3" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Type the first characters of a customer ID…"
                   className="w-full rounded-lg border border-line bg-surface py-2 pl-9 pr-3 text-sm focus:outline-none focus:ring-2 focus:ring-brand/40" />
          </div>
          {search.data && search.data.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-2">
              {search.data.slice(0, 6).map((r) => (
                <button key={r.customer_key} onClick={() => { setKey(r.customer_key); setQ(""); }}
                        className="rounded border border-line px-2 py-1 font-mono text-xs hover:border-brand">{r.customer_key.slice(0, 12)}… · {brl(r.monetary)}</button>
              ))}
            </div>
          )}
          {examples.data && (
            <div className="mt-3 flex flex-wrap gap-2">
              {examples.data.map((e) => (
                <button key={e.customer_key + e.why} onClick={() => setKey(e.customer_key)}
                        className={`rounded-lg border px-3 py-1.5 text-left text-xs ${key === e.customer_key ? "border-brand bg-brand-soft" : "border-line hover:border-brand"}`}>
                  <div className="font-medium text-ink">{e.why}</div>
                  <div className="font-mono text-ink-3">{e.customer_key.slice(0, 10)}…</div>
                </button>
              ))}
            </div>
          )}
          {key && (
            <div className="mt-5">
              <Async state={recs}>
                {(d) => (
                  <div className="grid gap-6 lg:grid-cols-3">
                    <div>
                      <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-2">Bought before</div>
                      <ul className="space-y-1.5 text-sm">
                        {d.history.length === 0 && <li className="text-ink-3">No purchases — showing trending products.</li>}
                        {d.history.map((h: any) => (
                          <li key={h.product_id} className="rounded border border-line px-2 py-1.5">
                            <div className="font-medium">{h.product_name}</div>
                            <div className="text-xs text-ink-3">{label(h.category)} · {date(h.purchase_ts)}{h.review_score ? ` · ${h.review_score}★` : ""}</div>
                          </li>
                        ))}
                      </ul>
                      <Link href={`/customer-360?key=${d.customer_key}`} className="mt-3 inline-block text-sm text-brand hover:underline">Open Customer 360 →</Link>
                    </div>
                    <div className="lg:col-span-2">
                      <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-2">Recommended</div>
                      <RecommendationList recs={d.recommendations} />
                    </div>
                  </div>
                )}
              </Async>
            </div>
          )}
        </Card>

        <div className="grid gap-6 lg:grid-cols-2">
          <Card title="What do shoppers buy next?" subtitle="Category affinity learnt from returning customers and multi-category baskets"
                right={<Select value={cat} onChange={setCat} options={(allCats.data ?? []).map((c: any) => ({ value: c.category, label: label(c.category) }))} />}>
            <Async state={aff}>
              {(rows) => (
                <>
                  <HBars items={rows.map((r) => ({ label: label(r.to_category), value: r.probability * 100, note: `${num(r.lift, 1)}× more likely than average` }))}
                         format={(v) => pct(v)} />
                  <p className="mt-3 text-xs text-ink-3">Probability that the next category bought is X, given a purchase in {label(cat)} (smoothed towards overall popularity).
                    Lift &gt; 1 = a genuine cross-sell link.</p>
                </>
              )}
            </Async>
          </Card>
          <Card title="Trending now" subtitle="Recent bestsellers with good reviews — what new visitors see">
            <Async state={summary}>
              {(s) => (
                <Table rows={s.trending} maxHeight={420} columns={[
                  { key: "rank", header: "#", align: "right" },
                  { key: "product_name", header: "Product" },
                  { key: "category", header: "Category", render: (r) => label(r.category) },
                  { key: "units_last_90d", header: "Sold (90 d)", align: "right", render: (r) => num(r.units_last_90d) },
                  { key: "review_score_adj", header: "Review", align: "right", render: (r) => num(r.review_score_adj, 2) },
                ]} />
              )}
            </Async>
          </Card>
        </div>

        <Async state={summary}>
          {(s) => (
            <Card title="Where recommendations come from" subtitle="Share of all recommendation slots by source">
              <HBars items={s.sources.map((x: any) => ({ label: { last_purchase: "Last purchase", category: "Category match", buy_again: "Buy again", also_bought: "Also bought", trending: "Trending" }[x.source as string] ?? x.source, value: x.pct }))}
                     format={(v) => pct(v)} />
              <p className="mt-3 text-xs text-ink-3">“Also bought” is rare because only 3% of customers ever bought twice — there is little co-purchase data;
                category affinity carries most of the personalisation.</p>
            </Card>
          )}
        </Async>
      </div>
    </>
  );
}
