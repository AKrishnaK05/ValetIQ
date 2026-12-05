[CmdletBinding()]
param([ValidateRange(10, 300)][int]$TimeoutSeconds = 60, [switch]$Simulation)

. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location
try {
    Initialize-Demo -Simulation:$Simulation
    Invoke-DemoCompose stop --timeout $TimeoutSeconds @DemoServices
    Invoke-DemoCompose ps -a
    Write-Host 'Demo services stopped. Containers and volumes remain available for startup.'
} finally {
    Pop-Location
}
