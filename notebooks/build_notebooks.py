"""Builds (and executes) the analysis notebooks from the cell lists below.

    python notebooks/build_notebooks.py          # write + execute all notebooks
    python notebooks/build_notebooks.py 03       # only notebooks starting with 03

Keeping the notebook source here makes it reviewable in git; the generated .ipynb files
contain the executed outputs (tables + charts) for reading in Jupyter / VS Code.
"""
from __future__ import annotations

import sys
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).resolve().parent
md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

SETUP = code("""import numpy as np, pandas as pd, matplotlib.pyplot as plt
from cbi_style import *
setup()""")

# =====================================================================
EDA = [
md("""# 01 · Exploratory Data Analysis
**Questions answered (problem statement §6):** current revenue · top products · best regions ·
monthly trends · seasonality · most valuable / loyal / at-risk customers.

Data: PostgreSQL `cbi`, schemas `core` + `analytics` (read-only user).
Period: **Jan 2017 – Aug 2018**, completed orders only. Currency: **BRL (R$)**.

> ⚠️ *Profit/margin, returns and web sessions are generated (synthetic) — see README. Treat
> those numbers as a demonstration of the method, not as real Olist facts.*"""),
SETUP,
md("## 1. Headline KPIs"),
code("""kpi = q("select * from analytics.kpi_overview").T.rename(columns={0: 'value'})
kpi"""),

md("## 2. Sales trend\n### 2.1 Monthly revenue"),
code("""m = q("select * from analytics.sales_monthly")
fig, ax = plt.subplots()
ax.plot(m.year_month, m.revenue, color=BLUE, marker='o')
ax.set_title('Monthly revenue'); money(ax); ax.tick_params(axis='x', rotation=45)
pk = m.loc[m.revenue.idxmax()]
ax.annotate(f"{pk.year_month}: R${pk.revenue/1e6:.2f}M\\n(Black Friday)", (pk.year_month, pk.revenue),
            xytext=(-120, -10), textcoords='offset points', color=TEXT_2,
            arrowprops=dict(arrowstyle='-', color=TEXT_2))
save(fig, 'monthly_revenue'); plt.show()
m[['year_month','orders','revenue','avg_order_value','revenue_mom_growth_pct','revenue_yoy_growth_pct']].tail(8)"""),
md("### 2.2 Month-over-month growth (blue = growth, red = decline)"),
code("""g = m.dropna(subset=['revenue_mom_growth_pct'])
fig, ax = plt.subplots()
ax.bar(g.year_month, g.revenue_mom_growth_pct, color=np.where(g.revenue_mom_growth_pct >= 0, BLUE, NEG), width=0.7)
ax.axhline(0, color=TEXT_2, lw=0.8); ax.set_ylabel('% vs previous month'); ax.set_title('Revenue growth, month over month')
ax.tick_params(axis='x', rotation=45); save(fig, 'mom_growth'); plt.show()"""),
md("### 2.3 Daily revenue & weekly seasonality (STL decomposition)"),
code("""from statsmodels.tsa.seasonal import STL
d = q("select date, revenue from analytics.sales_daily order by date").set_index('date')
d.index = pd.to_datetime(d.index); d = d.asfreq('D', fill_value=0)
stl = STL(d.revenue, period=7, robust=True).fit()
fig, ax = plt.subplots()
ax.plot(d.index, d.revenue, color='#b7d3f6', lw=1, label='daily')
ax.plot(d.index, stl.trend, color=BLUE, label='trend')
ax.set_title('Daily revenue and underlying trend'); money(ax); ax.legend(loc='upper left')
save(fig, 'daily_trend'); plt.show()
wk = pd.Series(stl.seasonal.values, index=d.index.day_name()).groupby(level=0).mean()
wk.reindex(['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']).rename('weekly effect (R$/day vs trend)').to_frame()"""),
md("### 2.4 When do customers buy? (weekday × hour)"),
code("""h = q("select day_of_week, day_name, hour, orders from analytics.seasonality_weekday_hour")
pv = h.pivot_table(index=['day_of_week','day_name'], columns='hour', values='orders', fill_value=0)
pv.index = pv.index.get_level_values(1)
fig, ax = plt.subplots(figsize=(11, 3.6))
im = ax.imshow(pv.values, aspect='auto', cmap=SEQ)
ax.set_yticks(range(7), pv.index); ax.set_xticks(range(0, 24, 2), range(0, 24, 2)); ax.grid(False)
ax.set_xlabel('hour of day'); ax.set_title('Orders by weekday and hour')
fig.colorbar(im, ax=ax, label='orders'); save(fig, 'weekday_hour'); plt.show()"""),
code("""q("select * from analytics.holiday_sales order by revenue_vs_avg_day desc limit 8")"""),

md("## 3. Regions"),
code("""r = q("select * from analytics.sales_by_region order by revenue desc")
top = r.head(12).iloc[::-1]
fig, ax = plt.subplots(figsize=(10, 4.6))
ax.barh(top.state_name, top.revenue, color=BLUE, height=0.65)
for y, (v, s) in enumerate(zip(top.revenue, top.revenue_share_pct)):
    ax.text(v, y, f"  {s:.1f}%", va='center', color=TEXT_2, fontsize=9)
ax.set_title('Revenue by state (top 12, label = share of total)'); money(ax, 'x'); ax.grid(axis='y', visible=False)
save(fig, 'revenue_by_state'); plt.show()"""),
code("""q(\"\"\"select region_name, sum(orders) orders, round(sum(revenue)) revenue,
          round(100*sum(revenue)/sum(sum(revenue)) over (),1) share_pct,
          round(sum(avg_delivery_days*orders)/sum(orders),1) avg_delivery_days,
          round(sum(late_pct*orders)/sum(orders),1) late_pct,
          round(sum(avg_review_score*orders)/sum(orders),2) avg_review
   from analytics.sales_by_region group by 1 order by revenue desc\"\"\")"""),

md("## 4. Products & categories\n### 4.1 Best and worst categories by revenue"),
code("""c = q("select * from analytics.category_performance order by revenue desc")
fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
for ax, part, title, col in [(axes[0], c.head(10), 'Top 10 categories', BLUE),
                             (axes[1], c[c.units_sold >= 30].tail(10), 'Bottom 10 categories (≥30 units)', ORANGE)]:
    p = part.iloc[::-1]; ax.barh(p.category, p.revenue, color=col, height=0.65)
    ax.set_title(title); money(ax, 'x'); ax.grid(axis='y', visible=False)
save(fig, 'categories_top_bottom'); plt.show()
c.head(10)"""),
md("### 4.2 Revenue concentration (Pareto)"),
code("""pp = q("select revenue from analytics.product_performance order by revenue desc")
cum = pp.revenue.cumsum() / pp.revenue.sum()
n80 = int((cum < 0.8).sum()) + 1
fig, ax = plt.subplots()
ax.plot(np.arange(1, len(cum)+1) / len(cum) * 100, cum * 100, color=BLUE)
ax.axhline(80, color=TEXT_2, lw=0.8, ls='--'); ax.axvline(n80/len(cum)*100, color=TEXT_2, lw=0.8, ls='--')
ax.set_xlabel('% of products'); ax.set_ylabel('% of revenue'); ax.set_title('Product revenue concentration')
save(fig, 'pareto'); plt.show()
print(f"{n80:,} of {len(cum):,} products ({n80/len(cum):.1%}) generate 80% of revenue")"""),
code("""q(\"\"\"select product_name, category, units_sold, revenue, margin_pct, avg_review_score, return_rate_pct
   from analytics.product_performance order by revenue desc limit 10\"\"\")"""),

md("## 5. Customers\n### 5.1 How often do customers come back?"),
code("""cs = q("select orders, count(*) customers from analytics.customer_summary group by 1 order by 1")
cs['share_pct'] = 100 * cs.customers / cs.customers.sum(); cs"""),
md("### 5.2 RFM segments — share of customers vs share of revenue"),
code("""seg = q("select * from analytics.segment_summary order by revenue desc")
x = np.arange(len(seg)); w = 0.38
fig, ax = plt.subplots(figsize=(11, 4.4))
ax.bar(x - w/2, seg.customers_pct, w, color=BLUE, label='% of customers')
ax.bar(x + w/2, seg.revenue_pct, w, color=ORANGE, label='% of revenue')
ax.set_xticks(x, seg.segment, rotation=30, ha='right'); ax.set_ylabel('%'); ax.legend()
ax.set_title('RFM segments'); ax.grid(axis='x', visible=False); save(fig, 'rfm_segments'); plt.show()
seg[['segment','customers','customers_pct','revenue_pct','avg_recency_days','avg_monetary','recommended_action']]"""),
md("### 5.3 Cohort retention (% of each first-purchase month that bought again N months later)"),
code("""co = q("select * from analytics.cohort_retention where months_since_first between 1 and 12")
pv = co.pivot(index='cohort', columns='months_since_first', values='retention_pct')
fig, ax = plt.subplots(figsize=(11, 5))
im = ax.imshow(pv.values, aspect='auto', cmap=SEQ)
ax.set_yticks(range(len(pv)), pv.index); ax.set_xticks(range(pv.shape[1]), pv.columns); ax.grid(False)
for i in range(pv.shape[0]):
    for j in range(pv.shape[1]):
        v = pv.values[i, j]
        if not np.isnan(v): ax.text(j, i, f"{v:.1f}", ha='center', va='center', fontsize=7,
                                    color='white' if v > np.nanmax(pv.values)*0.6 else TEXT)
ax.set_xlabel('months since first purchase'); ax.set_title('Cohort retention %')
fig.colorbar(im, ax=ax, label='% retained'); save(fig, 'cohort_retention'); plt.show()"""),
md("### 5.4 Most valuable customers"),
code("""q(\"\"\"select s.customer_key, s.state_code, s.orders, s.monetary, s.recency_days, s.favourite_category, r.segment
   from analytics.customer_summary s join analytics.customer_rfm r using (customer_key)
   order by s.monetary desc limit 10\"\"\")"""),

md("## 6. Delivery & customer satisfaction"),
code("""dl = q(\"\"\"select case when delay_days is null then null
              when delay_days <= -10 then '10+ days early' when delay_days <= -5 then '5-10 days early'
              when delay_days <= 0 then '0-5 days early' when delay_days <= 5 then '1-5 days late'
              when delay_days <= 10 then '6-10 days late' else '10+ days late' end bucket,
          min(delay_days) ord, count(*) orders, round(avg(review_score),2) avg_review
   from analytics.orders_completed where delay_days is not null group by 1 order by ord\"\"\")
fig, ax = plt.subplots()
ax.bar(dl.bucket, dl.avg_review, color=np.where(dl.bucket.str.contains('late'), NEG, BLUE), width=0.65)
for i, v in enumerate(dl.avg_review): ax.text(i, v + 0.05, f"{v:.2f}", ha='center', color=TEXT_2)
ax.set_ylim(0, 5); ax.set_ylabel('average review score (1-5)'); ax.set_title('Review score by delivery timing')
ax.grid(axis='x', visible=False); save(fig, 'review_by_delivery'); plt.show()
dl.drop(columns='ord')"""),
code("""rv = q("select review_score, count(*) n from core.fact_review group by 1 order by 1")
rv['share_pct'] = 100 * rv.n / rv.n.sum(); rv"""),
code("""q("select * from analytics.delivery_monthly order by year_month").tail(8)"""),

md("## 7. Payments & returns"),
code("""q("select * from analytics.payment_summary order by value desc")"""),
code("""q("select * from analytics.returns_summary order by returns desc")"""),

md("""## 8. Key findings
Full write-up with recommended actions: **`docs/analytics_findings.md`**

1. **R$15.7M revenue**, 97.9K orders, AOV R$160. Growth flattened in 2018 at ~R$1.0–1.15M/month.
2. **Black Friday = 6.9× an average day**; Mon–Wed are the strongest weekdays.
3. **Southeast = 65% of revenue**; Northeast/North have the slowest, latest deliveries and the lowest reviews.
4. **26% of products generate 80% of revenue**; Health & Beauty and Watches & Gifts lead.
5. **97% of customers buy once** → retention is the biggest untapped lever.
6. **"At Risk" high spenders = 27.6% of revenue** → priority win-back segment.
7. **Late delivery is the #1 cause of bad reviews** (2.56★ vs 4.29★; 5.8× more 1-2★ reviews)."""),
]

