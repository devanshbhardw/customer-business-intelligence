# Customer Review Insights — Findings (Milestone 7)

Source: `notebooks/06_reviews_nlp.ipynb`; tables `ml.review_sentiment`, `ml.review_topics`,
`ml.review_topic_assignments`, `ml.category_review_insights`, `ml.review_executive_summary`.
Re-run: `python -m ml.run_all sentiment review_topics review_summaries`.

## Pipeline
| Step | Method | Where it runs |
|---|---|---|
| Sentiment | `cardiffnlp/twitter-xlm-roberta-base-sentiment` on 42K Portuguese review texts, **then a classifier tuned on our own reviews** (TF-IDF + transformer probabilities); star rating used for the 57K reviews without text | Local CPU (~40 min first run, then only new reviews; tuning ~2 min) |
| Complaint & praise themes | Multilingual sentence embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) + K-Means, class-TF-IDF keywords | Local CPU (~10 min) |
| Labels, root causes, translations, summaries | Gemini (Flash models with automatic fallback), every answer cached in `ml.llm_cache` | Gemini API, ~31 requests |

Model choice: XLM-RoBERTa vs DistilBERT benchmarked on 2,000 reviews — similar overall agreement with stars,
XLM-RoBERTa much better at negative/neutral. int8 quantisation was tested and rejected (accuracy collapsed).
Only review text and aggregate statistics go to Gemini — no customer or order identifiers.

## Are customers satisfied?
**Mostly yes — 77.9% positive, 5.9% neutral, 16.2% negative; average 4.09★.**

- **Accuracy review (update):** the transformer alone agreed with the star rating on 75% of later reviews.
  A classifier tuned on our own reviews (trained on reviews before March 2018) reaches **86.6%** on the
  19.5K reviews written after that date, which it never saw. Remaining disagreements are mostly 3★ reviews.
- **3★ reviews hide complaints:** read by the independent transformer, their text is 41% negative vs 24% positive. Treat 3★ as an early warning, not "OK".
- **855 strong mismatches** (e.g. 4–5★ with clearly negative text) are flagged in `ml.review_sentiment.mismatch`
  for customer-service follow-up.

## What are the most common complaints? (13,705 complaint reviews, 11 themes)
| Theme (Gemini label) | Share | Avg ★ | Orders late |
|---|---|---|---|
| Delivery failures & unresponsive support | 13.7% | 1.5 | 24% |
| Defective or damaged products received | 11.6% | 1.9 | 7% |
| Non-delivery & shipping delays | 10.8% | 1.2 | **50%** |
| Seller non-delivery & incorrect items | 10.3% | 1.7 | 30% |
| Significant delivery delays | 10.1% | 1.8 | **49%** |
| Incomplete deliveries & missing items | 9.8% | 1.4 | 6% |
| Product quality & misrepresentation (colour/photo/material) | 9.7% | 2.1 | 6% |
| Defective or incomplete products | 6.9% | 1.9 | 5% |
| Slow delivery times | 6.7% | 2.4 | 20% |
| Non-receipt of orders marked delivered | 6.6% | 1.6 | 29% |
| Delayed & missing deliveries | 3.9% | 2.0 | 21% |

Grouped:
- **Delivery & fulfilment (not received, late, slow, marked delivered but missing): ~52%** of complaints
  (~62% including seller wrong-item/non-delivery).
- **Product problems (defective, damaged, not as pictured): ~28%.**
- **Missing items in multi-item orders: ~10%** — consistent with the lower reviews for multi-item baskets found in Milestone 4.
- Support responsiveness appears inside the largest theme: customers who contact the store and get no answer.

## What do customers like? (4 themes)
General praise & recommendation (31%), product quality (28%), **early / on-time and accurate delivery (27%)**,
reliable store (14%). Delivery is both the #1 complaint and a top-3 reason for praise — it is the lever.

## Categories (AI summaries for the 15 biggest)
Highest share of negative reviews: **Telephony (15.9%)**, **Bed Bath & Table (15.3%)**, **Furniture & Decor (15.2%)**,
Computers Accessories (~15%). Examples of Gemini's per-category recommendations:
- Telephony: stricter pre-shipment quality checks; audit sellers with high defect rates.
- Bed Bath & Table: enforce accurate product descriptions/photos; SLA tracking for shipping.
- Furniture & Decor: audit logistics partners; stop false "delivered" scans and severe delays.

## Recommended actions
1. **Delivery reliability first** — carrier SLAs, realistic delivery promises, and investigation of "marked
   delivered but not received" cases (Milestones 3–5 reach the same conclusion from different data).
2. **Proactive communication** for delayed or split shipments (tell customers before they complain).
3. **Customer-support response time** — the largest complaint theme includes unanswered contact attempts.
4. **Seller quality programme** for wrong/defective items and misleading photos, starting with Telephony,
   Bed Bath & Table, Furniture & Decor.
5. Route **3★ reviews and text/star mismatches** to customer service for follow-up.

## Limitations & honesty notes
- Clusters of short texts overlap (silhouette 0.07 complaints / 0.16 praise); themes are useful summaries, not exact categories.
- Labels, translations and summaries are **AI-generated** from real reviews and verified numbers; the
  executive summary is regenerated text — use the tables above for exact figures.
- Gemini free tier hit rate limits (429) and overload (503) during the run; the wrapper retries, falls back across
  models and caches results. Without a key, keyword labels are used and everything else still works.
