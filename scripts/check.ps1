$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot)
$steps = @(
    { uv run --no-sync ruff format --check . },
    { uv run --no-sync ruff check . },
    { uv run --no-sync mypy },
    { uv run --no-sync bandit -q -c pyproject.toml -r src },
    { uv run --no-sync python scripts/check_copy.py },
    { uv run --no-sync python scripts/check_no_emoji.py },
    { uv run --no-sync python scripts/check_tracked.py },
    { pnpm --dir web format },
    { pnpm --dir web lint },
    { pnpm --dir web typecheck }
)
foreach ($step in $steps) {
    & $step
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
