[CmdletBinding()]
param([switch]$PublishOnly, [ValidateRange(30, 900)][int]$WaitSeconds = 360)

. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location
try {
    Initialize-Demo -Simulation
    Assert-OtherDemoStopped
    if (!$PublishOnly) { Invoke-DemoSimulation recent }

    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    do {
        $receipts = Invoke-DemoCompose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U valetiq_user -d valetiq_academic_simulation -Atc "SELECT count(*) || ':' || count(kafka_offset) FROM outbox_events;"
        $counts = $receipts -split ':'
        $silver = Invoke-DemoCompose exec -T spark_stream python -c "import os, sqlite3; p='/stream/events.sqlite'; print(sqlite3.connect('file:'+p+'?mode=ro',uri=True).execute('SELECT count(*) FROM silver').fetchone()[0] if os.path.exists(p) else 0)"
        if ([int]$counts[0] -gt 0 -and $counts[0] -eq $counts[1] -and $counts[0] -eq "$silver") { break }
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $deadline)
    if ([int]$counts[0] -le 0 -or $counts[0] -ne $counts[1] -or $counts[0] -ne "$silver") {
        throw "Wait for outbox, Kafka receipts and Silver to reconcile. Outbox:acknowledged=$receipts; Silver=$silver."
    }
    if (!(Invoke-DemoCompose ps -q airflow)) {
        Invoke-DemoCompose up -d --no-build --pull never --wait --wait-timeout 180 airflow
    }
    $dag = 'valetiq_medallion_pipeline'
    $run = 'academic-simulation-' + [guid]::NewGuid().ToString('N')
    Invoke-DemoCompose exec -T airflow airflow dags unpause $dag
    Invoke-DemoCompose exec -T airflow airflow dags trigger $dag --run-id $run
    $deadline = (Get-Date).AddSeconds($WaitSeconds)
    do {
        $state = Invoke-DemoCompose exec -T airflow_metadata psql -X -v ON_ERROR_STOP=1 -U airflow -d airflow -Atc "SELECT state FROM dag_run WHERE dag_id='$dag' AND run_id='$run';"
        if ($state -in @('success', 'failed')) { break }
        Start-Sleep -Seconds 5
    } while ((Get-Date) -lt $deadline)
    if ($state -ne 'success') { throw "Airflow run $run did not succeed. Inspect the validate_and_publish task log." }

    $summary = Invoke-DemoCompose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U valetiq_user -d valetiq_academic_simulation -Atc "SELECT quality::text FROM dw.run WHERE outcome='published' AND quality->>'airflow_run_id'='$run';"
    $quality = ConvertFrom-Json $summary
    $stats = $quality.reconciliation
    $findings = @($quality.checks.PSObject.Properties | Where-Object { $_.Value.count -gt 0 })
    if ($stats.gold_events -ne [int]$silver -or $stats.bronze.validated -ne [int]$silver -or
        $stats.quarantine -gt 0 -or $stats.bronze.duplicates -gt 0 -or $findings.Count -gt 0 -or
        $stats.confirmed_not_in_gold -ne 0 -or $stats.outbox_identity_mismatch -ne 0 -or
        $stats.pending_outbox -ne 0 -or $stats.failed_outbox -ne 0) {
        throw "Airflow run $run has unexpected reconciliation or data quality findings."
    }
    # A first bulk load can leave the planner using empty-table estimates for facility queries.
    Invoke-DemoCompose exec -T postgres psql -X -v ON_ERROR_STOP=1 -U valetiq_user -d valetiq_academic_simulation -c 'ANALYZE;'
    $quality | ConvertTo-Json -Depth 12
    if (!$PublishOnly) {
        $login = Invoke-RestMethod -Uri "$Gateway/api/v1/auth/login" -Method Post -ContentType 'application/json' -Body (
            @{email = 'admin@restauranta.com'; password = 'Admin@123'} | ConvertTo-Json)
        $request = @{
            Uri = "$Gateway/api/v1/ml/predict/demand"
            Method = 'Post'
            ContentType = 'application/json'
            Headers = @{Authorization = "Bearer $($login.access_token)"}
            Body = @{business_id = $login.business_id} | ConvertTo-Json
        }
        $forecast = Invoke-RestMethod @request
        if ($forecast.status -ne 'available' -or $forecast.model_source -ne 'operational_rolling_hour' -or
            $forecast.expected_60m -le 0 -or $forecast.expected_30m -ne ($forecast.expected_60m / 2) -or
            $forecast.expected_120m -ne ($forecast.expected_60m * 2)) {
            throw 'Gold is published, but the rolling-hour rule has no positive forecast. Refresh again after recent activity is eligible.'
        }
        $forecast | Select-Object model_source, feature_as_of, expected_30m, expected_60m, expected_120m
    }
} finally {
    Pop-Location
}