# =====================================================================
STATS = [
md("""# 02 · Statistical Analysis
Each section states a **business hypothesis**, tests it, and gives a plain-English verdict.

* Order values and review scores are **not normally distributed** → we use non-parametric
  tests (Mann-Whitney U, Kruskal-Wallis, Spearman) plus χ² for proportions.
* With ~95k orders almost everything is "statistically significant", so we always report an
  **effect size** and judge whether the difference matters for the business.
* Significance level α = 0.05."""),
SETUP,
code("""from scipy import stats
results = []
def verdict(name, test, stat, p, effect, effect_name, meaning):
    sig = p < 0.05
    results.append(dict(hypothesis=name, test=test, statistic=round(stat, 3), p_value=p,
                        effect_size=round(effect, 3), effect_measure=effect_name, significant=sig))
    print(f"{test}: statistic={stat:,.3f}  p={p:.2e}  {effect_name}={effect:.3f}")
    print(('✅ SIGNIFICANT — ' if sig else '❌ not significant — ') + meaning)

def rank_biserial(u, n1, n2):  # effect size for Mann-Whitney: -1..1
    return 1 - 2 * u / (n1 * n2)

o = q(\"\"\"select o.order_id, o.customer_key, o.order_value, o.items_count, o.freight_value, o.delivery_days,
                 o.delay_days, o.is_late, o.review_score, o.region_name, o.is_weekend,
                 p.payment_type, p.installments
          from analytics.orders_completed o
          left join (select distinct on (order_id) order_id, payment_type, installments
                     from core.fact_payment order by order_id, payment_value desc) p using (order_id)\"\"\")
len(o)"""),

md("""## H1 · Late deliveries lead to worse reviews
*H0: review scores are the same for late and on-time orders.*"""),
code("""x = o[o.is_late == True].review_score.dropna(); y = o[o.is_late == False].review_score.dropna()
u, p = stats.mannwhitneyu(x, y, alternative='less')
verdict('Late delivery → lower review score', 'Mann-Whitney U', u, p, rank_biserial(u, len(x), len(y)),
        'rank-biserial r', f'late orders average {x.mean():.2f}★ vs {y.mean():.2f}★ on time')"""),
code("""ct = pd.crosstab(o.is_late, o.review_score <= 2)
chi2, p, dof, _ = stats.chi2_contingency(ct)
cramers_v = np.sqrt(chi2 / (ct.values.sum() * (min(ct.shape) - 1)))
neg_late, neg_ok = (ct.loc[True, True] / ct.loc[True].sum()), (ct.loc[False, True] / ct.loc[False].sum())
verdict('Late delivery → more 1-2★ reviews', 'Chi-square', chi2, p, cramers_v, "Cramér's V",
        f'{neg_late:.1%} of late orders get 1-2★ vs {neg_ok:.1%} on time ({neg_late/neg_ok:.1f}× more likely)')"""),

md("## H2 · Longer delivery time correlates with lower review score"),
code("""s = o.dropna(subset=['delivery_days', 'review_score'])
rho, p = stats.spearmanr(s.delivery_days, s.review_score)
verdict('Delivery days ↔ review score', 'Spearman ρ', rho, p, rho, 'ρ',
        'negative correlation: the longer the wait, the lower the score')"""),

md("## H3 · Order value differs by payment method"),
code("""grp = [g.order_value.values for _, g in o.dropna(subset=['payment_type']).groupby('payment_type')]
h, p = stats.kruskal(*grp)
n = sum(len(g) for g in grp); eps2 = h / (n - 1)
verdict('Payment type → order value', 'Kruskal-Wallis H', h, p, eps2, 'ε²',
        'median order value by method: ' + ', '.join(f"{k} R${v:.0f}" for k, v in
        o.groupby('payment_type').order_value.median().sort_values(ascending=False).items()))"""),

md("## H4 · More instalments → bigger orders (credit card only)"),
code("""cc = o[o.payment_type == 'credit_card']
rho, p = stats.spearmanr(cc.installments, cc.order_value)
verdict('Instalments ↔ order value', 'Spearman ρ', rho, p, rho, 'ρ',
        'customers split larger purchases into more instalments → instalment offers support higher AOV')
cc.groupby(pd.cut(cc.installments, [0, 1, 3, 6, 10, 24]), observed=True).order_value.agg(['count', 'median', 'mean'])"""),

md("## H5 · Customer satisfaction differs by region"),
code("""s = o.dropna(subset=['review_score'])
grp = [g.review_score.values for _, g in s.groupby('region_name')]
h, p = stats.kruskal(*grp); eps2 = h / (len(s) - 1)
verdict('Region → review score', 'Kruskal-Wallis H', h, p, eps2, 'ε²',
        'means: ' + ', '.join(f"{k} {v:.2f}" for k, v in s.groupby('region_name').review_score.mean().sort_values().items()))
s.groupby('region_name').agg(avg_review=('review_score', 'mean'), late_pct=('is_late', 'mean'),
                             avg_delivery_days=('delivery_days', 'mean')).sort_values('avg_review')"""),

md("## H6 · Weekend orders are larger than weekday orders"),
code("""x = o[o.is_weekend].order_value; y = o[~o.is_weekend].order_value
u, p = stats.mannwhitneyu(x, y, alternative='two-sided')
verdict('Weekend vs weekday order value', 'Mann-Whitney U', u, p, rank_biserial(u, len(x), len(y)), 'rank-biserial r',
        f'median weekend R${x.median():.0f} vs weekday R${y.median():.0f}')"""),

md("""## H7 · A bad first experience stops customers from coming back
*This one matters most for churn: does the first order's review score affect repeat purchase?*"""),
code("""first = q(\"\"\"with f as (select distinct on (customer_key) customer_key, review_score, is_late
                          from core.fact_order where is_completed order by customer_key, purchase_ts)
             select f.*, s.orders > 1 as repeat_buyer from f join analytics.customer_summary s using (customer_key)
             where f.review_score is not null\"\"\")
first['bad_first'] = first.review_score <= 2
ct = pd.crosstab(first.bad_first, first.repeat_buyer)
chi2, p, _, _ = stats.chi2_contingency(ct)
cv = np.sqrt(chi2 / ct.values.sum())
rep = first.groupby('bad_first').repeat_buyer.mean()
verdict('Bad first review → less likely to buy again', 'Chi-square', chi2, p, cv, "Cramér's V",
        f'repeat rate {rep[True]:.2%} after a 1-2★ first order vs {rep[False]:.2%} after 3-5★')
first.groupby('review_score').repeat_buyer.agg(['count', 'mean']).rename(columns={'mean': 'repeat_rate'})"""),

md("## H8 · High freight share (shipping vs order value) lowers satisfaction"),
code("""s = o[(o.order_value > 0)].dropna(subset=['review_score']).copy()
s['freight_share'] = s.freight_value / s.order_value
rho, p = stats.spearmanr(s.freight_share, s.review_score)
verdict('Freight share ↔ review score', 'Spearman ρ', rho, p, rho, 'ρ',
        'effect is tiny if |ρ| < 0.1 — shipping cost alone is not what drives bad reviews')
s.groupby(pd.qcut(s.freight_share, 5), observed=True).review_score.mean().rename('avg_review').to_frame()"""),

md("## Summary of all tests"),
code("""summary = pd.DataFrame(results)
summary['p_value'] = summary.p_value.map(lambda v: f"{v:.1e}")
summary"""),
md("""### How to read effect sizes
| measure | small | medium | large |
|---|---|---|---|
| rank-biserial r / Spearman ρ | 0.1 | 0.3 | 0.5 |
| Cramér's V (2×2) | 0.1 | 0.3 | 0.5 |
| ε² (Kruskal-Wallis) | 0.01 | 0.06 | 0.14 |"""),
]

