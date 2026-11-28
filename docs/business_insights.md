# Business Insights Report

**AI-Powered Customer & Business Intelligence Platform** · Olist Brazilian e-commerce data, Jan 2017 – Aug 2018
· Snapshot date for predictions: 1 Sep 2018 · All money in Brazilian Reais (R$)

This report answers every question in §6 of the problem statement, using numbers produced by the platform. Each
answer says where to see it live: the web app at http://localhost:3000 and the Power BI report pages.

> **Read this first.** Revenue = item price + freight of completed orders. **August 2018 is incomplete**
> (the data ends on 21 Aug). Product cost/profit, returns and website sessions are **synthetic**: Olist does not
> contain them, so they were generated to demonstrate the analysis. Those figures are marked *(synthetic)*.

---

## 1. Executive summary

1. **The business grew fast, then levelled off.** Revenue reached **R$15.7M** from 97,910 orders. Jan–Jul 2018
   was **+161%** on Jan–Jul 2017, but monthly revenue has been flat at **R$1.0–1.16M since January 2018**.
2. **Growth came almost entirely from new customers.** **97% of customers bought only once**, and existing
   customers are expected to bring just **R$255K in the next 12 months (~2% of annual revenue)**. Getting
   customers to make a **second purchase** is the biggest untapped lever.
3. **Late delivery is the #1 driver of unhappy customers.** Late orders average **2.56★ vs 4.29★** on time, and
   **about half of all written complaints are about delivery**. Rio de Janeiro (13.5% late) and the Northeast
   (14.4% late, 20+ days to deliver) are hit hardest.
4. **Most customers are satisfied: 78% positive, 16% negative.** The complaints cluster into a small number of
   fixable themes: delivery failures, defective or damaged items, missing items, misleading listings and slow support.
5. **Next quarter: about R$1.09M (Sep), R$1.16M (Oct) and R$1.60M (Nov, with Black Friday).** The Black Friday
   day itself should be planned at **~7× a normal day**.

**Top three actions:** fix delivery reliability where it is worst; run a second-purchase and win-back programme
aimed by churn risk and CLV; prepare stock and logistics for Black Friday 2018 (23 Nov).

---

## 2. Answers to the business questions

### Sales

#### Q1. What is our current revenue?
| Metric | Value |
|---|---|
| Revenue, Jan 2017 – Aug 2018 | **R$15.68M** (product revenue R$13.45M + freight) |
| Orders · customers · average order | 97,910 · 94,707 · **R$160.18** |
| Last complete month (Jul 2018) | **R$1.04M**, 6,233 orders |
| Jan–Jul 2018 vs Jan–Jul 2017 | R$7.60M vs R$2.91M → **+161%** |
| Gross margin *(synthetic cost)* | 50.9% (R$6.85M gross profit) |

*See it in:* web **Overview** · Power BI **Executive Summary** (the totals match exactly; this is checked automatically).

#### Q2. Which products generate the most revenue?
- **Top categories:** Health & Beauty R$1.25M (9.3%), Watches & Gifts R$1.19M (8.9%), Bed Bath & Table R$1.04M (7.7%),
  Sports & Leisure R$0.98M (7.3%), Computers Accessories R$0.90M (6.7%).
- **Revenue is concentrated:** **26% of products generate 80% of product revenue**, and 55% of products sold only once.
- **Top single products:** two Health & Beauty items (R$64K and R$55K), a Computers item (R$49K, only 35 units
  at a high price), a Computers Accessories item (R$47K) and a Bed Bath & Table item (R$43K).
- **Weakest performers by rating:** Office Furniture (3.49★, 7.5% returns *(synthetic)*), Fixed Telephony
  (3.71★, 10.9% returns *(synthetic)*), Audio and Home Comfort (3.83★).

*Action:* protect stock and listing quality for the ~26% of products that drive 80% of revenue. Review the sellers
and descriptions in Office Furniture and Telephony before promoting them.
*See it in:* web **Products** (sortable, Pareto chart) · Power BI **Products & Returns**.

