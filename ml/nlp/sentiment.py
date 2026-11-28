"""Review sentiment with a multilingual transformer (reviews are in Portuguese).

    python -m ml.nlp.sentiment

Model: cardiffnlp/twitter-xlm-roberta-base-sentiment (negative / neutral / positive), run locally on CPU.
Chosen over a faster DistilBERT model after a 2,000-review benchmark: similar agreement with stars
(71.9% vs 70.2%) but far better at recognising negative reviews (64% vs 62%) and neutral ones.
Speed-ups: texts sorted by length (less padding) -> ~17 reviews/s on CPU. int8 quantisation was tried
and rejected (agreement fell to 19%).

Incremental: model outputs are cached in ml.review_sentiment_cache (by review_id); only new reviews are
scored on later runs, so the ~40-minute first run happens once.

Outputs
  ml.review_sentiment_cache  review_id -> model probabilities (text reviews only)
  ml.review_sentiment        every review: sentiment, score (-1..1), source (text model | stars),
                             agreement with stars, mismatch flag

Tuning on our own reviews (added after the accuracy review): the transformer alone agrees with the star
rating on ~75% of later reviews. A logistic regression on TF-IDF words + characters + the transformer's
probabilities, trained on reviews before 2018-03-01 with the star rating as label, reaches ~87% on reviews
written after that date. Stored labels are out-of-fold predictions; the transformer-only label is kept in
`sentiment_zero_shot` and drives the mismatch flag (the tuned model learnt from stars, so it can't).
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import torch
from sqlalchemy import text

from ml.common import engine, log_run, read_sql, write_table

MODEL = "cardiffnlp/twitter-xlm-roberta-base-sentiment"
LABELS = np.array(["negative", "neutral", "positive"])
BATCH = 64
CHUNK = 2000          # write to cache every N reviews (safe to interrupt)


def _cached_ids() -> set[str]:
    with engine().connect() as c:
        exists = c.execute(text("select to_regclass('ml.review_sentiment_cache')")).scalar()
        if not exists:
            return set()
        return {r[0] for r in c.execute(text("select review_id from ml.review_sentiment_cache"))}


def _ensure_cache_table():
    with engine().begin() as c:
        c.execute(text("""create table if not exists ml.review_sentiment_cache (
                            review_id text primary key, p_negative double precision,
                            p_neutral double precision, p_positive double precision, model text)"""))
        c.execute(text("grant select on ml.review_sentiment_cache to cbi_readonly"))


def score_new_reviews() -> int:
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    _ensure_cache_table()
    r = read_sql("""select distinct on (review_id) review_id,
                           trim(coalesce(comment_title, '') || '. ' || coalesce(comment_message, ''), '. ') as txt
                    from core.fact_review where has_text""")
    todo = r[~r.review_id.isin(_cached_ids())].reset_index(drop=True)
    print(f"    {len(r):,} text reviews, {len(todo):,} not yet scored")
    if todo.empty:
        return 0
    torch.set_num_threads(max(1, torch.get_num_threads()))
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).eval()
    t0 = time.time()
    for start in range(0, len(todo), CHUNK):
        part = todo.iloc[start:start + CHUNK]
        texts = part.txt.tolist()
        order = np.argsort([len(t) for t in texts])
        probs = np.zeros((len(texts), 3))
        with torch.inference_mode():
            for i in range(0, len(texts), BATCH):
                idx = order[i:i + BATCH]
                enc = tok([texts[j] for j in idx], padding=True, truncation=True, max_length=128, return_tensors="pt")
                probs[idx] = torch.softmax(model(**enc).logits, -1).numpy()
        out = pd.DataFrame({"review_id": part.review_id.values, "p_negative": probs[:, 0],
                            "p_neutral": probs[:, 1], "p_positive": probs[:, 2], "model": MODEL})
        from pipeline.db import copy_dataframe
        copy_dataframe(engine(), out, "ml.review_sentiment_cache")
        done = start + len(part)
        rate = done / (time.time() - t0)
        print(f"    scored {done:,}/{len(todo):,}  ({rate:.0f}/s, ~{(len(todo) - done) / rate / 60:.0f} min left)", flush=True)
    return len(todo)


TUNE_CUTOFF = pd.Timestamp("2018-03-01")   # tuned model is evaluated on reviews written after this date


def _tuned_features(texts: pd.Series, probs: np.ndarray, fit_on: pd.Series | None = None):
    """TF-IDF word (1-2 grams) + character (2-5 grams) features of the Portuguese text, plus the
    transformer's three probabilities (stacking). Returns (matrix, vectorizers)."""
    from scipy.sparse import csr_matrix, hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    words = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=200_000, sublinear_tf=True,
                            strip_accents="unicode")
    chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=5, max_features=200_000,
                            sublinear_tf=True, strip_accents="unicode")
    src = texts if fit_on is None else fit_on
    words.fit(src)
    chars.fit(src)
    return lambda t, p: hstack([words.transform(t), chars.transform(t), csr_matrix(p * 3)]).tocsr()


