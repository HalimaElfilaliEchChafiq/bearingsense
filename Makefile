.PHONY: setup data dev check test e2e bench reproduce up down

setup: ## install the Python and web dependencies (add GPU=1 for CUDA)
	uv sync --extra $(if $(GPU),gpu,cpu) --extra train --group notebooks
	cd web && pnpm install --frozen-lockfile && pnpm build

data: ## download and convert the recordings, then compute the features
	uv run --no-sync bearingsense data prepare
	uv run --no-sync bearingsense features build

dev: ## API on port 8380
	uv run --no-sync bearingsense serve

check: ## format, lint, types, security and repository rules
	uv run --no-sync ruff format --check .
	uv run --no-sync ruff check .
	uv run --no-sync mypy
	uv run --no-sync bandit -q -c pyproject.toml -r src
	uv run --no-sync python scripts/check_copy.py
	uv run --no-sync python scripts/check_no_emoji.py
	uv run --no-sync python scripts/check_tracked.py
	cd web && pnpm format && pnpm lint && pnpm typecheck

test: ## unit and integration tests with coverage
	uv run --no-sync pytest -n 4 --cov --cov-report term
	cd web && pnpm test

e2e: ## journeys in a real browser
	cd web && pnpm exec playwright install chromium && pnpm e2e && pnpm build-storybook && pnpm test:stories

bench: ## time features, models, the API and the replay
	uv run --no-sync bearingsense bench

reproduce: data ## every number in the README
	uv run --no-sync bearingsense select
	uv run --no-sync bearingsense evaluate

up: ## the whole application in Docker
	docker compose up --build

down:
	docker compose down
