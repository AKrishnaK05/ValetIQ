# ValetIQ Power BI DAX Measures

Copy these measures into your Power BI Semantic Model (`fact_valet_sessions`, `fact_retrievals`, `fact_reviews`, `fact_payments`, `bi_ml_demand_forecasts`):

```dax
Total Valet Requests = COUNTROWS(fact_valet_sessions)

Completed Handovers =
CALCULATE(
    COUNTROWS(fact_valet_sessions),
    fact_valet_sessions[session_status] = "COMPLETED"
)

Completion Rate % =
DIVIDE([Completed Handovers], [Total Valet Requests], 0)

Avg Parking Duration (Min) =
DIVIDE(AVERAGE(fact_valet_sessions[total_parking_duration_sec]), 60, 0)

Avg Retrieval Time (Min) =
DIVIDE(AVERAGE(fact_retrievals[total_retrieval_time_sec]), 60, 0)

P95 Retrieval Time (Min) =
DIVIDE(PERCENTILEX.INC(fact_retrievals, fact_retrievals[total_retrieval_time_sec], 0.95), 60, 0)

Total Revenue (INR) =
SUM(fact_payments[amount])

Customer Avg Rating =
AVERAGE(fact_reviews[overall_rating])

Negative Review Share % =
DIVIDE(
    CALCULATE(COUNTROWS(fact_reviews), fact_reviews[sentiment_label] = "NEGATIVE"),
    COUNTROWS(fact_reviews),
    0
)

Forecasted Hourly Demand =
AVERAGE(bi_ml_demand_forecasts[predicted_next_60m])

Recommended Active Valets =
MAX(bi_ml_demand_forecasts[recommended_valets])
```
