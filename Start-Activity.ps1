$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'reports') | Out-Null
$pidFile = Join-Path $PSScriptRoot 'reports\wsl-keepalive.pid'
$existingKeepalive = $null
if (Test-Path -LiteralPath $pidFile) {
    $activityPid = [int](Get-Content -LiteralPath $pidFile)
    $existingKeepalive = Get-CimInstance Win32_Process -Filter "ProcessId=$activityPid"
}
# WSL systemd services alone do not keep a distribution alive.
if (-not $existingKeepalive -or $existingKeepalive.Name -ne 'wsl.exe' -or $existingKeepalive.CommandLine -notmatch 'sleep infinity') {
    $keepalive = Start-Process -FilePath wsl.exe -ArgumentList '-d Ubuntu-24.04 -- sleep infinity' -WindowStyle Hidden -PassThru
    $keepalive.Id | Set-Content -LiteralPath $pidFile
}
wsl -d Ubuntu-24.04 --cd $PSScriptRoot -- bash scripts/sync-runtime.sh
if ($LASTEXITCODE -ne 0) { throw 'Runtime sync failed' }
wsl -d Ubuntu-24.04 --cd /home/saadalit/mlops-activity -- bash scripts/activity.sh up
if ($LASTEXITCODE -ne 0) { throw 'Startup failed; see README.md' }
Start-Process 'http://localhost:3000'
Start-Process 'http://localhost:5000'
