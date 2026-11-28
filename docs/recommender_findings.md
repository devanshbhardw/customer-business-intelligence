# Product Recommendations — Findings (Milestone 8)

Source: `ml/recommender/train.py`; tables `ml.recommendations`, `ml.similar_products`, `ml.category_affinity`,
`ml.trending_products`, `ml.recommender_evaluation`. Re-run: `python -m ml.run_all recommender` (~2 min).
Web app: **Recommendations** page and the **Customer 360** "Recommended products" card.

## What the data allows
| Fact | Value | Consequence |
|---|---|---|
| Customers who ever came back | 2,096 (≈3%) | Very little personal history to learn from |
| Products sold only once | 55% of 32,951 | Classic collaborative filtering (matrix factorisation) has almost nothing to learn |
| Returning customers who bought the **same category** again | **40%** | Category affinity is the strongest signal |
| Returning customers who **re-bought the same product** | **15%** | "Buy again" is worth offering |

## Method: hybrid recommender driven by the last purchase (6 sources, every recommendation has a reason)
1. **Buy again** — products the customer already bought (if still selling).
2. **Also bought** — item-item co-purchase similarity (cosine on shared customers).
3. **Category affinity** — P(next category | categories bought before), learnt from returning customers and
   multi-category baskets, smoothed towards overall popularity, recent purchases weighted more.
4. **Bestsellers in those categories** — popularity over the last 90 days × review quality (Bayesian-shrunk average).
5. **Trending** — fallback, and what brand-new visitors see.
6. **Last purchase ("Because you bought X")** — top-rated bestsellers in the **same category** as the products of the
   customer's most recent order, preferring a **similar price** (bought a R$97 perfume → perfumes around that price).
   Business requirement, always on and strongly weighted; its weight was tuned on the validation period.

Guards: only products sold in the last 120 days (likely in stock) and with an adjusted review ≥ 3★;
at most 6 of the 10 from one category (diversity — this *improved* category accuracy from 36.0% to 37.9%).
Blend weights tuned on Nov 2017–Feb 2018, then tested on a later period.

## Results (test: 659 customers who came back Mar–Aug 2018; model saw only data before March)
| | Right product in top 10 | Right category in top 3 |
|---|---|---|
| Baseline: recommend trending products | 2.1% | 11.5% |
| Hybrid, previous version (no last-purchase source) | 9.3% (4.4×) | 37.9% (3.3×) |
| **Hybrid driven by the last purchase — current** | **9.0% (4.2×)** | **37.5% (3.3×)** |

The last-purchase version changes accuracy by 2 customers out of 659, which is within noise. It was adopted because it
matches how the business wants recommendations to behave ("bought a perfume → show perfumes").

- 94,326 customers have a personal top 10 (943K recommendations); 12,367 different products are recommended.
- Sources of recommendation slots: **last purchase 54.3%**, category affinity 38.4%, buy again 6.0%, also bought 1.2%.
  Every customer has a "Because you bought…" item in their top 3.
- Example cross-sell links (lift = how much more likely than average): Bed Bath & Table → Home Comfort (14×),
  Furniture & Decor (2.2×); Telephony → Computers Accessories.

**Plain English:** predicting the *exact* product someone buys next is hard here, but the recommender is 4×
better than "show bestsellers", and it picks the right *category* for more than a third of returning customers —
good enough to personalise emails and home-page rows.

## Recommended use
1. **Post-purchase email** (7–30 days after an order): top 3 recommendations from the customer's list.
2. **Home page row** for logged-in customers; **trending** row for new visitors.
3. **Product page** "Customers also bought" from `ml.similar_products` where available.
4. **Category campaigns** using `ml.category_affinity` (e.g. target Bed Bath & Table buyers with Home Comfort).
5. Combine with churn: send recommendations to the **Medium-risk** band first (most likely to respond).

## Limitations
- Evaluated on returning customers only (the only ones whose next purchase is known); first-time buyers get
  category + trending suggestions whose quality cannot be measured offline — an A/B test is the next step.
- "Also bought" covers few products (14,794 product pairs) because co-purchase data is scarce.
- No stock or margin data: in production, filter out-of-stock items and consider margin in ranking.
