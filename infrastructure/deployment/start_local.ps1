# Host-only development. Use a separate SQLite file from the old dev database.
$repo = Resolve-Path (Join-Path $PSScriptRoot '../..')
$env:APP_ENV = 'development'
$env:REDIS_MODE = 'memory'
$env:DATABASE_URL = 'sqlite+aiosqlite:///./valetiq_local.db'

Push-Location (Join-Path $repo 'backend')
try {
    python -m app.database.migrate
    if ($LASTEXITCODE -ne 0) { throw 'Local database migration failed.' }
    python -m app.database.seed
    if ($LASTEXITCODE -ne 0) { throw 'Demo seeding failed.' }
    Write-Host 'Starting ValetIQ API on http://127.0.0.1:8000'
    Start-Process -WindowStyle Hidden python -ArgumentList @(
        '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000',
        '--no-access-log', '--log-level', 'warning'
    )
} finally {
    Pop-Location
}

Push-Location (Join-Path $repo 'frontend/admin_dashboard')
try {
    npm run dev
} finally {
    Pop-Location
}
