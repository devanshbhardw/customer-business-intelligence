# Churn Prediction — Findings (Milestone 5)

Source: `notebooks/04_churn.ipynb`; tables `ml.churn_scores`, `ml.churn_model_comparison`,
`ml.churn_deciles`, `ml.churn_feature_importance`. Re-run with `python -m ml.run_all churn`.

## Definition
A customer has **churned** if they place **no order in the 180 days after a snapshot date**.
In this dataset that describes **98.8%** of customers. A model that says "everyone churns" would be
98.8% accurate and completely useless. So the model predicts the rare event *"will buy again"*, and
its value lies in **ranking** customers: who to spend retention budget on, and who not to.

## How it was built (and kept honest)
- **Point-in-time features** (`ml/features.py`): 47 features per customer using only data before the
  snapshot — recency, tenure, orders, spend (log scale), basket size, categories, reviews, late deliveries,
  delivery time, instalments, freight share, payment type, region, category.
  Synthetic data (returns, web sessions) is **excluded**.
- **Training** snapshots 2017-03-01 and 2017-09-01 (6 months apart so the outcome windows never overlap).
  **Test** snapshot 2018-03-01, outcome Mar–Aug 2018 — completely in the future of the training data.
- **Model choice** by 5-fold cross-validation grouped by customer. Candidates: logistic regression,
  two LightGBM configurations, and a simple business rule as a baseline.
- **Leakage caught during development:** monthly overlapping snapshots produced a validation ROC-AUC of
  **0.85** but only **0.55** on the clean test, because the same future purchase appeared as a label in
  neighbouring snapshots. The design was changed; the numbers below are from the clean setup.
- Removed `last_purchase_month` (captured the season of the snapshot, not customer behaviour) and moved
  money features to a log scale (single R$5–13K orders were distorting the linear model).

## Results on the test snapshot (56,622 customers, 669 came back)

| Model | ROC-AUC | Top 10% finds | Lift |
|---|---|---|---|
| Rule: most orders, then most recent | 0.587 | 20% of returners | 2.0× |
| Logistic regression | 0.592 | 18% | 1.8× |
| **LightGBM (shallow) — selected** | **0.597** | **21%** | **2.1×** |
| LightGBM (medium) | 0.588 | 19% | 1.9× |

**Plain English:** contacting the model's top 10% reaches about twice as many returning customers as
contacting a random 10%; the top 20% reaches a third of them. That is useful for **prioritising** a
campaign but far from a crystal ball. The project target of ROC-AUC ≥ 0.75 is **not reachable** with
this data: for one-time buyers, whether they return is close to random given what Olist records.
**A simple rule performs almost as well** — worth knowing before investing in complex models.

The ML model is still used in the platform because it adds what the rule cannot:
a probability per customer, **three readable reasons per customer**, and it uses review / delivery
signals for one-time buyers where the rule has nothing to go on.

## Accuracy review: what else was tried (Nov 2026)
After the first version, seven more ideas were tested to raise ROC-AUC. Selection always used cross-validation on the
training snapshots, and the 2018 test was looked at only afterwards.

| Attempt | CV ROC-AUC | Test ROC-AUC | Top-10% capture | Adopted? |
|---|---|---|---|---|
| Current model (LightGBM shallow, 2 snapshots) | 0.575 | **0.597** | 20.8% | ✅ kept |
| 7 monthly training snapshots (3× more rows) | 0.575 | 0.589 | 20.8% | ❌ worse |
| Logistic regression + LightGBM rank-average | 0.580 | 0.602 | 21.5% | ❌ within noise |
| New features: past repeat-rate of the customer's category, state, zip area and seller; customer–seller distance; product popularity; price vs category | 0.591–0.602 | 0.594 | 20.6–21.1% | ❌ better CV, worse test (doesn't carry over to a new period) |
| Very regularised LightGBM (4 leaves, ≥500 customers per leaf) | 0.586 | 0.598 | 22.4% | ❌ loses on the pre-set selection metric (PR-AUC); +0.001 is noise |
| Bagging 10 regularised models | 0.582 | 0.598 | 21.8% | ❌ |
| Bagged model + business rule | 0.583 | 0.602 | 22.0% | ❌ within noise |

**Why it stops at ~0.60.** For one-time buyers (97% of customers) the return rate is 1.1%, and even the most
informative single new feature only reaches AUC 0.54 on its own. The data simply doesn't record what makes a
one-time buyer come back: marketing contact, competitor prices, life events. With 669 returners in the test, AUC has a
standard error of about ±0.01, so every variant above (0.589–0.602) is statistically the same model. Raising the
selection metric until a test number looks better would be overfitting to the test, so the original model is kept.

