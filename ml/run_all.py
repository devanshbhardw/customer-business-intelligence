"""Train + score every model and write results to the `ml` schema.

    python -m ml.run_all              # all models
    python -m ml.run_all clv          # just one (names below)

Run AFTER `python -m pipeline.run_pipeline`. Each job logs metrics to ml.model_runs.
"""
from __future__ import annotations

import sys
import time

from ml.churn import online_retail as churn_retail
from ml.churn import train as churn
from ml.clv import clv
from ml.forecasting import demand, sales
from ml.nlp import sentiment, summarize, topics
from ml.recommender import train as recommender
from ml.segmentation import kmeans

JOBS = {
    "segmentation": kmeans.main,
    "clv": clv.main,
    "churn": churn.main,
    "sales_forecast": sales.main,
    "demand_forecast": demand.main,
    "sentiment": sentiment.main,          # first run ~40 min on CPU, then incremental (cached)
    "review_topics": topics.main,
    "review_summaries": summarize.main,   # uses Gemini if GEMINI_API_KEY is set, cached
    "recommender": recommender.main,
    "churn_retail": churn_retail.main,    # second dataset (UCI Online Retail II), downloads on first run
}


def main(argv: list[str]) -> int:
    names = argv or list(JOBS)
    unknown = [n for n in names if n not in JOBS]
    if unknown:
        print(f"Unknown job(s) {unknown}. Choose from {list(JOBS)}")
        return 1
    for n in names:
        t = time.perf_counter()
        JOBS[n]()
        print(f"    [{n}] done in {time.perf_counter() - t:.0f}s\n")
    print("ML OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
