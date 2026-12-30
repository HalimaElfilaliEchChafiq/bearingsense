$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$steps = @(
    { uv run --no-sync bearingsense data prepare },
    { uv run --no-sync bearingsense features build },
    { uv run --no-sync bearingsense select },
    { uv run --no-sync bearingsense evaluate }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