#### Q3. Which regions perform best?
- **Southeast = 64.6% of revenue.** São Paulo alone is 37.4%, then Rio de Janeiro 13.4% and Minas Gerais 11.7%.
  The South is 14.5%, the Northeast 11.9% and the North only 2.6%.
- **Service quality is uneven.** Most of São Paulo's orders (5.9% late, 4.21★) arrive on time. **Rio de Janeiro has
  13.5% late deliveries and 3.90★**, and the **Northeast** has 14.4% late, 20–23-day deliveries and the lowest ratings (~3.9★).

*Action:* use a regional carrier or local stock for the Northeast and Rio de Janeiro, and promise realistic delivery dates there.
*See it in:* web **Sales** (states) · Power BI **Regions & Delivery** (state scorecard).

#### Q4. What are the monthly sales trends?
| Period | What happened |
|---|---|
| Jan → Oct 2017 | Fast growth, R$137K → R$765K per month (new-customer acquisition) |
| **Nov 2017** | **Black Friday peak R$1.17M.** 24 Nov alone was 6.9× an average day |
| Jan → Jul 2018 | **Plateau at R$1.0–1.16M per month.** Year-on-year growth slowed from +705% (Jan) to +80% (Jul) |
| Aug 2018 | Incomplete month (data ends 21 Aug). Not a real decline |

- **Seasonality:** Monday–Wednesday are the strongest days and Saturday the weakest. Most orders are placed
  between 10:00 and 22:00. Apart from Black Friday, holidays barely move sales.

*Action:* schedule campaigns on Monday–Wednesday. Plan for a flat baseline plus a Black Friday spike, not continued 2017-style growth.
*See it in:* web **Sales**, **Overview** · Power BI **Sales Trends** (revenue vs the same month last year).

### Customers

#### Q5. Who are our most valuable customers?
- **By past spend:** the RFM **Champions** (1,236 customers, average R$322) and **Loyal Customers** (1,196, average R$304).
- **By predicted future value (CLV):** the **Platinum tier** (top 10% = 9,615 customers) holds **31% of all predicted
  12-month value**. The highest individual CLVs (R$500–925 in 12 months) all belong to Champions with 3–5 orders.
- **By behaviour:** the cluster *"Instalment Payers · High Spenders"* is **12.9% of customers but 27.8% of revenue**
  (average R$358, 8 instalments).

*Action:* give Platinum and Champions VIP service and early access, without discounts. Promote interest-free instalments on premium items.
*See it in:* web **Segments & CLV**, **Customer 360** · Power BI **Customers & Segments**.

#### Q6. Which customers are loyal?
- **Very few: only 3.0% of customers ever ordered twice.** Champions + Loyal Customers = **2,432 customers**.
  Month-1 retention per cohort is only ~0.3–0.7%.
- The *"Repeat Buyers · High Spenders"* cluster (3% of customers) has **6× the average CLV**.
- Customers with **3+ orders return 17% of the time vs 1.1%** for one-time buyers. Each extra purchase sharply raises loyalty.

*Action:* make the **second purchase** the main KPI. Send onboarding e-mails with a next-order incentive 7–30 days after
the first order. Moving the repeat rate from 3% to 6% would roughly double the value of the customer base.
*See it in:* web **Segments & CLV** (cohort retention) · Power BI **Customers & Segments**.

#### Q7. Which customers are at risk?
- RFM **"At Risk": 14,030 customers who used to spend a lot** (average R$309) and have been silent for ~400 days.
  They account for **27.6% of all revenue**, making them the largest win-back opportunity.
- RFM **"Can't Lose Them": 455** high-value customers going quiet.
- **7,286 customers had every order arrive late** (average 32 days, 2.58★). They are unhappy and need service recovery before any marketing.

*Action:* send a personalised win-back offer (using the recommendations) to At Risk and Can't Lose Them. Send an
apology and voucher to the late-delivery cluster.
*See it in:* web **Segments & CLV**, **Churn risk** · Power BI **Customers & Segments**, **Churn Risk**.

