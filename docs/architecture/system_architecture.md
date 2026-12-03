# ValetIQ system architecture

The diagrams show implemented components across the reviewed Phase 1–6 scopes. The Phase 7 report tracks which components have committed release inputs and which were verified on local source.

~~~mermaid
flowchart LR
    Guest["Guest browser"] --> Gateway["Nginx loopback gateway"]
    Command["Command browser"] --> Gateway
    Crew["Crew Android"] --> Gateway
    Gateway --> Bundles["Command and Guest bundles"]
    Gateway --> API["FastAPI REST and WebSockets"]
    API --> DB["PostgreSQL custody + outbox"]
    API --> Redis["Redis rate limits + realtime"]
    API --> Media["Private inspection media volume"]
    DB --> Relay["Outbox relay"]
    Relay --> Kafka["Private Kafka broker"]
    Kafka --> Spark["Spark Structured Streaming"]
    Spark --> Bronze["Bronze deliveries"]
    Spark --> Silver["Silver canonical events"]
    Spark --> Quarantine["Invalid event quarantine"]
    Silver --> Gold["PostgreSQL Gold publisher"]
    DB --> Gold
    Airflow["Airflow scheduler + private metadata DB"] --> Gold
    Gold --> API
    Gold --> CSV["Power BI CSV refresh source"]
~~~

The core Compose app uses PostgreSQL, Redis, a one-shot Alembic migration, FastAPI and Nginx. Successful migration and backend readiness gate gateway startup. Optional data services have distinct project-scoped storage. [Operational topology](../deployment/OPERATIONAL_STACK.md) · [Event-streaming details](EVENT_STREAMING_ARCHITECTURE.md) · [Gold publication and Airflow](ANALYTICAL_PLATFORM_ARCHITECTURE.md)

~~~mermaid
sequenceDiagram
    participant G as Guest
    participant C as Command
    participant V as Crew
    participant A as FastAPI
    participant P as PostgreSQL
    G->>A: Resolve QR and register vehicle
    A->>P: Commit request and outbox
    C->>A: View and manage scoped assignment
    V->>A: Inspect and upload private image
    V->>A: Receive and confirm parked
    A->>P: Guarded custody transitions and reservation
    G->>A: Request retrieval with ticket bearer
    V->>A: Start retrieval and mark ready
    G->>A: Retrieve pickup code privately
    V->>A: Verify presented code as assigned staff
    A->>P: Complete custody and record event
    G->>A: Submit feedback
~~~

Staff bearer credentials are scoped to role and resource. Guests use a distinct ticket capability. Realtime clients mint a short-lived one-use ticket and refetch current state on reconnection. Private media checks authorization before returning bytes. Emergency handover requires scoped staff authority and an audited reason. [Custody and auth contract](../api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md) · [Threat model](../security/THREAT_MODEL.md)

~~~mermaid
flowchart LR
    R["Seeded research events"] --> P["Point-in-time features and chronological splits"]
    P --> E["Held-out evaluation and model manifests"]
    P --> S["Recorded research comparisons"]
    L["Authorized facility and session data"] --> T["Configured travel estimate"]
    W["Fresh published arrival data"] --> F["Recent-arrival demand estimate"]
    O["Scoped operational snapshot"] --> A["Read-only shadow advice"]
    H["Synthetic scenario inputs"] --> D["Hypothetical solver / paired simulation"]
~~~

Research models remain offline. An unavailable estimate produces explicit unavailable state and its provenance where supported. Advice has no custody mutation authority. [Feature and release boundaries](INTELLIGENCE_FEATURE_CONTRACT.md) · [Intelligence contract](../api/PHASE_06_INTELLIGENCE_CONTRACT.md)

## Failure and recovery

Kafka outages leave durable outbox rows for retry. Spark resumes using its checkpoint and retained stream state. A failed warehouse publication preserves the preceding committed snapshot. Redis-dependent rate protection fails closed during Redis outages. PostgreSQL failure prevents authoritative mutations and makes readiness fail. Restore operational and analytical state at aligned recovery points and reconcile the outbox, canonical events and publication cursor before resuming. [Recovery procedures](../deployment/RELEASE_CANDIDATE_RUNBOOK.md)
