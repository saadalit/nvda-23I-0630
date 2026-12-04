$ErrorActionPreference = 'Stop'
Write-Host 'Paste the Slack incoming webhook URL below. Input is hidden.'
$webhookInput = Read-Host 'Slack webhook URL' -AsSecureString
$webhookUrl = (New-Object Net.NetworkCredential('', $webhookInput)).Password.Trim()
if ($webhookUrl -notmatch '^https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+$') {
    throw 'Expected a Slack incoming webhook URL beginning with https://hooks.slack.com/services/ . Nothing was saved.'
}
$secretDirectory = Join-Path $PSScriptRoot 'secrets'
New-Item -ItemType Directory -Force -Path $secretDirectory | Out-Null
[IO.File]::WriteAllText((Join-Path $secretDirectory 'slack_webhook'), $webhookUrl + "`n", [Text.Encoding]::ASCII)
$webhookUrl = $null
wsl -d Ubuntu-24.04 --cd $PSScriptRoot -- bash scripts/sync-runtime.sh
if ($LASTEXITCODE -ne 0) { throw 'Webhook saved, but runtime sync failed.' }
wsl -d Ubuntu-24.04 --cd /home/saadalit/mlops-activity -- bash scripts/activity.sh slack-up
if ($LASTEXITCODE -ne 0) { throw 'Webhook saved, but Alertmanager activation failed.' }
Write-Host 'Slack receiver enabled. Normal activity startup will preserve it. No test message was sent.'
