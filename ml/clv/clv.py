"""Customer Lifetime Value with BG/NBD (how many future purchases) + Gamma-Gamma (how much per purchase).

    python -m ml.clv.clv

How it works (plain English)
  * BG/NBD learns, from every customer's purchase history (frequency, recency, age), how often
    people buy and how likely they are to have silently "dropped out".
  * Gamma-Gamma learns how much a customer spends per order, shrinking customers with few orders
    towards the average.
  * CLV = expected purchases x expected spend, discounted 1%/month, over the next 6 and 12 months.

Validation: the model is first trained on data up to 2018-02-28 and asked to predict the next
6 months (Mar-Aug 2018), which we already know. Then it is retrained on all data for the final scores.

Caveat: 97% of Olist customers bought once. For them BG/NBD can only use recency and age, and
prob_alive is not meaningful (the model assumes nobody drops out before a first repeat), so the
churn model in Milestone 5 is the tool for "who will leave"; CLV is the tool for "how much is each worth".

Outputs: ml.customer_clv, ml.clv_validation, models/clv_bgnbd.pkl + clv_gamma_gamma.pkl
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from lifetimes import BetaGeoFitter, GammaGammaFitter
from lifetimes.utils import calibration_and_holdout_data, summary_data_from_transaction_data

from ml.common import MODELS_DIR, SNAPSHOT, log_run, read_sql, write_table

warnings.filterwarnings("ignore", category=RuntimeWarning)

OBS_END = SNAPSHOT - pd.Timedelta(days=1)          # 2018-08-31
CAL_END = pd.Timestamp("2018-02-28")
HOLDOUT_DAYS = (OBS_END - CAL_END).days            # 184
DISCOUNT_MONTHLY = 0.01
PENALIZER = 0.001        # BG/NBD
GG_PENALIZER = 0.0       # Gamma-Gamma: any penalty pushes q towards 1 and explodes the mean spend
TIERS = [(0.10, "Platinum"), (0.30, "Gold"), (0.60, "Silver"), (1.00, "Bronze")]


def load_transactions() -> pd.DataFrame:
    return read_sql("""select customer_key, purchase_ts::date as date, order_value
                       from core.fact_order
                       where is_completed and purchase_ts < :snap and order_value > 0""", snap=SNAPSHOT)


def check_gamma_gamma(ggf: GammaGammaFitter, observed_mean: float) -> None:
    """Sanity check: the model's population mean spend must be finite and near the observed mean."""
    p, q, v = (ggf.params_[k] for k in ("p", "q", "v"))
    model_mean = v * p / (q - 1) if q > 1 else float("inf")
    if not (0.67 * observed_mean <= model_mean <= 1.5 * observed_mean):
        raise RuntimeError(f"Gamma-Gamma mean spend {model_mean:.1f} far from observed {observed_mean:.1f}: params {dict(ggf.params_)}")


