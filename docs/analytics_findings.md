# Analytics Findings (Milestone 3)

Source: `notebooks/01_eda.ipynb`, `notebooks/02_statistical_analysis.ipynb`, views in the
`analytics` schema. Period Jan 2017 – Aug 2018, completed orders, BRL.
Charts are saved in `docs/figures/`.

> ⚠️ Profit/margin, returns and web sessions are **synthetic** (see README). Findings marked
> **(synthetic)** show how the platform works, not real Olist facts.

## Answers to the business questions (problem statement §6)

| Question | Answer |
|---|---|
| What is our current revenue? | **R$15.68M** from 97,910 orders (avg order R$160). Last complete month (Jul 2018): R$1.04M |
| Monthly sales trend? | Fast growth through 2017 (Jan R$137K → Oct R$765K), **Black Friday peak Nov 2017 (R$1.17M)**, then a plateau of R$1.0–1.16M/month in 2018. YoY growth is slowing: +705% (Jan) → +51% (Aug) |
| Which products/categories earn most? | Health & Beauty (9.3% of revenue), Watches & Gifts (8.9%), Bed Bath & Table (7.7%), Sports & Leisure, Computer Accessories. **26% of products generate 80% of revenue** |
| Which regions perform best? | **Southeast = 64.6% of revenue** (São Paulo alone the largest state), then South 14.5%, Northeast 11.9%. North is smallest (2.6%) |
| Who are our most valuable customers? | Top spenders spent R$4.6K–13.7K; most bought once. RFM "Champions" (1.3% of customers) average R$322 |
| Which customers are loyal? | Very few: **only 3.0% of customers ever ordered twice**. Champions + Loyal = 2,432 customers |
| Which customers are at risk? | **"At Risk" = 14,030 high-spending customers (avg R$309) silent for ~400 days — 27.6% of all revenue**. This is the main retention target |

## Key findings

### Sales
1. **Black Friday is the single biggest day** — 6.9× the revenue of an average day (Nov 24 2017).
   Other holidays barely move sales (Labour Day 1.5×, Mother's Day 1.4×).
2. **Weekdays beat weekends**: Monday–Wednesday sit above trend, Saturday is the weakest day.
   Order *size* is the same on weekends (H6: not significant) — weekends just have fewer orders.
3. Peak shopping hours are 10:00–22:00 on weekdays (see `weekday_hour.png`).
4. Growth has stalled in 2018 (monthly revenue flat at ~R$1.0–1.15M Mar–Jul). *Correction (Milestone 6):
   the Olist extract tails off after 2018-08-21, so **August 2018 is incomplete** — its apparent −4% MoM
   is partly an artefact (`analytics.sales_monthly.is_complete_month`). The 2017 growth was
   new-customer acquisition; with 97% one-time buyers, **retention is the untapped lever**.

### Customers
5. **97% of customers buy only once**; month-1 retention per cohort is only ~0.3–0.7%.
   Customer value today depends almost entirely on acquisition.
6. In RFM, "At Risk" holds the largest revenue share (27.6%) — high-value one-time buyers
   who have gone quiet. Win-back campaigns here have the best upside.

### Delivery & satisfaction (strongest finding)
7. **Late delivery is the #1 driver of bad reviews** (H1, large effect r = 0.55):
   late orders average **2.56★ vs 4.29★** on time, and are **5.8× more likely** to get a 1–2★ review (H2: ρ = −0.23 with delivery days).
   Orders >5 days late average below 2★.
8. **Northeast and North are under-served**: 20–23 days average delivery, 14.4% late in the
   Northeast (vs 7.5% Southeast) and the lowest review scores (3.91 / 3.98).
9. Delivery problems spiked in **Feb–Mar 2018 (16–21% late)** — a logistics incident worth investigating.
10. Shipping *cost* share has almost no effect on reviews (H8: ρ = −0.03). It's **speed, not price**.

### Payments
11. Credit card = 78% of value; customers spread larger purchases over more instalments
    (H4: ρ = 0.46; median R$72 at 1 instalment vs R$206 at 7–10). **Instalment offers support higher AOV.**
12. Boleto (bank slip) is 18% of value — important for customers without cards.

### Surprising non-result
13. **A bad first review does NOT reduce repeat purchase** (H7: 2.9% vs 3.1%, not significant).
    Repeat purchase is rare for everyone, so churn modelling (Milestone 5) must rely on
    recency, spend, category and behaviour rather than satisfaction alone.

### Returns (synthetic)
14. Top return reasons: damaged/defective (19%), not as described (18%), changed mind (17%).
    Refunds total R$729K (5.4% of items).

## Recommended actions
| # | Action | Evidence | Owner |
|---|---|---|---|
| 1 | Fix delivery in the Northeast/North (regional carrier, local stock) and set honest delivery estimates | Findings 7, 8 | Operations |
| 2 | Proactive "your order is delayed" message + voucher when an order passes its estimated date | Finding 7 | CRM |
| 3 | Win-back campaign for the 14K "At Risk" high spenders | Finding 6 | Marketing |
| 4 | Second-purchase programme for new customers (onboarding emails, next-order discount) | Finding 5 | Marketing |
| 5 | Plan inventory and campaigns around Black Friday; schedule promos Mon–Wed | Findings 1, 2 | Sales |
| 6 | Promote interest-free instalments on high-value categories | Finding 11 | Sales |
| 7 | Investigate the Feb–Mar 2018 logistics incident | Finding 9 | Operations |
