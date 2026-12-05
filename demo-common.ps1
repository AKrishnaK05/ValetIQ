$ErrorActionPreference = 'Stop'

function Invoke-DemoCompose {
    & docker compose @script:DemoCompose @args
    if ($LASTEXITCODE -ne 0) {
        throw "Compose '$($args[0])' failed. Inspect the demo project with compose ps -a and service logs in a private terminal. See the manual operation guide."
    }
}

function Initialize-Demo {
    param([switch]$Simulation)

    Set-Location -LiteralPath $PSScriptRoot
    foreach ($file in 'docker-compose.yml', '.env.manual', 'backend/app/main.py') {
        if (!(Test-Path -LiteralPath $file -PathType Leaf)) {
            throw "Missing $file. Restore the checkout or create the private configuration using the manual guide."
        }
    }
    if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Install Docker Desktop and Compose.' }

    $configFile = if ($Simulation) { '.env.simulation' } else { '.env.manual' }
    if (!(Test-Path -LiteralPath $configFile -PathType Leaf)) { throw "Missing $configFile. Run prepare-demo-data.ps1 for the simulation." }
    $settings = @{}
    foreach ($line in Get-Content -LiteralPath $configFile) {
        if ($line -match '^\s*([A-Z][A-Z0-9_]*)\s*=\s*(.*?)\s*$') { $settings[$Matches[1]] = $Matches[2] }
    }
    $project = $settings['COMPOSE_PROJECT_NAME']
    $projectPattern = if ($Simulation) { '^valetiq-academic-simulation$' } else { '^valetiq-manual-[a-z0-9][a-z0-9_-]*$' }
    if ($project -cnotmatch $projectPattern) { throw "Unexpected demo project in $configFile." }
    if ($Simulation -and ($settings['POSTGRES_DB'] -ne 'valetiq_academic_simulation' -or
        $settings['KAFKA_EVENT_TOPIC'] -ne 'valetiq.academic.simulation' -or
        $settings['SIMULATION_IMAGE_PROJECT'] -cnotmatch '^valetiq-manual-[a-z0-9][a-z0-9_-]*$')) {
        throw 'The simulation requires its own database and Kafka topic and the retained project image names.'
    }
    foreach ($key in 'GATEWAY_PORT', 'AIRFLOW_PORT') {
        $port = 0
        if (!([int]::TryParse($settings[$key], [ref]$port)) -or $port -lt 1024 -or $port -gt 65535) {
            throw "Set $key in .env.manual to a port between 1024 and 65535."
        }
    }
    $script:GatewayPort = [int]$settings['GATEWAY_PORT']
    $script:AirflowPort = [int]$settings['AIRFLOW_PORT']
    if ($GatewayPort -eq $AirflowPort) { throw 'Gateway and Airflow require distinct ports.' }
    $script:Gateway = "http://127.0.0.1:$GatewayPort"
    $script:Airflow = "http://127.0.0.1:$AirflowPort"
    if ($settings['PUBLIC_BASE_URL'] -ne $Gateway) { throw 'Set PUBLIC_BASE_URL to the loopback gateway in .env.manual.' }
    foreach ($key in 'STREAMING_ENABLED', 'WAREHOUSE_ENABLED') {
        if ($settings[$key] -ne 'true') { throw "Set $key=true in .env.manual." }
    }
    foreach ($key in 'SECRET_KEY', 'OTP_HMAC_SECRET', 'POSTGRES_PASSWORD', 'REDIS_PASSWORD', 'AIRFLOW_DB_PASSWORD', 'AIRFLOW_WEB_SECRET', 'CORS_ORIGINS') {
        if ([string]::IsNullOrWhiteSpace($settings[$key])) { throw "Missing $key in .env.manual." }
    }
    $source = Get-Content -Raw -LiteralPath 'docker-compose.yml'
    $keys = [regex]::Matches($source, '\$\{([A-Z][A-Z0-9_]*)') | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique
    foreach ($key in @($keys) + @('COMPOSE_FILE', 'COMPOSE_ENV_FILES', 'COMPOSE_PROFILES', 'SIMULATION_IMAGE_PROJECT')) {
        if (Test-Path "Env:$key") { throw "Clear the inherited $key variable in this PowerShell session and rerun." }
    }
    foreach ($key in 'DATABASE_URL', 'OUTBOX_PG_DSN', 'REDIS_URL') {
        if ($settings[$key]) { throw "Review the $key override in .env.manual. The demo expects Compose-managed storage." }
    }

    $engine = & docker info --format '{{.OSType}}'
    if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') {
        throw 'Start Docker Desktop with Linux containers and wait for docker version to show a Server section.'
    }
    $script:DemoCompose = @('--project-name', $project, '--env-file', $configFile, '--file',
        'docker-compose.yml', '--profile', 'app', '--profile', 'streaming', '--profile', 'airflow')
    if ($Simulation) {
        $script:DemoCompose += @('--file', 'docker-compose.simulation.yml')
        Write-Host 'ACADEMIC SIMULATION | fictional customer activity'
    }
    $original = Get-Content -LiteralPath '.env.manual' | Where-Object { $_ -match '^COMPOSE_PROJECT_NAME=valetiq-manual-[a-z0-9_-]+$' }
    $script:OtherDemoProject = if ($Simulation) { $original -replace '^COMPOSE_PROJECT_NAME=' } else { 'valetiq-academic-simulation' }
    if (!$OtherDemoProject) { throw 'Cannot identify the other demo project safely.' }
    $script:DemoServices = @('admin_dashboard', 'backend', 'postgres', 'redis', 'kafka',
        'relay', 'spark_stream', 'airflow', 'airflow_metadata')
    Invoke-DemoCompose config --quiet
}