# =====================================================================
SEG = [
md("""# 03 · Customer Segmentation (K-Means) & Customer Lifetime Value
Produced by `python -m ml.run_all segmentation clv`; this notebook only **reads and explains** the results
stored in the `ml` schema.

* **RFM** (Milestone 3) groups customers by *value*. **K-Means** groups them by *behaviour*:
  satisfaction, delivery experience, payment style, basket size.
* **CLV** = expected purchases (BG/NBD) × expected spend (Gamma-Gamma), next 12 months, 1%/month discount."""),
SETUP,
md("## 1. How many clusters? (higher silhouette = better separated)"),
code("""ks = q("select * from ml.segmentation_k_search order by k")
fig, ax = plt.subplots(figsize=(8, 3.4))
ax.plot(ks.k, ks.silhouette, color=BLUE, marker='o')
best = q("select (params->>'k')::int k from ml.model_runs where model_name='segmentation_kmeans' order by run_id desc limit 1").k[0]
ax.axvline(best, color=TEXT_2, ls='--', lw=0.8); ax.text(best, ks.silhouette.min(), f'  chosen k={best}', color=TEXT_2)
ax.set_xlabel('k'); ax.set_ylabel('silhouette'); ax.set_title('Silhouette score by number of clusters')
save(fig, 'kmeans_silhouette'); plt.show()
ks"""),
md("""Silhouette ≈ 0.2 means clusters overlap — normal for customer data, where behaviour varies
continuously. We pick k inside 4–7 so every group is large enough to act on."""),
md("## 2. Cluster profiles"),
code("""prof = q("select * from ml.segment_profiles order by total_revenue desc")
prof[['cluster_name','customers','customers_pct','revenue_pct','avg_monetary','avg_review_score',
      'late_ratio','avg_delivery_days','avg_installments','avg_recency_days','recommended_action']]"""),
code("""feat = ['avg_recency_days','avg_monetary','avg_orders','avg_items_per_order','avg_review_score',
        'late_ratio','avg_delivery_days','avg_installments','avg_freight_share']
w = prof.set_index('cluster_name')[feat + ['customers']]
overall = (w[feat].mul(w.customers, axis=0).sum() / w.customers.sum())
z = (w[feat] - overall) / w[feat].std()
fig, ax = plt.subplots(figsize=(11, 4.2))
lim = np.nanmax(np.abs(z.values))
im = ax.imshow(z.values, cmap=DIV, vmin=-lim, vmax=lim, aspect='auto')
ax.set_yticks(range(len(z)), z.index); ax.set_xticks(range(len(feat)), [f.replace('avg_','') for f in feat], rotation=30, ha='right')
ax.grid(False); ax.set_title('What makes each cluster different (blue = above average, red = below)')
for i in range(z.shape[0]):
    for j in range(z.shape[1]):
        ax.text(j, i, f"{w[feat].values[i, j]:.2f}" if w[feat].values[i, j] < 100 else f"{w[feat].values[i, j]:.0f}",
                ha='center', va='center', fontsize=7.5, color='white' if abs(z.values[i, j]) > 1.5 else TEXT)
fig.colorbar(im, ax=ax, label='difference from average (std units)'); save(fig, 'kmeans_profiles'); plt.show()"""),
code("""x = np.arange(len(prof)); bw = 0.38
fig, ax = plt.subplots(figsize=(11, 4.2))
ax.bar(x - bw/2, prof.customers_pct, bw, color=BLUE, label='% of customers')
ax.bar(x + bw/2, prof.revenue_pct, bw, color=ORANGE, label='% of revenue')
ax.set_xticks(x, prof.cluster_name, rotation=25, ha='right'); ax.legend(); ax.set_ylabel('%')
ax.set_title('Behavioural clusters: customers vs revenue'); ax.grid(axis='x', visible=False)
save(fig, 'kmeans_share'); plt.show()"""),
md("## 3. RFM segment × behavioural cluster (customers)"),
code("""xt = q(\"\"\"select r.segment, s.cluster_name, count(*) n from analytics.customer_rfm r
            join ml.customer_segments s using (customer_key) group by 1, 2\"\"\").pivot(index='segment', columns='cluster_name', values='n').fillna(0).astype(int)
xt"""),
md("## 4. CLV model validation\nTrained on data up to 2018-02-28, asked to predict Mar–Aug 2018 (known)."),
code("""m = q("select metrics from ml.model_runs where model_name='clv_bgnbd_gg' order by run_id desc limit 1").metrics[0]
pd.Series({k: m[k] for k in ['actual_repeat_purchases','predicted_repeat_purchases','purchase_error_pct',
           'actual_repeat_revenue','predicted_repeat_revenue','revenue_error_pct','auc_repeat_in_holdout',
           'top10pct_share_of_holdout_purchases','repeaters_in_calibration_pct']}).to_frame('value')"""),
code("""v = q("select * from ml.clv_validation order by freq_cal")
x = np.arange(len(v)); bw = 0.38
fig, ax = plt.subplots(figsize=(9, 3.8))
ax.bar(x - bw/2, v.actual_purchases, bw, color=BLUE, label='actual')
ax.bar(x + bw/2, v.predicted_purchases, bw, color=ORANGE, label='predicted')
ax.set_xticks(x, [f"{int(f)}{'+' if f == 4 else ''}\\n(n={c:,})" for f, c in zip(v.freq_cal, v.customers)])
ax.set_xlabel('repeat purchases before Mar 2018'); ax.set_ylabel('avg purchases Mar–Aug 2018')
ax.set_title('BG/NBD: predicted vs actual future purchases'); ax.legend(); ax.grid(axis='x', visible=False)
save(fig, 'clv_validation'); plt.show()"""),
md("""**Reading it:** totals are accurate (±15%) and the model works well for the 98% with 0–1 repeats.
For the few heavy repeaters (2+ repeats, ~65 customers) it over-predicts — small samples.
Individual ranking is modest (AUC ≈ 0.59): with 97% one-time buyers, history alone says little about
*who* will return. Milestone 5's churn model adds behavioural features for that."""),
md("## 5. CLV results"),
code("""t = q(\"\"\"select clv_tier, count(*) customers, round(avg(clv_12m)::numeric, 2) avg_clv_12m,
                  round(sum(clv_12m)::numeric) total_clv_12m, round(avg(historical_revenue)::numeric, 2) avg_historical,
                  round(avg(repeat_purchases)::numeric, 3) avg_repeat_purchases
           from ml.customer_clv group by 1
           order by array_position(array['Platinum','Gold','Silver','Bronze'], clv_tier)\"\"\")
t['share_of_clv_pct'] = 100 * t.total_clv_12m / t.total_clv_12m.sum(); t"""),
code("""tot = q(\"\"\"select (select sum(clv_12m) from ml.customer_clv) clv_12m,
                  (select sum(revenue) from analytics.sales_monthly where year_month between '2017-09' and '2018-08') last_12m_revenue\"\"\")
c12, r12 = float(tot.clv_12m[0]), float(tot.last_12m_revenue[0])
print(f"Expected revenue from EXISTING customers next 12 months: R${c12:,.0f}")
print(f"Revenue in the last 12 months:                          R${r12:,.0f}")
print(f"=> existing customers are expected to deliver only {c12/r12:.1%} of a year's revenue; the rest must come from new customers.")"""),
code("""q(\"\"\"select c.customer_key, c.clv_tier, round(c.clv_12m::numeric,2) clv_12m, round(c.historical_revenue::numeric,2) historical_revenue,
          c.repeat_purchases, round(c.expected_purchases_12m::numeric,3) exp_purchases_12m, r.segment rfm_segment, s.cluster_name
   from ml.customer_clv c join analytics.customer_rfm r using (customer_key) join ml.customer_segments s using (customer_key)
   order by c.clv_12m desc limit 10\"\"\")"""),
code("""q(\"\"\"select s.cluster_name, count(*) customers, round(avg(c.clv_12m)::numeric, 2) avg_clv_12m,
          round(100.0 * count(*) filter (where c.clv_tier = 'Platinum') / count(*), 1) platinum_pct
   from ml.customer_clv c join ml.customer_segments s using (customer_key) group by 1 order by 3 desc\"\"\")"""),
md("## 6. Key findings\nSee `docs/segmentation_clv_findings.md`."),
]