### Prediction

#### Q8. Which customers are likely to churn?
- Churn = no order in the next 180 days. **This describes 98.8% of customers**, so the model's job is to
  **rank** customers for retention budget, not to say "everyone churns".
- **Today's scores (94,983 customers):** High risk 56,989 · Medium 28,495 · Low 9,499.
  **11,851 customers are both high-value (top 20% by spend) and high-risk.** This is the priority list,
  and each customer has three readable reasons (e.g. *"Last order 500 days ago · Deliveries take 33 days · Average review 1★"*).
- **How good is the model?** On a clean test of the future (Mar–Aug 2018), **ROC-AUC 0.60**. Contacting the
  model's top 10% reaches **2.1× more returning customers than random** (21% of them). This is useful for prioritising,
  not a crystal ball. A simple rule (most orders, then most recent) does almost as well. We report this honestly
  rather than an inflated 0.85 that came from data leakage, which we found and removed.
- **What drives churn:** long time since the last order, slow or late deliveries, single-payment large one-off purchases,
  and living in the Northeast.

*Action:* low risk → loyalty perks without discounts. High value + high risk → personal win-back. Everyone
else → cheap automated e-mail. Export the list from the web **Churn risk** page (CSV) for the CRM team.
*See it in:* web **Churn risk**, **Customer 360** · Power BI **Churn Risk**.

#### Q9. What will sales look like next month?
| Month | Revenue forecast | 90% range | vs same month 2017 | Orders |
|---|---|---|---|---|
| **Sep 2018** | **R$1.09M** | R$0.84–1.20M | +53% | ~7.1K |
| Oct 2018 | R$1.16M | R$0.89–1.28M | +52% | ~7.5K |
| Nov 2018 | R$1.60M (incl. Black Friday) | R$1.22–1.75M | +36% | ~10.8K |

- Model: an equal-weight **ensemble of Holt-Winters and a seasonal-naive forecast**, selected by back-testing on
  5 past periods against each model alone and Prophet. A 3-month total is typically within **~7.5%**
  (daily error 19%), better than any single model.
- **Upside scenario:** 1–21 Aug 2018 ran ~30% above July. If that level holds, September would be ~R$1.26M.
  Plan on the base forecast, treat the gap as upside or safety stock, and re-forecast when September data arrives.
- **Black Friday (23 Nov 2018):** plan **~7× a normal day's orders** that day and ~2× for the following week.

*See it in:* web **Overview**, **Forecasts** · Power BI **Forecasts**.

#### Q10. Which products are likely to have high demand?
- **Next 13 weeks, highest units:** Health & Beauty (~2.6K), Bed Bath & Table (~2.2K), Housewares (~1.9K),
  Sports & Leisure (~1.6K), Watches & Gifts (~1.6K), Furniture & Decor (~1.5K).
- **Rising categories** (next 13 weeks vs the last 13): Cool Stuff +24%, Fashion Bags +22%, Computers Accessories +18%,
  Telephony +17%, Sports & Leisure +16%, Furniture & Decor +16%, Auto +15%. No category is falling.
- A ranked list of the **100 individual products** with the highest expected demand is in the platform.
- **Accuracy:** an average of 4-, 8-, 13- and 26-week moving averages beat Holt and LightGBM in back-tests (28% error).
  Bed Bath & Table (14%) and Health & Beauty (24%) are reliable. For Computers Accessories, Garden Tools, Stationery
  and Cool Stuff (>40%), hold safety stock.

*Action:* stock up the top 5 and rising categories 2–3 weeks before Black Friday week (~2.7× normal weekly units).
*See it in:* web **Forecasts** · Power BI **Forecasts** (pick a category).

### AI

#### Q11. Are customers satisfied with our products?
**Mostly yes.** An AI sentiment model read 42K Portuguese review texts and used the star rating for the rest.
It found **77.9% positive, 5.9% neutral and 16.2% negative**, with an average of **4.09★**.