def validate(tx: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    ch = calibration_and_holdout_data(tx, "customer_key", "date", calibration_period_end=CAL_END,
                                      observation_period_end=OBS_END, freq="D", monetary_value_col="order_value")
    bgf = BetaGeoFitter(penalizer_coef=PENALIZER).fit(ch.frequency_cal, ch.recency_cal, ch.T_cal)
    ch["pred_purchases"] = bgf.conditional_expected_number_of_purchases_up_to_time(
        HOLDOUT_DAYS, ch.frequency_cal, ch.recency_cal, ch.T_cal)

    rep = ch[ch.frequency_cal > 0]
    ggf = GammaGammaFitter(penalizer_coef=GG_PENALIZER).fit(rep.frequency_cal, rep.monetary_value_cal)
    check_gamma_gamma(ggf, rep.monetary_value_cal.mean())
    ch["pred_spend"] = ggf.conditional_expected_average_profit(ch.frequency_cal, ch.monetary_value_cal)
    ch["pred_revenue"] = ch.pred_purchases * ch.pred_spend
    ch["actual_revenue"] = ch.frequency_holdout * ch.monetary_value_holdout

    # Comparison grouped by number of past repeat purchases (classic BG/NBD check)
    grp = ch.assign(freq_cal=ch.frequency_cal.clip(upper=4)).groupby("freq_cal").agg(
        customers=("T_cal", "size"), actual_purchases=("frequency_holdout", "mean"),
        predicted_purchases=("pred_purchases", "mean")).reset_index()

    # Ranking quality: do customers with higher predicted value really buy more?
    top = ch.pred_revenue.rank(pct=True) >= 0.9
    metrics = {
        "calibration_customers": int(len(ch)),
        "holdout_days": HOLDOUT_DAYS,
        "actual_repeat_purchases": float(ch.frequency_holdout.sum()),
        "predicted_repeat_purchases": float(ch.pred_purchases.sum()),
        "purchase_error_pct": float(100 * (ch.pred_purchases.sum() / ch.frequency_holdout.sum() - 1)),
        "actual_repeat_revenue": float(ch.actual_revenue.sum()),
        "predicted_repeat_revenue": float(ch.pred_revenue.sum()),
        "revenue_error_pct": float(100 * (ch.pred_revenue.sum() / ch.actual_revenue.sum() - 1)),
        "spearman_pred_vs_actual_purchases": float(ch.pred_purchases.corr(ch.frequency_holdout, method="spearman")),
        # AUC: how well the predicted purchases rank "will buy again in holdout" (0.5 = random)
        "auc_repeat_in_holdout": float(roc_auc_score(ch.frequency_holdout > 0, ch.pred_purchases)),
        "top10pct_share_of_holdout_purchases": float(ch.loc[top, "frequency_holdout"].sum() / ch.frequency_holdout.sum()),
        "repeaters_in_calibration_pct": float(100 * (ch.frequency_cal > 0).mean()),
        "freq_monetary_corr_repeaters": float(rep.frequency_cal.corr(rep.monetary_value_cal)),
    }
    return metrics, grp


def fit_final(tx: pd.DataFrame):
    s = summary_data_from_transaction_data(tx, "customer_key", "date", monetary_value_col="order_value",
                                           observation_period_end=OBS_END, freq="D")
    bgf = BetaGeoFitter(penalizer_coef=PENALIZER).fit(s.frequency, s.recency, s["T"])
    rep = s[s.frequency > 0]
    ggf = GammaGammaFitter(penalizer_coef=GG_PENALIZER).fit(rep.frequency, rep.monetary_value)

    check_gamma_gamma(ggf, rep.monetary_value.mean())
    s["expected_purchases_6m"] = bgf.conditional_expected_number_of_purchases_up_to_time(182, s.frequency, s.recency, s["T"])
    s["expected_purchases_12m"] = bgf.conditional_expected_number_of_purchases_up_to_time(365, s.frequency, s.recency, s["T"])
    s["prob_alive"] = bgf.conditional_probability_alive(s.frequency, s.recency, s["T"])
    s["expected_avg_order_value"] = ggf.conditional_expected_average_profit(s.frequency, s.monetary_value)
    for months in (6, 12):
        s[f"clv_{months}m"] = ggf.customer_lifetime_value(
            bgf, s.frequency, s.recency, s["T"], s.monetary_value, time=months, freq="D",
            discount_rate=DISCOUNT_MONTHLY)
    return s, bgf, ggf


def main():
    print("==> Customer Lifetime Value (BG/NBD + Gamma-Gamma)")
    tx = load_transactions()

    metrics, grp = validate(tx)
    print(f"    holdout {HOLDOUT_DAYS}d: actual repeat purchases {metrics['actual_repeat_purchases']:,.0f} "
          f"vs predicted {metrics['predicted_repeat_purchases']:,.0f} ({metrics['purchase_error_pct']:+.1f}%)")
    print(f"    AUC (who buys again in holdout): {metrics['auc_repeat_in_holdout']:.3f}")
    print(f"    top-10% predicted customers made {metrics['top10pct_share_of_holdout_purchases']:.0%} of holdout repeat purchases")

    s, bgf, ggf = fit_final(tx)
    hist = read_sql("select customer_key, monetary as historical_revenue, orders from analytics.customer_summary")
    s = s.reset_index().merge(hist, on="customer_key", how="left")
    s["historical_revenue"] = s.historical_revenue.fillna(0)

    # Total expected value = what they already spent + what they are expected to spend next 12 months
    s["total_value_12m"] = s.historical_revenue + s.clv_12m
    rank = s.clv_12m.rank(pct=True, ascending=False)
    s["clv_tier"] = pd.cut(rank, [0] + [t for t, _ in TIERS], labels=[n for _, n in TIERS]).astype(str)

    out = s[["customer_key", "frequency", "recency", "T", "monetary_value", "historical_revenue",
             "expected_purchases_6m", "expected_purchases_12m", "prob_alive", "expected_avg_order_value",
             "clv_6m", "clv_12m", "total_value_12m", "clv_tier"]].rename(columns={
        "frequency": "repeat_purchases", "recency": "recency_age_days", "T": "customer_age_days",
        "monetary_value": "avg_repeat_order_value"})
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(4)

    write_table(out, "customer_clv", "customer_key")
    write_table(grp.round(4), "clv_validation", "freq_cal")
    # lifetimes' own serializer (plain pickle fails on its internal lambdas)
    bgf.save_model(str(MODELS_DIR / "clv_bgnbd.pkl"), save_data=False, save_generate_data_method=False)
    ggf.save_model(str(MODELS_DIR / "clv_gamma_gamma.pkl"), save_data=False, save_generate_data_method=False)

    metrics.update({"total_clv_12m": float(out.clv_12m.sum()), "mean_clv_12m": float(out.clv_12m.mean()),
                    "bgnbd_params": bgf.params_.round(4).to_dict(), "gg_params": ggf.params_.round(4).to_dict()})
    log_run("clv_bgnbd_gg", {"penalizer": PENALIZER, "gg_penalizer": GG_PENALIZER, "discount_monthly": DISCOUNT_MONTHLY,
                             "calibration_end": str(CAL_END.date())}, metrics)
    print(f"    expected revenue from existing customers, next 12 months: R${out.clv_12m.sum():,.0f}")
    print(f"    holdout revenue: actual R${metrics['actual_repeat_revenue']:,.0f} vs predicted "
          f"R${metrics['predicted_repeat_revenue']:,.0f} ({metrics['revenue_error_pct']:+.1f}%)")
    print(out.groupby("clv_tier", sort=False).agg(customers=("customer_key", "count"), avg_clv_12m=("clv_12m", "mean"),
                                       avg_hist=("historical_revenue", "mean"),
                                       avg_repeat=("repeat_purchases", "mean")).round(2).to_string())


if __name__ == "__main__":
    main()
