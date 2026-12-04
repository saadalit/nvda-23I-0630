$ErrorActionPreference = 'Stop'
$configDirectory = Join-Path $env:USERPROFILE '.codex'
$uvConfigPath = Join-Path $configDirectory 'aws-proxy-uv.toml'
$uvConfig = 'exclude-newer-package = { mcp-proxy-for-aws-cli = "2026-11-17T23:59:59Z" }'
[IO.File]::WriteAllText($uvConfigPath, $uvConfig + "`n", (New-Object Text.UTF8Encoding($false)))
$codexConfigPath = Join-Path $configDirectory 'config.toml'
$configText = [IO.File]::ReadAllText($codexConfigPath)
$configText = [regex]::Replace($configText, '(?ms)(^\[mcp_servers\.aws-mcp\.env\]\r?\n)(.*?)(?=^\[|\z)', [System.Text.RegularExpressions.MatchEvaluator]{
    param($match)
    $body = $match.Groups[2].Value
    $body = [regex]::Replace($body, '(?m)^UV_(CONFIG_FILE|PYTHON)\s*=.*\r?\n?', '')
    $uvPathToml = $uvConfigPath.Replace('\', '/')
    return $match.Groups[1].Value + $body.TrimEnd() + "`nUV_CONFIG_FILE = `"$uvPathToml`"`nUV_PYTHON = `"3.12`"`n"
})
[IO.File]::WriteAllText($codexConfigPath, $configText, (New-Object Text.UTF8Encoding($false)))
Write-Output 'AWS MCP compatibility configuration applied; command and args preserved.'
