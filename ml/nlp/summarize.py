"""Turn review topics into plain-English business insight with Gemini (optional).

    python -m ml.nlp.summarize       # needs ml.review_topics (python -m ml.nlp.topics)

Without GEMINI_API_KEY the step is skipped and keyword labels remain - nothing else breaks.

What is sent to Gemini: review TEXT (public Olist dataset, Portuguese) and aggregate statistics.
Never customer IDs, order IDs or any personal data. Every answer is cached in ml.llm_cache.

Outputs
  ml.review_topics            label, description, root cause, action, English example translations
  ml.category_review_insights per top-15 category: sentiment stats + summary, issues, praise, action
  ml.review_executive_summary one-row executive summary of customer satisfaction
"""
from __future__ import annotations

import json

import pandas as pd

from ml import llm
from ml.common import log_run, read_sql, write_table

TOP_CATEGORIES = 15

TOPIC_PROMPT = """You are a customer-experience analyst for a Brazilian e-commerce marketplace.
Below is one cluster of {polarity} customer reviews (Portuguese), found by clustering similar reviews.

Statistics for this cluster:
- reviews: {reviews} ({share_pct:.1f}% of all {polarity} reviews)
- average star rating: {avg_stars:.2f}
- share of these orders delivered late: {late_delivery_pct:.1f}%
- average delivery time: {avg_delivery_days:.1f} days
- most common product categories: {top_categories}
- distinctive keywords: {keywords}

The 12 most typical reviews:
{examples}

Return JSON with exactly these keys:
{{"label": "short English name for this theme, max 5 words",
  "description": "1-2 sentences in English on what these customers are saying",
  "root_cause": "the most likely operational cause, 1 sentence (for praise: what the business does well)",
  "recommended_action": "one concrete action for the business, 1 sentence",
  "examples_en": ["English translation of 3 of the reviews above that best represent the theme"]}}"""

CATEGORY_PROMPT = """You are a product manager's analyst for a Brazilian e-commerce marketplace.
Category: {category}
- reviews: {reviews}; average stars {avg_stars:.2f}; negative {negative_pct:.1f}%; positive {positive_pct:.1f}%
- most common complaint themes (share of this category's complaints): {complaint_mix}

Sample negative reviews (Portuguese):
{neg}

Sample positive reviews (Portuguese):
{pos}

Return JSON with exactly these keys:
{{"summary": "2 sentences in English: overall satisfaction and the main problem",
  "top_issues": ["up to 3 short English bullet points"],
  "what_customers_like": "1 sentence in English",
  "recommendation": "1 concrete action for the category manager"}}"""

EXEC_PROMPT = """You are writing for senior management of a Brazilian e-commerce marketplace.
Facts from analysing {reviews:,} customer reviews:
- average rating {avg_stars:.2f} stars; {positive_pct:.1f}% positive, {negative_pct:.1f}% negative, {neutral_pct:.1f}% neutral
- late deliveries: average {late_review:.2f} stars vs {ontime_review:.2f} on time
- complaint themes (share of complaints): {complaints}
- praise themes (share of praise): {praise}
- categories with the highest share of negative reviews: {worst_categories}

Return JSON with exactly these keys:
{{"headline": "one sentence answering: are customers satisfied?",
  "key_points": ["4-5 short English bullet points with numbers"],
  "actions": ["3-5 prioritised actions, most impactful first"]}}"""


def label_topics() -> pd.DataFrame:
    topics = read_sql("select * from ml.review_topics order by polarity, topic_id")
    for i, t in topics.iterrows():
        ex = "\n".join(f"- {e}" for e in json.loads(t.examples_pt))
        prompt = TOPIC_PROMPT.format(examples=ex, **{k: (0 if pd.isna(v) else v) for k, v in t.items() if k != "examples_pt"})
        try:
            r = llm.generate_json(prompt)
            topics.loc[i, ["label", "description", "root_cause", "recommended_action"]] = [
                r["label"], r["description"], r["root_cause"], r["recommended_action"]]
            topics.loc[i, "examples_en"] = json.dumps(r.get("examples_en", []), ensure_ascii=False)
            topics.loc[i, "labelled_by"] = "gemini"
            print(f"    {t.topic_id}: {r['label']}")
        except Exception as e:  # keep keyword label if the LLM fails
            print(f"    {t.topic_id}: LLM failed ({str(e)[:80]}), keeping keyword label")
    write_table(topics, "review_topics", "topic_id")
    return topics


