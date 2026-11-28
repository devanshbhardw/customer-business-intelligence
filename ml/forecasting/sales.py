"""Sales forecasting: daily revenue and orders for the next ~3 months (to 2018-11-30).

    python -m ml.forecasting.sales

Data: daily completed-order revenue/orders 2017-01-01 .. 2018-08-21.
  The Olist extract is cut off after ~2018-08-21 (orders fall from ~250/day to ~10/day as the export
  ends), so those incomplete days are excluded from training.

Models compared by rolling-origin backtest (5 cut-offs, 90-day horizon each):
  1. Seasonal naive  - each weekday = average of that weekday over the last 4 weeks (baseline)
  2. Holt-Winters    - exponential smoothing, damped trend + weekly seasonality
  3. Prophet         - trend with changepoints + weekly seasonality + Brazilian holidays
  4. Ensemble        - equal-weight average of 1 and 2 (added after the accuracy review: lower error than
                       either model alone on every backtest metric, for revenue and orders)

Black Friday: only one occurrence in history (2017-11-24, 7x a normal day). Its day-by-day uplift
(BF-1 .. BF+6) relative to the 3 weeks before is measured once and applied to whichever model wins,
so the November 2018 forecast includes Black Friday (2018-11-23).

Monthly output also carries a "recent run-rate" scenario (last 4 weeks repeated + Black Friday), because
Aug 1-21 2018 ran ~30% above July and the selected model reverts to the 2018 average.

Outputs: ml.sales_forecast (daily actual + forecast + 90% interval), ml.sales_forecast_monthly,
         ml.forecast_backtest
"""
from __future__ import annotations

import logging
import warnings

import holidays
import numpy as np
import pandas as pd

from ml.common import log_run, read_sql, write_table

logging.getLogger("cmdstanpy").setLevel(logging.ERROR)
logging.getLogger("prophet").setLevel(logging.ERROR)
warnings.filterwarnings("ignore")

TRAIN_START = pd.Timestamp("2017-01-01")
DATA_END = pd.Timestamp("2018-08-21")            # last complete day in the extract
FORECAST_END = pd.Timestamp("2018-11-30")
CUTOFFS = pd.to_datetime(["2018-02-01", "2018-03-01", "2018-04-01", "2018-05-01", "2018-05-21"])
HORIZON = 90
BF_2017, BF_2018 = pd.Timestamp("2017-11-24"), pd.Timestamp("2018-11-23")
BF_WINDOW = range(-1, 7)
METRICS = ["revenue", "orders"]


def load_daily() -> pd.DataFrame:
    d = read_sql("select date, revenue, orders from analytics.sales_daily order by date")
    d["date"] = pd.to_datetime(d.date)
    d = d.set_index("date").asfreq("D", fill_value=0).astype(float)
    return d.loc[TRAIN_START:DATA_END]


# ------------------------------------------------------------------ Black Friday uplift
def black_friday_uplift(y: pd.Series) -> pd.Series:
    """uplift[offset] = actual / baseline, baseline = mean of the 3 weeks before BF week (2017)."""
    base = y.loc[BF_2017 - pd.Timedelta(days=28): BF_2017 - pd.Timedelta(days=8)].mean()
    return pd.Series({k: y.loc[BF_2017 + pd.Timedelta(days=k)] / base for k in BF_WINDOW})


def apply_uplift(fc: pd.Series, uplift: pd.Series, bf: pd.Timestamp) -> pd.Series:
    fc = fc.copy()
    for k, u in uplift.items():
        d = bf + pd.Timedelta(days=k)
        if d in fc.index:
            fc.loc[d] *= u
    return fc


def mask_black_friday(y: pd.Series) -> pd.Series:
    """Replace the 2017 BF window by the baseline so models don't learn a one-off spike as trend."""
    y = y.copy()
    base = y.loc[BF_2017 - pd.Timedelta(days=28): BF_2017 - pd.Timedelta(days=8)].mean()
    for k in BF_WINDOW:
        y.loc[BF_2017 + pd.Timedelta(days=k)] = base
    return y


# ------------------------------------------------------------------ models
def seasonal_naive(y: pd.Series, days: int) -> pd.Series:
    idx = pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=days)
    last4 = y.iloc[-28:]
    by_wd = last4.groupby(last4.index.dayofweek).mean()
    return pd.Series([by_wd[d.dayofweek] for d in idx], index=idx)


def holt_winters(y: pd.Series, days: int) -> pd.Series:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    m = ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7,
                             initialization_method="estimated").fit()
    return m.forecast(days).clip(lower=0)


def _br_holidays() -> pd.DataFrame:
    h = holidays.Brazil(years=[2016, 2017, 2018])
    return pd.DataFrame({"holiday": list(h.values()), "ds": pd.to_datetime(list(h.keys()))})


def prophet(y: pd.Series, days: int) -> pd.Series:
    from prophet import Prophet
    logging.getLogger("cmdstanpy").disabled = True
    m = Prophet(weekly_seasonality=True, yearly_seasonality=False, daily_seasonality=False,
                changepoint_prior_scale=0.1, seasonality_mode="multiplicative", holidays=_br_holidays())
    m.fit(pd.DataFrame({"ds": y.index, "y": y.values}))
    fut = m.make_future_dataframe(periods=days, include_history=False)
    return pd.Series(m.predict(fut).yhat.clip(lower=0).values, index=fut.ds)


def ensemble_hw_sn(y: pd.Series, days: int) -> pd.Series:
    """Equal-weight average of Holt-Winters and seasonal naive (no weights tuned on the backtest).
    Their errors partly cancel: HW reverts to the long-run level, seasonal naive follows the last 4 weeks."""
    return (holt_winters(y, days) + seasonal_naive(y, days)) / 2


