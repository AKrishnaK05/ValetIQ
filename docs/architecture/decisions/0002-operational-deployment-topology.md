# Operational deployment topology

**Status** Accepted for local and production-oriented validation.

Publish one loopback-bound Nginx gateway for the admin shell, REST, WebSockets, customer QR routes, and health. PostgreSQL and Redis have no host port mappings and share an internal network with the application. The gateway also joins an ingress network. It waits for the backend to become ready, and the backend waits for both migrations and healthy Redis. Docker DNS resolution lets the gateway follow a replaced backend container. Connections through the gateway preserve same-origin API and WebSocket routes.

Build the customer SPA in a Node stage using `npm ci` and ship its compiled files in the backend image. This keeps the existing FastAPI `/valet` assets and deep-link fallback, so there is no new service or second routing convention. The admin image continues to build and serve its own static bundles.

Persist PostgreSQL data, Redis AOF data, and uploaded media in distinct project-scoped volumes. The production overlay requires an explicit environment file. Its configured HTTPS public origin determines QR URLs. An external TLS terminator still needs provisioning and verification. The loopback gateway retains the existing inspection-media route for the controlled demo. Public use awaits the media and authorization work in Phase 3.

The Airflow, MinIO, and Kafka profiles are isolated from the operational stack. Their loopback bindings are for explicit development use. The operational verification does not start them.
