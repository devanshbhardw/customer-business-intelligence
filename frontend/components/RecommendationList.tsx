"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */
import { Badge } from "@/components/ui";
import { brl, label, num } from "@/lib/format";

const SOURCE: Record<string, { text: string; tone: "brand" | "good" | "ai" | "neutral" }> = {
  last_purchase: { text: "Because you bought", tone: "brand" },
  buy_again: { text: "Buy again", tone: "good" },
  also_bought: { text: "Also bought", tone: "ai" },
  category: { text: "Category match", tone: "brand" },
  trending: { text: "Trending", tone: "neutral" },
};

export default function RecommendationList({ recs }: { recs: any[] }) {
  return (
    <ol className="divide-y divide-line/70 rounded-lg border border-line">
      {recs.map((r) => {
        const s = SOURCE[r.source] ?? SOURCE.trending;
        return (
          <li key={r.product_id} className="flex items-start gap-3 px-3 py-2.5 text-sm">
            <span className="mt-0.5 w-5 shrink-0 text-right tabular-nums text-ink-3">{r.rank}</span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-ink">{r.product_name}</span>
                <Badge tone={s.tone}>{s.text}</Badge>
              </div>
              <div className="mt-0.5 text-xs text-ink-2">{r.reason}</div>
            </div>
            <div className="hidden shrink-0 text-right text-xs text-ink-3 sm:block">
              <div>{label(r.category)}</div>
              {r.avg_price != null && <div>{brl(r.avg_price)} · {num(r.avg_review_score, 1)}★ · {num(r.units_sold)} sold</div>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
