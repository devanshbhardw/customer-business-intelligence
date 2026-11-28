# Model Cards

One card per model: what it is for, what it was trained on, how it was tested, and where it should **not** be trusted.
All models use the snapshot date **2018-09-01** as "today", write results to the `ml` schema, and log each run
(parameters and metrics) in `ml.model_runs`. Retrain everything with `python -m ml.run_all`, or one job with
`python -m ml.run_all <job>`. The latest metrics are shown on the web **Model health** page and the Power BI **Model Quality** page.

Shared rules:
- Features are computed **point-in-time**: only data before the snapshot is used.
- Evaluation always looks **forward in time**: train on the past, test on a later period.
- Synthetic data (cost, returns, web sessions) is **never used as a model input**.
- Every model is compared with a simple baseline.

---

## 1. Customer segmentation — K-Means (`segmentation`)
| | |
|---|---|
| Purpose | Behavioural customer groups with a recommended action each |
| Input | 94,990 customers × 9 standardised features: recency, log spend, orders, items per order, average review, share of late orders, delivery days, instalments, freight share |
| Method | K-Means, k = 3…8 compared, **k = 7** (best silhouette inside the actionable 4–7 range); clusters named automatically from their two most distinctive traits |
| Quality | Silhouette **0.20** (overlapping groups, normal for customer behaviour); consistent with RFM (every *Dormant* customer is in RFM At Risk/Hibernating/Lost) |
| Output | `ml.customer_segments`, `ml.segment_profiles` |
| Don't use for | Hard rules about one customer. The groups overlap |

## 2. Customer lifetime value — BG/NBD + Gamma-Gamma (`clv`)
| | |
|---|---|
| Purpose | Expected purchases and revenue per customer in the next 6 and 12 months; CLV tiers |
| Method | `lifetimes` BG/NBD (purchase frequency) + Gamma-Gamma (spend per order, **unpenalised**, with an automatic sanity check that mean spend stays within 50% of the observed mean) |
| Validation | Train to Feb 2018, predict Mar–Aug 2018. Purchases +14%, revenue +15% vs actual; AUC 0.59 for "will return"; top 10% = 21% of repeat purchases |
| Output | `ml.customer_clv` (tiers Platinum 10% / Gold 20% / Silver 30% / Bronze 40%) |
| Don't use for | Ranking individuals precisely (98% have no repeat history); profit-based CLV (cost data is synthetic). `prob_alive` is 1.0 for one-time buyers by design, so use the churn model instead |

## 3. Churn prediction — LightGBM (`churn`)
| | |
|---|---|
| Purpose | Probability a customer buys again in the next 180 days; risk band; 3 readable reasons; recommended action |
| Input | 47 point-in-time features (recency, tenure, orders, log spend, basket, categories, reviews, late deliveries, delivery time, instalments, freight share, payment type, region) |
| Training | Snapshots 2017-03-01 and 2017-09-01 (non-overlapping outcome windows); 5-fold CV grouped by customer; candidates: business rule, logistic regression, 2 LightGBM configurations |
| Test | Snapshot 2018-03-01 → outcome Mar–Aug 2018 (56,622 customers, 669 returned). **ROC-AUC 0.597**, PR-AUC 0.022 (base rate 1.2%), top-10% capture 21% (2.1× lift), top-20% capture 34% |
| Explanations | SHAP contributions → three reasons per customer (`ml.churn_scores.reason_1..3`), global drivers in `ml.churn_feature_importance` |
| Known issue fixed | Overlapping monthly snapshots leaked labels (validation 0.85 vs test 0.55); replaced by the design above |
| Don't use for | Judging an individual customer, or automatic decisions. It ranks only modestly better than "most orders, then most recent" (0.587) |

## 3b. Churn on a second dataset — UCI Online Retail II (`churn_retail`)
| | |
|---|---|
| Purpose | Show the churn method on real data with many repeat buyers (Olist has 97% one-time buyers) |
| Data | UCI Online Retail II, UK online gift retailer 2009–2011, CC BY 4.0, downloaded automatically to `data/external/` |
| Definition | Active customers (bought in the last 365 days); churn = no purchase in the next 90 days |
| Features | 19 point-in-time features: recency, tenure, invoices, spend, basket, purchase-gap mean/std, overdue ratio, 30/90/180/365-day activity, trend, cancellations, UK flag |
| Training | 6 quarterly snapshots 2010-03 … 2011-06 (non-overlapping label windows); grouped 5-fold CV ROC-AUC → LightGBM (0.769) over logistic regression (0.764) |
| Test | Snapshot 2011-09-01, 4,335 customers: **ROC-AUC 0.763**, accuracy 68.5% (majority 50.5%), recall 90%, rule baseline 0.709 |
| Output | `ml.retail_churn_scores`, `ml.retail_churn_comparison`, `ml.retail_churn_feature_importance` |
| Don't use for | Olist customers. It is a different business, used as evidence that the method works when the data allows |

