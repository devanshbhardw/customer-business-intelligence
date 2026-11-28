"""Churn model: who will NOT buy again in the next 180 days?

    python -m ml.churn.train

Definition
  For a snapshot date T, every customer with >=1 completed order before T is scored.
  churned = 1 if they place no completed order in [T, T+180 days).
  Because ~98.5% of Olist customers never return, we model the rare event
  "repurchase" and report churn_probability = 1 - P(repurchase). Business value comes from
  RANKING customers (who is most / least likely to come back), so ranking metrics are used.

Time-based setup (no leakage)
  train      snapshots 2017-03-01 and 2017-09-01 (6 months apart -> label windows never overlap;
             overlapping monthly snapshots were tried first and leaked: validation AUC 0.85 vs test 0.55)
  selection  5-fold cross-validation grouped by customer on the training rows
  test       snapshot 2018-03-01 (labels Mar-Aug 2018) -> honest performance
  final      retrain on 2017-03 + 2017-09 + 2018-03, score everyone at 2018-09-01

Outputs
  ml.churn_scores            one row per customer: probabilities, risk band, top 3 reasons, action
  ml.churn_model_comparison  baseline vs logistic regression vs LightGBM
  ml.churn_deciles           lift table on the test snapshot
  ml.churn_feature_importance
  models/churn_model.joblib
"""
from __future__ import annotations

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from ml.common import MODELS_DIR, RANDOM_STATE, SNAPSHOT, log_run, read_sql, write_table
from ml.features import customer_features, repurchase_label

HORIZON = 180
TRAIN_SNAPSHOTS = [pd.Timestamp("2017-03-01"), pd.Timestamp("2017-09-01")]
TEST_SNAPSHOT = pd.Timestamp("2018-03-01")

# Candidates compared by grouped CV. Rare positives (~1.5%) -> strongly regularised trees.
CANDIDATES = {
    "Logistic regression": {"kind": "logreg", "C": 0.1},
    "LightGBM (shallow)": {"kind": "lgbm", "num_leaves": 7, "learning_rate": 0.03, "n_estimators": 250, "min_child_samples": 300},
    "LightGBM (medium)": {"kind": "lgbm", "num_leaves": 15, "learning_rate": 0.03, "n_estimators": 300, "min_child_samples": 200},
    # added in the accuracy review: tiny trees + large leaves generalise better to a new period
    "LightGBM (very regularised)": {"kind": "lgbm", "num_leaves": 4, "learning_rate": 0.02, "n_estimators": 400, "min_child_samples": 500},
}
# Also tried in the accuracy review and NOT adopted (no gain on the future test, see docs/churn_findings.md):
#   7 monthly training snapshots instead of 2; bagging 10 seeds; LR + LightGBM rank-average; point-in-time
#   repeat-rate encodings of category / state / zip / seller, customer-seller distance, product popularity.
LGB_COMMON = dict(subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=5.0,
                  random_state=RANDOM_STATE, verbose=-1)


# ------------------------------------------------------------------ data
def snapshot(as_of) -> tuple[pd.DataFrame, pd.Series]:
    X = customer_features(as_of)
    y = pd.Series(X.index.isin(repurchase_label(as_of, HORIZON).index).astype(int), index=X.index)
    return X, y


def stack(dates) -> tuple[pd.DataFrame, pd.Series]:
    parts = [snapshot(d) for d in dates]
    return pd.concat([p[0] for p in parts]), pd.concat([p[1] for p in parts])


# ------------------------------------------------------------------ metrics
def evaluate(y: np.ndarray, p: np.ndarray) -> dict:
    """p = predicted probability of REPURCHASE (the rare class)."""
    order = np.argsort(-p)
    n = len(y)
    cap = lambda frac: y[order[: int(n * frac)]].sum() / max(y.sum(), 1)
    return {
        "roc_auc": roc_auc_score(y, p),
        "pr_auc": average_precision_score(y, p),
        "base_rate": y.mean(),
        "capture_top10pct": cap(0.10),          # share of returning customers found in top 10%
        "capture_top20pct": cap(0.20),
        "lift_top10pct": cap(0.10) / 0.10,
        "brier": brier_score_loss(y, np.clip(p, 0, 1)),
    }


def deciles(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    d = pd.DataFrame({"y": y, "p": p})
    d["decile"] = pd.qcut(d.p.rank(method="first", ascending=False), 10, labels=range(1, 11)).astype(int)
    out = d.groupby("decile").agg(customers=("y", "size"), returned=("y", "sum"),
                                  actual_repurchase_rate=("y", "mean"), predicted_repurchase_rate=("p", "mean"))
    out["lift"] = out.actual_repurchase_rate / d.y.mean()
    out["cumulative_capture"] = out.returned.cumsum() / d.y.sum()
    return out.reset_index()


# ------------------------------------------------------------------ models
def fit(X, y, cfg):
    cfg = dict(cfg)
    if cfg.pop("kind") == "logreg":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(max_iter=3000, C=cfg["C"])).fit(X, y)
    return lgb.LGBMClassifier(**cfg, **LGB_COMMON).fit(X, y)


