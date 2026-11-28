# Demo Script (≈15 minutes)

A walkthrough of the platform that follows the problem statement: **data → insights → predictions → AI → dashboards**.
Each step lists **what to click** and **what to say**. Timings are approximate.

## Before the demo (10 minutes earlier)
```bash
cd /var/www/html/Devansh/customer-business-intelligence
source .venv/bin/activate
./run_app.sh prod                       # API :8000 + web app :3000 (production build)
python -m pytest -q tests backend/tests # should say "95 passed"
```
- Open these browser tabs: http://localhost:3000, http://localhost:3000/customer-360, http://localhost:3000/ask, http://localhost:8000/docs.
- **Warm up Ask AI:** ask one question before the audience arrives, because the first Gemini call is the slowest.
  If Gemini is busy on the day, use the backup below.
- If showing Power BI: open `CBI.pbip` on the Windows PC and click **Refresh** beforehand.
- Keep [business_insights.md](business_insights.md) open for exact numbers.

---

## 1. The problem and the platform (1 min) — no clicking
> "An e-commerce company has data in many places: orders, payments, reviews, deliveries, website. It can't
> answer simple questions like *who are our best customers* or *what will we sell next month*. We built one
> platform that cleans and joins the data, analyses it, predicts the future, reads reviews with AI and shows it
> all in a web app and in Power BI."

The architecture, in one sentence each:
1. **Data:** 9 Olist files (100K real orders, 2016–18) plus generated cost, returns and web data where Olist has gaps. A Python pipeline with 15 quality checks loads it.
2. **Database:** PostgreSQL star schema (`core`), KPI views (`analytics`), model outputs (`ml`).
3. **Models:** nine ML/AI jobs write their results back to the database, so the web app and Power BI show the **same numbers**.

## 2. Overview — "What is our current revenue?" (2 min)
**Click:** Overview (home page).
- "**R$15.7M revenue, 97,910 orders, average order R$160.**"
- Point at the trend: "Fast growth in 2017, the **Black Friday peak**, then a **plateau around R$1.0–1.16M a month** in 2018."
- Point at the dashed forecast: "Next month about **R$1.09M**. I'll show where that comes from."
- "August looks lower because the data stops on 21 August. The app marks it as incomplete instead of hiding it."

## 3. Sales & Products — "Which products and regions perform best?" (2 min)
**Click:** Sales.
- States: "**São Paulo is 37% of revenue**, while **Rio de Janeiro has 13.5% late deliveries**."
- Weekday × hour heatmap: "Monday to Wednesday daytime is when people buy; Saturday is weakest."

**Click:** Products.
- "Health & Beauty, Watches & Gifts and Bed Bath & Table lead. The Pareto chart shows **26% of products make 80% of revenue**."

## 4. Customers — "Who is valuable, loyal, at risk?" (2 min)
**Click:** Segments & CLV.
- "**97% of customers bought only once.** That is the most important fact in the data."
- RFM: "**14,030 'At Risk' customers** used to spend a lot and went quiet. They are 27.6% of revenue, so they are the win-back target."
- Clusters: "Machine learning found 7 behaviour groups. One is customers **whose every order was late**. They're unhappy, and marketing should apologise before it sells."

**Click:** Customer 360 → pick an example customer.
- "Everything about one customer: value, segment, predicted lifetime value, churn risk **with three reasons in plain English**, orders, reviews and **personal recommendations**."

## 5. Predictions (3 min)
**Click:** Churn risk.
- "The model ranks who is likely to come back. We're honest: **ROC-AUC is 0.60**. That's useful for prioritising, since the top 10% contains 2× more returning customers than random, but it's not a crystal ball."
- "During development we got 0.85, found that this came from **data leakage**, and fixed it. We'd rather show the true number."
- Click **Export CSV**: "The CRM team gets the list with the reason and the recommended action."

**Click:** Forecasts.
- "**Sep R$1.09M, Oct R$1.16M, Nov R$1.60M** with Black Friday. We back-tested four approaches on 5 past periods; averaging Holt-Winters with a simple 'same weekdays as recently' forecast beat each one alone. A 3-month total is typically within **~7.5%**."
- Demand: "Health & Beauty and Bed Bath & Table need the most stock. Auto and Furniture are rising. Black Friday week will be ~2.7× normal."

## 6. AI — reviews, recommendations, Ask AI (3 min)
**Click:** Review insights.
- "An AI model read **42,000 Portuguese reviews**: 78% positive, 16% negative. A model we trained on our own reviews agrees with the star rating 87% of the time on reviews it never saw."
- "Clustering plus Gemini grouped the complaints into themes. **About half are about delivery.** Late orders get **2.6★ vs 4.3★**."

**Click:** Recommendations.
- "Every customer gets a top 10 driven by their **last purchase**: buy a perfume and you see perfumes at a similar price, each with a reason like *Because you bought…*. Tested on customers who came back: **4.2× better than recommending bestsellers**."

**Click:** Ask AI → type: *"Which categories have the worst reviews, and why?"*
- While it works (~30–60 s): "Gemini writes SQL, runs it **read-only** on the database and explains the answer. It can only read whitelisted tables, with an 8-second limit and a 200-row cap."
- When it answers: expand a query: "**You can check every number**: here is the SQL and the data it used."

## 7. Power BI (1–2 min, if a Windows PC is available)
**Open:** `CBI.pbip` → Executive Summary → click a region in the slicer → Churn Risk page.
- "The same data in Power BI: 10 pages, 50 measures. The headline numbers are **automatically checked to equal the web app's**."
- "It was built as text files on Linux (Power BI Project format) and validated against Microsoft's schemas."

## 8. Close — insights and actions (1 min)
> "Three things to do: **fix delivery** where it's worst (Rio, Northeast), because it's the #1 cause of bad reviews;
> **win the second purchase**, since only 3% come back and doubling that doubles customer value; and **prepare for Black Friday** at 7× a normal day.
> The platform recommends; people decide. Nothing is automated without human review, as the scope requires."

---

## Backup plan
| If… | Do this |
|---|---|
| Gemini is slow or rate-limited (Ask AI shows "try again") | Say it's the free tier, then show an earlier answer still in the chat history, or open http://localhost:8000/docs and run `/api/ask/status`. All other pages work without Gemini |
| A page loads slowly the first time | The API caches responses for 10 minutes. Click through every page once before the demo |
| No Windows PC for Power BI | Show `powerbi/README.md` and the check output of `python -m powerbi.build_powerbi` (KPIs = web app) |
| Asked "is this real data?" | Orders, products, reviews, delivery and payments are real (Olist, public). Cost/profit, returns and web sessions are **generated** and labelled *synthetic* everywhere |

## Likely questions
| Question | Short answer |
|---|---|
| Why is churn accuracy so low? | 97% are one-time buyers. Whether they return is nearly random given what Olist records. We report the honest test result and use the model for ranking |
| How do you know the forecast is good? | Rolling back-tests on 5 past cut-offs vs 2 alternatives; errors are stored in `ml.model_runs` |
| Can Ask AI damage the data? | No. It runs as a read-only database user in a read-only transaction, single SELECT only, whitelisted tables, with 21 automated guard tests |
| What is sent to Gemini? | Review text and aggregates for summaries; for Ask AI, the question and the query results (public anonymised data). No names or e-mails exist in the data |
| How is it kept up to date? | `python -m pipeline.run_pipeline` → `python -m ml.run_all` → `python -m powerbi.build_powerbi` |
| What would you do next? | A/B test the recommendations and win-back campaign; login and roles; scheduled monthly refresh; live Postgres connection for Power BI |
