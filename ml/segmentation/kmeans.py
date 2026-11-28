"""Behavioural customer segmentation with K-Means.

RFM (analytics.customer_rfm) groups customers by *value*; K-Means adds *behaviour*:
satisfaction, delivery experience, payment style, basket size. The two are complementary.

    python -m ml.segmentation.kmeans

Outputs
  ml.customer_segments   one row per customer: cluster id + name + 2-D PCA coords (for plots)
  ml.segment_profiles    one row per cluster: size, averages, description, recommended action
  ml.segmentation_k_search  silhouette / inertia for every K tried
  models/segmentation_kmeans.joblib
"""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from ml.common import MODELS_DIR, RANDOM_STATE, log_run, read_sql, write_table

K_RANGE = range(3, 9)
K_ALLOWED = range(4, 8)      # business wants 4-7 actionable groups; pick best silhouette inside it
SILHOUETTE_SAMPLE = 20_000

FEATURES = ["recency_days", "log_monetary", "orders", "items_per_order", "avg_review_score",
            "late_ratio", "avg_delivery_days", "avg_installments", "avg_freight_share"]

# (feature, direction) -> human label, used to name clusters from their centroid
TRAIT_LABELS = {
    ("recency_days", 1): "Dormant", ("recency_days", -1): "Recent",
    ("log_monetary", 1): "High Spenders", ("log_monetary", -1): "Low Spenders",
    ("orders", 1): "Repeat Buyers", ("orders", -1): "One-time",
    ("items_per_order", 1): "Multi-item Baskets", ("items_per_order", -1): "Single-item",
    ("avg_review_score", 1): "Happy", ("avg_review_score", -1): "Unhappy",
    ("late_ratio", 1): "Hit by Late Delivery", ("late_ratio", -1): "On-time",
    ("avg_delivery_days", 1): "Slow Delivery (remote)", ("avg_delivery_days", -1): "Fast Delivery",
    ("avg_installments", 1): "Instalment Payers", ("avg_installments", -1): "Pay Upfront",
    ("avg_freight_share", 1): "High Shipping Share", ("avg_freight_share", -1): "Low Shipping Share",
}
# "absence" traits that describe most customers -> poor names; skipped when naming
WEAK_TRAITS = {("late_ratio", -1), ("avg_freight_share", -1), ("orders", -1), ("items_per_order", -1),
               ("avg_delivery_days", -1)}
ACTIONS = {
    "Repeat Buyers": "Loyalty programme, early access, referral rewards",
    "Unhappy": "Service recovery: apology + voucher, fix root cause before marketing to them",
    "Hit by Late Delivery": "Apology voucher, prioritise their next delivery, review carrier for their region",
    "Slow Delivery (remote)": "Regional stock / faster carrier; set realistic delivery promises",
    "High Spenders": "VIP treatment, premium category recommendations",
    "Instalment Payers": "Promote interest-free instalments on high-value items",
    "Multi-item Baskets": "Bundles and cross-sell recommendations",
    "Dormant": "Win-back campaign with personalised recommendations",
    "Recent": "Onboarding journey and second-purchase incentive",
    "Low Spenders": "Low-cost automated campaigns, upsell to higher-value items",
    "High Shipping Share": "Free-shipping threshold to grow basket size",
}


def load_features() -> pd.DataFrame:
    df = read_sql("""select customer_key, recency_days, orders, items, monetary, avg_review_score,
                            late_orders, avg_delivery_days, avg_installments, avg_freight_share
                     from analytics.customer_summary""")
    df["log_monetary"] = np.log1p(df.monetary)
    df["items_per_order"] = df["items"] / df.orders
    df["late_ratio"] = df.late_orders / df.orders
    df["orders"] = df.orders.clip(upper=5)                     # cap extreme repeaters (one has 16 orders)
    for c in ["avg_review_score", "avg_delivery_days", "avg_installments", "avg_freight_share"]:
        df[c] = df[c].fillna(df[c].median())                   # ~1% missing (no review / not delivered)
    return df