MODELS = {"Seasonal naive": seasonal_naive, "Holt-Winters": holt_winters, "Prophet": prophet,
          "Ensemble (Holt-Winters + seasonal naive)": ensemble_hw_sn}


# ------------------------------------------------------------------ evaluation
def score(actual: pd.Series, fc: pd.Series) -> dict:
    a, f = actual.align(fc, join="inner")
    wa, wf = a.resample("W").sum(), f.resample("W").sum()
    full = wa.index[1:-1]                                   # drop partial first/last week
    return {"wape_daily": float(np.abs(a - f).sum() / a.sum() * 100),
            "mape_weekly": float((np.abs(wa[full] - wf[full]) / wa[full]).mean() * 100),
            "total_error_pct": float((f.sum() / a.sum() - 1) * 100)}


def backtest(y: pd.Series, metric: str) -> tuple[pd.DataFrame, dict]:
    rows, rel_err = [], {n: [] for n in MODELS}
    y_masked = mask_black_friday(y)
    for cut in CUTOFFS:
        train, test = y_masked.loc[:cut - pd.Timedelta(days=1)], y.loc[cut: cut + pd.Timedelta(days=HORIZON - 1)]
        for name, fn in MODELS.items():
            fc = fn(train, HORIZON)
            rows.append({"metric": metric, "model": name, "cutoff": cut.date().isoformat(), **score(test, fc)})
            a, f = test.align(fc, join="inner")
            rel_err[name].extend(((a - f) / f.replace(0, np.nan)).dropna().tolist())
            # 30-day totals for monthly intervals
            for k in range(3):
                seg = slice(k * 30, (k + 1) * 30)
                rel_err.setdefault(f"{name}|30d", []).append(a.iloc[seg].sum() / f.iloc[seg].sum() - 1)
    return pd.DataFrame(rows), rel_err


# ------------------------------------------------------------------ main
def main():
    print("==> Sales forecast")
    daily = load_daily()
    bt_all, out_daily, out_monthly, chosen = [], [], [], {}
    for metric in METRICS:
        y = daily[metric]
        bt, rel = backtest(y, metric)
        summary = bt.groupby("model")[["wape_daily", "mape_weekly", "total_error_pct"]].mean()
        best = summary.mape_weekly.idxmin()
        chosen[metric] = (best, summary.loc[best].to_dict())
        print(f"    {metric}: backtest (mean of {len(CUTOFFS)} cut-offs, 90-day horizon)")
        print(summary.round(2).to_string().replace("\n", "\n      "))
        print(f"    -> {best}")
        bt_all.append(bt)

        # final forecast from the day after DATA_END, with Black Friday uplift
        days = (FORECAST_END - DATA_END).days
        fc = MODELS[best](mask_black_friday(y), days)
        uplift = black_friday_uplift(y)
        fc = apply_uplift(fc, uplift, BF_2018)

        # 90% interval from the chosen model's backtest daily errors (empirical, honest)
        lo_q, hi_q = np.quantile(rel[best], [0.05, 0.95])
        hist = pd.DataFrame({"date": y.index, "metric": metric, "actual": y.values, "forecast": np.nan,
                             "lower": np.nan, "upper": np.nan, "is_forecast": False})
        fut = pd.DataFrame({"date": fc.index, "metric": metric, "actual": np.nan, "forecast": fc.values,
                            "lower": (fc * (1 + lo_q)).clip(lower=0).values, "upper": (fc * (1 + hi_q)).values,
                            "is_forecast": True})
        out_daily += [hist, fut]

        # monthly roll-up (Sep-Nov 2018) with interval from 30-day backtest errors + last-year comparison
        lo30, hi30 = np.quantile(rel[f"{best}|30d"], [0.05, 0.95])
        mf = fc.loc["2018-09-01":].resample("MS").sum()
        # Second scenario for planners: keep the most recent 4-week run-rate (seasonal naive + Black Friday)
        alt = apply_uplift(seasonal_naive(mask_black_friday(y), days), uplift, BF_2018)
        alt_m = alt.loc["2018-09-01":].resample("MS").sum()
        ly = y.resample("MS").sum()
        for month, v in mf.items():
            last_year = ly.get(month - pd.DateOffset(years=1), np.nan)
            out_monthly.append({"month": month.strftime("%Y-%m"), "metric": metric, "forecast": v,
                                "lower": v * (1 + lo30), "upper": v * (1 + hi30),
                                "same_month_last_year": last_year,
                                "yoy_growth_pct": (v / last_year - 1) * 100 if last_year else np.nan,
                                "recent_runrate_scenario": alt_m.get(month, np.nan),
                                "model": best})
        print(f"    Black Friday uplift applied (x on BF day): {uplift.loc[0]:.1f}")

    daily_df = pd.concat(out_daily, ignore_index=True)
    daily_df["model"] = daily_df.metric.map(lambda m: chosen[m][0])
    monthly = pd.DataFrame(out_monthly)
    write_table(daily_df.round(2), "sales_forecast")
    write_table(monthly.round(2), "sales_forecast_monthly")
    write_table(pd.concat(bt_all).round(3), "forecast_backtest")
    for metric, (best, m) in chosen.items():
        log_run(f"sales_forecast_{metric}", {"model": best, "cutoffs": [str(c.date()) for c in CUTOFFS],
                                             "horizon_days": HORIZON, "data_end": str(DATA_END.date())}, m)
    print(monthly.round(0).to_string(index=False))


if __name__ == "__main__":
    main()
