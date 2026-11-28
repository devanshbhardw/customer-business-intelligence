# Segmentation & Customer Lifetime Value — Findings (Milestone 4)

Source: `notebooks/03_segmentation_clv.ipynb`; tables `ml.customer_segments`, `ml.segment_profiles`,
`ml.customer_clv`, `ml.model_runs`. Re-run with `python -m ml.run_all segmentation clv`.

## 1. Behavioural segmentation (K-Means)

**Method.** 9 behaviour features per customer (recency, log spend, orders, items per order,
avg review, share of late orders, delivery days, instalments, freight share), standardised,
K-Means with k = 3…8. **k = 7** chosen (best silhouette 0.20 inside the actionable 4–7 range).
A silhouette of ~0.2 means groups overlap — normal for customer behaviour — but each group has a
clearly different profile. Clusters are named automatically from their two most distinctive traits.

| Cluster | Customers | Revenue | What defines them | Action |
|---|---|---|---|---|
| Recent · Pay Upfront | 31.4% | 30.3% | Bought in the last ~4 months, few instalments, happy (4.34★) | Onboarding + second-purchase incentive |
| Instalment Payers · High Spenders | 12.9% | **27.8%** | Avg R$358, **8 instalments** | Promote interest-free instalments on premium items |
| Dormant · Pay Upfront | 22.2% | 17.6% | Last order ~14 months ago | Win-back with personalised recommendations |
| **Hit by Late Delivery · Slow Delivery** | 7.7% | 7.8% | **100% late, 32 days delivery, 2.58★** | Service recovery: apology voucher, fix carrier |
| High Shipping Share · Low Spenders | 20.8% | 6.3% | Avg R$50, freight = 37% of order | Free-shipping threshold to grow baskets |
| Repeat Buyers · High Spenders | 3.0% | 5.5% | 2+ orders, R$304 | Loyalty programme, referrals |
| Multi-item Baskets · High Spenders | 2.1% | 4.8% | ~4 items/order, R$385, lower reviews (3.46★) | Bundles; check multi-item fulfilment quality |

**Insights**
- **12.9% of customers who pay in instalments bring 27.8% of revenue.** Instalment offers are a revenue lever.
- **7,286 customers had every order arrive late** (avg 32 days) and are clearly unhappy — a concrete,
  reachable list for service recovery.
- **1 in 5 customers buys cheap items where shipping is over a third of the price** — a free-shipping
  threshold (e.g. R$99) could nudge them to add items.
- Multi-item baskets get worse reviews (3.46★) — likely split shipments arriving at different times.

RFM and K-Means agree where they should (all "Dormant" customers fall in RFM At Risk/Hibernating/Lost)
and complement each other: RFM says *how valuable*, K-Means says *why they behave that way*.

## 2. Customer Lifetime Value (BG/NBD + Gamma-Gamma)

**Validation** (trained to Feb 2018, predicted Mar–Aug 2018):

| Metric | Result |
|---|---|
| Repeat purchases | predicted 821 vs actual 720 (**+14%**) |
| Repeat revenue | predicted R$123K vs actual R$107K (**+15%**) |
| Ranking (AUC: who buys again) | **0.59** (0.5 = random) |
| Top-10% predicted customers | made 21% of the actual repeat purchases (2.1× lift) |

→ Accurate for **totals** (budgeting, forecasting the value of the customer base); only modest at
picking **individuals**, because 98% of customers have no repeat history to learn from.

**Fix made during development:** with a regularisation penalty, the Gamma-Gamma spend model blew up
the average spend to R$280 (real: R$148) and doubled the revenue forecast. It now runs unpenalised and
a built-in check stops the job if the model's mean spend drifts more than 50% from the observed mean.

**Results**
- Expected revenue from **existing** customers over the next 12 months: **R$255K — only 2.1% of a
  year's revenue (R$12.1M)**. The business runs almost entirely on new-customer acquisition.
- Tiers (by 12-month CLV): Platinum = top 10%, Gold = next 20%, Silver = next 30%, Bronze = rest.
  Platinum holds 31% of future value; its customers are mostly RFM *Champions*.
- The "Repeat Buyers · High Spenders" cluster has **6× the average CLV** (R$16 vs R$2.7) — 55% of them are Platinum.

## Recommended actions
1. **Retention is the biggest growth lever.** Even moving the repeat rate from 3% to 6% roughly
   doubles the value of the customer base. Start with the *Recent* cluster (31%, happy, just bought).
2. Run **service recovery** for the 7.3K "Hit by Late Delivery" customers before any marketing to them.
3. Test a **free-shipping threshold** on the low-spend / high-freight cluster.
4. Use **CLV tier** to cap acquisition and retention spend per customer (don't spend R$20 to retain a R$2 CLV).

## Limitations
- CLV uses **revenue**, not profit (profit margins in this dataset are synthetic).
- `prob_alive` from BG/NBD is 1.0 for one-time buyers by model design — use the churn model
  (Milestone 5) for "who is leaving".
- Web-session features are synthetic and were intentionally *not* used in segmentation.
