# ValetIQ — API & Kafka Event Contracts (v1)

## REST & WebSocket Prefix
Base URL: `/api/v1`

### Core Operational Endpoints
- `POST /auth/login`, `POST /auth/refresh`, `GET /auth/me`
- `GET|POST /webhooks/whatsapp`, `POST /mock/whatsapp/inbound`, `GET /mock/whatsapp/threads/{phone}`
- `POST /businesses`, `GET /businesses/{id}/qr`, `PATCH /businesses/{id}/config`
- `POST /facilities`, `POST /facilities/{id}/spaces/bulk`, `GET /facilities/{id}/occupancy`
- `GET /sessions`, `GET /sessions/{id}`, `POST /sessions/{id}/collect`, `POST /sessions/{id}/confirm-parked`, `POST /sessions/{id}/request-retrieval`, `POST /sessions/{id}/admin-retrieve`, `POST /sessions/{id}/retrieval-progress`, `POST /sessions/{id}/verify-handover`, `POST /sessions/{id}/admin-override-handover`, `POST /sessions/{id}/override-slot`, `POST /sessions/{id}/photos`, `POST /sessions/{id}/review`, `POST /sessions/{id}/tip`, `POST /sessions/{id}/payment`
- `PATCH /valets/me/status`, `POST /valets/me/location`, `POST /valets/assignments/{id}/respond`, `GET /valets/me/metrics`
- `POST /ml/predict/demand`, `POST /ml/predict/retrieval-time`, `POST /ml/predict/departure`
- `POST /optimize/parking-allocation`, `POST /optimize/valet-assignment`
- `WS /ws/valet`, `WS /ws/admin/{business_id}`

## Kafka Event Envelope (`valetiq.operations.events`, key=`session_id`)
```json
{
  "event_id": "uuid-v4",
  "event_type": "vehicle.parked",
  "event_version": "1.0",
  "occurred_at": "2026-11-29T14:22:10Z",
  "source_system": "valetiq-backend",
  "correlation_id": "uuid-v4",
  "business_id": "uuid-v4",
  "session_id": "uuid-v4",
  "is_synthetic": false,
  "payload": {}
}
```
Supported `event_type` values: `vehicle.requested`, `vehicle.received`, `vehicle.inspected`, `vehicle.assigned`, `vehicle.parking_started`, `vehicle.parked`, `retrieval.requested`, `valet.assigned`, `retrieval.started`, `vehicle.ready`, `vehicle.handed_over`, `review.submitted`.