# =====================================================================
CHURN = [
md("""# 04 · Churn Prediction
Produced by `python -m ml.run_all churn`; this notebook reads the results from the `ml` schema.

**Definition.** At a snapshot date, a customer has **churned** if they place **no order in the next 180 days**.
Because ~98.5% of Olist customers never come back, we model the rare event *"will buy again"* and report
`churn_probability = 1 − P(buy again)`. The business value is in **ranking**: who is most / least likely to return.

**No-leakage design.** Features use only data before each snapshot. Train: 2017-03-01 and 2017-09-01
(6 months apart, so label windows never overlap). Test: 2018-03-01 (outcome = Mar–Aug 2018).
Model chosen by 5-fold cross-validation grouped by customer."""),
SETUP,
md("## 1. How rare is coming back?"),
code("""r = q("select metrics from ml.model_runs where model_name='churn' order by run_id desc limit 1").metrics[0]
print(f"Test snapshot: {r['test_customers']:,} customers, {r['test_returned']} bought again within 180 days "
      f"({r['base_rate']:.2%}) -> churn rate {1 - r['base_rate']:.2%}")"""),
md("## 2. Model comparison on the test snapshot"),
code("""cmp_ = q("select * from ml.churn_model_comparison")
cmp_[['model','selected','cv_pr_auc','roc_auc','pr_auc','capture_top10pct','capture_top20pct','lift_top10pct','brier']]"""),
md("""**Reading it.** ROC-AUC 0.5 = random, 1.0 = perfect. All approaches land around **0.59**, and the
simple rule *"most orders first, then most recent"* is as good as machine learning here. The selected
LightGBM model finds **~21% of returning customers in its top 10%** (2.1× random) and adds probabilities
and per-customer reasons, which the rule cannot.

> During development, monthly overlapping snapshots gave a validation AUC of 0.85 — that was **leakage**
> (the same purchase appeared as a label in neighbouring snapshots). The clean test shows ~0.59. We report the honest number."""),
md("## 3. Lift by decile (test snapshot)"),
code("""d = q("select * from ml.churn_deciles order by decile")
fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
axes[0].bar(d.decile, d.actual_repurchase_rate * 100, color=BLUE, width=0.7)
axes[0].axhline(d.returned.sum() / d.customers.sum() * 100, color=TEXT_2, ls='--', lw=0.8)
axes[0].text(10.4, d.returned.sum() / d.customers.sum() * 100, ' average', color=TEXT_2, va='center')
axes[0].set_xticks(d.decile); axes[0].set_xlabel('decile (1 = most likely to return)'); axes[0].set_ylabel('% who bought again')
axes[0].set_title('Actual repurchase rate by predicted decile'); axes[0].grid(axis='x', visible=False)
axes[1].plot(np.r_[0, d.decile * 10], np.r_[0, d.cumulative_capture * 100], color=BLUE, marker='o', label='model')
axes[1].plot([0, 100], [0, 100], color=TEXT_2, ls='--', lw=0.8, label='random')
axes[1].set_xlabel('% of customers contacted'); axes[1].set_ylabel('% of returning customers reached')
axes[1].set_title('Cumulative gains'); axes[1].legend(loc='lower right')
save(fig, 'churn_lift'); plt.show()
d"""),
md("## 4. What drives the prediction?"),
code("""imp = q("select * from ml.churn_feature_importance order by mean_abs_contribution desc limit 12").iloc[::-1]
fig, ax = plt.subplots(figsize=(9, 4.4))
ax.barh(imp.feature, imp.mean_abs_contribution, color=BLUE, height=0.65)
ax.set_xlabel('average |contribution| to the prediction'); ax.set_title('Top 12 churn drivers'); ax.grid(axis='y', visible=False)
save(fig, 'churn_drivers'); plt.show()
imp.iloc[::-1][['feature','mean_abs_contribution','direction']]"""),
md("## 5. Scoring today's customers (snapshot 2018-09-01)"),
code("""q(\"\"\"select risk_band, count(*) customers, round(avg(repurchase_probability)::numeric * 100, 2) avg_buy_again_pct,
          round(sum(historical_revenue)::numeric) historical_revenue, round(sum(value_at_risk)::numeric) value_at_risk
   from ml.churn_scores group by 1 order by 3 desc\"\"\")"""),
code("""q(\"\"\"select recommended_action, count(*) customers, round(sum(value_at_risk)::numeric) value_at_risk
   from ml.churn_scores group by 1 order by 3 desc\"\"\")"""),
md("### Top 10 high-value customers at high risk (win-back list for the CRM team)"),
code("""q(\"\"\"select c.customer_key, round(c.historical_revenue::numeric) spent, round(c.churn_probability::numeric, 4) churn_p,
          c.reason_1, c.reason_2, c.reason_3, r.segment rfm_segment
   from ml.churn_scores c join analytics.customer_rfm r using (customer_key)
   where c.risk_band = 'High' order by c.historical_revenue desc limit 10\"\"\")"""),
md("### Most common churn reasons"),
code("""q(\"\"\"select regexp_replace(reason_1, '[0-9.,]+', 'N', 'g') reason_pattern, count(*) customers
   from ml.churn_scores group by 1 order by 2 desc limit 10\"\"\")"""),
md("## 6. Key findings\nSee `docs/churn_findings.md`."),
]

