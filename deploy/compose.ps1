$ComposeArguments = $args
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$dockerCommand = Get-Command docker -ErrorAction SilentlyContinue
$dockerPath = if ($dockerCommand) { $dockerCommand.Source } else { Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe' }
if (!(Test-Path -LiteralPath $dockerPath)) { throw '请先安装并启动 Docker Desktop。' }
& $dockerPath compose version *> $null
if ($LASTEXITCODE -eq 0) {
    & $dockerPath compose @ComposeArguments
    exit $LASTEXITCODE
}
# Some Desktop installations have plugins but do not discover them. Use only
# a project-local config; do not change the user's Docker registry settings.
$pluginDirectory = Join-Path $env:ProgramFiles 'Docker\Docker\resources\cli-plugins'
if (!(Test-Path -LiteralPath (Join-Path $pluginDirectory 'docker-compose.exe'))) {
    throw '未找到 Docker Compose 插件，请修复 Docker Desktop 安装。'
}
$clientDirectory = Join-Path $projectRoot '.runtime\docker-deploy-client'
New-Item -ItemType Directory -Path $clientDirectory -Force | Out-Null
@{cliPluginsExtraDirs=@($pluginDirectory)} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $clientDirectory 'config.json') -Encoding UTF8
& $dockerPath --config $clientDirectory compose @ComposeArguments
exit $LASTEXITCODE
