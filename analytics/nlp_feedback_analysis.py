"""
NLP Customer Feedback & Satisfaction Analytics.

Analyzes `fact_reviews` + `fact_valet_sessions` from the Star Schema Warehouse:
- Sentiment distribution by business type
- Complaint / praise theme extraction across written_feedback
- Wait-time bucket vs. satisfaction degradation curve
- Outputs BI-ready CSVs in `analytics/power_bi/datasets/`
"""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd


THEME_KEYWORDS: dict[str, list[str]] = {
    "wait_time_delay": ["wait", "long", "slow", "delay", "minutes", "took too long"],
    "staff_behavior": ["polite", "staff", "valet", "overwhelmed"],
    "whatsapp_ux": ["whatsapp", "app", "location", "effortless", "otp", "secure"],
    "peak_crowd": ["peak", "rush", "weekend", "crowd"],
}


def run_feedback_analytics(
    warehouse_dir: str = "data/warehouse",
    out_dir: str = "analytics/power_bi/datasets",
) -> dict:
    w_root = Path(warehouse_dir)
    o_root = Path(out_dir)
    o_root.mkdir(parents=True, exist_ok=True)

    reviews = pd.read_parquet(w_root / "fact_reviews")
    sessions = pd.read_parquet(w_root / "fact_valet_sessions", columns=["session_id", "total_retrieval_time_sec", "is_peak_hour"])
    businesses = pd.read_parquet(w_root / "dim_business", columns=["business_id", "business_name", "business_type"])

    df = reviews.merge(sessions, on="session_id", how="inner").merge(businesses, on="business_id", how="left")
    df["wait_min"] = df["total_retrieval_time_sec"] / 60.0
    df["wait_bucket"] = pd.cut(
        df["wait_min"],
        bins=[0, 5, 10, 15, 1000],
        labels=["0-5 min", "5-10 min", "10-15 min", "15+ min"],
        include_lowest=True,
    )

    # 1. Wait Bucket vs Satisfaction Curve
    wait_curve = (
        df.groupby("wait_bucket", observed=False)
        .agg(
            review_count=("review_id", "count"),
            avg_overall_rating=("overall_rating", "mean"),
            avg_wait_rating=("waiting_time_rating", "mean"),
            negative_pct=("sentiment_label", lambda s: (s == "NEGATIVE").mean() * 100.0),
        )
        .reset_index()
        .round(2)
    )
    wait_curve.to_csv(o_root / "bi_wait_vs_satisfaction.csv", index=False)

    # 2. Business-type Sentiment Summary
    biz_sent = (
        df.groupby(["business_type", "sentiment_label"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )
    biz_sent.to_csv(o_root / "bi_sentiment_by_business_type.csv", index=False)

    # 3. Theme extraction across written feedback
    fb_lower = df["written_feedback"].fillna("").str.lower()
    theme_rows = []
    for theme, kws in THEME_KEYWORDS.items():
        mask = fb_lower.apply(lambda txt: any(k in txt for k in kws))
        sub = df[mask]
        theme_rows.append(
            {
                "theme": theme,
                "mention_count": int(mask.sum()),
                "avg_overall_rating": round(float(sub["overall_rating"].mean()), 2) if len(sub) else 0.0,
                "negative_share_pct": round(float((sub["sentiment_label"] == "NEGATIVE").mean() * 100.0), 2) if len(sub) else 0.0,
            }
        )
    themes_df = pd.DataFrame(theme_rows)
    themes_df.to_csv(o_root / "bi_feedback_themes.csv", index=False)

    summary = {
        "total_reviews_analyzed": int(len(df)),
        "overall_avg_rating": round(float(df["overall_rating"].mean()), 3),
        "sentiment_counts": df["sentiment_label"].value_counts().to_dict(),
        "wait_vs_satisfaction": wait_curve.to_dict("records"),
        "themes": theme_rows,
    }
    (o_root / "nlp_feedback_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run_feedback_analytics(), indent=2))