**What would genuinely raise it:** data Olist doesn't have, such as e-mail/app engagement, website visits (real, not
synthetic), loyalty membership, or customer service contacts. Alternatively, a longer history with more repeat buyers.

## Second dataset: the same method where customers really repeat (UCI Online Retail II)
To check that the ~0.60 ceiling comes from Olist's data and not from the method, the churn pipeline was run on a
second **real** dataset: UCI *Online Retail II* (UK online gift retailer, Dec 2009 – Dec 2011, 5,878 customers,
36,969 invoices, many repeat and wholesale buyers). Script: `ml/churn/online_retail.py`
(`python -m ml.run_all churn_retail`, downloads the data on first run).

Setup (same principles as Olist): active customers (bought in the last 365 days); churn = no purchase in the next
90 days; 6 quarterly training snapshots 2010-03 … 2011-06 with non-overlapping label windows; model chosen by grouped
5-fold CV ROC-AUC; honest test on snapshot 2011-09-01 (4,335 customers, 50.5% churned).

| Model (future test) | ROC-AUC | Accuracy | Recall (churners caught) | Churn rate in top-20% risk |
|---|---|---|---|---|
| Always guess the majority | 0.500 | 50.5% | – | 50.5% |
| Rule: days since last purchase | 0.709 | 67.2% | 67% | 71.9% |
| Logistic regression | 0.762 | 68.4% | 89% | 75.1% |
| **LightGBM — selected** | **0.763** | **68.5%** | **90%** | 74.7% |

**Conclusion:** with real repeat behaviour, the same features + LightGBM + time-based testing reach **ROC-AUC 0.76**
and clearly beat the simple rule (0.71). Olist's 0.60 is a property of Olist (97% one-time buyers), not of the
approach. Strongest signals: spend and number of purchases in the last 90 days, regularity of purchase gaps,
recency. Outputs: `ml.retail_churn_scores` (4,264 customers scored at 2011-12-10), `ml.retail_churn_comparison`,
`ml.retail_churn_feature_importance`. This dataset is a separate business and is not shown in the Olist dashboards.

## What drives the prediction
| Signal | Effect |
|---|---|
| Instalments | Customers who pay in instalments are more likely to return |
| Recency | The longer since the last order, the more likely to churn |
| Delivery time / last delay | Slow deliveries push towards churn |
| Order value | Very large one-off purchases (appliances, electronics) rarely repeat |
| Region | Northeast customers churn more (slower, later deliveries) |
| Review score | Higher reviews → slightly more likely to return |
| Number of orders | 3+ orders → 17% return vs 1.1% for one-time buyers (strongest single rule) |

## Today's scores (snapshot 2018-09-01, 94,983 customers)
| Risk band | Customers | Chance to buy again (6 mo) | Recommended action |
|---|---|---|---|
| Low (top 10%) | 9,499 | 2.7% | Nurture: loyalty perks, no discount needed |
| Medium (next 30%) | 28,495 | 1.3% | Personalised recommendations; discount for high-value |
| High (bottom 60%) | 56,989 | 0.8% | High-value → personal win-back; rest → cheap automated email |

- **11,851 high-value, high-risk customers** (top 20% by spend) are the priority win-back list —
  each has three reasons attached (e.g. *"Last order 500 days ago · Deliveries take 33 days · Average review 1★"*).
- Most common top reason: **"Last order N days ago"** (46%), then single-instalment payment, high shipping share.

## Recommended actions
1. Use the **Low-risk band** for loyalty perks *without discounts* (they are likely to return anyway).
2. Spend win-back budget on **high-value, high-risk** customers; use cheap automated emails for the rest.
3. Fix the causes the model points to: **slow / late delivery** and **Northeast logistics**.
4. Make the **second purchase** the KPI: customers with 2+ orders are 3–16× more likely to keep buying.
5. Re-train monthly (`python -m ml.run_all churn`) and track ROC-AUC / top-10% capture in `ml.model_runs`.

## Limitations
- ROC-AUC ~0.6: ranking power is modest; probabilities are low for everyone (base rate 1.2%).
- "Value at risk" ≈ historical revenue × churn probability, so it is close to historical revenue for all.
- Reasons are model explanations (feature contributions), not proven causes.
