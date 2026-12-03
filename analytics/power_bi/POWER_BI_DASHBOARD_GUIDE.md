# ValetIQ Power BI Desktop build and refresh

Use the published warehouse CSV generation in Import mode. The PostgreSQL connector supports Import and DirectQuery, but the default ValetIQ deployment has a private database and does not need a host binding or a Power BI gateway for Desktop imports. [Microsoft PostgreSQL connector](https://learn.microsoft.com/en-us/power-query/connectors/postgresql)

Power BI Desktop artifact creation and UI refresh verification are pending on this workstation. The warehouse export, CSV consistency and metric comparison are covered by the disposable analytical verifier.

## Generate the source

After a successful warehouse publication, run these commands from the repository root in PowerShell. Use an ignored local reporting directory or a private absolute path for the export.

```powershell
$bi = Join-Path (Get-Location) 'data/warehouse/powerbi'
New-Item -ItemType Directory -Force $bi | Out-Null
docker compose --profile app --profile streaming run --rm --no-deps -v "${bi}:/bi" relay python -m data_engineering.warehouse.export_bi /bi
```

Each refresh writes an immutable directory and updates `current.json` after all files are complete. The manifest includes the published run ID, source, timestamp and table names. Keep the manifest stable until Desktop finishes Refresh. Run the exporter again before the next refresh. A published report service would need a managed source location or gateway and explicit tenant security configuration.

To inspect the same source over SQL without exposing PostgreSQL, open `psql` in the local Compose network:

```powershell
docker compose --profile app exec postgres psql -U valetiq_user -d valetiq
```

Use your configured database and role if they differ. For a separately approved Desktop PostgreSQL connection, use a private route to the database with a dedicated read-only role granted only schema usage and SELECT on the named serving views. Choose Import and keep database credentials out of the report. [Microsoft PostgreSQL connector](https://learn.microsoft.com/en-us/power-query/connectors/postgresql)

## Build the Desktop model

1. Open a new blank report. Disable automatic date/time and automatic relationship detection for the current file.
2. In Transform data, create a Text parameter named `ExportRoot`, using the absolute export directory without a trailing slash.
3. In a blank query named `ReadWarehouseCsv`, open Advanced Editor and paste this function. Disable loading for the function.

   ```powerquery
   (tableName as text) as table =>
   let
       manifest = Json.Document(File.Contents(ExportRoot & "/current.json")),
       path = ExportRoot & "/" & manifest[generation] & "/" & tableName & ".csv",
       input = Csv.Document(File.Contents(path), [Delimiter=",", Encoding=65001]),
       headers = Table.PromoteHeaders(input, [PromoteAllScalars=true])
   in
       headers
   ```

4. Create one blank query per exported table, exactly named `businesses`, `facilities`, `sessions`, `reviews`, `workforce`, `parking`, `capacity`, and `quality`. Use `= ReadWarehouseCsv("sessions")` for sessions and substitute the matching file stem for each query. [Power Query CSV connector](https://learn.microsoft.com/en-us/power-query/connectors/text-csv), [JSON parser](https://learn.microsoft.com/en-us/powerquery-m/json-document)
5. Assign types before Close & Apply. UUIDs, source, statuses, categories, event names and dimension names stay text. Suffixes `_date` use Date, while UTC timestamps ending in `_at` use Date/Time/Timezone in Power Query. Counts, ratings, capacities and `retrieval_sla_seconds` use Whole Number. Duration seconds and utilization use Decimal Number. `missing_request_event` and `invalid_duration` are logical values (PostgreSQL exports them as `t`/`f`; replace these with `true`/`false` first). Preserve empty duration and timestamp fields as null.
6. Add a DAX date table as `Dates = CALENDARAUTO()`, mark it as a Date table on `Dates[Date]`, and add year, month and sortable year/month fields. Add the following relationships in Model view. Each uses one-to-many cardinality, single direction from dimension to fact.

| Dimension key | Fact keys |
| --- | --- |
| businesses[business_id] | sessions, reviews, workforce and parking `business_id` |
| facilities[facility_id] | sessions, reviews, workforce, parking and capacity `facility_id` |
| Dates[Date] | sessions[request_date] active, sessions[retrieval_date] inactive |
| Dates[Date] | reviews[review_date], workforce[assigned_date], parking[assigned_date], capacity[observation_date] active |

Quality is a separate operational monitoring table. Do not link facts directly. Limit the dataset to platform authors. Exported business IDs enable a future deployment to filter from the Business dimension through fact relationships using an independently managed user-to-venue mapping. Network capacity and quality do not inherit that filter and must be omitted or isolated before tenant sharing. Validate each venue role as a viewer in the actual workspace before release.

7. Create each measure from [DAX measures](DAX_MEASURES.md), format durations and ratings as decimals and SLA/utilization as percentages. Add UTC date and venue slicers to business pages. Use a facility slicer on the physical capacity page. Use request cohorts for the executive session counts and retrieval cohorts for the retrieval performance page.
8. Save as PBIX locally. Run the export again, Refresh, and compare the measures to SQL. Test date, venue and facility filters, including a venue without records. Empty cards should retain blank durations and rates. Record the exported run ID when saving verification evidence.

## Report pages

| Page | Visuals |
| --- | --- |
| Executive Overview | Session, completion, cancellation and satisfaction cards, and request trend by UTC date. |
| Demand and Arrival Patterns | Arrivals by UTC date and hour, with venue and vehicle-size slicers. |
| Retrieval Performance and SLA | Requests and eligible counts, delay counts, mean/median/P95 seconds, and SLA trend using retrieval cohort. |
| Parking Network and Capacity | Facility and hour observations for occupied, reserved, blocked and available, plus current utilization. Keep the page platform-only. |
| Workforce and Dispatch | Assigned/completed task volumes by type and task durations where both timestamps exist. |
| Guest Satisfaction | Review count, separate distributions and trends for all five dimensions, and rating associations with eligible retrieval wait. |
| Data Quality and Freshness | Publication timestamps, check issue counts and failed runs. Keep the page platform-only. |

Use a separate report or explicit demo model for synthetic data queried from `dw.session_metrics WHERE source='synthetic'`. The default export is operational. The older Parquet-based exporter is a research workflow and does not supply these report pages.
