"""Demand forecasting: weekly units sold per product category (+ top products), next 15 weeks.

    python -m ml.forecasting.demand

Series: weekly units (Mon-Sun) for the 20 biggest categories + "other", Jan 2017 .. week of 2018-08-13
(the last complete week before the extract cut-off).

Models compared by rolling-origin backtest (5 cut-offs, 13-week horizon):
  1. Moving average  - mean of the last 8 weeks, flat (baseline)
  2. Damped Holt     - exponential smoothing with a damped trend, per category
  3. LightGBM global - one model for all categories, "direct" multi-horizon: predicts the ratio
                       units[t+h] / avg(last 8 weeks) from recent levels, momentum and horizon h
  4. Multi-window average - mean of the 4/8/13/26-week averages (added after the accuracy review)

Black Friday week (2017-11-20) is replaced by the 3-week average before training and its measured
uplift is re-applied to the 2018 Black Friday week (2018-11-19).

Outputs: ml.demand_forecast (category x week), ml.demand_summary (rising / stable / falling),
         ml.product_demand_forecast (top 100 products), ml.demand_backtest
"""
from __future__ import annotations

import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd

from ml.common import RANDOM_STATE, log_run, read_sql, write_table

warnings.filterwarnings("ignore")

TOP_N = 20
FIRST_WEEK, LAST_WEEK = pd.Timestamp("2017-01-02"), pd.Timestamp("2018-08-13")
CUTOFFS = pd.to_datetime(["2018-02-05", "2018-03-05", "2018-04-02", "2018-05-07", "2018-05-21"])
H = 13
FORECAST_WEEKS = 15                       # 2018-08-20 .. 2018-11-26 (includes Black Friday week)
BF_WEEK_2017, BF_WEEK_2018 = pd.Timestamp("2017-11-20"), pd.Timestamp("2018-11-19")
TREND_THRESHOLD = 10                      # % change next vs last 13 weeks to call rising/falling


def load_weekly() -> tuple[pd.DataFrame, pd.DataFrame]:
    items = read_sql("""select date_trunc('week', o.purchase_ts)::date as week, p.category, i.product_id,
                               count(*) as units
                        from core.fact_order_item i
                        join core.fact_order o using (order_id)
                        join core.dim_product p using (product_id)
                        where o.is_completed and o.purchase_ts >= :a and o.purchase_ts < :b
                        group by 1, 2, 3""", a=FIRST_WEEK, b=LAST_WEEK + pd.Timedelta(days=7))
    items["week"] = pd.to_datetime(items.week)
    top = items[items.category != "unknown"].groupby("category").units.sum().nlargest(TOP_N).index
    items["series"] = items.category.where(items.category.isin(top), "other")
    weeks = pd.date_range(FIRST_WEEK, LAST_WEEK, freq="W-MON")
    wide = items.pivot_table(index="week", columns="series", values="units", aggfunc="sum").reindex(weeks).fillna(0)
    return wide, items


def bf_uplift(wide: pd.DataFrame) -> pd.Series:
    """Total-units uplift for BF week and the week after, vs the 3 weeks before (2017)."""
    tot = wide.sum(axis=1)
    base = tot.loc[BF_WEEK_2017 - pd.Timedelta(weeks=3): BF_WEEK_2017 - pd.Timedelta(weeks=1)].mean()
    return pd.Series({0: tot.loc[BF_WEEK_2017] / base, 1: tot.loc[BF_WEEK_2017 + pd.Timedelta(weeks=1)] / base})


def mask_bf(wide: pd.DataFrame) -> pd.DataFrame:
    w = wide.copy()
    base = w.loc[BF_WEEK_2017 - pd.Timedelta(weeks=3): BF_WEEK_2017 - pd.Timedelta(weeks=1)].mean()
    for k in (0, 1):
        w.loc[BF_WEEK_2017 + pd.Timedelta(weeks=k)] = base
    return w


# ------------------------------------------------------------------ models (train: wide df up to origin)
def moving_average(train: pd.DataFrame, h: int) -> pd.DataFrame:
    idx = pd.date_range(train.index[-1] + pd.Timedelta(weeks=1), periods=h, freq="W-MON")
    return pd.DataFrame(np.repeat(train.iloc[-8:].mean().values[None, :], h, axis=0), index=idx, columns=train.columns)


