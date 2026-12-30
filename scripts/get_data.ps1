$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$steps = @(
    { uv run --no-sync bearingsense data prepare },
    { uv run --no-sync bearingsense features build }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