## 4. Sales forecast — ensemble Holt-Winters + seasonal naive (`sales_forecast`)
| | |
|---|---|
| Purpose | Daily revenue and orders to 2018-11-30, with a 90% range; monthly table; run-rate scenario |
| Method | Rolling-origin backtest (5 cut-offs Feb–May 2018, 90-day horizon); seasonal naive vs Holt-Winters vs Prophet vs an **equal-weight average of Holt-Winters and seasonal naive**; Black Friday uplift measured once, removed before training, re-applied to 2018-11-23 |
| Accuracy (revenue) | Daily WAPE **19.4%** (HW 20.7%, seasonal naive 20.7%, Prophet 24.6%); **typical 90-day total error 7.5%** (HW 9.8%, naive 8.8%, Prophet 17.2%) |
| Accuracy (orders) | Daily WAPE 17.8%, typical 90-day total error 6.6% |
| Output | `ml.sales_forecast`, `ml.sales_forecast_monthly`, `ml.forecast_backtest` |
| Don't use for | Long horizons (only 20 months of history, one Black Friday). Re-forecast monthly |

## 5. Demand forecast — multi-window moving average (`demand_forecast`)
| | |
|---|---|
| Purpose | Weekly units for the top 20 categories + other, 13 weeks ahead; top 100 products by expected units |
| Method | Backtest of 8-week moving average vs **average of 4/8/13/26-week moving averages** vs damped Holt vs global LightGBM; Black Friday week uplift (×2.7) applied |
| Accuracy | WAPE **28.2%** (8-week MA 29.0%, Holt 34.7%, LightGBM 39.2%); Bed Bath & Table 14%, Health & Beauty 24%, small categories > 40% |
| Output | `ml.demand_forecast`, `ml.demand_summary`, `ml.product_demand_forecast`, `ml.demand_backtest` |
| Don't use for | Exact product-level stock. Product numbers are an allocation of the category forecast |

## 6. Review sentiment — transformer + model tuned on our reviews (`sentiment`)
| | |
|---|---|
| Purpose | Positive / neutral / negative per review (Portuguese) |
| Model | `cardiffnlp/twitter-xlm-roberta-base-sentiment` (local CPU, cached) **plus** a logistic regression trained on our own reviews: TF-IDF words (1–2-grams) + characters (2–5-grams) + the transformer's probabilities, label = star rating (1–2 / 3 / 4–5). No text → sentiment from the stars |
| Honest evaluation | Trained on reviews written before 2018-03-01, tested on 19.5K later reviews it never saw. Stored labels are 5-fold out-of-fold predictions |
| Quality | Agreement with the star rating on unseen later reviews: **86.6%** (transformer alone 75.1%, "always positive" 65.8%). 3★ reviews remain hard (mixed wording) |
| Mismatch flag | 855 strong text-vs-stars mismatches, flagged by the **independent** transformer (`sentiment_zero_shot`, `p_*`), because the tuned model learnt from stars |
| Output | `ml.review_sentiment` |

## 7. Complaint & praise themes — embeddings + K-Means + Gemini (`review_topics`, `review_summaries`)
| | |
|---|---|
| Purpose | What customers complain about / like, per theme and per category, in English |
| Method | `paraphrase-multilingual-MiniLM-L12-v2` embeddings → K-Means (11 complaint, 4 praise themes) → class-TF-IDF keywords → Gemini writes the label, root cause, action and English examples; per-category summaries |
| Quality | Silhouette 0.07 (complaints) / 0.16 (praise): short texts overlap. Shares are exact counts; labels are AI-written from real examples |
| Privacy | Only review text and aggregates are sent to Gemini; no customer or order IDs. Answers are cached in `ml.llm_cache` |
| Output | `ml.review_topics`, `ml.review_topic_assignments`, `ml.category_review_insights`, `ml.review_executive_summary` |

## 8. Product recommender — hybrid (`recommender`)
| | |
|---|---|
| Purpose | Top-10 products per customer, each with a reason; "customers also bought"; trending |
| Method | **Driven by the last purchase:** same-category bestsellers at a similar price ("Because you bought…"), blended with buy-again, item-item co-purchase (cosine), category affinity P(next category \| past), bestsellers in those categories (popularity × Bayesian-shrunk rating), trending fallback; guards: sold in the last 120 days, rating ≥ 3★, ≤ 6 per category |
| Validation | Weights tuned on Nov 2017–Feb 2018; test on 659 customers who returned Mar–Aug 2018: **HitRate@10 9.0%** (baseline 2.1%; previous version without the last-purchase source 9.3%), **category hit@3 37.5%** (baseline 11.5%; previous 37.9%) |
| Output | `ml.recommendations` (943K rows), `ml.similar_products`, `ml.category_affinity`, `ml.trending_products`, `ml.recommender_evaluation` |
| Don't use for | Claims about first-time buyers' accuracy (they can't be measured offline). Next step: an A/B test |

## 9. Ask AI — Gemini with a read-only SQL tool (web app)
| | |
|---|---|
| Purpose | Answer business questions in plain English from the database |
| Method | Gemini function calling with one tool, `run_sql`. The prompt holds a whitelist of tables and their columns, plus rules: always query, use the whole period unless asked, never average percentages |
| Safety | Single SELECT/WITH only, whitelisted schemas/tables (no raw, no system catalogs), no comments or `;`, run as `cbi_readonly` in a READ ONLY transaction, 8 s timeout, 200 rows; 21 guard tests |
| Quality | Every answer shows its SQL and data. Two early errors (an unweighted average of percentages, latest month only) were caught and fixed with prompt rules |
| Privacy | Query results are sent to Gemini (public, anonymised dataset) |
| Don't use for | Numbers you can't verify in the shown queries. Answers are AI-generated |
