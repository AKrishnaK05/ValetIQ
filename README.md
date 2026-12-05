# ValetIQ

ValetIQ coordinates vehicle custody across venues, valet crews and shared parking facilities. It gives staff a common record of who has the vehicle, where it is parked and whether it can be released. Guests can follow the same journey from a venue QR code.

`main` is the consolidated branch. The [`v1.0.0-rc1` tag](https://github.com/AKrishnaK05/ValetIQ/tree/v1.0.0-rc1) identifies the verified academic release.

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

### Isolated academic simulation

After the local quick start, stop the verified project and prepare the fictional venue once. The simulation reuses its images and ports with separate storage and an ignored `.env.simulation`.

~~~powershell
.\stop-demo.ps1
.\prepare-demo-data.ps1 -Days 90 -DailyArrivals 12
~~~

For later sessions, run `.\start-demo.ps1 -Simulation`, `.\refresh-demo-data.ps1` and `.\check-demo.ps1 -Simulation`. Refresh shortly before presenting to include recent arrivals in the warehouse and rolling-hour forecast. Run `.\stop-demo.ps1 -Simulation` before returning to the verified project with `.\start-demo.ps1`. [Simulation setup and rehearsal evidence](docs/deployment/ACADEMIC_SIMULATION.md)

## Intelligence and known limits

Demand uses a rolling-hour rule over recent venue-scoped operational Gold events. The chart stays unavailable until the warehouse publication and history gates are satisfied. Retrieval ETA is a travel rule. Departure likelihood lacks an approved serving model. Learned models remain offline research, and optimization comparisons are advisory. [Forecast prerequisites and manual evidence](docs/reports/ACADEMIC_DEMO_VERIFICATION.md) · [Feature contract](docs/architecture/INTELLIGENCE_FEATURE_CONTRACT.md)

RC1 targets a controlled local academic demonstration. Loopback Guest URLs open on the host. Gold requires a successful publication. Physical-device coverage, production capacity testing and full base-image security advisory coverage remain unverified. Hosted streaming and analytical CI require manual dispatch.

## Verification

Hosted GitHub Actions verification finished with **6 passed, 0 failed and 2 skipped**. Streaming and analytical functionality was verified through controlled local integration testing. [GitHub Actions run](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47513684261)

| CI job | Result |
| --- | --- |
| Admin Dashboard Build | Passed |
| Operational Stack | Passed |
| Backend Tests | Passed |
| Customer Web Build | Passed |
| Docker Compose Validation | Passed |
| Flutter Verification | Passed |
| Streaming Stack | Skipped (requires manual dispatch) |
| Analytical Stack | Skipped (requires manual dispatch) |

Gate 2 recorded 29 Python tests, 15 Command and 11 Guest Vitest tests, three live Command browser tests, 17 Flutter tests, and local PostgreSQL/Redis, Kafka/Spark and Airflow verification. Its report records the tested commits and retries. In a subsequent controlled user-operated run, one completed session and one review yielded 12 outbox events, 12 Kafka acknowledgements and 12 validated Spark events. Airflow published matching event IDs to Gold. [Gate 2 results](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md) · [Manual run results](docs/reports/ACADEMIC_DEMO_VERIFICATION.md)

The separate academic simulation retained **1,298 fictional sessions and 580 reviews** after restart. The running pipeline reconciled **14,408 events** from the outbox through Kafka acknowledgements, Bronze, Silver and Gold with zero observed quality findings, quarantines, duplicates or identity mismatches. The rolling-hour rule returned **3.5, 7 and 14** expected cumulative arrivals at 30, 60 and 120 minutes. This verifies the serving path in a controlled workload. Predictive accuracy and production-scale capacity remain unverified. [Simulation rehearsal evidence](docs/deployment/ACADEMIC_SIMULATION.md#december-5-rehearsal-evidence)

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

| Member | Responsibility | Contributions |
| --- | --- | --- |
| Adwaid | Project Lead & System Integration | System architecture, backend development, cross-component integration, deployment, release management and system-wide testing |
| Aadhil | Machine Learning & Optimization Lead | Demand forecasting, retrieval ETA prediction, departure likelihood, feature engineering, model evaluation and optimization |
| Azbin | Machine Learning & Research Support | Data preprocessing, exploratory data analysis, feature engineering, model experimentation and validation |
| Madhav | Data Engineering Lead | Synthetic data generation, transactional outbox, Kafka, Spark Structured Streaming, Medallion architecture, Airflow, analytical warehouse and pipeline testing |
| Ananjay | Data Analytics & Visualization Lead | Business Analytics, KPI development, dashboard implementation, visualization and operational performance analysis |
| Emad | Data Analysis & Research Support | Customer feedback analysis, statistical analysis, data quality validation, literature survey and documentation |

Adwaid leads the project and coordinates overall integration testing. Aadhil leads machine learning and optimization with support from Azbin. Madhav leads data engineering. Ananjay leads data analytics with support from Emad. Quality assurance is shared across technical domains.
