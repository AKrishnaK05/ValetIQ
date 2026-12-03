# ValetIQ application API reference index

Use this index with a candidate commit that includes the applicable contract and runtime. Phase 5 and 6 entries describe the reviewed local implementation and await a committed release baseline.

| Surface | Contract |
| --- | --- |
| Staff identity, venues, facilities, custody, private media and Crew | Bearer credentials and endpoint-specific role and venue scope. See request, response, and error examples in the [Phase 3 frontend contract](PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md). |
| Guest and realtime | Customer bearer on ticket routes and single-use staff or guest WebSocket tickets. See [Phase 3 transport and cutover](PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md). |
| Data Platform | Platform-admin health contract, response version 1. See the [Phase 4 contract](PHASE_04_DATA_PLATFORM_CONTRACT.md). Warehouse health is the Phase 5 additive field. |
| Published analytics and reviews | `GET /api/v1/analytics/warehouse` and `GET /api/v1/analytics/reviews`. Role and venue scope, publication boundaries, paging and documented 503 behavior are described in the [Phase 5 contract](PHASE_05_ANALYTICS_CONTRACT.md). |
| Prediction and advice | Phase 6 governs all `/api/v1/ml/*` and `/api/v1/optimize/*` requests. Its demand schema supersedes the older Phase 3 demand example. See scoped authorization, null estimates and solver saturation in the [Phase 6 contract](PHASE_06_INTELLIGENCE_CONTRACT.md). |

Use the FastAPI OpenAPI schema from the running candidate to confirm the exact request and response models against these contracts. Treat a null estimate or an unavailable service response as an explicit state. Keep published observations, forecasts, hypothetical solver results and recorded research distinct. The versioned staff API uses `/api/v1`, the secured guest API uses `/api/customer`, and the realtime protocol is `valetiq.v1`.
