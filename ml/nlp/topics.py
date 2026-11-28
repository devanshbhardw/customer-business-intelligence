"""Find what customers complain about (and what they praise) by clustering review text.

    python -m ml.nlp.topics          # needs ml.review_sentiment (python -m ml.nlp.sentiment)

1. Complaints = text reviews that are negative (text model) or rated 1-2 stars.
   Praise     = text reviews that are positive and rated 4-5 stars (sample of 12K).
2. Each review -> sentence embedding (paraphrase-multilingual-MiniLM-L12-v2, local, understands Portuguese).
3. K-Means on embeddings; k chosen by silhouette (complaints 6-14, praise 4-8).
4. Each topic gets keywords (class-based TF-IDF), the 12 most typical reviews, and business evidence
   (share of late deliveries, average stars, top categories) - used by summarize.py for labels.

Outputs: ml.review_topics, ml.review_topic_assignments, models/review_embeddings_*.npy (cache)
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import silhouette_score

from ml.common import MODELS_DIR, RANDOM_STATE, log_run, read_sql, write_table

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
PRAISE_SAMPLE = 12_000
K_RANGE = {"complaint": range(6, 15), "praise": range(4, 9)}

PT_STOPWORDS = """a o e é de do da dos das em no na nos nas um uma uns umas para pra por pelo pela com sem
que se não nao mas mais muito muita muitos muitas já ja foi ser ter tem tinha está esta estava estão
eu me meu minha meus minhas você voce ele ela eles elas isso isto esse essa este aquele aquela lhe
ao aos à às ou como quando onde até ate também tambem só so ainda bem pois porque pq então entao
nem nada tudo todo toda todos todas ao sobre entre depois antes aqui ali lá la vai vou fiz feito
há ha seu sua seus suas dia dias the q n vc ok etc tô to pro pra qual quais era fui foram sido
""".split()


def load_corpus() -> pd.DataFrame:
    r = read_sql("""
        select distinct on (r.review_id) r.review_id, r.order_id, r.review_score,
               trim(coalesce(r.comment_title, '') || '. ' || coalesce(r.comment_message, ''), '. ') as txt,
               s.sentiment, s.p_negative, s.p_positive, o.is_late, o.delivery_days,
               (select p.category from core.fact_order_item i join core.dim_product p using (product_id)
                where i.order_id = r.order_id order by i.price desc limit 1) as category
        from core.fact_review r
        join ml.review_sentiment s using (review_id, order_id)
        join core.fact_order o using (order_id)
        where r.has_text""")
    r = r[r.txt.str.len() >= 10]
    complaint = r[(r.sentiment == "negative") | (r.review_score <= 2)].assign(polarity="complaint")
    praise = r[(r.sentiment == "positive") & (r.review_score >= 4)]
    praise = praise.sample(min(PRAISE_SAMPLE, len(praise)), random_state=RANDOM_STATE).assign(polarity="praise")
    return pd.concat([complaint, praise], ignore_index=True)


def embed(texts: list[str], cache_name: str) -> np.ndarray:
    path = MODELS_DIR / f"review_embeddings_{cache_name}.npy"
    ids_path = MODELS_DIR / f"review_embeddings_{cache_name}.txt"
    key = hashlib.md5("\x1f".join(texts).encode()).hexdigest()   # stable across runs
    if path.exists() and ids_path.exists() and ids_path.read_text() == key:
        return np.load(path)
    from sentence_transformers import SentenceTransformer
    m = SentenceTransformer(EMBED_MODEL, device="cpu")
    e = m.encode(texts, batch_size=128, show_progress_bar=False, normalize_embeddings=True)
    np.save(path, e)
    ids_path.write_text(key)
    return e


def keywords(texts: pd.Series, labels: np.ndarray, top: int = 8) -> dict[int, list[str]]:
    """Class-based TF-IDF: words frequent in one topic but not in the others."""
    docs = texts.groupby(labels).apply(" ".join)
    cv = CountVectorizer(stop_words=PT_STOPWORDS, ngram_range=(1, 2), min_df=3, token_pattern=r"(?u)\b[^\d\W]{3,}\b")
    X = cv.fit_transform(docs.str.lower()).toarray().astype(float)
    tf = X / X.sum(axis=1, keepdims=True)
    idf = np.log(1 + X.sum() / X.sum(axis=0))
    score = tf * idf
    vocab = np.array(cv.get_feature_names_out())
    return {int(t): vocab[np.argsort(-score[i])[:top]].tolist() for i, t in enumerate(docs.index)}


def cluster(df: pd.DataFrame, emb: np.ndarray, polarity: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(RANDOM_STATE)
    sample = rng.choice(len(emb), min(8000, len(emb)), replace=False)
    best = (None, -1, None)
    for k in K_RANGE[polarity]:
        km = KMeans(n_clusters=k, n_init=5, random_state=RANDOM_STATE).fit(emb)
        s = silhouette_score(emb[sample], km.labels_[sample], metric="cosine")
        print(f"    {polarity}: k={k:<2} silhouette={s:.3f}")
        if s > best[1]:
            best = (k, s, km)
    k, sil, km = best
    df = df.copy()
    df["topic_num"] = km.labels_
    df["distance"] = np.linalg.norm(emb - km.cluster_centers_[km.labels_], axis=1)
    kw = keywords(df.txt, df.topic_num.to_numpy())

    rows = []
    for t, g in df.groupby("topic_num"):
        typical = g.nsmallest(12, "distance")
        rows.append({
            "topic_id": f"{polarity[0].upper()}{t:02d}", "polarity": polarity, "reviews": len(g),
            "share_pct": 100 * len(g) / len(df), "avg_stars": g.review_score.mean(),
            "late_delivery_pct": 100 * g.is_late.fillna(False).astype(float).mean(),
            "avg_delivery_days": g.delivery_days.mean(),
            "top_categories": ", ".join(g.category.value_counts().head(3).index),
            "keywords": ", ".join(kw[int(t)]),
            "examples_pt": json.dumps(typical.txt.str.slice(0, 300).tolist(), ensure_ascii=False),
            # defaults, replaced by summarize.py when Gemini is available
            "label": " / ".join(kw[int(t)][:3]), "description": None, "root_cause": None,
            "recommended_action": None, "examples_en": None, "labelled_by": "keywords",
        })
    df["topic_id"] = df.topic_num.map(lambda t: f"{polarity[0].upper()}{t:02d}")
    print(f"    {polarity}: chose k={k} (silhouette {sil:.3f})")
    return pd.DataFrame(rows), df, {"k": k, "silhouette": sil}


def main():
    print("==> Review topics")
    corpus = load_corpus()
    topics, assigns, info = [], [], {}
    for pol in ["complaint", "praise"]:
        part = corpus[corpus.polarity == pol].reset_index(drop=True)
        print(f"    embedding {len(part):,} {pol} reviews ...", flush=True)
        emb = embed(part.txt.tolist(), pol)
        t, a, i = cluster(part, emb, pol)
        topics.append(t)
        assigns.append(a[["review_id", "order_id", "polarity", "topic_id", "distance"]])
        info[pol] = i
    topics = pd.concat(topics, ignore_index=True).round(3)
    write_table(topics, "review_topics", "topic_id")
    write_table(pd.concat(assigns, ignore_index=True).round(4), "review_topic_assignments")
    log_run("review_topics", {"embedding_model": EMBED_MODEL},
            {f"{p}_{k}": v for p, d in info.items() for k, v in d.items()})
    print(topics[["topic_id", "reviews", "share_pct", "avg_stars", "late_delivery_pct", "keywords"]].to_string(index=False))


if __name__ == "__main__":
    main()