# =====================================================================
FORECAST = [
md("""# 05 · Sales & Demand Forecasting
Produced by `python -m ml.run_all sales_forecast demand_forecast`; this notebook reads the `ml` schema.

Questions answered: **What will sales look like next month?** · **Which products are likely to have high demand?**

Method in one line: compare simple baselines against smarter models on **past periods we already know**
(rolling-origin backtest), use the winner, and give an honest uncertainty band from its backtest errors."""),
SETUP,
md("## 1. A data problem first: the extract ends mid-August 2018"),
code("""d = q("select date, orders from analytics.sales_daily where date >= '2018-06-01' order by date")
d['date'] = pd.to_datetime(d.date)
fig, ax = plt.subplots(figsize=(10, 3.4))
ax.plot(d.date, d.orders, color=BLUE)
ax.axvline(pd.Timestamp('2018-08-21'), color=NEG, ls='--', lw=1)
ax.text(pd.Timestamp('2018-08-21'), d.orders.max() * 0.9, '  data complete until 2018-08-21', color=NEG)
ax.set_title('Daily orders, Jun–Aug 2018'); ax.set_ylabel('orders')
save(fig, 'data_cutoff'); plt.show()"""),
md("Orders fall from ~250/day to ~10/day — that is the export ending, not customers leaving. Models train on data **up to 2018-08-21**."),
md("## 2. Sales forecast — which model?"),
code("""bt = q("select * from ml.forecast_backtest")
summary = bt.groupby(['metric','model'])[['wape_daily','mape_weekly','total_error_pct']].mean().round(1)
summary"""),
md("""* **WAPE daily** = average daily error as % of actual. **MAPE weekly** = average weekly error.
  **Total error** = how far off the 90-day total was (+ = over-forecast).
* **Holt-Winters** wins (total within ~2–3%). **Prophet over-forecasts** (+17–24%): it extends 2017's
  fast growth into 2018, when sales had already plateaued. The simple seasonal baseline is almost as good —
  a sign that sales in 2018 were stable."""),
md("## 3. Revenue forecast to end of November 2018"),
code("""f = q("select * from ml.sales_forecast where metric = 'revenue' order by date")
f['date'] = pd.to_datetime(f.date)
w = f.set_index('date')[['actual','forecast','lower','upper']].resample('W-SUN').sum(min_count=1)
w = w.loc['2017-09-01':]
hist, fut = w[w.actual.notna() & (w.index <= '2018-08-19')], w[w.forecast.notna()].iloc[1:]
fig, ax = plt.subplots(figsize=(11, 4.2))
ax.plot(hist.index, hist.actual, color=BLUE, label='actual (weekly)')
ax.plot(fut.index, fut.forecast, color=ORANGE, ls='--', label='forecast (weekly)')
ax.fill_between(fut.index, fut.lower, fut.upper, color=ORANGE, alpha=0.15, lw=0, label='90% band (approx.)')
ax.annotate('Black Friday 2017', (pd.Timestamp('2017-11-26'), hist.actual.max()), xytext=(10, -5),
            textcoords='offset points', color=TEXT_2)
ax.annotate('Black Friday 2018 (forecast)', (pd.Timestamp('2018-11-25'), fut.forecast.max()), xytext=(-170, -5),
            textcoords='offset points', color=TEXT_2)
money(ax); ax.set_title('Weekly revenue: actual and forecast'); ax.legend(loc='upper left')
save(fig, 'sales_forecast'); plt.show()"""),
code("""m = q("select * from ml.sales_forecast_monthly order by metric desc, month")
m"""),
code("""act = q("select year_month, revenue from analytics.sales_monthly where is_complete_month and year_month >= '2018-03'")
print('Recent complete months:', ', '.join(f"{r.year_month} R${r.revenue/1e6:.2f}M" for r in act.itertuples()))
r = m[m.metric == 'revenue']
print('Forecast:              ', ', '.join(f"{r.month} R${r.forecast/1e6:.2f}M (R${r.lower/1e6:.2f}–{r.upper/1e6:.2f}M)" for r in r.itertuples()))
print('Run-rate scenario:     ', ', '.join(f"{r.month} R${r.recent_runrate_scenario/1e6:.2f}M" for r in r.itertuples()))"""),
md("""**Two readings of the future.** Holt-Winters (best backtest) assumes sales return to the 2018 average.
But Aug 1–21 2018 ran ~30% above July. If that jump is real, the *run-rate scenario* is closer.
Plan inventory for the base forecast, and keep the gap as upside / safety stock."""),
md("## 4. Demand forecast by category"),
code("""dbt = q("select model, avg(wape) wape from ml.demand_backtest where series = 'ALL' group by 1 order by 2")
dbt.round(1)"""),
md("""The **8-week moving average beats both smarter models** on weekly category demand: the series are noisy
and had no stable trend in 2018, so trend-following models chase noise. Using the simplest model that wins
is the right call; the backtest WAPE per category tells planners how much to trust each number."""),
code("""sm = q("select * from ml.demand_summary order by change_pct desc")
sm[['category','last_13w_units','next_13w_excl_black_friday','change_pct','trend','black_friday_week_units','backtest_wape']].round(1)"""),
code("""p = sm.sort_values('change_pct')
fig, ax = plt.subplots(figsize=(9, 6))
ax.barh(p.category, p.change_pct, color=np.where(p.change_pct >= 0, BLUE, NEG), height=0.65)
ax.axvline(0, color=TEXT_2, lw=0.8)
for x in (-10, 10): ax.axvline(x, color=GRID, ls='--', lw=0.8)
ax.set_xlabel('% change: next 13 weeks vs last 13 weeks (excl. Black Friday)')
ax.set_title('Category demand momentum'); ax.grid(axis='y', visible=False)
save(fig, 'demand_momentum'); plt.show()"""),
code("""df = q(\"\"\"select week_start, category, coalesce(units_actual, units_forecast) units, is_forecast
            from ml.demand_forecast where category in ('health_beauty','bed_bath_table','watches_gifts')
              and week_start >= '2017-09-01' order by week_start\"\"\")
df['week_start'] = pd.to_datetime(df.week_start)
fig, ax = plt.subplots(figsize=(11, 4))
for c, col in zip(['health_beauty','bed_bath_table','watches_gifts'], [BLUE, ORANGE, AQUA]):
    s_ = df[df.category == c]
    h, f_ = s_[~s_.is_forecast], s_[s_.is_forecast]
    ax.plot(h.week_start, h.units, color=col, label=c.replace('_', ' '))
    ax.plot(pd.concat([h.tail(1), f_]).week_start, pd.concat([h.tail(1), f_]).units, color=col, ls='--')
ax.set_ylabel('units / week'); ax.set_title('Top 3 categories: weekly units (dashed = forecast)'); ax.legend(loc='upper left')
save(fig, 'demand_top3'); plt.show()"""),
md("### Products likely to have the highest demand (next 13 weeks)"),
code("""q("select product_name, category, last_13w_units, round(next_13w_units_forecast::numeric) next_13w_forecast from ml.product_demand_forecast order by next_13w_units_forecast desc limit 15")"""),
md("## 5. Key findings\nSee `docs/forecasting_findings.md`."),
]

