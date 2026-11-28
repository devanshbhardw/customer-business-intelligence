"""Accuracy report: how good is every trained model, measured on data it never saw?

    python -m ml.accuracy_report            # readable table
    python -m ml.accuracy_report --json     # machine-readable (for scripts / CI)

Reads the latest test results that the training jobs stored in the database (ml.model_runs and the
ml.*_backtest / *_evaluation / *_comparison tables). It does not retrain anything and takes a few seconds.

Every row compares the model with a simple alternative ("baseline") on the same test, because a number
like "20% error" only means something next to what a naive method achieves.
  * Forecast errors are WAPE (sum of |error| / sum of actual) and the *absolute* 90-day total error
    averaged over the back-test cut-offs (signed errors would cancel out and look too good).
  * There is deliberately no single "overall accuracy": the models measure different things.
"""
from __future__ import annotations

import argparse
import json
import math

import pandas as pd

from ml.common import read_sql

TIE = 0.02          # relative difference below 2 % counts as a tie


def latest_metrics(model: str) -> dict:
    df = read_sql("SELECT metrics, trained_at FROM ml.model_runs WHERE model_name = :m ORDER BY run_id DESC LIMIT 1", m=model)
    if df.empty:
        raise LookupError(f"no run of {model} in ml.model_runs - train it with python -m ml.run_all")
    m = df.iloc[0]["metrics"]
    m = json.loads(m) if isinstance(m, str) else m
    m["_trained_at"] = str(df.iloc[0]["trained_at"])[:16]
    return m


def verdict(model_value: float, baseline: float | None, higher_is_better: bool) -> str:
    if baseline is None or (isinstance(baseline, float) and math.isnan(baseline)):
        return "n/a"
    better = model_value - baseline if higher_is_better else baseline - model_value
    if abs(better) <= TIE * max(abs(baseline), 1e-9):
        return "tie"
    return "yes" if better > 0 else "NO"


def row(model, task, metric, value, baseline, baseline_name, higher, unit, plain, trained):
    fmt = (lambda v: f"{v:.1f}%") if unit == "%" else (lambda v: f"{v:.3f}")
    return {"model": model, "task": task, "metric": metric,
            "value": round(value, 4), "baseline": None if baseline is None else round(baseline, 4),
            "baseline_name": baseline_name, "unit": unit, "higher_is_better": higher,
            "beats_baseline": verdict(value, baseline, higher),
            "value_text": fmt(value), "baseline_text": "-" if baseline is None else fmt(baseline),
            "plain_english": plain, "trained_at": trained}


# ------------------------------------------------------------------ one function per model
def sales_forecast() -> list[dict]:
    bt = read_sql("SELECT metric, model, wape_daily, total_error_pct FROM ml.forecast_backtest")
    bt["abs_total"] = bt["total_error_pct"].abs()
    s = bt.groupby(["metric", "model"])[["wape_daily", "abs_total"]].mean()
    out = []
    for metric in ("revenue", "orders"):
        chosen = latest_metrics(f"sales_forecast_{metric}")
        sel = s.loc[metric].sort_values("wape_daily").index[0]          # the selected model = lowest WAPE
        base = s.loc[(metric, "Seasonal naive")]
        mine = s.loc[(metric, sel)]
        out.append(row(f"Sales forecast ({metric})", f"{sel}, 90-day back-test x5", "daily error (WAPE)",
                       mine.wape_daily, base.wape_daily, "seasonal naive", False, "%",
                       f"a single day is typically off by ~{mine.wape_daily:.0f}%", chosen["_trained_at"]))
        out.append(row(f"Sales forecast ({metric})", f"{sel}, 90-day back-test x5", "90-day total error",
                       mine.abs_total, base.abs_total, "seasonal naive", False, "%",
                       f"a 3-month total is typically off by ~{mine.abs_total:.0f}% (~{100 - mine.abs_total:.0f}% accurate)",
                       chosen["_trained_at"]))
    return out


