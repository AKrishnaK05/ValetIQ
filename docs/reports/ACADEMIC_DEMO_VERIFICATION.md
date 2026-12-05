# Controlled academic demonstration verification

The project owner completed one application-originated valet custody session and submitted one customer review. The vehicle details were simulated for the walkthrough. Its events came from the application transaction and traversed the operational pipeline. Offline synthetic research data has separate provenance and was outside this run.

| Check | Observed result |
| --- | --- |
| Custody and feedback | One completed session and one customer review |
| Transactional outbox | 12 events |
| Kafka acknowledgement | 12 acknowledgements, partition 2, offsets 0 through 11 |
| Spark validation | 12 validated events |
| Identity reconciliation | Matching event IDs across Outbox, Bronze-linked Silver and Gold |
| Data quality | Zero observed quarantined or duplicate events during this run |
| Airflow | Manual publication succeeded in approximately 2.18 seconds |

This timing describes one controlled run. Dashboard completeness, security, physical-device behavior and restart recovery were outside the evidence collected for this run. Earlier Gate 2 checks have their own fixtures and results. [Gate 2 report](FINAL_INTEGRATION_GATE_02_REPORT.md)

## Demand forecast prerequisites

Command requests `POST /api/v1/ml/predict/demand` for the selected business. The chart requires an available response and three non-null horizons. The service resolves tenant scope and reads the latest successful `dw.run` and qualifying `dw.fact_event` rows in one PostgreSQL statement. It looks for operational `vehicle.requested` events for that business, within the prior 169 hours and known at publication time. The snapshot must be at most 45 minutes old, the read must stay within 20,000 events, and at least one eligible arrival must be at or before the one-hour feature boundary. The shared `pit-1` contract then counts arrivals in the latest hour. Rule `rule-1` scales that count to 30, 60 and 120 minutes. This route has no learned artifact loader or model enable switch.

If the data gate fails, the service returns `insufficient_published_history` and three null horizons. The reason covers several conditions, including missing or stale publication. A successful publication immediately after a single new session supplies a recent arrival but no prior arrival at the one-hour boundary. Republishing after that arrival ages can satisfy the code's minimal history gate while leaving the current feature hour empty. A resulting zero is a rolling-hour rule output with sparse input.

On December 5, the retained warehouse initially showed a publication age of about 13 hours 44 minutes and one eligible prior operational arrival. The stale publication failed the 45-minute gate. After Airflow resumed and the warehouse published again, an authenticated request returned `available`, source `operational_rolling_hour`, and horizons `0, 0, 0` at 11:00:04 UTC. The one existing arrival supplied prior history, while the latest feature hour had no arrivals. No new sessions were added during diagnosis.

Retain the API's unavailable state whenever eligible data is missing. For a separate rehearsal, create a fresh private demo project and volumes following the manual guide. Label the rehearsal and its vehicle details as simulated. Create an initial session through the app, wait at least one hour, then make new arrivals through the same app and publish after Silver validates them. Record UTC event and publication timestamps, counts and the three horizons. This demonstrates the rule with controlled inputs. It provides no estimate of predictive accuracy. Keep the original project, database and checkpoint intact. Offline research imports remain source-labelled synthetic and the serving query excludes them.

[Manual operation guide](../deployment/MANUAL_OPERATION_GUIDE.md) · [Feature contract](../architecture/INTELLIGENCE_FEATURE_CONTRACT.md)