def contributions(model, X: pd.DataFrame) -> pd.DataFrame:
    """Per-customer, per-feature contribution to the repurchase log-odds (model explanation)."""
    if isinstance(model, lgb.LGBMClassifier):
        c = model.booster_.predict(X, pred_contrib=True)[:, :-1]        # last column = bias
    else:
        imp, sc, lr = model.named_steps.values()
        c = sc.transform(imp.transform(X)) * lr.coef_[0]                 # coef x standardised value
    return pd.DataFrame(c, index=X.index, columns=X.columns)


def grouped_cv(X, y, cfg, folds: int = 5) -> float:
    from sklearn.model_selection import GroupKFold
    scores = []
    for tr, va in GroupKFold(folds).split(X, y, groups=X.index):
        p = fit(X.iloc[tr], y.iloc[tr], cfg).predict_proba(X.iloc[va])[:, 1]
        scores.append(average_precision_score(y.iloc[va], p))
    return float(np.mean(scores))


# ------------------------------------------------------------------ explanations
REASONS = {  # feature -> function(value) giving a human sentence when it pushes towards churn
    "recency_days": lambda v: f"Last order {v:.0f} days ago",
    "orders": lambda v: "Only one order so far" if v <= 1 else f"Only {v:.0f} orders",
    "tenure_days": lambda v: f"Customer for {v:.0f} days",
    "orders_last_90d": lambda v: "No orders in the last 90 days" if v == 0 else f"{v:.0f} orders in last 90 days",
    "avg_review_score": lambda v: f"Average review {v:.1f}★",
    "last_review_score": lambda v: f"Last review {v:.0f}★",
    "min_review_score": lambda v: f"Has given a {v:.0f}★ review",
    "late_ratio": lambda v: f"{v:.0%} of orders arrived late",
    "last_order_late": lambda v: "Last order arrived late" if v == 1 else "Last order on time",
    "last_delay_days": lambda v: f"Last delivery {abs(v):.0f} days {'late' if v > 0 else 'early'}",
    "avg_delivery_days": lambda v: f"Deliveries take {v:.0f} days on average",
    "log_monetary": lambda v: f"Lifetime spend R${np.expm1(v):,.0f}",
    "log_avg_order_value": lambda v: (f"Large one-off purchase (avg R${np.expm1(v):,.0f})" if np.expm1(v) >= 1000
                                      else f"Average order R${np.expm1(v):,.0f}"),
    "avg_installments": lambda v: "Pays in a single instalment" if v <= 1 else f"Pays in {v:.0f} instalments on average",
    "avg_freight_share": lambda v: f"Shipping is {v:.0%} of order value",
    "distinct_categories": lambda v: f"Bought from {v:.0f} categor{'y' if v == 1 else 'ies'}",
    "items_per_order": lambda v: f"{v:.1f} items per order",
    "review_text_ratio": lambda v: "Never wrote a review comment" if v == 0 else "Writes review comments",
    "local_seller_ratio": lambda v: "Buys from out-of-state sellers" if v < 0.5 else "Buys from local sellers",
    "avg_sellers_per_order": lambda v: f"{v:.1f} sellers per order",
    "no_review_yet": lambda v: "Has not reviewed yet" if v == 1 else "Has reviewed",
}


def reason_text(feature: str, value: float, row: pd.Series) -> str | None:
    """Readable reason, or None if this feature would not make a useful sentence for this customer."""
    if pd.isna(value):
        return None
    if feature.startswith(("region_", "payment_type_", "category_")):
        if value != 1:                       # "Category is not X" is not a useful reason
            return None
        kind, val = ("Payment", feature[len("payment_type_"):]) if feature.startswith("payment_type_") \
            else (feature.split("_", 1)[0].title(), feature.split("_", 1)[1])
        return f"{kind}: {val.replace('_', ' ')}"
    if feature == "tenure_days" and row.get("orders", 0) <= 1:
        return None                          # same as recency for one-time buyers
    if feature in REASONS:
        return REASONS[feature](value)
    return None


