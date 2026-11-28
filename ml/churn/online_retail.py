"""Churn model on a second, real dataset: UCI "Online Retail II" (UK online gift retailer, Dec 2009 - Dec 2011).

    python -m ml.churn.online_retail          # or: python -m ml.run_all churn_retail

Why: Olist churn is capped at ROC-AUC ~0.60 because 97% of its customers buy only once (see
docs/churn_findings.md). Online Retail II has many repeat (often wholesale) customers, so it shows how the
same churn approach performs when the data contains real repeat behaviour. It is a SEPARATE business:
its results are not mixed with Olist and do not appear in the Olist dashboards.

Data: https://archive.ics.uci.edu/dataset/502/online+retail+ii (CC BY 4.0). Downloaded automatically to
data/external/online_retail_ii/ on first run; the 45 MB Excel file is read once (~3 min) and cached as parquet.

Definition
  Active customer at snapshot T = at least one purchase in the 365 days before T (long-lapsed customers are
  trivially "churned" and would inflate the score, so they are excluded).
  churned = 1 if the customer makes NO purchase in [T, T + 90 days).

Time-based setup (no leakage)
  train  quarterly snapshots 2010-03-01 .. 2011-06-01 (6 snapshots; 90-day label windows never overlap
         and all end before the test snapshot)
  select 5-fold cross-validation grouped by customer, metric ROC-AUC (chosen before looking at the test)
  test   snapshot 2011-09-01, labels Sep-Nov 2011  -> honest performance on the future
  final  retrain on all labelled snapshots, score active customers at 2011-12-10 (day after the data ends)

Outputs: ml.retail_churn_comparison, ml.retail_churn_scores, ml.retail_churn_feature_importance,
         ml.model_runs ('churn_online_retail')
"""
from __future__ import annotations

import io
import urllib.request
import zipfile

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.common import RANDOM_STATE, log_run, write_table
from pipeline.db import PROJECT_ROOT

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
RAW = PROJECT_ROOT / "data" / "external" / "online_retail_ii"
XLSX, PARQUET = RAW / "online_retail_II.xlsx", RAW / "online_retail_ii.parquet"

HORIZON = 90
ACTIVE_DAYS = 365
TRAIN_SNAPSHOTS = pd.to_datetime(["2010-03-01", "2010-06-01", "2010-09-01", "2010-12-01", "2011-03-01", "2011-06-01"])
TEST_SNAPSHOT = pd.Timestamp("2011-09-01")
SCORE_DATE = pd.Timestamp("2011-12-10")

CANDIDATES = {
    "Logistic regression": {"kind": "logreg", "C": 0.5},
    "LightGBM": {"kind": "lgbm", "num_leaves": 15, "learning_rate": 0.03, "n_estimators": 400, "min_child_samples": 50},
}


# ------------------------------------------------------------------ data
def load_raw() -> pd.DataFrame:
    if PARQUET.exists():
        return pd.read_parquet(PARQUET)
    RAW.mkdir(parents=True, exist_ok=True)
    if not XLSX.exists():
        print(f"    downloading {URL} ...")
        with urllib.request.urlopen(URL, timeout=300) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extract("online_retail_II.xlsx", RAW)
    print("    reading Excel (one-off, ~3 min) ...")
    sheets = pd.read_excel(XLSX, sheet_name=None, dtype={"Invoice": str, "StockCode": str, "Description": str})
    d = pd.concat(sheets.values(), ignore_index=True)
    d.to_parquet(PARQUET, index=False)
    return d