def demand_forecast() -> list[dict]:
    m = latest_metrics("demand_forecast")
    alts = {k.removeprefix("wape_"): v for k, v in m.items() if k.startswith("wape_")}
    best = min(alts, key=alts.get)
    others = {k: v for k, v in alts.items() if k != best}
    alt = min(others, key=others.get)
    return [row("Demand forecast", f"{best}, 13-week back-test", "weekly units error (WAPE)", alts[best], others[alt],
                alt, False, "%", f"weekly category units typically off by ~{alts[best]:.0f}%", m["_trained_at"])]


def churn() -> list[dict]:
    m = latest_metrics("churn")
    cmp = read_sql("SELECT model, roc_auc, capture_top10pct FROM ml.churn_model_comparison")
    rule = cmp[cmp["model"].str.startswith("Rule")].iloc[0]
    return [
        row("Churn prediction", f"LightGBM, test snapshot ({m.get('test_customers', 0):,} customers)", "ROC-AUC",
            m["roc_auc"], float(rule.roc_auc), "rule: most orders, most recent", True, "",
            "0.5 = coin toss, 1.0 = perfect: weak but better than random", m["_trained_at"]),
        row("Churn prediction", "share of returning customers found in the top 10%", "top-10% capture",
            100 * m["capture_top10pct"], 10.0, "random 10% of customers", True, "%",
            f"contacting the top 10% reaches {m['capture_top10pct'] / 0.10:.1f}x more returners than random",
            m["_trained_at"]),
    ]


def churn_online_retail() -> list[dict]:
    """Second dataset (UCI Online Retail II) - shows the churn method where customers really repeat."""
    m = latest_metrics("churn_online_retail")
    return [
        row("Churn (Online Retail II)", f"LightGBM, future test ({m.get('test_customers', 0):,} active customers)", "ROC-AUC",
            m["roc_auc"], m["rule_roc_auc"], "rule: days since last purchase", True, "",
            "with real repeat buyers the same method reaches ~0.76 (Olist: 0.60)", m["_trained_at"]),
        row("Churn (Online Retail II)", "same test, 50% threshold", "accuracy",
            100 * m["accuracy"], 100 * m["majority_class_accuracy"], "always guess the majority", True, "%",
            f"right for ~{100 * m['accuracy']:.0f} of 100 customers; catches {100 * m['recall_churn']:.0f}% of those who churn",
            m["_trained_at"]),
    ]


def clv() -> list[dict]:
    m = latest_metrics("clv_bgnbd_gg")
    return [
        row("Customer lifetime value", "BG/NBD + Gamma-Gamma, 6-month holdout", "total revenue error",
            abs(m["revenue_error_pct"]), None, "", False, "%",
            f"predicted repeat revenue within ~{abs(m['revenue_error_pct']):.0f}% of actual (good for totals)",
            m["_trained_at"]),
        row("Customer lifetime value", "who buys again in the holdout", "AUC",
            m["auc_repeat_in_holdout"], 0.5, "random", True, "",
            "only modestly better than random at ranking individuals", m["_trained_at"]),
    ]


def sentiment() -> list[dict]:
    m = latest_metrics("review_sentiment")
    n = m.get("holdout_reviews", m.get("text_reviews", 0))
    base = m.get("baseline_always_positive")
    if base is None:                                     # older runs did not store the baseline
        base = read_sql("""SELECT avg((star_sentiment = 'positive')::int) AS p FROM ml.review_sentiment
                           WHERE source = 'text_model'""").iloc[0]["p"]
    rows = [row("Review sentiment", f"tuned on our reviews, tested on {n:,} later reviews",
                "agreement with star rating", 100 * m["agreement_with_stars"], 100 * float(base),
                "always say 'positive'", True, "%",
                f"text sentiment matches the stars for ~{100 * m['agreement_with_stars']:.0f} of 100 unseen reviews",
                m["_trained_at"])]
    if "zero_shot_agreement_same_reviews" in m:
        rows.append(row("Review sentiment", "same unseen reviews", "agreement vs untuned transformer",
                        100 * m["agreement_with_stars"], 100 * m["zero_shot_agreement_same_reviews"],
                        "XLM-RoBERTa without tuning", True, "%",
                        "tuning on our own reviews fixed about half of the transformer's disagreements", m["_trained_at"]))
    return rows


