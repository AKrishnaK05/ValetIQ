# ValetIQ

**Intelligent Valet Parking & Operations Platform**

ValetIQ coordinates vehicle custody when a venue parks cars across shared remote facilities. It gives guests a way to track and request their vehicle, gives valets the instructions and evidence they need for each handoff, and gives administrators visibility into staff, parking capacity and service performance. Every custody step, from arrival to verified pickup, belongs to the same vehicle session.

The [`v1.0.0-rc1` tag](https://github.com/AKrishnaK05/ValetIQ/tree/v1.0.0-rc1) identifies the academic release. See [Verification](#verification) for the release evidence and the later checks on `main`.

## Three applications, one custody workflow

| Application | What it does |
| --- | --- |
| **ValetIQ Command** | Venue administrators monitor live operations and vehicle custody, manage staff and authorized facility inventory, and inspect shared parking capacity. Business Analytics, Customer Feedback and arrival demand forecasting support planning. Super Admins can inspect pipeline health and warehouse publication in the Data Platform Observatory. |
| **ValetIQ Guest** | Guests scan a venue QR code, register a vehicle and receive a digital valet ticket. They can track status, request retrieval, present a pickup code for verified release and rate the service after handover. |
| **ValetIQ Crew** | Valets accept collection and retrieval assignments, record inspection evidence, follow the allocated bay guidance, confirm custody updates and verify the guest's code at handover. |

![ValetIQ Command showing outbox, Spark and warehouse health during Gate 2](docs/reports/assets/gate02/command-data-platform-final.png)

*Gate 2 application captures from a controlled synthetic session.* [Guest digital ticket and retrieval action](docs/reports/assets/gate02/guest-parked.png) · [Crew parking guidance](docs/reports/assets/gate02/crew-parking-guidance.png)

### Vehicle custody

1. **Register and dispatch.** The venue QR opens Guest. Registration creates a ticket and requests a collection assignment. Dispatch considers eligible venue staff, availability and workload.
2. **Inspect and park.** Assigned Crew records condition and inspection photos, confirms vehicle receipt, follows the allocated bay and confirms parking.
3. **Retrieve and verify.** The guest requests the vehicle. Assigned Crew brings it to pickup and marks it ready. The guest presents the pickup code and Crew verifies it to complete handover.
4. **Review and report.** Guest can rate the service after completion. Command tracks the session and later shows published operational metrics and feedback.

[Custody transitions](docs/security/LIFECYCLE_TRANSITIONS.md) · [Permissions matrix](docs/security/PERMISSIONS_MATRIX.md)

## System architecture

```mermaid
flowchart LR
    Command["Command · React web"]
    Guest["Guest · React web"]
    Crew["Crew · Flutter Android"]
    Gateway["Nginx gateway"]
    API["FastAPI REST and WebSocket"]
    Ops["PostgreSQL operational state"]
    Redis["Redis rate limits and realtime signals"]
    Media["Private inspection media"]
    Gold["PostgreSQL Gold warehouse"]
    Rules["Operational intelligence rules"]

    Command --> Gateway
    Guest --> Gateway
    Crew --> Gateway
    Gateway --> API
    API --> Ops
    API --> Redis
    API --> Media
    API -->|Analytics queries| Gold
    API --> Rules
    Rules -->|Published arrivals| Gold
    Rules -->|Configured facility links| Ops
```

Command and Guest use TypeScript and Vite. Docker Compose runs the local gateway and services. FastAPI scopes access by role, venue, facility and assignment. PostgreSQL transactions and locks protect custody transitions and shared bay reservations. Inspection media reads require authorization. WebSocket subscriptions use expiring single-use tickets, and clients can refresh authoritative state over REST after reconnecting. [Architecture](docs/architecture/system_architecture.md) · [Threat model](docs/security/THREAT_MODEL.md)

## Event pipeline and warehouse

```mermaid
flowchart LR
    Ops["Custody and outbox · one PostgreSQL transaction"]
    Relay["Outbox relay"]
    Kafka["Kafka broker"]
    Spark["Spark Structured Streaming"]
    Bronze["Bronze deliveries · SQLite"]
    Silver["Silver canonical events · SQLite"]
    Quarantine["Quarantine · SQLite"]
    Airflow["Airflow publication DAG"]
    Gold["Gold facts and aggregates · PostgreSQL"]
    API["Analytics API"]
    Command["Command analytics and feedback"]
    CSV["Separate CSV exporter"]

    Ops -->|Read committed outbox| Relay
    Relay -->|Publish and retry| Kafka
    Kafka -.->|Broker acknowledgement| Relay
    Kafka --> Spark
    Spark --> Bronze
    Bronze -->|Validate and deduplicate| Silver
    Bronze -->|Invalid or conflicting data| Quarantine
    Silver --> Airflow
    Airflow -->|Quality checks and atomic publication| Gold
    Gold --> API --> Command
    Gold --> CSV
```

- The custody change and outbox row commit together. The relay publishes to Kafka, records acknowledged topic, partition and offset coordinates and retries unconfirmed rows. Delivery is **at least once**. A failure between broker acknowledgement and recording that receipt can result in another delivery.
- Spark Structured Streaming resumes from a persistent checkpoint. SQLite records Bronze deliveries by broker coordinates and Silver events by logical event ID. Replayed offsets and duplicate events are handled without duplicating Silver rows. Malformed events and conflicting event IDs are quarantined.
- Airflow orchestrates a bounded, quality-checked publication. Gold facts, aggregates and publication metadata commit transactionally to the `dw` schema in the local operational PostgreSQL instance. A rejected publication preserves the preceding usable snapshot. Airflow uses a separate metadata database. Command reads Gold through the analytics API, and the CSV exporter runs separately.

[Event streaming architecture](docs/architecture/EVENT_STREAMING_ARCHITECTURE.md) · [Warehouse architecture](docs/architecture/ANALYTICAL_PLATFORM_ARCHITECTURE.md) · [Warehouse model](docs/database/ANALYTICAL_WAREHOUSE_MODEL.md)

## Analytics and customer feedback

| Command view | Published information |
| --- | --- |
| **Business Analytics** | UTC date and facility filters, retrieval demand and outstanding requests, request-to-ready mean, median and P95, five-minute SLA compliance, parking assignments, and assigned/completed workforce tasks with mean duration. |
| **Customer Feedback** | Published review count, overall rating and averages for waiting time, staff behavior, vehicle handling and communication, plus paginated review ratings. |
| **Data Platform Observatory** | Dependency health, outbox backlog and receipts, Spark batch health and latest-event age, warehouse publication and quality findings. Available to Super Admins. |

The analytics API exposes additional aggregates, including hourly arrivals. The Command analytics window includes the start date and excludes the end date, both in UTC. [Analytics API contract](docs/api/PHASE_05_ANALYTICS_CONTRACT.md) · [Platform health contract](docs/api/PHASE_04_DATA_PLATFORM_CONTRACT.md)

## Operational intelligence and research

| Capability | Operational behavior |
| --- | --- |
| **Arrival demand** | A deterministic rule extrapolates the latest eligible rolling hour of venue arrivals published to Gold into cumulative 30-, 60- and 120-minute counts. It reports unavailable when publication freshness or history is insufficient. |
| **Retrieval travel estimate** | Uses the active facility link's configured walking and driving times for the parked session. The estimate applies 75% of the walking time, the full driving time and a 45-second allowance. It excludes queue and handover time and has no calibrated interval. |
| **Dispatch and allocation** | Operational rules and database transactions govern assignments and bay reservations. Optimization experiments provide hypothetical or read-only shadow comparisons. |
| **Departure-request likelihood** | Studied offline using whether a parked vehicle has a later retrieval request within a horizon. The operational endpoint reports unavailable because no model is approved for serving. |

[Feature and model contract](docs/architecture/INTELLIGENCE_FEATURE_CONTRACT.md) · [Intelligence API](docs/api/PHASE_06_INTELLIGENCE_CONTRACT.md)

### Three distinct fictional datasets

| Dataset | Scope and purpose |
| --- | --- |
| Original synthetic research archive | **120,928 sessions** and **1,343,903 event rows**, verified from Parquet metadata as an archive-size and reporting-workload check. |
| Corrected model-study cohort | **906 sessions** and **9,144 unique canonical events** for point-in-time evaluation with chronological splits. |
| December 5, 2026 academic rehearsal | **1,298 retained fictional sessions** and **580 retained reviews** after restart. These transactions exercised the operational ingestion path in an isolated Compose project. |

[Archive verification](docs/reports/PHASE_07_RELEASE_HARDENING_REPORT.md) · [Model study](docs/reports/PHASE_06_INTELLIGENCE_REPORT.md) · [Rehearsal record](docs/deployment/ACADEMIC_SIMULATION.md#december-5-rehearsal-evidence)

### Corrected research findings

- **Retrieval ETA.** On **232 held-out completed retrievals**, the facility-mean research baseline achieved **162.31 seconds MAE** and LightGBM achieved **283.05 seconds MAE**. The corrected feature-availability and temporal evaluation supersedes earlier favorable results. The learned model stayed offline because it underperformed the simpler baseline on this cohort. The deployed travel rule uses configured facility links, while the research baseline uses observed facility mean durations.
- **Resource optimization.** Across **180 measured simulation runs**, the tested policy increased mean collection wait from **362.22 to 986.95 seconds** under event surge and from **365.53 to 697.53 seconds** under reduced staffing. The policy changed scheduling and retrieval priority together, so the study cannot isolate the solver's effect. The result supports keeping this configuration advisory.

The experiments use synthetic outcomes and paired simulated workloads. Real-world predictive accuracy and operational benefits remain unverified. [Methodology and results](docs/reports/PHASE_06_INTELLIGENCE_REPORT.md) · [Archived simulation output](docs/reports/assets/phase06/simulation.json)

## Verification

| Evidence | Result |
| --- | --- |
| [December 6 hosted CI on `52cff98`](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47690039445) | **5 passed, 1 failed, 2 skipped.** The operational-stack test expected HTTP 403 when a linked business admin requested the shared bay roster. The current endpoint returned HTTP 200. This was the newest hosted run found during the audit. |
| [December 5 hosted CI on `8192c02`](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47533362502) | **6 passed, 0 failed, 2 skipped.** The automatic backend, Command, Guest, Flutter, Compose and operational-stack jobs passed. Streaming and analytical jobs require manual dispatch and were skipped in both runs. |
| [Gate 2 release verification](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md) | A controlled synthetic journey exercised all three apps, including inspection and verified handover. Event identities and analytical results reconciled across the pipeline, warehouse API and CSV. The gate recorded 29 Python tests, 14 PostgreSQL/Redis integration checks, 15 Command and 11 Guest Vitest checks, and 17 Flutter tests. Streaming and warehouse recovery checks passed on retry. |
| [December 5 academic rehearsal](docs/deployment/ACADEMIC_SIMULATION.md#december-5-rehearsal-evidence) | **90 days** of fictional history. Airflow reconciled **14,408 event identities** from outbox through Kafka acknowledgements, Bronze, Silver and Gold, with **zero observed** identity mismatches, quarantines, duplicates or warehouse quality findings. **16 local data-engineering tests passed.** Restart retained **1,298 sessions**, **580 reviews**, inspection media and the Spark checkpoint. The final recorded forecast was **3.5, 7 and 14** cumulative arrivals at 30, 60 and 120 minutes. |

The rehearsal forecasts are recorded outputs for that date. Current values depend on the latest publication and eligible arrivals. [Acceptance matrix](docs/reports/FINAL_ACCEPTANCE_MATRIX.md) · [Manual demo verification](docs/reports/ACADEMIC_DEMO_VERIFICATION.md)

## Local quick start

Use Windows PowerShell from the repository root. Start Docker Desktop with the WSL 2 engine, Linux containers and Compose support for `up --wait`. For a fresh checkout, follow [First startup](docs/deployment/MANUAL_OPERATION_GUIDE.md#2-first-startup) to create a private, ignored `.env.manual`, build images once, apply migrations, seed the demo and initialize streaming and Airflow. Reuse the retained environment and images for later runs.

```powershell
.\start-demo.ps1
.\check-demo.ps1
.\stop-demo.ps1
```

The example gateway is **http://127.0.0.1:25173/**. Guest opens at **http://127.0.0.1:25173/valet/REST-A** and local Airflow at **http://127.0.0.1:28081/**. The health check prints the configured addresses and checks the gateway and Airflow. Stop retains the project containers and volumes.

### Academic simulation

The simulation reuses the demo images and loopback ports with separate storage and an ignored `.env.simulation`. All customers, vehicles and reviews in **[SIMULATED] Saffron Bistro** are fictional. The **Operational** source in Command identifies how the transactions entered the pipeline. **Synthetic (Research)** identifies a separate offline import source.

```powershell
# Prepare once after the local demo has been initialized.
.\stop-demo.ps1
.\prepare-demo-data.ps1 -Days 90 -DailyArrivals 12

# Reopen the retained simulation and refresh the rehearsal data.
.\start-demo.ps1 -Simulation
.\refresh-demo-data.ps1
.\check-demo.ps1 -Simulation
```

Use the following refresh mode while the simulation is running to publish events already present without generating another batch of fictional arrivals. Stop the simulation when finished or before returning to the base demo.

```powershell
.\refresh-demo-data.ps1 -PublishOnly
.\stop-demo.ps1 -Simulation
```

### Crew on Android

With a booted emulator and a Crew APK already installed, run the following. Add `-Simulation` when presenting the isolated dataset.

```powershell
.\start-demo.ps1 -AndroidSerial emulator-5554 -RestoreAdbReverse -LaunchCrew
```

Use `-Avd <name>` in place of `-AndroidSerial emulator-5554` to start a configured emulator. For the first install, follow the [Crew setup instructions](docs/deployment/MANUAL_OPERATION_GUIDE.md#build-and-install-crew) to build the APK with `VALETIQ_API_BASE_URL` set to the configured loopback gateway plus `/api/v1`. The start script can restore ADB port forwarding after an emulator restart.

[Simulation runbook](docs/deployment/ACADEMIC_SIMULATION.md) · [Presentation walkthrough](docs/deployment/DEMONSTRATION_CHEAT_SHEET.md)

## Repository layout

| Path | Contents |
| --- | --- |
| [`backend/`](backend/) | FastAPI, custody and dispatch services, migrations and tests |
| [`frontend/`](frontend/) | Command, Guest and Crew applications |
| [`data_engineering/`](data_engineering/) | Outbox relay, stream processing, Airflow, warehouse publication and CSV export |
| [`machine_learning/`](machine_learning/) | Operational estimators, offline evaluation and optimization experiments |
| [`data_generation/`](data_generation/) and [`analytics/`](analytics/) | Synthetic research generation and supplementary analytics and BI work |
| [`infrastructure/`](infrastructure/) and [`docs/`](docs/) | Container builds, verification tooling, architecture, contracts and reports |

## Limitations and future scope

The release targets a controlled local academic demonstration. Loopback Guest URLs are host-local. Gold reports depend on a successful publication, and the arrival rule needs fresh history. Physical Android validation, production-scale capacity, live calibration, fairness across concurrently used shared facilities and complete base-image advisory coverage remain open. [Capstone technical report](docs/reports/final_capstone_report.md) · [Gate 2 release verification](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md)

## Team contributions

| Member | Responsibility | Contribution or assigned showcase scope |
| --- | --- | --- |
| Adwaid Krishna K | Project Lead & System Integration | System architecture, backend development, cross-component integration, deployment, release management and system-wide testing |
| Madhav Hemakumar | Data Engineering Lead | Synthetic data generation, transactional outbox, Kafka, Spark Structured Streaming, Medallion architecture, Airflow, analytical warehouse and pipeline testing |
| Nitin Gupta | Data Engineering Support & Pipeline Monitoring | Assigned showcase scope covers the Data Platform Observatory, data pipeline health monitoring, Airflow execution, warehouse publication status and data engineering support |
| Azbin Muhammed | Machine Learning & Research Support | Data preprocessing, exploratory analysis, feature engineering, model experimentation and validation |
| Aadhil Ajas Kareem | Machine Learning & Optimization Lead | Arrival forecasting, retrieval-time and departure-request research, feature engineering, model evaluation and advisory optimization |
| Ananjay Pampalli | Data Analytics & Visualization Lead | Business Analytics, KPI development, dashboard implementation, visualization and operational performance analysis |
| Emad Yahya | Data Analysis & Research Support | Customer feedback analysis, statistical analysis, data quality validation, literature survey and documentation |

Quality assurance is shared across the seven-member team. Adwaid coordinates system-wide verification and Madhav leads data engineering.

## Technical references

- [Final capstone technical report](docs/reports/final_capstone_report.md)
- [Release candidate runbook](docs/deployment/RELEASE_CANDIDATE_RUNBOOK.md)
- [Final API reference index](docs/api/FINAL_API_REFERENCE_INDEX.md)
- [Capstone demonstration runbook](docs/deployment/DEMONSTRATION_RUNBOOK.md)
