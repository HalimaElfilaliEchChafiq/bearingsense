$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$steps = @(
    { uv run --no-sync bearingsense serve }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
