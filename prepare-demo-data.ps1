[CmdletBinding()]
param(
    [ValidateRange(7, 100)][int]$Days = 90,
    [ValidateRange(10, 75)][int]$DailyArrivals = 12,
    [switch]$ProvisionOnly
)

. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath '.env.simulation')) {
        $original = @{}
        foreach ($line in Get-Content -LiteralPath '.env.manual') {
            if ($line -match '^(COMPOSE_PROJECT_NAME|GATEWAY_PORT|AIRFLOW_PORT)=([a-z0-9_-]+)$') {
                $original[$Matches[1]] = $Matches[2]
            }
        }
        if ($original.Count -ne 3 -or $original.COMPOSE_PROJECT_NAME -cnotmatch '^valetiq-manual-[a-z0-9_-]+$') {
            throw 'Cannot resolve the retained project image names and ports from .env.manual.'
        }
        $origin = "http://127.0.0.1:$($original.GATEWAY_PORT)"
        $settings = @(
            'COMPOSE_PROJECT_NAME=valetiq-academic-simulation'
            "SIMULATION_IMAGE_PROJECT=$($original.COMPOSE_PROJECT_NAME)"
            "GATEWAY_PORT=$($original.GATEWAY_PORT)"
            "AIRFLOW_PORT=$($original.AIRFLOW_PORT)"
            "PUBLIC_BASE_URL=$origin"
            ('CORS_ORIGINS=["{0}"]' -f $origin)
            'APP_ENV=development'
            'POSTGRES_DB=valetiq_academic_simulation'
            'KAFKA_EVENT_TOPIC=valetiq.academic.simulation'
            'STREAMING_ENABLED=true'
            'WAREHOUSE_ENABLED=true'
            'ENABLE_BACKGROUND_WORKERS=false'
        )
        foreach ($key in 'SECRET_KEY','OTP_HMAC_SECRET','POSTGRES_PASSWORD','REDIS_PASSWORD','AIRFLOW_DB_PASSWORD','AIRFLOW_WEB_SECRET') {
            $settings += "$key=$([guid]::NewGuid().ToString('N'))$([guid]::NewGuid().ToString('N'))"
        }
        $settings | Set-Content -LiteralPath '.env.simulation' -Encoding ascii
    }
    Initialize-Demo -Simulation
    Assert-OtherDemoStopped
    & .\start-demo.ps1 -Simulation
    Invoke-DemoCompose --profile seed run --rm --no-deps --pull never seed
    if (!$ProvisionOnly) {
        Invoke-DemoSimulation history --days $Days --daily-arrivals $DailyArrivals
        & .\refresh-demo-data.ps1 -WaitSeconds 900
    }
} finally {
    Pop-Location
}