# =====================================================================
REVIEWS = [
md("""# 06 · Customer Reviews: Sentiment, Complaints & AI Summaries
Produced by `python -m ml.run_all sentiment review_topics review_summaries`.

Questions answered: **Are customers satisfied?** · **What are the most common complaints?** · **What do they like?**

| Step | How | Runs |
|---|---|---|
| Sentiment | `twitter-xlm-roberta-base-sentiment` (multilingual transformer) on 42K Portuguese review texts; star rating for reviews without text | locally, free |
| Topics | multilingual sentence embeddings + K-Means → complaint & praise themes, keywords, typical reviews | locally, free |
| Labels & summaries | Gemini names each theme, explains root cause & action, translates examples, summarises categories | Gemini API (cached; optional) |

Only review text and aggregate numbers are sent to Gemini — no customer or order identifiers."""),
SETUP,
code("""import json
from IPython.display import Markdown, display"""),
md("## 1. Executive summary (AI-generated from the numbers below)"),
code("""es = q("select * from ml.review_executive_summary").iloc[0]
if es.headline:
    display(Markdown(f"**{es.headline}**\\n\\n" + "\\n".join(f"- {p}" for p in json.loads(es.key_points))
                     + "\\n\\n**Actions**\\n\\n" + "\\n".join(f"{i+1}. {a}" for i, a in enumerate(json.loads(es.actions)))))
else:
    print("No Gemini key configured - executive summary skipped.")"""),
md("## 2. Are customers satisfied?"),
code("""s = q("select sentiment, source, count(*) n from ml.review_sentiment group by 1, 2")
tot = s.groupby('sentiment').n.sum(); print((tot / tot.sum() * 100).round(1).rename('% of all reviews').to_string())
q(\"\"\"select (metrics->>'agreement_with_stars')::float agreement, (metrics->>'text_reviews')::int text_reviews,
          (metrics->>'mismatches')::int strong_mismatches from ml.model_runs where model_name='review_sentiment'
   order by run_id desc limit 1\"\"\")"""),
code("""ct = q(\"\"\"select review_score, sentiment, count(*) n from ml.review_sentiment where source='text_model' group by 1, 2\"\"\")
pv = ct.pivot(index='review_score', columns='sentiment', values='n').fillna(0)
pv = (pv.div(pv.sum(axis=1), axis=0) * 100)[['negative','neutral','positive']]
fig, ax = plt.subplots(figsize=(9, 3.6)); left = np.zeros(len(pv))
for col, c in zip(pv.columns, [NEG, '#c3c2b7', BLUE]):
    ax.barh(pv.index.astype(str) + '★', pv[col], left=left, color=c, label=col, height=0.65, edgecolor=SURFACE, linewidth=2)
    left += pv[col].values
ax.set_xlabel('% of text reviews'); ax.set_title('What the TEXT says, by star rating'); ax.legend(loc='lower right', ncol=3)
ax.grid(axis='y', visible=False); save(fig, 'sentiment_by_stars'); plt.show()"""),
md("""Text and stars mostly agree. Note the **3★ reviews lean negative in text** — "average" ratings often hide a complaint.
**Mismatches** (e.g. 5★ with clearly negative text) are flagged in `ml.review_sentiment.mismatch` for human follow-up."""),
code("""m = q(\"\"\"select to_char(o.purchase_ts, 'YYYY-MM') ym, 100 * avg((s.sentiment='positive')::int) positive_pct,
                 100 * avg((s.sentiment='negative')::int) negative_pct
          from ml.review_sentiment s join core.fact_order o using (order_id)
          where o.in_analysis_period group by 1 order by 1\"\"\")
fig, ax = plt.subplots(figsize=(10, 3.6))
ax.plot(m.ym, m.positive_pct, color=BLUE, label='positive %'); ax.plot(m.ym, m.negative_pct, color=NEG, label='negative %')
ax.set_ylim(0, 100); ax.tick_params(axis='x', rotation=45); ax.legend(loc='center right'); ax.set_title('Sentiment over time')
save(fig, 'sentiment_trend'); plt.show()"""),
md("## 3. What are the most common complaints?"),
code("""t = q("select * from ml.review_topics where polarity = 'complaint' order by share_pct desc")
p = t.iloc[::-1]
fig, ax = plt.subplots(figsize=(10, 0.45 * len(t) + 1))
ax.barh(p.label, p.share_pct, color=NEG, height=0.65)
for y, (v, l) in enumerate(zip(p.share_pct, p.late_delivery_pct)):
    ax.text(v, y, f"  {v:.0f}%  (late: {l:.0f}%)", va='center', color=TEXT_2, fontsize=9)
ax.set_xlabel('% of complaints'); ax.set_title('Complaint themes (label: share; share of those orders delivered late)')
ax.grid(axis='y', visible=False); ax.set_xlim(0, p.share_pct.max() * 1.35); save(fig, 'complaint_topics'); plt.show()"""),
code("""pd.set_option('display.max_colwidth', 160)
t[['topic_id','label','share_pct','avg_stars','late_delivery_pct','description','root_cause','recommended_action']]"""),
code("""for r in t.head(4).itertuples():
    ex = json.loads(r.examples_en) if r.examples_en else json.loads(r.examples_pt)[:3]
    display(Markdown(f"**{r.label}** ({r.share_pct:.0f}% of complaints) — keywords: _{r.keywords}_\\n\\n" + "\\n".join(f"> {e}" for e in ex)))"""),
md("## 4. What do customers like?"),
code("""pr = q("select topic_id, label, share_pct, avg_stars, description, root_cause from ml.review_topics where polarity = 'praise' order by share_pct desc")
pr"""),
md("## 5. Category insights (AI summary per category)"),
code("""ci = q("select * from ml.category_review_insights order by negative_pct desc")
ci[['category','reviews','avg_stars','negative_pct','complaint_mix','summary','recommendation']]"""),
md("## 6. Key findings\nSee `docs/review_insights_findings.md`."),
]


def build(name: str, cells, execute: bool = True):
    nb = nbf.v4.new_notebook()
    nb.cells = cells
    nb.metadata["kernelspec"] = {"name": "cbi", "display_name": "CBI (.venv)", "language": "python"}
    if execute:
        ExecutePreprocessor(timeout=600, kernel_name="cbi").preprocess(nb, {"metadata": {"path": str(HERE)}})
    path = HERE / name
    nbf.write(nb, path)
    print(f"wrote {path}")


if __name__ == "__main__":
    run = "--no-exec" not in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("--")]   # e.g. `03` to build one notebook
    for name, cells in [("01_eda.ipynb", EDA), ("02_statistical_analysis.ipynb", STATS),
                        ("03_segmentation_clv.ipynb", SEG), ("04_churn.ipynb", CHURN),
                        ("05_forecasting.ipynb", FORECAST), ("06_reviews_nlp.ipynb", REVIEWS)]:
        if not only or any(name.startswith(o) for o in only):
            build(name, cells, run)