def clean(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """-> (invoices: one row per sales invoice, cancellations: one row per cancelled invoice)."""
    d = d.dropna(subset=["Customer ID"]).drop_duplicates().copy()
    d["customer_id"] = d["Customer ID"].astype(int).astype(str)
    d["ts"] = pd.to_datetime(d.InvoiceDate)
    is_cancel = d.Invoice.str.startswith("C")
    cancels = d[is_cancel].groupby("Invoice").agg(customer_id=("customer_id", "first"), ts=("ts", "min")).reset_index()
    s = d[~is_cancel & (d.Quantity > 0) & (d.Price > 0)].copy()
    s["amount"] = s.Quantity * s.Price
    inv = s.groupby("Invoice").agg(customer_id=("customer_id", "first"), ts=("ts", "min"), amount=("amount", "sum"),
                                   units=("Quantity", "sum"), lines=("StockCode", "nunique"),
                                   country=("Country", "first")).reset_index()
    return inv.sort_values("ts"), cancels


# ------------------------------------------------------------------ features (point-in-time)
def features(inv: pd.DataFrame, cancels: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    past = inv[inv.ts < as_of]
    active = past[past.ts >= as_of - pd.Timedelta(days=ACTIVE_DAYS)].customer_id.unique()
    past = past[past.customer_id.isin(active)]
    g = past.groupby("customer_id")
    days_ago = (as_of - past.ts).dt.days
    win = lambda a, b: past[(days_ago >= a) & (days_ago < b)].groupby("customer_id")
    gaps = past.assign(gap=g.ts.diff().dt.days).groupby("customer_id").gap
    f = pd.DataFrame({
        "recency_days": (as_of - g.ts.max()).dt.days,
        "tenure_days": (as_of - g.ts.min()).dt.days,
        "invoices": g.size(),
        "log_monetary": np.log1p(g.amount.sum()),
        "log_avg_basket": np.log1p(g.amount.mean()),
        "avg_lines": g.lines.mean(),
        "log_avg_units": np.log1p(g.units.mean()),
        "mean_gap_days": gaps.mean(),
        "std_gap_days": gaps.std(),
        "active_months": g.ts.apply(lambda s: s.dt.to_period("M").nunique()),
        "is_uk": (g.country.first() == "United Kingdom").astype(int),
    })
    for a, b, name in [(0, 30, "inv_last_30d"), (0, 90, "inv_last_90d"), (90, 180, "inv_prev_90d"), (0, 365, "inv_last_365d")]:
        f[name] = win(a, b).size().reindex(f.index).fillna(0)
    f["log_spend_last_90d"] = np.log1p(win(0, 90).amount.sum().reindex(f.index).fillna(0))
    f["trend_90d"] = f.inv_last_90d - f.inv_prev_90d
    f["overdue_ratio"] = f.recency_days / f.mean_gap_days.clip(lower=1)   # >1 = later than their usual rhythm
    c = cancels[cancels.ts < as_of].groupby("customer_id").size()
    f["cancel_ratio"] = c.reindex(f.index).fillna(0) / f.invoices
    return f.astype(float).replace([np.inf, -np.inf], np.nan)


def label(inv: pd.DataFrame, customers: pd.Index, as_of: pd.Timestamp) -> pd.Series:
    nxt = inv[(inv.ts >= as_of) & (inv.ts < as_of + pd.Timedelta(days=HORIZON))].customer_id.unique()
    return pd.Series((~customers.isin(nxt)).astype(int), index=customers, name="churned")


def snapshot(inv, cancels, as_of):
    X = features(inv, cancels, as_of)
    return X, label(inv, X.index, as_of)


# ------------------------------------------------------------------ models & metrics
def fit(X, y, cfg):
    cfg = dict(cfg)
    if cfg.pop("kind") == "logreg":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(max_iter=3000, C=cfg["C"])).fit(X, y)
    return lgb.LGBMClassifier(**cfg, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=2.0,
                              random_state=RANDOM_STATE, verbose=-1).fit(X, y)


def evaluate(y: np.ndarray, p: np.ndarray) -> dict:
    """p = predicted probability of CHURN."""
    pred = (p >= 0.5).astype(int)
    order = np.argsort(-p)
    top20 = y[order[: int(len(y) * 0.2)]]
    return {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
            "accuracy": accuracy_score(y, pred), "balanced_accuracy": balanced_accuracy_score(y, pred),
            "precision_churn": precision_score(y, pred, zero_division=0), "recall_churn": recall_score(y, pred),
            "f1_churn": f1_score(y, pred), "base_rate": y.mean(),
            "majority_class_accuracy": max(y.mean(), 1 - y.mean()),
            "churn_rate_in_top20pct": top20.mean()}


def main():
    print("==> Churn on Online Retail II (second dataset)")
    inv, cancels = clean(load_raw())
    print(f"    {inv.customer_id.nunique():,} customers, {len(inv):,} invoices, "
          f"{inv.ts.min().date()} .. {inv.ts.max().date()}")
    parts = [snapshot(inv, cancels, d) for d in TRAIN_SNAPSHOTS]
    X_tr = pd.concat([p[0] for p in parts]); y_tr = pd.concat([p[1] for p in parts])
    X_te, y_te = snapshot(inv, cancels, TEST_SNAPSHOT)
    print(f"    train {len(X_tr):,} rows (churn {y_tr.mean():.0%}) | test {len(X_te):,} (churn {y_te.mean():.0%})")

    # 1) selection by grouped CV ROC-AUC on training rows only
    cv = {}
    for name, cfg in CANDIDATES.items():
        s = []
        for tr, va in GroupKFold(5).split(X_tr, y_tr, groups=X_tr.index):
            s.append(roc_auc_score(y_tr.iloc[va], fit(X_tr.iloc[tr], y_tr.iloc[tr], cfg).predict_proba(X_tr.iloc[va])[:, 1]))
        cv[name] = float(np.mean(s))
        print(f"    CV  {name:<22} ROC-AUC {cv[name]:.3f}")
    best = max(cv, key=cv.get)
    print(f"    selected: {best}")

    # 2) honest test on the future snapshot
    # rule baseline: the longer since the last purchase, the more likely to churn (scaled to 0..1)
    rule = X_te.recency_days.rank(pct=True).to_numpy()
    preds = {"Rule: days since last purchase": rule}
    models = {}
    for name, cfg in CANDIDATES.items():
        models[name] = fit(X_tr, y_tr, cfg)
        preds[name] = models[name].predict_proba(X_te)[:, 1]
    rows = []
    for name, p in preds.items():
        m = evaluate(y_te.to_numpy(), p)
        rows.append({"model": name, "selected": name == best, "cv_roc_auc": cv.get(name, np.nan), **m})
        print(f"    TEST {name:<32} ROC-AUC {m['roc_auc']:.3f}  accuracy {m['accuracy']:.1%} "
              f"(always-majority {m['majority_class_accuracy']:.1%})  F1(churn) {m['f1_churn']:.3f}")
    comparison = pd.DataFrame(rows)

    # 3) feature importance of the selected model (on test rows)
    sel = models[best]
    if isinstance(sel, lgb.LGBMClassifier):
        contrib = sel.booster_.predict(X_te, pred_contrib=True)[:, :-1]
        imp = pd.Series(np.abs(contrib).mean(0), index=X_te.columns)
    else:
        imp = pd.Series(np.abs(sel[-1].coef_[0]), index=X_te.columns)
    importance = imp.sort_values(ascending=False).rename("importance").rename_axis("feature").reset_index()

    # 4) final model on every labelled snapshot -> score today's active customers
    final = fit(pd.concat([X_tr, X_te]), pd.concat([y_tr, y_te]), CANDIDATES[best])
    X_now = features(inv, cancels, SCORE_DATE)
    p_now = final.predict_proba(X_now)[:, 1]
    scores = pd.DataFrame({"customer_id": X_now.index, "churn_probability": p_now.round(4),
                           "recency_days": X_now.recency_days.values, "invoices": X_now.invoices.values,
                           "monetary": np.expm1(X_now.log_monetary).round(2).values})
    scores["risk_band"] = pd.cut(scores.churn_probability, [-0.01, 0.3, 0.6, 1.0], labels=["Low", "Medium", "High"]).astype(str)
    scores["value_at_risk"] = (scores.monetary * scores.churn_probability).round(2)

    write_table(comparison.round(5), "retail_churn_comparison", "model")
    write_table(scores, "retail_churn_scores", "customer_id")
    write_table(importance.round(6), "retail_churn_feature_importance", "feature")
    bm = comparison.set_index("model").loc[best].drop("selected").to_dict()
    rule_m = comparison.set_index("model").iloc[0]
    log_run("churn_online_retail",
            {"model": best, "dataset": "UCI Online Retail II", "horizon_days": HORIZON, "active_days": ACTIVE_DAYS,
             "train_snapshots": [str(d.date()) for d in TRAIN_SNAPSHOTS], "test_snapshot": str(TEST_SNAPSHOT.date())},
            {**bm, "test_customers": len(X_te), "rule_roc_auc": float(rule_m.roc_auc),
             "rule_accuracy": float(rule_m.accuracy)})
    print(scores.risk_band.value_counts().to_string())
    print(importance.head(8).to_string(index=False))


if __name__ == "__main__":
    main()
