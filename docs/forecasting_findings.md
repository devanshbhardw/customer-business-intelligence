# Sales & Demand Forecasting — Findings (Milestone 6)

Source: `notebooks/05_forecasting.ipynb`; tables `ml.sales_forecast`, `ml.sales_forecast_monthly`,
`ml.forecast_backtest`, `ml.demand_forecast`, `ml.demand_summary`, `ml.product_demand_forecast`,
`ml.demand_backtest`. Re-run with `python -m ml.run_all sales_forecast demand_forecast`.

## A data issue found first
The Olist extract **tails off after 2018-08-21** (orders fall from ~250/day to ~10/day by Aug 29).
That is the export ending, not real sales. Forecasts train on data up to 2018-08-21, and
`analytics.sales_monthly.is_complete_month` now marks August 2018 as incomplete (this also corrects the
"August decline" mentioned in the Milestone 3 findings).

## Method
- **Rolling-origin backtest:** each model is trained up to a past date, asked to forecast the next 90 days
  (sales) or 13 weeks (demand), and scored against what really happened. 5 cut-offs between Feb and May 2018.
- **Model selection:** the lowest average backtest error wins. Simple baselines are always included.
- **Uncertainty:** 90% ranges come from the winning model's own backtest errors (empirical, not theoretical).
- **Black Friday:** there is only one in the data (2017-11-24 = 7× a normal day; week after ≈ 2×). Its
  measured day-by-day uplift is removed before training (so it is not mistaken for trend) and re-applied
  to Black Friday 2018 (2018-11-23).

## Sales forecast (revenue & orders, daily → monthly)

| Model (revenue) | Daily WAPE | Weekly MAPE | 90-day total error (typical, absolute) | 90-day total error (average, signed = bias) |
|---|---|---|---|---|
| Seasonal naive (baseline) | 20.7% | 18.0% | 8.8% | +5.4% |
| Holt-Winters | 20.7% | 18.0% | 9.8% | +1.7% |
| Prophet | 24.6% | 23.5% | 17.2% | +17.2% |
| **Ensemble: Holt-Winters + seasonal naive — selected** | **19.4%** | **16.3%** | **7.5%** | +3.5% |

Orders: ensemble WAPE 17.8% (Holt-Winters 19.0%, seasonal naive 19.0%), typical 90-day total error 6.6%.

**Accuracy review (update):** the first version selected Holt-Winters alone, which was no better than the simple
baseline. Averaging the two with equal weights (nothing tuned on the backtest) beats both on every metric, because
their errors partly cancel: Holt-Winters pulls towards the long-run 2018 level, seasonal naive follows the last
4 weeks. Prophet over-forecasts: it projects 2017's fast growth into 2018, when sales had plateaued.

| Month | Revenue forecast | 90% range | vs same month 2017 | Run-rate scenario |
|---|---|---|---|---|
| Sep 2018 | **R$1.09M** | R$0.84–1.20M | +53% | R$1.26M |
| Oct 2018 | **R$1.16M** | R$0.89–1.28M | +52% | R$1.34M |
| Nov 2018 | **R$1.60M** (incl. Black Friday) | R$1.22–1.75M | +36% | R$1.84M |

**Two readings of the future.** Sales plateaued at ~R$1.0–1.15M per complete month Mar–Jul 2018, but
**Aug 1–21 2018 ran ~30% above July**. The base forecast sits between the two; the run-rate scenario assumes the
August level holds. Plan on the base forecast, treat the difference as upside / safety stock, and re-forecast
as September data arrives.

Orders: Sep ≈ 7.1K, Oct ≈ 7.5K, Nov ≈ 10.8K.

## Demand forecast (weekly units, 20 categories + other)

| Model | Backtest WAPE |
|---|---|
| **Multi-window average (mean of 4/8/13/26-week averages) — selected** | **28.2%** |
| 8-week moving average | 29.0% |
| Damped Holt | 34.7% |
| LightGBM (global, multi-horizon) | 39.2% |

Simple averages win: weekly category demand is noisy and had no stable trend in 2018, so trend-following
models chase noise. Averaging several windows (added in the accuracy review) is slightly better than any single one.
Error varies by category: Bed Bath & Table (14%) and Health & Beauty (24%) are reliable; Computers Accessories,
Garden Tools, Stationery (>40%) and Cool Stuff (56%) are not (plan with buffers).

**Highest expected demand (next 13 weeks, excl. Black Friday):** Health & Beauty (~2.6K units), Bed Bath & Table (~2.2K),
Housewares (~1.9K), Sports & Leisure (~1.6K), Watches & Gifts (~1.6K), Furniture & Decor (~1.5K).

**Momentum** (next 13 weeks vs last 13): Cool Stuff (+24%), Fashion Bags (+22%), Computers Accessories (+18%),
Telephony (+17%), Sports & Leisure (+16%), Furniture & Decor (+16%) and Auto (+15%) are **rising**; no category is falling.

**Black Friday week 2018** is expected at ~2.7× normal weekly units across categories — stock up
2–3 weeks ahead, especially the top 5 categories.

`ml.product_demand_forecast` lists the 100 products with the highest expected units (category forecast ×
product share of its category over the last 13 weeks).

## Recommended actions
1. Use **R$1.09M / R$1.16M / R$1.60M** as the Sep / Oct / Nov base plan; review weekly against the run-rate scenario.
2. **Black Friday:** plan ~7× a normal day's orders on Nov 23 and ~2× for the following week — inventory,
   warehouse staff and carrier capacity (late deliveries are the #1 driver of bad reviews).
3. Increase stock for **rising categories** (Sports & Leisure, Furniture & Decor, Computers Accessories, Auto, Telephony).
4. For categories with backtest error >40%, hold more safety stock rather than trusting point forecasts.
5. Re-run forecasts monthly; backtest errors are logged in `ml.model_runs` to track accuracy over time.

## Limitations
- Only 20 months of history: no reliable yearly seasonality, and a single Black Friday to learn from.
- Demand is forecast at category level; product-level numbers are an allocation, not a separate model.
- 90% ranges on weekly charts are approximate (daily bounds summed).