def damped_holt(train: pd.DataFrame, h: int) -> pd.DataFrame:
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    idx = pd.date_range(train.index[-1] + pd.Timedelta(weeks=1), periods=h, freq="W-MON")
    out = {}
    for c in train.columns:
        y = train[c].iloc[-52:]
        try:
            f = ExponentialSmoothing(y, trend="add", damped_trend=True, initialization_method="estimated").fit().forecast(h)
            out[c] = np.clip(f.values, 0, None)
        except Exception:
            out[c] = np.repeat(y.iloc[-8:].mean(), h)
    return pd.DataFrame(out, index=idx)


def _features(w: pd.DataFrame, origin_pos: int) -> pd.DataFrame:
    """Features at an origin (row position) for every series. Scale-free so categories share one model."""
    hist = w.iloc[: origin_pos + 1]
    ma8 = hist.iloc[-8:].mean().replace(0, np.nan)
    f = pd.DataFrame({
        "ma4_ratio": hist.iloc[-4:].mean() / ma8,
        "ma13_ratio": hist.iloc[-13:].mean() / ma8,
        "ma26_ratio": hist.iloc[-26:].mean() / ma8,
        "last_ratio": hist.iloc[-1] / ma8,
        "log_level": np.log1p(ma8),
        "volatility": hist.iloc[-8:].std() / ma8,
    })
    f["ma8"] = ma8
    return f


def _lgb_dataset(w: pd.DataFrame, last_target_pos: int):
    rows = []
    for o in range(26, last_target_pos):
        f = _features(w, o)
        for h in range(1, H + 1):
            if o + h > last_target_pos:
                break
            g = f.copy()
            g["h"] = h
            g["target"] = w.iloc[o + h] / f.ma8
            g["series"] = w.columns
            rows.append(g)
    d = pd.concat(rows).replace([np.inf, -np.inf], np.nan).dropna(subset=["target", "ma8"])
    return d


LGB_FEATURES = ["ma4_ratio", "ma13_ratio", "ma26_ratio", "last_ratio", "log_level", "volatility", "h", "series"]


def lightgbm_global(train: pd.DataFrame, h: int) -> pd.DataFrame:
    d = _lgb_dataset(train, len(train) - 1)
    d["series"] = d.series.astype("category")
    model = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=40,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, objective="l1",
                              random_state=RANDOM_STATE, verbose=-1)
    model.fit(d[LGB_FEATURES], d.target)
    f = _features(train, len(train) - 1)
    idx = pd.date_range(train.index[-1] + pd.Timedelta(weeks=1), periods=h, freq="W-MON")
    out = {}
    for step in range(1, h + 1):
        g = f.copy()
        g["h"], g["series"] = step, pd.Categorical(train.columns, categories=d.series.cat.categories)
        out[idx[step - 1]] = np.clip(model.predict(g[LGB_FEATURES]) * f.ma8.fillna(0).values, 0, None)
    return pd.DataFrame(out, index=train.columns).T


def multi_window_average(train: pd.DataFrame, h: int) -> pd.DataFrame:
    """Average of the 4-, 8-, 13- and 26-week moving averages: reacts to recent change but is less noisy
    than any single window (fixed equal weights, nothing tuned on the backtest)."""
    idx = pd.date_range(train.index[-1] + pd.Timedelta(weeks=1), periods=h, freq="W-MON")
    level = sum(train.iloc[-n:].mean() for n in (4, 8, 13, 26)) / 4
    return pd.DataFrame(np.repeat(level.values[None, :], h, axis=0), index=idx, columns=train.columns)


MODELS = {"Moving average (8w)": moving_average, "Damped Holt": damped_holt, "LightGBM global": lightgbm_global,
          "Multi-window average (4/8/13/26w)": multi_window_average}


def wape(a: pd.DataFrame, f: pd.DataFrame) -> float:
    a, f = a.align(f, join="inner")
    return float(np.abs(a - f).to_numpy().sum() / a.to_numpy().sum() * 100)