- The sentiment model, tuned on our own reviews, agrees with the stars on **87%** of newer reviews it never saw
  (75% before tuning).
- **3★ is a warning sign, not "OK":** the text of 3★ reviews is 41% negative.
- **855 reviews have clearly negative text despite 4–5★** (or the reverse). These are flagged for customer service.
- Satisfaction depends mostly on **delivery**, not price: late 2.56★ vs on-time 4.29★, while shipping cost has almost no effect.
- Least-liked categories (share of negative reviews): Telephony 15.9%, Bed Bath & Table 15.3%, Furniture & Decor 15.2%.

*See it in:* web **Review insights** · Power BI **Reviews & Sentiment**.

#### Q12. What are the most common complaints?
13,705 complaint reviews were grouped automatically into 11 themes, then labelled and explained by Gemini:

| Group | Share of complaints | Typical themes |
|---|---|---|
| **Delivery & fulfilment** | **~52%** (~62% incl. seller errors) | Not delivered or delayed (half of these orders really were late), slow delivery, "marked delivered but not received", no answer from support |
| **Product problems** | ~28% | Defective or damaged on arrival; colour, photo or material not as described |
| **Missing items** | ~10% | Multi-item orders arriving incomplete (multi-item baskets also score lower: 3.46★) |

What customers **like**: general praise (31%), product quality (28%), **early, on-time and accurate delivery (27%)**.
Delivery is both the #1 complaint and a top-3 reason for praise.

*Action:* set delivery SLAs with carriers; investigate "delivered but not received" scans; message customers before a
delay; reply to support contacts faster; run a seller-quality programme starting with Telephony, Bed Bath & Table and Furniture & Decor.
*See it in:* web **Review insights**, or ask in **Ask AI** · Power BI **Reviews & Sentiment**.

#### Q13. Which products should be recommended to a customer?
Every customer has a **personal top-10 list, each item with a reason**. It covers 94,326 customers and 12,530
different products. The list is **driven by the customer's last purchase**: top-rated bestsellers from the same
category at a similar price (*"Because you bought…"*). These are combined with *buy again*, *customers also bought*,
*categories you're likely to shop next* and *trending* (for new visitors). It only recommends products that sold
recently and are rated 3★ or more, with at most 6 of the 10 from one category.

Example (last purchase: a R$97 perfume on 21 Aug 2018):

| # | Recommendation | Price | Reason shown |
|---|---|---|---|
| 1 | Perfumery 5A0C21 | R$104 | Buy again — you bought this on 21 Aug 2018 |
| 2–6 | Perfumery FBC148, 595FAC, 0E2D36, 2028BF, C7B3B8 | R$56–123 | Because you bought Perfumery 5A0C21 on 21 Aug 2018 |
| 7 | Health Beauty 19C91E | R$121 | Often bought by perfumery shoppers |

- **Accuracy** (tested on 659 customers who came back Mar–Aug 2018): the exact product they bought was in the top 10
  for **9.0%** of them (**4.2×** "recommend bestsellers"). The right **category** was in the top 3 for **37.5%** (3.3×).
  Making the last purchase the main driver changed accuracy by less than the noise (previous version 9.3% / 37.9%).
- **Cross-sell links:** Bed Bath & Table buyers are 14× more likely than average to buy Home Comfort next.

*Action:* send the top 3 in a post-purchase e-mail (7–30 days); show "customers also bought" on product pages;
start with the **Medium churn-risk** band. Confirm the uplift with an A/B test.
*See it in:* web **Recommendations**, **Customer 360** (any customer).

---

## 3. Business risks and opportunities

