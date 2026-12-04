$ErrorActionPreference = 'Stop'
wsl -d Ubuntu-24.04 --cd /home/saadalit/mlops-activity -- bash scripts/activity.sh airflow-stop
wsl -d Ubuntu-24.04 --cd /home/saadalit/mlops-activity -- bash scripts/activity.sh stop
wsl -d Ubuntu-24.04 -- docker stop mlops-activity-control-plane
$pidFile = Join-Path $PSScriptRoot 'reports\wsl-keepalive.pid'
if (Test-Path -LiteralPath $pidFile) {
    $activityPid = [int](Get-Content -LiteralPath $pidFile)
    $activityProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$activityPid"
    if ($activityProcess -and $activityProcess.Name -eq 'wsl.exe' -and $activityProcess.CommandLine -match 'sleep infinity') {
        Stop-Process -Id $activityPid
    }
    Remove-Item -LiteralPath $pidFile
}