def main():
    print("==> Demand forecast (weekly units by category)")
    wide, items = load_weekly()
    masked = mask_bf(wide)

    # ---- backtest
    rows, rel = [], {m: [] for m in MODELS}
    for cut in CUTOFFS:
        train = masked.loc[: cut - pd.Timedelta(weeks=1)]
        test = wide.loc[cut: cut + pd.Timedelta(weeks=H - 1)]
        for name, fn in MODELS.items():
            fc = fn(train, H)
            a, f = test.align(fc, join="inner")
            rows.append({"model": name, "cutoff": cut.date().isoformat(), "series": "ALL", "wape": wape(a, f)})
            for c in a.columns:
                rows.append({"model": name, "cutoff": cut.date().isoformat(), "series": c,
                             "wape": float(np.abs(a[c] - f[c]).sum() / max(a[c].sum(), 1) * 100)})
            rel[name].extend((((a - f) / f.replace(0, np.nan)).stack()).dropna().tolist())
    bt = pd.DataFrame(rows)
    overall = bt[bt.series == "ALL"].groupby("model").wape.mean().sort_values()
    best = overall.index[0]
    print("    backtest WAPE (all categories, mean of 5 cut-offs):")
    for m, v in overall.items():
        print(f"      {m:<22} {v:.1f}%")
    print(f"    -> {best}")

    # ---- final forecast
    fc = MODELS[best](masked, FORECAST_WEEKS)
    up = bf_uplift(wide)
    for k, u in up.items():
        wk = BF_WEEK_2018 + pd.Timedelta(weeks=k)
        if wk in fc.index:
            fc.loc[wk] *= u
    lo_q, hi_q = np.quantile(np.clip(rel[best], -1, 5), [0.05, 0.95])
    long = fc.rename_axis(index="week_start", columns="category").stack().rename("units_forecast").reset_index()
    long["lower"] = (long.units_forecast * (1 + lo_q)).clip(lower=0)
    long["upper"] = long.units_forecast * (1 + hi_q)
    long["is_black_friday_week"] = long.week_start.isin([BF_WEEK_2018])
    long["model"] = best
    hist = wide.rename_axis(index="week_start", columns="category").stack().rename("units_actual").reset_index()
    demand = pd.concat([hist.assign(is_forecast=False), long.assign(is_forecast=True)], ignore_index=True)
    demand["week_start"] = pd.to_datetime(demand.week_start)
    demand["is_black_friday_week"] = demand.is_black_friday_week.fillna(False).astype(bool)

    # ---- summary: next 13 weeks vs last 13 weeks (BF excluded on both sides for a fair trend)
    nxt = fc.iloc[:13].sum()
    nxt_nobf = MODELS[best](masked, 13).sum()
    last13 = wide.iloc[-13:].sum()
    summ = pd.DataFrame({"category": wide.columns, "last_13w_units": last13.values,
                         "next_13w_units_forecast": nxt.values, "next_13w_excl_black_friday": nxt_nobf.values})
    summ["change_pct"] = (summ.next_13w_excl_black_friday / summ.last_13w_units - 1) * 100
    summ["trend"] = np.select([summ.change_pct > TREND_THRESHOLD, summ.change_pct < -TREND_THRESHOLD],
                              ["Rising", "Falling"], "Stable")
    summ["black_friday_week_units"] = fc.loc[BF_WEEK_2018].values if BF_WEEK_2018 in fc.index else np.nan
    bt_cat = bt[(bt.model == best) & (bt.series != "ALL")].groupby("series").wape.mean()
    summ["backtest_wape"] = summ.category.map(bt_cat)
    summ = summ.sort_values("next_13w_units_forecast", ascending=False)

    # ---- top products: category forecast x product share of the category in the last 13 weeks
    recent = items[items.week > LAST_WEEK - pd.Timedelta(weeks=13)]
    share = recent.groupby(["series", "product_id"]).units.sum()
    share = (share / share.groupby(level=0).transform("sum")).rename("share").reset_index()
    share = share.merge(recent.groupby("product_id").units.sum().rename("last_13w_units"), on="product_id")
    share["next_13w_units_forecast"] = share.share * share.series.map(nxt)
    prod = share.nlargest(100, "next_13w_units_forecast").merge(
        read_sql("select product_id, product_name from core.dim_product"), on="product_id")
    prod = prod.rename(columns={"series": "category", "share": "share_of_category"})[
        ["product_id", "product_name", "category", "share_of_category", "last_13w_units", "next_13w_units_forecast"]]

    write_table(demand.round(3), "demand_forecast")
    write_table(summ.round(3), "demand_summary", "category")
    write_table(prod.round(3), "product_demand_forecast", "product_id")
    write_table(bt.round(3), "demand_backtest")
    log_run("demand_forecast", {"model": best, "series": TOP_N + 1, "horizon_weeks": H,
                                "cutoffs": [str(c.date()) for c in CUTOFFS]},
            {"wape": float(overall[best]), **{f"wape_{k}": float(v) for k, v in overall.items()},
             "bf_uplift_week": float(up[0])})
    print(summ[["category", "last_13w_units", "next_13w_excl_black_friday", "change_pct", "trend", "backtest_wape"]]
          .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
