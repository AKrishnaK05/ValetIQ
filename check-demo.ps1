[CmdletBinding()]
param([switch]$Simulation)

. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location
try {
    Initialize-Demo -Simulation:$Simulation
    Confirm-DemoReady
} finally {
    Pop-Location
}
