# ValetIQ

ValetIQ coordinates vehicle custody across venues, valet crews and shared parking facilities. It tracks each handoff, protects inspection media and pickup codes, and reconciles operational events into historical reports.

| Application | Who uses it | Main workflow |
| --- | --- | --- |
| Command | Venue and platform operators | Monitor sessions, manage staff and facilities, and review operational and analytical evidence. |
| Guest | Vehicle owners | Open a venue QR, register, track custody, request retrieval, present a pickup code and leave feedback. |
| Crew | Assigned valets | Accept tasks, document inspections, confirm parking, retrieve vehicles and complete authorized handover. |

Command and Guest use React, TypeScript and Vite. Crew uses Flutter for Android. Nginx routes browser traffic to the frontend and FastAPI. PostgreSQL and Alembic govern custody, Redis supports rate limiting and realtime, and the optional Kafka, Spark and Airflow services move events into transactional PostgreSQL Gold. Command provides built-in analytics and customer feedback. The warehouse also supports optional CSV exports. [Architecture](docs/architecture/system_architecture.md) · [API reference](docs/api/FINAL_API_REFERENCE_INDEX.md)

![Command overview in Daylight with mocked data](docs/reports/assets/phase07/command-daylight-mocked.png)

[Command Nighttime screenshot](docs/reports/assets/phase07/command-nighttime-mocked.png) · [Guest onboarding screenshot](docs/reports/assets/phase07/guest-onboarding-mocked.png)

## Local quick start

Use Docker Compose with health-wait support. Start from the permanent checkout at `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ`. Use a fresh project name and unused loopback gateway port for the first demonstration. The sample environment is for local demonstration.

~~~powershell
docker compose -p valetiq-demo-local --env-file .env.example --profile app build backend admin_dashboard
docker compose -p valetiq-demo-local --env-file .env.example --profile app run --rm seed
docker compose -p valetiq-demo-local --env-file .env.example --profile app up --no-build --wait
~~~

With the sample gateway port, open Command at **http://127.0.0.1:5173/** and Guest at **http://127.0.0.1:5173/valet/REST-A** after seeding. Check **/health/ready** before starting a journey. Add the streaming profile for the relay, Kafka and Spark, then add Airflow for scheduled analytical publication. Intelligence verification and the full demonstration require the reviewed Phase 5 and 6 inputs. [Release profiles and tests](docs/deployment/RELEASE_CANDIDATE_RUNBOOK.md) · [Demonstration runbook](docs/deployment/DEMONSTRATION_RUNBOOK.md)

## Tests and evidence

Run the fast Python suite with test settings and disposable media, using `python -B -m pytest -p no:cacheprovider -q backend/tests data_engineering/tests`. In each web app run `npm ci`, `npm run build`, `npm exec -- vitest run` and `npm exec -- playwright test`. The real-backend browser suite requires its dedicated gateway and fixtures. From `frontend/valet_app`, use the locked Flutter install, analyzer, tests and Android debug build commands in the release runbook.

Live custody records, published historical aggregates, operational estimates, synthetic datasets and simulated outcomes have separate provenance. The corrected study measured retrieval MAE of 162.31 seconds for the facility mean and 283.05 seconds for LightGBM. Learned models remain research-only. In the event-surge simulation the optimized policy increased mean collection wait from 362.22 to 986.95 seconds. Optimization remains advisory. [Intelligence study](docs/reports/PHASE_06_INTELLIGENCE_REPORT.md) · [Capstone report](docs/reports/final_capstone_report.md)

The approved checkpoints are merged on the isolated RC1 branch. RC1 was accepted for controlled academic use. Start with the [manual operation guide](docs/deployment/MANUAL_OPERATION_GUIDE.md) or the [demonstration cheat sheet](docs/deployment/DEMONSTRATION_CHEAT_SHEET.md). The Gate 2 report records the tested source and release evidence. [Gate 2 report](docs/reports/FINAL_INTEGRATION_GATE_02_REPORT.md)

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
