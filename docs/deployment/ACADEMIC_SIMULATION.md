# Academic simulation on a second Compose project

The Command venue and Guest registration page say **[SIMULATED] Saffron Bistro**. Every customer, vehicle and review in this project is fictional, including any live rehearsal. The operational and analytical pipelines actually processed the simulated transactions. The `operational` source label identifies the custody and ingestion contracts used to process the data. Customer provenance is fictional. The database, Kafka topic, Spark checkpoint, uploads and Airflow metadata are isolated. Offline research imports use their existing `synthetic` source and are absent from this project.

## Prepare and run

Run from the checkout root in a private Windows PowerShell. Start Docker Desktop first. The simulation uses the retained image tags and the same loopback gateway and Airflow ports as `.env.manual`. The retained Crew APK can use its existing API configuration. Each startup refuses to proceed while the other project has running services.

```powershell
# One-time preparation. Stop the verified project gracefully to free its ports and RAM.
.\stop-demo.ps1
.\prepare-demo-data.ps1 -Days 90 -DailyArrivals 12

# Presentation day
.\start-demo.ps1 -Simulation
.\refresh-demo-data.ps1
.\check-demo.ps1 -Simulation

# Optional Crew launch on the existing Android emulator
.\start-demo.ps1 -Simulation -AndroidSerial emulator-5554 -RestoreAdbReverse -LaunchCrew
```

Sign in again when switching projects because each project has independent signing secrets. Open Command and Guest through the local gateway. Use the existing simulated seed accounts privately. For Business Analytics use the **Operational** source inside the clearly labelled venue. Its date window is UTC with an exclusive end date. Expand the window to see more history. The release provides hourly data through the warehouse API, facility filtering and retrieval/parking metrics in Command, and a separate CSV exporter. Customer Feedback shows summary ratings and paginated reviews.

The Observatory displays the latest Spark batch and warehouse publication. The refresh command prints the publication's full Bronze, Silver and Gold reconciliation totals and refreshes PostgreSQL planner statistics for the isolated database. A quiet stream can show an older latest event while the dependencies remain healthy.

Command's **Stale** label describes the age of the last successful REST refresh. In a quiet browser check, it appeared after about 20 seconds while the authenticated WebSocket remained open and replied to a protocol ping. **Refresh operational data** restored **Live**. The separate offline banner identifies a disconnected socket.

For a publication without new arrivals use `.\refresh-demo-data.ps1 -PublishOnly`. Refresh batches use a half-hour key. If recent transactions already exist, the loader reuses recent activity to avoid backdating across existing custody intervals. Refresh close to the presentation. The rolling-hour rule counts only the eligible latest feature hour. A nonzero forecast demonstrates serving behavior and provides no predictive accuracy result.

```powershell
.\stop-demo.ps1 -Simulation
# Return to the verified dataset when needed.
.\start-demo.ps1
```

The stop commands retain both projects' containers and volumes. Keep `.env.simulation` private alongside `.env.manual`. Reuse the original preparation parameters for repeat execution. A committed history batch is reused, and different parameters are rejected.

## How the fixtures are generated

The loader reuses the research generator's restaurant hour, weekday and stay-duration calibration constants. A seeded chronological scheduler adds demand surges and varies stays, shifts, arrival outcomes and waiting-time-linked ratings. Existing application services assign staff and bays, enforce custody transitions and validate OTP handover. The review handler applies its normal eligibility checks. Only the one-off loader process uses the simulated clock. It records fixture membership in `academic_simulation.visits` and wraps each batch in a PostgreSQL transaction. IDs and secret credentials still use the application's normal secure generation. Kafka and Spark process the committed outbox, and Airflow publishes Gold through the normal quality checks. The loader suppresses Redis notifications for staged visits. Reload Command after publishing. Live walkthroughs use the normal realtime path.

Allow extra time for the first historical load. It drives each custody transition and retains the unpublished batch until it commits. Use lower `-DailyArrivals` on a fresh simulation if first-run time matters. Daily startup reuses the prepared data.

To run the existing CSV exporter inside the isolated Airflow container, use a private output location.

```powershell
docker compose --env-file .env.simulation -f docker-compose.yml -f docker-compose.simulation.yml --profile airflow exec -T airflow python -m data_engineering.warehouse.export_bi /tmp/academic-simulation-csv
```

The CSV manifest identifies the pipeline source as operational. Keep the simulation label with any private copy of the output.

## December 5 rehearsal evidence

The 90-day history contained 1,291 sessions and 577 reviews. Arrival timestamps ranged from September 5 at 05:06:46 UTC to December 3 at 16:31:56 UTC. Six recent fixtures added two parked vehicles and two reviews. The demand endpoint returned 3, 6 and 12 requests at 30, 60 and 120 minutes, and Command displayed all three values.

A subsequent walkthrough used the deployed APIs to complete a separate fictional vehicle journey with an uploaded inspection image, OTP handover and customer feedback. A fresh Android touch-control walkthrough remains unverified. Airflow reconciled 14,408 event identities across the outbox, Kafka acknowledgements, Bronze, Silver and Gold with zero observed quarantines, duplicates, identity mismatches or warehouse quality findings. Chrome verified Command Overview, Business Analytics, Customer Feedback and Data Platform Observatory. Historical arrival bins and rating distributions were verified through the APIs. The separate CSV exporter also ran successfully. All 16 data-engineering tests passed.

After a scoped stop and restart, the simulation retained 1,298 sessions (1,241 completed, 55 cancelled and 2 parked), 580 reviews, the uploaded image and the Spark checkpoint. Outbox, Silver and Gold event IDs produced matching fingerprints before and after restart. Immediate repeat executions reused the committed history and recent batch. The final live request brought the computed cumulative horizons to 3.5, 7 and 14 expected arrivals at 30, 60 and 120 minutes. Predictive accuracy and production-scale capacity remain unverified.
