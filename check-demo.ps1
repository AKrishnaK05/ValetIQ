. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location
try {
    Initialize-Demo
    Confirm-DemoReady
} finally {
    Pop-Location
}