def category_insights(topics: pd.DataFrame) -> pd.DataFrame:
    base = read_sql("""
        with r as (
            select s.*, (select p.category from core.fact_order_item i join core.dim_product p using (product_id)
                         where i.order_id = s.order_id order by i.price desc limit 1) as category
            from ml.review_sentiment s)
        select category, count(*) reviews, avg(review_score) avg_stars,
               100 * avg((sentiment = 'negative')::int) negative_pct, 100 * avg((sentiment = 'positive')::int) positive_pct
        from r where category is not null group by 1 order by reviews desc limit :n""", n=TOP_CATEGORIES)
    texts = read_sql("""
        select a.topic_id, a.polarity, a.distance, r.comment_message as txt,
               (select p.category from core.fact_order_item i join core.dim_product p using (product_id)
                where i.order_id = a.order_id order by i.price desc limit 1) as category
        from ml.review_topic_assignments a join core.fact_review r using (review_id, order_id)
        where r.comment_message is not null""")
    labels = topics.set_index("topic_id").label
    rows = []
    for _, c in base.iterrows():
        t = texts[texts.category == c.category]
        comp = t[t.polarity == "complaint"]
        mix = (comp.topic_id.map(labels).value_counts(normalize=True).head(4) * 100).round(0)
        row = {**c.to_dict(), "complaint_mix": "; ".join(f"{k} {v:.0f}%" for k, v in mix.items()),
               "summary": None, "top_issues": None, "what_customers_like": None, "recommendation": None}
        if llm.available():
            neg = "\n".join(f"- {x[:250]}" for x in comp.nsmallest(15, "distance").txt)
            pos = "\n".join(f"- {x[:250]}" for x in t[t.polarity == "praise"].nsmallest(5, "distance").txt)
            try:
                r = llm.generate_json(CATEGORY_PROMPT.format(neg=neg, pos=pos, **row))
                row.update(summary=r["summary"], top_issues=json.dumps(r["top_issues"], ensure_ascii=False),
                           what_customers_like=r["what_customers_like"], recommendation=r["recommendation"])
                print(f"    category {c.category}: done")
            except Exception as e:
                print(f"    category {c.category}: LLM failed ({str(e)[:80]})")
        rows.append(row)
    out = pd.DataFrame(rows).round(3)
    write_table(out, "category_review_insights", "category")
    return out


def executive_summary(topics: pd.DataFrame, cats: pd.DataFrame) -> None:
    s = read_sql("""select count(*) reviews, avg(review_score) avg_stars,
                           100 * avg((sentiment = 'positive')::int) positive_pct,
                           100 * avg((sentiment = 'negative')::int) negative_pct,
                           100 * avg((sentiment = 'neutral')::int) neutral_pct
                    from ml.review_sentiment""").iloc[0].to_dict()
    d = read_sql("""select avg(review_score) filter (where is_late) late_review,
                           avg(review_score) filter (where not is_late) ontime_review
                    from core.fact_order""").iloc[0].to_dict()
    fmt = lambda pol: "; ".join(f"{r.label} {r.share_pct:.0f}%" for r in
                                topics[topics.polarity == pol].sort_values("share_pct", ascending=False).itertuples())
    worst = "; ".join(f"{r.category} {r.negative_pct:.0f}%" for r in cats.nlargest(4, "negative_pct").itertuples())
    facts = {**s, **d, "complaints": fmt("complaint"), "praise": fmt("praise"), "worst_categories": worst}
    row = {**facts, "headline": None, "key_points": None, "actions": None}
    if llm.available():
        try:
            r = llm.generate_json(EXEC_PROMPT.format(**facts))
            row.update(headline=r["headline"], key_points=json.dumps(r["key_points"], ensure_ascii=False),
                       actions=json.dumps(r["actions"], ensure_ascii=False))
            print(f"    executive summary: {r['headline']}")
        except Exception as e:
            print(f"    executive summary: LLM failed ({str(e)[:80]})")
    write_table(pd.DataFrame([row]).round(3), "review_executive_summary")


def main():
    print("==> Review summaries (Gemini)" + ("" if llm.available() else " - SKIPPED: no GEMINI_API_KEY"))
    topics = label_topics() if llm.available() else read_sql("select * from ml.review_topics")
    cats = category_insights(topics)
    executive_summary(topics, cats)
    n = int((topics.labelled_by == "gemini").sum())
    log_run("review_summaries", {"llm": llm._models()[0] if llm.available() else None},
            {"topics_labelled_by_llm": n, "topics": len(topics),
             "categories_summarised": int(cats.summary.notna().sum())})


if __name__ == "__main__":
    main()
