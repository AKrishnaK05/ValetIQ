# ValetIQ

ValetIQ coordinates vehicle custody across venues, valet crews and shared parking facilities. It gives staff a common record of who has the vehicle, where it is parked and whether it can be released. Guests can follow the same journey from a venue QR code.

| Interface | Workflow |
| --- | --- |
| **Command** | Monitor custody, manage venue staff and shared capacity, review feedback, and inspect warehouse reports and pipeline health. |
| **Guest** | Register from a venue QR, track custody, request retrieval, present a pickup code and leave a review. |
| **Crew** | Accept assigned work, capture inspection evidence, confirm parking, retrieve vehicles and record authorized handover. |

![Command Data Platform Observatory from the live Gate 2 application](docs/reports/assets/gate02/command-data-platform-final.png)

[Guest retrieval](docs/reports/assets/gate02/guest-retrieval.png) · [Crew parking guidance](docs/reports/assets/gate02/crew-parking-guidance.png) · [Integration evidence](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md)

## System architecture

```mermaid
flowchart LR
    Command --> Gateway["Nginx gateway"]
    Guest --> Gateway
    Crew["Crew for Android"] --> Gateway
    Gateway --> API["FastAPI REST and WebSocket"]
    API --> Operational["PostgreSQL operational tables"]
    API --> Redis["Redis rate limits and realtime"]
    API --> Media["Private inspection uploads"]
    API --> Gold["PostgreSQL dw schema"]
    Alembic --> Operational
```

Command and Guest use React, TypeScript and Vite. Crew uses Flutter and Dart. The local stack uses Docker Compose, Nginx, FastAPI, SQLAlchemy, Alembic, PostgreSQL and Redis. The data pipeline uses Kafka, Spark Structured Streaming, SQLite stream storage and Airflow.

```mermaid
flowchart LR
    Transaction["Custody transaction"] --> Outbox["Transactional outbox"]
    Outbox --> Relay["Relay records broker acknowledgement"]
    Relay --> Kafka
    Kafka --> Spark["Spark Structured Streaming"]
    Spark --> Bronze["Bronze raw deliveries"]
    Bronze --> Silver["Silver validated and deduplicated events"]
    Bronze --> Quarantine
    Silver --> Publisher["Airflow validation and publication"]
    Publisher --> Gold["Gold facts and aggregates"]
    Gold --> Reports["Command reports and CSV"]
    Gold --> Demand["Demand rule"]
```

PostgreSQL operational tables own custody, assignments, reviews and the outbox. A custody write and its outbox event commit together. Kafka acknowledgement coordinates provide delivery evidence. Spark retains raw deliveries in Bronze, validates events in Silver and deduplicates logical events by identity. Airflow publishes quality-checked Gold data transactionally into the `dw` schema. The local release shares a PostgreSQL instance between operational tables and the analytical warehouse. Airflow has its own metadata database. [Data architecture](docs/architecture/ANALYTICAL_PLATFORM_ARCHITECTURE.md) · [Event streaming](docs/architecture/EVENT_STREAMING_ARCHITECTURE.md)

Role and tenant checks scope venue, session and warehouse access. Assignment checks gate Crew actions. Database transactions and locks serialize custody transitions and shared parking allocation. Inspection media requires authorization. Pickup verification, one-use WebSocket tickets and Redis-backed rate limits protect sensitive actions. [Permissions matrix](docs/security/PERMISSIONS_MATRIX.md) · [Threat model](docs/security/THREAT_MODEL.md)

## Local quick start

1. Start Docker Desktop with Linux containers and Compose support for `up --wait`.
2. In a fresh checkout, follow [First startup](docs/deployment/MANUAL_OPERATION_GUIDE.md#2-first-startup) to create the ignored `.env.manual`, build the images and seed an isolated venue. Keep the existing `.env.manual` when reopening a retained demo.
3. Run the scripts from Windows PowerShell.

~~~powershell
.\start-demo.ps1
.\check-demo.ps1
.\stop-demo.ps1
~~~

With the guide's example ports, Command is at **http://127.0.0.1:25173/**, Guest is at **http://127.0.0.1:25173/valet/REST-A**, and Airflow is at **http://127.0.0.1:28081/**. The check script prints the configured addresses. Stop preserves the project containers and volumes. Keep credentials in private local configuration.

Crew can use an existing installation on a booted emulator. The APK's built-in API base must match the configured gateway port.

~~~powershell
.\start-demo.ps1 -AndroidSerial emulator-5554 -RestoreAdbReverse -LaunchCrew
~~~

Use `-Avd <name>` in place of `-AndroidSerial` to start a configured emulator. [Manual operations and Android setup](docs/deployment/MANUAL_OPERATION_GUIDE.md) · [Demo walkthrough](docs/deployment/DEMONSTRATION_CHEAT_SHEET.md) · [Deployment and verification](docs/deployment/RELEASE_CANDIDATE_RUNBOOK.md)

## Intelligence and known limits

Demand uses a rolling-hour rule over recent venue-scoped operational Gold events. The chart stays unavailable until the warehouse publication and history gates are satisfied. Retrieval ETA is a travel rule. Departure likelihood lacks an approved serving model. Learned models remain offline research, and optimization comparisons are advisory. [Forecast prerequisites and manual evidence](docs/reports/ACADEMIC_DEMO_VERIFICATION.md) · [Feature contract](docs/architecture/INTELLIGENCE_FEATURE_CONTRACT.md)

RC1 targets a controlled local academic demonstration. Loopback Guest URLs open on the host. Gold requires a successful publication. Physical-device coverage, production capacity, hosted CI execution and full base-image advisory coverage remain unverified.

## Verification

Gate 2 recorded 29 Python tests, 15 Command and 11 Guest Vitest tests, three live Command browser tests, 17 Flutter tests, and local PostgreSQL/Redis, Kafka/Spark and Airflow verification. Its report records the tested commits and retries. In a subsequent controlled user-operated run, one completed session and one review yielded 12 outbox events, 12 Kafka acknowledgements and 12 validated Spark events. Airflow published matching event IDs to Gold. [Gate 2 results](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md) · [Manual run results](docs/reports/ACADEMIC_DEMO_VERIFICATION.md)

## Repository layout

| Path | Contents |
| --- | --- |
| `backend/` | API, custody services, database migrations and tests |
| `frontend/` | Command, Guest and Crew |
| `data_engineering/` | Relay, Spark, Airflow and warehouse publication |
| `machine_learning/` | Inference rules, evaluation and advisory optimization |
| `infrastructure/` | Container builds, deployment and integration harnesses |
| `docs/` | Architecture, API contracts, runbooks and acceptance reports |

## Team contributions

| Member | Contribution |
| --- | --- |
| Project Lead | Architecture, synthetic data, data engineering, ML, optimization and integration |
| Madhav | FastAPI, PostgreSQL, REST and realtime APIs, and operational logic |
| Ananjay | Flutter Crew and earlier conversation-flow work |
| Aadhil | React Command, business analytics and earlier reporting work |
| Azbin | UI and UX, wireframes and design support |
| Nitin | QA, API tests, load testing and issue tracking |
| Emad | Literature survey, research, data dictionary and documentation |