def name_clusters(centroids_z: pd.DataFrame) -> dict[int, tuple[str, str]]:
    """Name each cluster by its two most distinctive traits (largest |z| of centroid)."""
    names = {}
    for cid, row in centroids_z.iterrows():
        ranked = [(f, 1 if row[f] > 0 else -1) for f in row.abs().sort_values(ascending=False).index]
        labels = [TRAIT_LABELS[t] for t in ranked if t not in WEAK_TRAITS][:2]
        action = next((ACTIONS[l] for l in labels if l in ACTIONS), "Standard lifecycle marketing")
        names[cid] = (" · ".join(labels), action)
    # guarantee unique names
    seen = {}
    for cid, (n, a) in names.items():
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[cid] = (f"{n} ({seen[n]})", a)
    return names


def main():
    print("==> K-Means segmentation")
    df = load_features()
    X = StandardScaler().fit(df[FEATURES])
    scaler, Xs = X, X.transform(df[FEATURES])

    rng = np.random.default_rng(RANDOM_STATE)
    sample = rng.choice(len(Xs), min(SILHOUETTE_SAMPLE, len(Xs)), replace=False)
    search = []
    for k in K_RANGE:
        km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(Xs)
        sil = silhouette_score(Xs[sample], km.labels_[sample])
        search.append({"k": k, "inertia": km.inertia_, "silhouette": sil})
        print(f"    k={k}  silhouette={sil:.3f}  inertia={km.inertia_:,.0f}")
    search = pd.DataFrame(search)
    best_k = int(search[search.k.isin(K_ALLOWED)].sort_values("silhouette", ascending=False).k.iloc[0])
    print(f"    chosen k={best_k}")

    km = KMeans(n_clusters=best_k, n_init=20, random_state=RANDOM_STATE).fit(Xs)
    df["cluster_id"] = km.labels_
    centroids_z = pd.DataFrame(km.cluster_centers_, columns=FEATURES)
    names = name_clusters(centroids_z)
    df["cluster_name"] = df.cluster_id.map(lambda c: names[c][0])

    pca = PCA(n_components=2, random_state=RANDOM_STATE).fit(Xs)
    xy = pca.transform(Xs)
    df["pca_x"], df["pca_y"] = xy[:, 0].round(4), xy[:, 1].round(4)

    prof = df.groupby(["cluster_id", "cluster_name"]).agg(
        customers=("customer_key", "count"), avg_recency_days=("recency_days", "mean"),
        avg_orders=("orders", "mean"), avg_monetary=("monetary", "mean"), total_revenue=("monetary", "sum"),
        avg_items_per_order=("items_per_order", "mean"), avg_review_score=("avg_review_score", "mean"),
        late_ratio=("late_ratio", "mean"), avg_delivery_days=("avg_delivery_days", "mean"),
        avg_installments=("avg_installments", "mean"), avg_freight_share=("avg_freight_share", "mean"),
    ).reset_index()
    prof["customers_pct"] = 100 * prof.customers / prof.customers.sum()
    prof["revenue_pct"] = 100 * prof.total_revenue / prof.total_revenue.sum()
    prof["recommended_action"] = prof.cluster_id.map(lambda c: names[c][1])
    prof = prof.round(3).sort_values("total_revenue", ascending=False)

    write_table(df[["customer_key", "cluster_id", "cluster_name", "pca_x", "pca_y"]], "customer_segments", "customer_key")
    write_table(prof, "segment_profiles", "cluster_id")
    write_table(search.round(4), "segmentation_k_search", "k")
    joblib.dump({"scaler": scaler, "kmeans": km, "features": FEATURES, "names": names},
                MODELS_DIR / "segmentation_kmeans.joblib")

    sil_best = float(search.set_index("k").silhouette[best_k])
    log_run("segmentation_kmeans", {"k": best_k, "features": FEATURES, "n_init": 20},
            {"silhouette": sil_best, "customers": len(df), "pca_explained_var": pca.explained_variance_ratio_.sum()},
            "K chosen by best silhouette within 4-7")
    print(prof[["cluster_name", "customers_pct", "revenue_pct", "avg_monetary", "avg_review_score",
                "late_ratio", "avg_recency_days"]].to_string(index=False))


if __name__ == "__main__":
    main()