| | Finding | Size |
|---|---|---|
| ⚠️ Risk | **Dependence on new customers.** 97% one-time buyers; existing customers are worth only ~R$255K per year | ~98% of revenue must be re-acquired each year |
| ⚠️ Risk | **Delivery failures damage ratings and retention** | 8.1% of orders late; ~52% of complaints; Northeast/RJ worst |
| ⚠️ Risk | **Growth has stalled.** 2018 months are flat | R$1.0–1.16M per month since Jan 2018 |
| ⚠️ Risk | **Black Friday capacity.** One day = ~7× normal, and late deliveries spike when volume spikes | Feb–Mar 2018 already reached 16–21% late |
| ⚠️ Risk | **Seller and listing quality** in some categories | Telephony / Bed Bath & Table / Furniture ~15% negative reviews |
| ✅ Opportunity | **Second purchase.** Repeat rate 3% → 6% ≈ doubles customer-base value | +~R$250K per year from existing customers |
| ✅ Opportunity | **Win back the "At Risk" high spenders** | 14,030 customers, 27.6% of historical revenue |
| ✅ Opportunity | **Instalments raise basket size** (R$72 at 1 instalment vs R$206 at 7–10) | Instalment payers = 27.8% of revenue |
| ✅ Opportunity | **Free-shipping threshold** for low-spend customers whose shipping is 37% of the order | 20.8% of customers |
| ✅ Opportunity | **Personalised recommendations** | 4.2× better than bestseller lists |

## 4. Recommended action plan

| Priority | Action | Owner | Measure of success | Evidence |
|---|---|---|---|---|
| 1 | Carrier SLAs and regional stock for the Northeast and Rio de Janeiro; realistic delivery promises | Operations | Late % < 6% in every region | Q3, Q11, Q12 |
| 2 | Proactive delay message + voucher once an order passes its estimated date; service recovery for the 7.3K "every order late" customers | CRM | Review score of late orders | Q7, Q12 |
| 3 | Second-purchase programme: onboarding e-mails + top-3 recommendations 7–30 days after the first order | Marketing | Repeat-customer % (3.0% today) | Q6, Q13 |
| 4 | Win-back for the 11,851 high-value / high-risk customers and RFM At Risk; cheap automation for the rest | Marketing | Reactivation rate vs a control group | Q7, Q8 |
| 5 | Black Friday 2018 plan: stock top and rising categories 2–3 weeks early; staff and carrier capacity for ~7× a day | Sales / Ops | Stock-outs and late % in BF week | Q9, Q10 |
| 6 | Seller-quality programme for defective, wrong or misdescribed items; faster support replies | Marketplace | Complaint share per category | Q2, Q12 |
| 7 | Interest-free instalments on premium categories; free-shipping threshold test (e.g. R$99) | Sales | AOV, items per order | Q5, §3 |
| 8 | Monthly refresh: `python -m pipeline.run_pipeline`, then `python -m ml.run_all`; track model metrics | Data team | Model metrics stable in `ml.model_runs` | §5 |

All actions are **decision support**. As the problem statement's scope requires, the platform recommends and
a person decides. It does not contact customers or change prices by itself.

## 5. How reliable are these numbers?
| Area | Confidence | Why |
|---|---|---|
| Sales, products, regions, reviews, delivery | **High** | Real Olist data, 15 automated quality checks; the web app and Power BI show identical totals |
| Segments (RFM, K-Means) | High (RFM) / Medium (K-Means) | K-Means silhouette 0.20: groups overlap, but their profiles differ clearly |
| Sales forecast | **Medium–high** for totals | Back-tested: 3-month totals typically within ~7.5% (ensemble beats each single model); only one Black Friday in the history |
| Demand forecast | Medium | 29% weekly error overall; >50% for small categories |
| CLV | Good for totals, weak for individuals | Holdout: +14–15% on totals, AUC 0.59 for "who returns" |
| Churn | **Low–medium** | ROC-AUC 0.60, 2.1× lift. Use it to prioritise, not to judge individuals |
| Sentiment / complaint themes | High / medium | 87% agreement with stars on unseen reviews; theme labels are AI-written, but the shares are counted exactly |
| Profit, returns, web funnel | **Illustrative only** | Synthetic data |

Details per model: [model_cards.md](model_cards.md). Underlying analyses: the `*_findings.md` files in this folder.