function Assert-OtherDemoStopped {
    $running = & docker ps --filter "label=com.docker.compose.project=$OtherDemoProject" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect other demo project.' }
    if ($running) { throw "Stop $OtherDemoProject before starting this demo. The projects share the gateway port." }
}

function Invoke-DemoSimulation {
    $calibration = [Convert]::ToBase64String([IO.File]::ReadAllBytes(
        (Join-Path $PSScriptRoot 'data_generation/generators/public_calibration.py')))
    Get-Content -Raw -LiteralPath 'infrastructure/testing/simulate_demo.py' |
        & docker compose @script:DemoCompose exec -T -e "SIMULATION_CALIBRATION=$calibration" backend python - @args
    if ($LASTEXITCODE -ne 0) { throw 'The isolated simulation transaction failed.' }
}

function Get-DemoContainers {
    foreach ($row in @(Invoke-DemoCompose ps -a --format json)) { ConvertFrom-Json -InputObject $row }
}

function Test-DemoPorts {
    $containers = @(Get-DemoContainers)
    $listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    foreach ($binding in @(@{Port = $GatewayPort; Service = 'admin_dashboard'}, @{Port = $AirflowPort; Service = 'airflow'})) {
        if ($listeners.Port -notcontains $binding.Port) { continue }
        $owned = $containers | Where-Object {
            $_.Service -eq $binding.Service -and $_.State -eq 'running' -and
                $_.Publishers.PublishedPort -contains $binding.Port
        }
        if (!$owned) { throw "TCP port $($binding.Port) is occupied outside the expected demo service. Inspect the listener before proceeding." }
    }
}

function Confirm-DemoReady {
    Invoke-DemoCompose ps -a
    $containers = @(Get-DemoContainers)
    foreach ($name in $DemoServices) {
        $service = $containers | Where-Object Service -eq $name
        if (!$service -or $service.State -ne 'running' -or ($service.Health -and $service.Health -ne 'healthy')) {
            throw "Service $name is not ready. Inspect its Compose logs and rerun start-demo.ps1."
        }
    }
    foreach ($name in 'migrate', 'kafka_topics') {
        $job = $containers | Where-Object Service -eq $name
        if (!$job -or $job.State -ne 'exited' -or $job.ExitCode -ne 0) { throw "Initializer $name failed or is missing. Inspect its Compose logs." }
    }
    $ready = Invoke-RestMethod -Uri "$Gateway/health/ready" -TimeoutSec 10
    if (!$ready.ready -or !$ready.database -or !$ready.redis) { throw 'Gateway reports backend dependencies unavailable.' }
    foreach ($path in '/', '/valet/REST-A') {
        Invoke-WebRequest -UseBasicParsing -Uri "$Gateway$path" -TimeoutSec 10 | Out-Null
    }
    # Compose's Airflow healthcheck checks the scheduler, which can precede HTTP readiness.
    $deadline = (Get-Date).AddSeconds(90)
    do {
        try {
            $health = Invoke-RestMethod -Uri "$Airflow/health" -TimeoutSec 5
            if ($health.metadatabase.status -eq 'healthy' -and $health.scheduler.status -eq 'healthy') { break }
        } catch {
            $health = $null
        }
        Start-Sleep -Seconds 3
    } while ((Get-Date) -lt $deadline)
    if ($health.metadatabase.status -ne 'healthy' -or $health.scheduler.status -ne 'healthy') {
        throw 'Airflow HTTP readiness did not converge. Inspect the airflow webserver and scheduler logs.'
    }
    $errors = Invoke-DemoCompose exec -T airflow airflow dags list-import-errors -o json | Out-String
    $importErrors = ConvertFrom-Json -InputObject $errors
    if ($importErrors) { throw 'Inspect Airflow DAG import errors in a private terminal.' }
    $dagJson = Invoke-DemoCompose exec -T airflow airflow dags list -o json | Out-String
    $dags = ConvertFrom-Json -InputObject $dagJson
    if ($dags.dag_id -notcontains 'valetiq_medallion_pipeline') { throw 'The valetiq_medallion_pipeline DAG is missing.' }
    Write-Host "Command: $Gateway/"
    Write-Host "Guest:   $Gateway/valet/REST-A"
    Write-Host "Airflow: $Airflow/"
    Write-Host 'Check Observatory for stream progress and trigger publication after Silver catches up.'
}
