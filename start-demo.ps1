[CmdletBinding()]
param(
    [switch]$Simulation,
    [ValidateRange(30, 1800)][int]$WaitSeconds = 360,
    [ValidateRange(0, 1000)][int]$MinimumFreeGB = 5,
    [string]$Avd,
    [string]$AndroidSerial,
    [ValidateRange(5554, 5682)][int]$EmulatorPort = 5554,
    [switch]$RestoreAdbReverse,
    [switch]$LaunchCrew
)

. (Join-Path $PSScriptRoot 'demo-common.ps1')
Push-Location
try {
    Initialize-Demo -Simulation:$Simulation
    Assert-OtherDemoStopped
    $checkoutDrive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot((Get-Location).Path))
    if ($checkoutDrive.AvailableFreeSpace -lt ($MinimumFreeGB * 1GB)) {
        throw "The checkout volume has less than $MinimumFreeGB GB free. Free space or review the threshold."
    }
    Write-Host 'Check the Docker Desktop disk-image drive separately if it differs from the checkout drive.'
    Test-DemoPorts
    $images = Invoke-DemoCompose config --images | Sort-Object -Unique
    $missing = foreach ($image in $images) {
        & docker image inspect $image --format '{{.Id}}' | Out-Null
        if ($LASTEXITCODE -ne 0) { $image }
    }
    if ($missing) { throw "Missing local images: $($missing -join ', '). Follow the first-start build steps in the manual guide." }
    Invoke-DemoCompose up -d --no-build --pull never --wait --wait-timeout $WaitSeconds admin_dashboard relay spark_stream airflow
    Confirm-DemoReady

    if ($Avd -or $RestoreAdbReverse -or $LaunchCrew) {
        $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { $env:ANDROID_SDK_ROOT }
        if (!$sdk) { throw 'Set ANDROID_HOME to the Android SDK directory.' }
        $adb = Join-Path $sdk 'platform-tools/adb.exe'
        if (!(Test-Path -LiteralPath $adb -PathType Leaf)) { throw 'Install Android SDK Platform-Tools.' }
        if ($Avd) {
            if ($Avd -notmatch '^[\w.-]+$' -or $EmulatorPort % 2 -ne 0 -or $AndroidSerial) {
                throw 'Use a valid AVD name and even emulator port, or supply an existing AndroidSerial.'
            }
            $emulator = Join-Path $sdk 'emulator/emulator.exe'
            if (!(Test-Path -LiteralPath $emulator -PathType Leaf)) { throw 'Install Android Emulator.' }
            $avds = & $emulator -list-avds
            if ($LASTEXITCODE -ne 0 -or $avds -cnotcontains $Avd) { throw 'The requested AVD was not found.' }
            $AndroidSerial = "emulator-$EmulatorPort"
            $devices = & $adb devices
            if ($LASTEXITCODE -ne 0) { throw 'ADB could not enumerate devices.' }
            if ($devices -match "^$AndroidSerial\s") {
                $identity = & $adb -s $AndroidSerial emu avd name
                if ($LASTEXITCODE -ne 0 -or $identity -cnotcontains $Avd) { throw 'The emulator port belongs to a different or unresponsive AVD.' }
            } else {
                Start-Process -FilePath $emulator -ArgumentList @('-avd', $Avd, '-port', $EmulatorPort)
            }
        }
        if (!$AndroidSerial) { throw 'Specify -AndroidSerial for the linked device or -Avd to launch an emulator.' }
        $deadline = (Get-Date).AddSeconds($WaitSeconds)
        do {
            try {
                $boot = & $adb -s $AndroidSerial shell getprop sys.boot_completed 2>$null
                if ($LASTEXITCODE -eq 0 -and $boot -eq '1') { break }
            } catch [System.Management.Automation.RemoteException] {
                # Windows PowerShell can surface redirected ADB stderr while the device connects.
                $boot = $null
            }
            Start-Sleep -Seconds 2
        } while ((Get-Date) -lt $deadline)
        if ($boot -ne '1') { throw "Android $AndroidSerial did not finish booting or authorize ADB. Check adb devices -l." }
        if ($RestoreAdbReverse) {
            & $adb -s $AndroidSerial reverse "tcp:$GatewayPort" "tcp:$GatewayPort"
            if ($LASTEXITCODE -ne 0) { throw 'ADB reverse failed. Verify the device and gateway port.' }
        }
        if ($LaunchCrew) {
            $package = 'com.valetiq.valetiq_valet_app'
            $installed = & $adb -s $AndroidSerial shell pm path $package
            if ($LASTEXITCODE -ne 0 -or !$installed) { throw 'Crew is missing. Use the manual guide to build and install the APK.' }
            $launch = & $adb -s $AndroidSerial shell am start -W -n "$package/.MainActivity"
            $launch | Write-Host
            if ($LASTEXITCODE -ne 0 -or $launch -match '^(Error|Exception)') { throw 'Crew launch failed. Inspect the installed APK.' }
            if ($launch -notcontains 'Status: ok') {
                # A cold Flutter launch can outlast Android's activity-manager wait.
                $deadline = (Get-Date).AddSeconds(30)
                do {
                    $activities = & $adb -s $AndroidSerial shell dumpsys activity activities
                    $foreground = $activities -match "(topResumedActivity|mResumedActivity).* $([regex]::Escape($package))/"
                    if ($foreground) { break }
                    Start-Sleep -Seconds 2
                } while ((Get-Date) -lt $deadline)
                if (!$foreground) { throw 'Crew did not reach the foreground. Open the installed app and verify its configured API base.' }
            }
            Write-Host "Crew is open on $AndroidSerial."
        }
    }
} finally {
    Pop-Location
}
