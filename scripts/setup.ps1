param([switch]$Gpu)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$extra = if ($Gpu) { "gpu" } else { "cpu" }
uv sync --extra $extra --extra train --group notebooks
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Set-Location web
pnpm install --frozen-lockfile
if ($LASTEXITCODE) { exit $LASTEXITCODE }
pnpm build
exit $LASTEXITCODE
