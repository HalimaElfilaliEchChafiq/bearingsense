$ErrorActionPreference = "Stop"
Set-Location (Join-Path (Split-Path $PSScriptRoot) "web")
$steps = @(
    { pnpm exec playwright install chromium },
    { pnpm e2e },
    { pnpm build-storybook },
    { pnpm test:stories }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