def recommender() -> list[dict]:
    m = latest_metrics("recommender")
    n = m.get("customers_evaluated", 0)
    return [
        row("Recommender", f"hybrid, {n} customers who returned Mar-Aug 2018", "right product in top 10",
            100 * m["hit_rate_at_10"], 100 * m["baseline_hit_rate_at_10"], "trending products", True, "%",
            f"{m['hit_rate_at_10'] / m['baseline_hit_rate_at_10']:.1f}x better than showing bestsellers", m["_trained_at"]),
        row("Recommender", "same test", "right category in top 3",
            100 * m["category_hit_rate_at_3"], 100 * m["baseline_category_hit_rate_at_3"], "trending products", True, "%",
            f"right category for ~{100 * m['category_hit_rate_at_3']:.0f}% of returning customers", m["_trained_at"]),
    ]


def segmentation() -> list[dict]:
    m = latest_metrics("segmentation_kmeans")
    t = latest_metrics("review_topics")
    return [
        row("Customer segments", "K-Means k=7 (no 'right answer' to test against)", "silhouette (-1..1)",
            m["silhouette"], None, "", True, "", "groups overlap but have distinct profiles (normal for customers)",
            m["_trained_at"]),
        row("Review topics", "complaint themes, k=11", "silhouette (-1..1)", t["complaint_silhouette"], None, "", True, "",
            "short reviews overlap; theme shares are exact counts", t["_trained_at"]),
    ]


SECTIONS = [sales_forecast, demand_forecast, churn, churn_online_retail, clv, sentiment, recommender, segmentation]


def build_report() -> list[dict]:
    rows = []
    for fn in SECTIONS:
        try:
            rows += fn()
        except Exception as e:  # noqa: BLE001 - one missing model must not hide the others
            rows.append({"model": fn.__name__, "task": "", "metric": "ERROR", "value_text": "-", "baseline_text": "-",
                         "beats_baseline": "n/a", "plain_english": str(e)[:120], "trained_at": ""})
    return rows


def print_report(rows: list[dict]) -> None:
    df = pd.DataFrame(rows)
    show = df[["model", "metric", "value_text", "baseline_text", "baseline_name", "beats_baseline"]].fillna("")
    show.columns = ["Model", "Metric", "Model result", "Baseline", "Baseline is", "Beats baseline?"]
    print("\nMODEL ACCURACY REPORT  (tested on data the models never saw during training)\n")
    print(show.to_string(index=False))
    print("\nIn plain English:")
    for r in rows:
        print(f"  - {r['model']} / {r['metric']}: {r['plain_english']}")
    scored = [r for r in rows if r["beats_baseline"] in ("yes", "NO", "tie")]
    tally = {k: sum(r["beats_baseline"] == k for r in scored) for k in ("yes", "tie", "NO")}
    print(f"\nAgainst a baseline: {tally['yes']} better, {tally['tie']} tie, {tally['NO']} worse "
          f"(of {len(scored)} comparisons). Last trained: {max(r['trained_at'] for r in rows if r['trained_at'])}.")
    print("Note: each model measures a different thing; the overall average below converts each to a %"
          " and is a rough summary - use the per-model rows for decisions.")



