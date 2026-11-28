"""Hybrid product recommender: "which products should we recommend to this customer?"

    python -m ml.recommender.train

Why hybrid (from the data): 97% of customers bought once, 55% of products sold once, but among
customers who DO come back, 40% buy from the same category again and 15% re-buy the same product.
Classic collaborative filtering has almost nothing to learn from, so candidates come from 5 sources:

  1. Buy again          - products the customer already bought (if still selling)
  2. Also bought        - item-item co-purchase similarity (same customer, any order)
  3. Category affinity  - P(next category | categories bought before), learnt from repeat customers
                          and multi-category baskets, smoothed towards overall popularity
  4. Bestsellers        - top-rated, recently popular products inside those categories
  5. Trending           - recent bestsellers overall (fallback, and for brand-new customers)
  6. Last purchase      - "Because you bought X": top-rated bestsellers in the SAME category as the products of
                          the customer's most recent order, preferring a similar price (e.g. bought a perfume ->
                          more perfumes). Always on and strongly weighted (business requirement); its weight is
                          tuned on the validation period and the version without it is reported for comparison.

Scores are blended with weights tuned on a validation period; every recommendation carries a reason.

Evaluation (time-based, no leakage): model built from purchases before 2018-03-01, tested on what
returning customers actually bought 2018-03-01 .. 2018-08-21. Metrics: product HitRate@10 and
category HitRate@3, compared with a "trending" baseline.

Outputs: ml.recommendations (top 10 per customer), ml.similar_products, ml.category_affinity,
         ml.trending_products, ml.recommender_evaluation
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from itertools import product as cartesian

import numpy as np
import pandas as pd

from ml.common import SNAPSHOT, log_run, read_sql, write_table

K = 10
DATA_END = pd.Timestamp("2018-08-22")         # extract is complete until 2018-08-21
TEST_START = pd.Timestamp("2018-03-01")
VALID_START = pd.Timestamp("2017-11-01")      # validation: Nov 2017 - Feb 2018 (for weight tuning)
RECENT_DAYS = 90                              # popularity window
ACTIVE_DAYS = 120                             # only recommend products sold in this window (likely in stock)
TOP_PER_CATEGORY = 30
MAX_PER_CATEGORY = 6                          # diversity: at most 6 of the 10 from one category
ALPHA = 20.0                                  # smoothing of category transitions towards popularity
DATE_IN_REASON = re.compile(r"on \d{2} \w{3} \d{4}$")   # "... on 21 Aug 2018" at the end of a reason
LAST_PURCHASE_CANDIDATES = 20                 # same-category products considered per last-order item
WEIGHT_GRID = [  # (rebuy, also_bought, category, trending, last_purchase); last_purchase > 0 = always on
    (w_r, w_i, w_c, 0.3, w_l) for w_r, w_i, w_c, w_l in cartesian([0.5, 1.0, 2.0], [0.5, 1.0, 2.0], [1.0, 2.0], [1.0, 2.0, 4.0])
]
NO_LAST_GRID = [w[:4] + (0.0,) for w in WEIGHT_GRID if w[4] == 1.0]   # previous model, for comparison only


# ------------------------------------------------------------------ data
def load_purchases() -> pd.DataFrame:
    tx = read_sql("""select o.customer_key, o.order_id, o.purchase_ts, i.product_id, p.product_name, p.category,
                            o.review_score, i.price
                     from core.fact_order o
                     join core.fact_order_item i using (order_id)
                     join core.dim_product p using (product_id)
                     where o.is_completed""")
    tx["purchase_ts"] = pd.to_datetime(tx.purchase_ts)
    return tx[tx.purchase_ts < DATA_END]


# ------------------------------------------------------------------ model
class Recommender:
    """All structures are built from purchases strictly before `as_of`."""

    def __init__(self, tx: pd.DataFrame, as_of: pd.Timestamp):
        self.as_of = as_of
        h = tx[tx.purchase_ts < as_of]
        self.names = dict(zip(tx.product_id, tx.product_name))
        self.cat_of = dict(zip(tx.product_id, tx.category))
        self.price = h.groupby("product_id").price.median().to_dict()

        # --- product quality + popularity
        g = h.groupby("product_id")
        recent = h[h.purchase_ts >= as_of - pd.Timedelta(days=RECENT_DAYS)].groupby("product_id").size()
        last_sold = g.purchase_ts.max()
        mu = h.review_score.mean()
        n_rev = g.review_score.count()
        bayes_review = (g.review_score.sum() + 10 * mu) / (n_rev + 10)        # shrink few-review products
        stats = pd.DataFrame({"units": g.size(), "recent": recent, "review": bayes_review, "last_sold": last_sold}).fillna({"recent": 0})
        stats["active"] = stats.last_sold >= as_of - pd.Timedelta(days=ACTIVE_DAYS)
        stats["pop_score"] = (np.log1p(stats.recent) + 0.3 * np.log1p(stats.units)) * (stats.review / 5) ** 2
        stats["category"] = stats.index.map(self.cat_of)
        self.stats = stats
        active = stats[stats.active & (stats.review >= 3.0)]
        self.max_pop = float(active.pop_score.max() or 1)
        # plain dicts/sets: recommend() is called ~100K times, pandas lookups would be too slow
        self.recommendable = set(active.index)
        self.pop = (stats.pop_score / self.max_pop).to_dict()

        # --- trending + top products per category
        self.trending = active.sort_values("pop_score", ascending=False).head(50)
        self.top_in_cat = {c: list(grp.sort_values("pop_score", ascending=False).head(TOP_PER_CATEGORY).index)
                           for c, grp in active.groupby("category")}

        # --- category transitions: P(next category | category) from repeat customers + baskets
        cat_pop = h.groupby("category").size()
        self.cat_prior = cat_pop / cat_pop.sum()
        pairs = Counter()
        orders = h.drop_duplicates(["customer_key", "order_id", "category"]).sort_values("purchase_ts")
        for _, grp in orders.groupby("customer_key"):
            if grp.order_id.nunique() < 2 and grp.category.nunique() < 2:
                continue
            cats = list(grp.category)
            for i, a in enumerate(cats):
                for b in cats[i + 1:]:
                    pairs[(a, b)] += 1
                    if a != b:
                        pairs[(b, a)] += 0.5                           # weaker reverse direction
        trans = defaultdict(dict)
        totals = Counter()
        for (a, b), n in pairs.items():
            totals[a] += n
        for c in self.cat_prior.index:
            denom = totals[c] + ALPHA
            for d, prior in self.cat_prior.items():
                trans[c][d] = (pairs.get((c, d), 0) + ALPHA * prior) / denom
        self.trans = trans

        # --- item-item co-purchase (same customer), cosine-normalised
        cust_prod = h.drop_duplicates(["customer_key", "product_id"])
        multi = cust_prod[cust_prod.customer_key.map(cust_prod.customer_key.value_counts()) > 1]
        co = Counter()
        for _, prods in multi.groupby("customer_key").product_id:
            p = list(prods)
            for i, a in enumerate(p):
                for b in p[i + 1:]:
                    co[(a, b)] += 1
                    co[(b, a)] += 1
        n_cust = cust_prod.groupby("product_id").size()
        sim = defaultdict(list)
        for (a, b), n in co.items():
            sim[a].append((b, n / math.sqrt(n_cust[a] * n_cust[b]), n))
        self.sim = {a: sorted(v, key=lambda t: -t[1])[:20] for a, v in sim.items()}

    def pop_norm(self, pid: str) -> float:
        return self.pop.get(pid, 0.0)

    def is_recommendable(self, pid: str) -> bool:
        return pid in self.recommendable

    def recommend(self, history: list[tuple[str, pd.Timestamp]], k: int = K, w=(1.0, 1.0, 2.0, 0.3, 2.0)):
        """history: [(product_id, purchase_ts)]. Returns [(product_id, score, reason, source)]."""
        w_rebuy, w_also, w_cat, w_trend, w_last = w
        cand: dict[str, list] = {}

        def add(pid, score, reason, source):
            if score <= 0 or not self.is_recommendable(pid):
                return
            if pid not in cand:
                cand[pid] = [0.0, reason, source, score]
            cand[pid][0] += score
            if score > cand[pid][3]:                     # reason = strongest contributing source
                cand[pid][1:4] = [reason, source, score]

        bought = {}
        for pid, ts in history:
            bought[pid] = max(ts, bought.get(pid, ts))
        # 1 buy again
        for pid, ts in bought.items():
            add(pid, w_rebuy * (0.5 + 0.5 * self.pop_norm(pid)),
                f"Buy again — you bought this on {ts:%d %b %Y}", "buy_again")
        # 2 also bought
        for pid in bought:
            for other, s, n in self.sim.get(pid, []):
                if other not in bought:
                    add(other, w_also * s, f"Customers who bought {self.names.get(pid, pid)} also bought this", "also_bought")
        # 3 + 4 category affinity x bestsellers in that category
        cats = Counter()
        for pid, ts in bought.items():
            age = max((self.as_of - ts).days, 0)
            cats[self.cat_of.get(pid)] += 0.5 ** (age / 180)          # recent purchases count more
        if cats:
            total = sum(cats.values())
            cat_score = Counter()
            for c, wt in cats.items():
                for d, p in self.trans.get(c, {}).items():
                    cat_score[d] += wt / total * p
            for d, p in cat_score.most_common(4):
                why = (f"Bestseller in {d.replace('_', ' ')} — a category you shop" if d in cats
                       else f"Often bought by {next(iter(cats)).replace('_', ' ')} shoppers")
                for rank, pid in enumerate(self.top_in_cat.get(d, [])[:15]):
                    if pid not in bought:
                        add(pid, w_cat * p * self.pop_norm(pid) / (1 + 0.1 * rank), why, "category")
        # 6 last purchase: same category as the most recent order, similar price
        if w_last > 0 and bought:
            last_ts = max(bought.values())
            for lp in [p for p, t in bought.items() if t == last_ts]:
                c, p0 = self.cat_of.get(lp), self.price.get(lp)
                for rank, pid in enumerate(self.top_in_cat.get(c, [])[:LAST_PURCHASE_CANDIDATES]):
                    if pid in bought:
                        continue
                    p1 = self.price.get(pid)
                    price_sim = math.exp(-abs(math.log(p1 / p0))) if p0 and p1 else 0.5   # 1 = same price
                    add(pid, w_last * (0.3 + 0.7 * self.pop_norm(pid)) * (0.5 + 0.5 * price_sim) / (1 + 0.05 * rank),
                        f"Because you bought {self.names.get(lp, lp)} on {last_ts:%d %b %Y}", "last_purchase")
        # 5 trending
        for pid in self.trending.index[:30]:
            if pid not in bought:
                add(pid, w_trend * 0.1 * self.pop_norm(pid), "Trending now", "trending")
        out, per_cat = [], Counter()
        for pid, v in sorted(cand.items(), key=lambda kv: -kv[1][0]):
            c = self.cat_of.get(pid)
            if per_cat[c] < MAX_PER_CATEGORY:
                out.append((pid, v[0], v[1], v[2]))
                per_cat[c] += 1
            if len(out) == k:
                break
        return out

    def trending_list(self, k: int = K):
        return [(pid, self.pop_norm(pid), "Trending now", "trending") for pid in self.trending.index[:k]]


# ------------------------------------------------------------------ evaluation
def evaluate(tx: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, weights_list) -> pd.DataFrame:
    model = Recommender(tx, start)
    hist = tx[tx.purchase_ts < start]
    fut = tx[(tx.purchase_ts >= start) & (tx.purchase_ts < end)]
    returning = sorted(set(hist.customer_key) & set(fut.customer_key))
    hist_by = {c: list(zip(g.product_id, g.purchase_ts)) for c, g in hist[hist.customer_key.isin(returning)].groupby("customer_key")}
    fut_prod = fut[fut.customer_key.isin(returning)].groupby("customer_key").product_id.apply(set).to_dict()
    fut_cat = fut[fut.customer_key.isin(returning)].groupby("customer_key").category.apply(set).to_dict()

    def score(recs_by_customer, name):
        hit = cat_hit = 0
        rec_items = set()
        for c in returning:
            recs = recs_by_customer[c]
            rec_items.update(r[0] for r in recs)
            hit += bool({r[0] for r in recs} & fut_prod[c])
            top_cats = []
            for r in recs:
                cat = model.cat_of.get(r[0])
                if cat not in top_cats:
                    top_cats.append(cat)
            cat_hit += bool(set(top_cats[:3]) & fut_cat[c])
        return {"model": name, "customers_evaluated": len(returning), "hit_rate_at_10": hit / len(returning),
                "category_hit_rate_at_3": cat_hit / len(returning), "distinct_products_recommended": len(rec_items)}

    rows = [score({c: model.trending_list() for c in returning}, "Baseline: trending products")]
    for w in weights_list:
        rows.append({**score({c: model.recommend(hist_by[c], w=w) for c in returning}, "Hybrid"), "weights": str(w)})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ main
def main():
    print("==> Recommender")
    tx = load_purchases()

    # 1) tune blend weights on the validation period
    val = evaluate(tx, VALID_START, TEST_START, WEIGHT_GRID + NO_LAST_GRID)
    val["last_purchase_on"] = val.weights.map(lambda x: isinstance(x, str) and eval(x)[4] > 0)  # noqa: S307
    rank_cols = ["hit_rate_at_10", "category_hit_rate_at_3"]
    hyb = val[(val.model == "Hybrid") & val.last_purchase_on].sort_values(rank_cols, ascending=False)
    old = val[(val.model == "Hybrid") & ~val.last_purchase_on].sort_values(rank_cols, ascending=False)
    best_w = eval(hyb.weights.iloc[0])  # noqa: S307 - our own tuple string
    old_w = eval(old.weights.iloc[0])  # noqa: S307
    print(f"    validation ({val.customers_evaluated.iloc[0]} returning customers): best weights {best_w} "
          f"HitRate@10 {hyb.hit_rate_at_10.iloc[0]:.3f} vs trending {val.hit_rate_at_10.iloc[0]:.3f}")

    # 2) honest test on the later period with the chosen weights
    test = evaluate(tx, TEST_START, DATA_END, [best_w, old_w])
    test.loc[test.weights == str(old_w), "model"] = "Hybrid without last-purchase (previous version)"
    for r in test.itertuples():
        print(f"    TEST {r.model:<30} HitRate@10 {r.hit_rate_at_10:.3f}  CategoryHit@3 {r.category_hit_rate_at_3:.3f}"
              f"  ({r.customers_evaluated} returning customers)")

    # 3) final model on all data, top-10 for every customer
    model = Recommender(tx, DATA_END)
    rows = []
    cache: dict[tuple, list] = {}
    for c, g in tx.groupby("customer_key"):
        hist = list(zip(g.product_id, g.purchase_ts))
        key = tuple(sorted({p for p, _ in hist}))
        if len(key) == 1 and key in cache:                 # most customers bought one product: reuse,
            own_date = f"on {g.purchase_ts.max():%d %b %Y}"  # but keep each customer's own purchase date
            recs = [(pid, s, DATE_IN_REASON.sub(own_date, reason) if src in ("buy_again", "last_purchase") else reason, src)
                    for pid, s, reason, src in cache[key]]
        else:
            recs = model.recommend(hist, w=best_w)
            if len(key) == 1:
                cache[key] = recs
        for rank, (pid, s, reason, src) in enumerate(recs, 1):
            rows.append((c, rank, pid, s, reason, src))
    recs = pd.DataFrame(rows, columns=["customer_key", "rank", "product_id", "score", "reason", "source"])
    recs["product_name"] = recs.product_id.map(model.names)
    recs["category"] = recs.product_id.map(model.cat_of)
    recs["score"] = recs.score.round(5)

    # supporting tables
    sim_rows = [(a, r, b, round(s, 5), n) for a, lst in model.sim.items() for r, (b, s, n) in enumerate(lst[:10], 1)]
    similar = pd.DataFrame(sim_rows, columns=["product_id", "rank", "similar_product_id", "score", "shared_customers"])
    similar["similar_product_name"] = similar.similar_product_id.map(model.names)
    similar["similar_category"] = similar.similar_product_id.map(model.cat_of)
    aff = pd.DataFrame([(a, b, p, p / model.cat_prior[b]) for a, d in model.trans.items() for b, p in d.items()],
                       columns=["from_category", "to_category", "probability", "lift"])
    aff = aff[aff.groupby("from_category").probability.rank(ascending=False) <= 8].round(5)
    trending = model.trending.head(50).reset_index().rename(columns={"index": "product_id"})
    trending.insert(0, "rank", range(1, len(trending) + 1))
    trending["product_name"] = trending.product_id.map(model.names)
    trending = trending[["rank", "product_id", "product_name", "category", "recent", "units", "review", "pop_score"]] \
        .rename(columns={"recent": f"units_last_{RECENT_DAYS}d", "units": "units_total", "review": "review_score_adj"}).round(4)
    evaluation = pd.concat([test.assign(period="test: Mar-Aug 2018"),
                            hyb.head(1).assign(period="validation: Nov 2017-Feb 2018"),
                            val.head(1).assign(period="validation: Nov 2017-Feb 2018")], ignore_index=True).round(5)

    write_table(recs, "recommendations")
    write_table(similar, "similar_products")
    write_table(aff, "category_affinity")
    write_table(trending, "trending_products", "rank")
    write_table(evaluation, "recommender_evaluation")

    t = test.set_index("model")
    log_run("recommender", {"weights_rebuy_also_category_trending": best_w, "recent_days": RECENT_DAYS,
                            "active_days": ACTIVE_DAYS, "test_start": str(TEST_START.date())},
            {"hit_rate_at_10": float(t.loc["Hybrid", "hit_rate_at_10"]),
             "category_hit_rate_at_3": float(t.loc["Hybrid", "category_hit_rate_at_3"]),
             "baseline_hit_rate_at_10": float(t.loc["Baseline: trending products", "hit_rate_at_10"]),
             "baseline_category_hit_rate_at_3": float(t.loc["Baseline: trending products", "category_hit_rate_at_3"]),
             "customers_evaluated": int(t.customers_evaluated.iloc[0]),
             "customers_with_recs": int(recs.customer_key.nunique()),
             "catalog_coverage_products": int(recs.product_id.nunique()),
             "previous_hit_rate_at_10": float(t.loc["Hybrid without last-purchase (previous version)", "hit_rate_at_10"]),
             "previous_category_hit_rate_at_3": float(t.loc["Hybrid without last-purchase (previous version)", "category_hit_rate_at_3"]),
             "share_recs_last_purchase": float((recs.source == "last_purchase").mean())})
    lp = recs[recs["rank"] <= 3].groupby("customer_key").source.apply(lambda s: (s == "last_purchase").any()).mean()
    print(f"    customers with a 'Because you bought' item in their top 3: {lp:.0%}")
    print(recs.source.value_counts(normalize=True).round(3).to_string())


if __name__ == "__main__":
    main()
