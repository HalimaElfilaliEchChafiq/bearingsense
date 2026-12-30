$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$steps = @(
    { uv run --no-sync pytest -n 4 --cov --cov-report term },
    { pnpm --dir web test },
    { pnpm --dir web e2e }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