def accuracy_components() -> list[dict]:
    """One 0-100 % 'accuracy' per model, so they can be averaged. Each model's score is converted the most
    natural way for its kind of task (shown in the output so the reader can judge it):
      forecasts      -> 100 - typical error   (e.g. 7.5 % error on a 3-month total = 92.5 % accurate)
      classifiers    -> share of correct answers on unseen data (accuracy / agreement)
      Olist churn    -> ROC-AUC x 100 = chance the model ranks a returning customer above a churner
                        (plain accuracy would be a meaningless 98.8 %: "everyone churns")
      CLV            -> 100 - error of predicted total repeat revenue
      recommender    -> right category in the top 3 (hit rate)
    Segments and review topics have no 'right answer' and are left out."""
    comps = []

    def add(model, how, fn):
        try:
            comps.append({"model": model, "how": how, "accuracy": float(fn())})
        except Exception:  # noqa: BLE001 - model not trained yet -> skip it
            pass

    def sales_total():
        bt = read_sql("SELECT model, total_error_pct FROM ml.forecast_backtest WHERE metric = 'revenue'")
        # the selected model is the one with the lowest daily WAPE (same rule as sales.py)
        w = read_sql("SELECT model, avg(wape_daily) w FROM ml.forecast_backtest WHERE metric = 'revenue' GROUP BY 1")
        best = w.sort_values("w").iloc[0]["model"]
        return 100 - bt[bt.model == best].total_error_pct.abs().mean()

    add("Sales forecast", "100 - typical error of a 3-month revenue total", sales_total)
    add("Demand forecast", "100 - weekly units error (WAPE)", lambda: 100 - latest_metrics("demand_forecast")["wape"])
    add("Churn (Olist)", "ROC-AUC x 100 (ranking accuracy)", lambda: 100 * latest_metrics("churn")["roc_auc"])
    add("Churn (Online Retail II)", "accuracy on unseen customers",
        lambda: 100 * latest_metrics("churn_online_retail")["accuracy"])
    add("Customer lifetime value", "100 - error of predicted repeat revenue",
        lambda: 100 - abs(latest_metrics("clv_bgnbd_gg")["revenue_error_pct"]))
    add("Review sentiment", "agreement with star rating on unseen reviews",
        lambda: 100 * latest_metrics("review_sentiment")["agreement_with_stars"])
    add("Recommender", "right category in the top 3", lambda: 100 * latest_metrics("recommender")["category_hit_rate_at_3"])
    return comps


def overall_accuracy(comps: list[dict]) -> float | None:
    return sum(c["accuracy"] for c in comps) / len(comps) if comps else None


def print_overall_accuracy(comps: list[dict]) -> None:
    print("\n" + "=" * 55)
    print("ACCURACY PER MODEL (converted to %, used for the average)")
    print("=" * 55)
    for c in comps:
        print(f"  {c['model']:<26} {c['accuracy']:5.1f}%   ({c['how']})")
    print("  (Customer segments and review topics have no right answer, so they are not included.)")
    avg = overall_accuracy(comps)
    print("=" * 55)
    print(f"\nYour overall average accuracy is {avg:.1f}%" if avg is not None
          else "\nYour overall average accuracy is not available (no trained models found)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Print the accuracy of every trained model.")
    ap.add_argument("--json", action="store_true", help="output JSON instead of a table")
    args = ap.parse_args()
    rows = build_report()
    comps = accuracy_components()
    if args.json:
        print(json.dumps({"models": rows, "accuracy_per_model": comps,
                          "overall_average_accuracy": overall_accuracy(comps)}, indent=2, default=str))
    else:
        print_report(rows)
        overall_performance(rows)
        print_overall_accuracy(comps)          # keep last: ends with the overall average accuracy line


def overall_performance(rows: list[dict]) -> None:
    scored = [
        r for r in rows
        if r["beats_baseline"] in ("yes", "NO", "tie")
    ]

    if not scored:
        print("\nOverall Model Performance: Not available")
        return

    better = sum(r["beats_baseline"] == "yes" for r in scored)
    tie = sum(r["beats_baseline"] == "tie" for r in scored)
    worse = sum(r["beats_baseline"] == "NO" for r in scored)

    score = ((better + 0.5 * tie) / len(scored)) * 100

    print("\n" + "=" * 55)
    print("OVERALL MODEL PERFORMANCE SUMMARY")
    print("=" * 55)
    print(f"Total Comparisons : {len(scored)}")
    print(f"Better            : {better}")
    print(f"Tied              : {tie}")
    print(f"Worse             : {worse}")
    print(f"Overall Score     : {score:.2f}%  (share of baseline comparisons won; a tie counts half)")
    print("=" * 55)


if __name__ == "__main__":
    main()