def top_reasons(model, X: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Top-k readable features pushing each customer TOWARDS churn (most negative contribution)."""
    contrib = contributions(model, X)
    order = np.argsort(contrib.to_numpy(), axis=1)[:, :12]          # 12 most negative candidates
    cols = X.columns.to_numpy()
    rows = []
    for i, (key, row) in enumerate(X.iterrows()):
        picked = []
        for j in order[i]:
            if contrib.iat[i, j] >= 0:
                break
            text = reason_text(cols[j], row.iat[j], row)
            if text and text not in picked:
                picked.append(text)
            if len(picked) == k:
                break
        rows.append(picked + [None] * (k - len(picked)))
    return pd.DataFrame(rows, index=X.index, columns=[f"reason_{j + 1}" for j in range(k)]), contrib


# ------------------------------------------------------------------ main
def main():
    print("==> Churn model")
    X_tr, y_tr = stack(TRAIN_SNAPSHOTS)
    X_te, y_te = snapshot(TEST_SNAPSHOT)
    print(f"    train {len(X_tr):,} rows ({y_tr.sum()} returned) | test {len(X_te):,} ({y_te.sum()} returned)")

    # 1) model selection: grouped CV on training rows only
    cv = {name: grouped_cv(X_tr, y_tr, cfg) for name, cfg in CANDIDATES.items()}
    for name, v in cv.items():
        print(f"    CV  {name:<36} PR-AUC {v:.4f}")
    best_name = max(cv, key=cv.get)
    best_cfg = CANDIDATES[best_name]
    print(f"    selected: {best_name}")

    # 2) honest test on the 2018-03-01 snapshot
    preds = {"Rule: most orders, then most recent": (X_te.orders * 10_000 - X_te.recency_days).to_numpy()}
    fitted = {}
    for name, cfg in CANDIDATES.items():
        fitted[name] = fit(X_tr, y_tr, cfg)
        preds[name] = fitted[name].predict_proba(X_te)[:, 1]
    rows = []
    for name, p in preds.items():
        m = evaluate(y_te.to_numpy(), p)
        if name.startswith("Rule"):
            m["brier"] = np.nan        # a ranking rule, not a probability
        rows.append({"model": name, "selected": name == best_name, "cv_pr_auc": cv.get(name, np.nan), **m})
        print(f"    TEST {name:<36} ROC-AUC {m['roc_auc']:.3f}  PR-AUC {m['pr_auc']:.4f}  "
              f"top-10% captures {m['capture_top10pct']:.0%} (lift {m['lift_top10pct']:.1f}x)")
    comparison = pd.DataFrame(rows)
    best_model = fitted[best_name]
    dec = deciles(y_te.to_numpy(), preds[best_name])

    contrib_te = contributions(best_model, X_te)
    importance = (contrib_te.abs().mean().sort_values(ascending=False).rename("mean_abs_contribution")
                  .reset_index().rename(columns={"index": "feature"}))
    importance["direction"] = [
        "higher -> more likely to return"
        if np.nan_to_num(np.corrcoef(X_te[f].fillna(X_te[f].median()), contrib_te[f])[0, 1]) > 0
        else "higher -> more likely to churn" for f in importance.feature]

    # 3) final model on every labelled snapshot, score all customers at the current snapshot
    X_all, y_all = pd.concat([X_tr, X_te]), pd.concat([y_tr, y_te])
    final = fit(X_all, y_all, best_cfg)
    X_now = customer_features(SNAPSHOT)
    p_now = final.predict_proba(X_now)[:, 1]
    reasons, _ = top_reasons(final, X_now)

    scores = pd.DataFrame({"customer_key": X_now.index, "repurchase_probability": p_now,
                           "churn_probability": 1 - p_now}).set_index("customer_key")
    scores["propensity_percentile"] = scores.repurchase_probability.rank(pct=True)
    scores["risk_band"] = np.select([scores.propensity_percentile >= 0.90, scores.propensity_percentile >= 0.60],
                                    ["Low", "Medium"], "High")
    scores = scores.join(reasons)
    value = read_sql("select customer_key, monetary as historical_revenue from analytics.customer_summary").set_index("customer_key")
    scores = scores.join(value)
    scores["historical_revenue"] = scores.historical_revenue.fillna(np.expm1(X_now.log_monetary))
    scores["value_at_risk"] = scores.historical_revenue * scores.churn_probability
    high_value = scores.historical_revenue >= scores.historical_revenue.quantile(0.8)
    scores["recommended_action"] = np.select(
        [(scores.risk_band == "High") & high_value,
         (scores.risk_band == "High"),
         (scores.risk_band == "Medium") & high_value,
         (scores.risk_band == "Medium"),
         (scores.risk_band == "Low")],
        ["Win-back: personal offer + service check (high value)",
         "Low-cost automated reactivation email",
         "Targeted discount on favourite category",
         "Personalised recommendations email",
         "Nurture: loyalty perks, no discount needed"], default="")
    scores["snapshot_date"] = SNAPSHOT.date().isoformat()
    scores = scores.reset_index()
    for c in ["repurchase_probability", "churn_probability", "propensity_percentile", "value_at_risk"]:
        scores[c] = scores[c].round(5)

    write_table(scores, "churn_scores", "customer_key")
    write_table(comparison.round(5), "churn_model_comparison", "model")
    write_table(dec.round(5), "churn_deciles", "decile")
    write_table(importance.round(6), "churn_feature_importance", "feature")
    joblib.dump({"model": final, "name": best_name, "features": list(X_now.columns)}, MODELS_DIR / "churn_model.joblib")

    cmp_ = comparison.set_index("model")
    best = cmp_.loc[best_name].drop(["selected"]).to_dict()
    log_run("churn", {"model": best_name, "horizon_days": HORIZON, **best_cfg,
                      "train_snapshots": [str(d.date()) for d in TRAIN_SNAPSHOTS],
                      "test_snapshot": str(TEST_SNAPSHOT.date()), "features": X_now.shape[1]},
            {**best, "test_customers": len(X_te), "test_returned": int(y_te.sum()),
             "rule_roc_auc": float(cmp_.roc_auc.iloc[0])})
    print(scores.risk_band.value_counts().to_string())
    print(importance.head(8).to_string(index=False))


if __name__ == "__main__":
    main()