def tuned_sentiment(t: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Train a sentiment classifier on OUR reviews (label = star rating 1-2 / 3 / 4-5) on top of the
    transformer. Honest evaluation:
      * headline metric: train on reviews before TUNE_CUTOFF, test on later reviews (never seen);
      * stored labels: 5-fold out-of-fold predictions, so no review is labelled by a model that saw it.
    The independent transformer output is kept (sentiment_zero_shot, p_*) and is still used for the
    text-vs-stars mismatch flag - the tuned model learnt from stars, so it can't judge that."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold

    P = t[["p_negative", "p_neutral", "p_positive"]].to_numpy()
    y = t.star_sentiment.to_numpy()
    clf = lambda: LogisticRegression(C=2.0, max_iter=3000)

    # 1) time-based holdout (the number we report)
    old = (t.created_ts < TUNE_CUTOFF).to_numpy()
    feats = _tuned_features(t.txt, P, fit_on=t.txt[old])
    m = clf().fit(feats(t.txt[old], P[old]), y[old])
    pred_new = m.predict(feats(t.txt[~old], P[~old]))
    metrics = {"agreement_with_stars": float((pred_new == y[~old]).mean()),
               "zero_shot_agreement_same_reviews": float((t.sentiment_zero_shot.to_numpy()[~old] == y[~old]).mean()),
               "baseline_always_positive": float((y[~old] == "positive").mean()),
               "holdout_reviews": int((~old).sum()), "train_reviews": int(old.sum())}

    # 2) out-of-fold labels for every text review
    proba = np.zeros((len(t), 3))
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=42).split(P, y):
        f = _tuned_features(t.txt, P, fit_on=t.txt.iloc[tr])
        mm = clf().fit(f(t.txt.iloc[tr], P[tr]), y[tr])
        proba[te] = mm.predict_proba(f(t.txt.iloc[te], P[te]))[:, [list(mm.classes_).index(c) for c in LABELS]]
    out = pd.DataFrame({"sentiment": LABELS[proba.argmax(1)],
                        "sentiment_score": (proba[:, 2] - proba[:, 0]).round(4)}, index=t.index)
    metrics["agreement_out_of_fold"] = float((out.sentiment.to_numpy() == y).mean())
    return out, metrics


def build_review_sentiment():
    r = read_sql("""select r.review_id, r.order_id, r.review_score, r.has_text, r.created_ts,
                           coalesce(r.comment_title, '') || ' ' || coalesce(r.comment_message, '') as txt,
                           c.p_negative, c.p_neutral, c.p_positive
                    from core.fact_review r left join ml.review_sentiment_cache c using (review_id)""")
    r["created_ts"] = pd.to_datetime(r.created_ts)
    star_label = pd.cut(r.review_score, [0, 2, 3, 5], labels=["negative", "neutral", "positive"]).astype(str)
    has_model = r.p_negative.notna()
    probs = r[["p_negative", "p_neutral", "p_positive"]].to_numpy()
    r["star_sentiment"] = star_label
    r["sentiment_zero_shot"] = np.where(has_model, LABELS[np.nan_to_num(probs).argmax(1)], None)
    # text reviews: tuned model (trained on our reviews); no text: sentiment from the stars
    tuned, tmetrics = tuned_sentiment(r[has_model])
    r["sentiment"] = star_label
    r["sentiment_score"] = ((r.review_score - 3) / 2).round(4)
    r.loc[has_model, "sentiment"] = tuned.sentiment
    r.loc[has_model, "sentiment_score"] = tuned.sentiment_score
    r["source"] = np.where(has_model, "text_model", "stars")
    r["agrees_with_stars"] = r.sentiment == r.star_sentiment
    # strong disagreement: e.g. 5 stars but clearly negative text (or vice versa) -> worth a human look
    # (uses the independent transformer, which never saw star ratings)
    r["mismatch"] = has_model & (((r.review_score >= 4) & (r.p_negative > 0.7)) | ((r.review_score <= 2) & (r.p_positive > 0.7)))
    out = r[["review_id", "order_id", "review_score", "has_text", "sentiment", "sentiment_score", "source",
             "star_sentiment", "agrees_with_stars", "mismatch", "sentiment_zero_shot",
             "p_negative", "p_neutral", "p_positive"]]
    write_table(out, "review_sentiment")
    t = out[out.source == "text_model"]
    metrics = {"text_reviews": int(len(t)), **tmetrics,
               "zero_shot_agreement_all": float((t.sentiment_zero_shot == t.star_sentiment).mean()),
               "mismatches": int(out.mismatch.sum()),
               **{f"pct_{k}": float(v) for k, v in (out.sentiment.value_counts(normalize=True) * 100).items()}}
    log_run("review_sentiment", {"model": MODEL, "tuned": "TF-IDF words+chars + transformer probs -> logistic regression (C=2)",
                                 "holdout_from": str(TUNE_CUTOFF.date())}, metrics)
    print(f"    agreement with stars on unseen later reviews: tuned {metrics['agreement_with_stars']:.1%} "
          f"vs transformer alone {metrics['zero_shot_agreement_same_reviews']:.1%} "
          f"(always 'positive': {metrics['baseline_always_positive']:.1%}); strong mismatches: {metrics['mismatches']:,}")


def main():
    print("==> Review sentiment")
    score_new_reviews()
    build_review_sentiment()


if __name__ == "__main__":
    main()
