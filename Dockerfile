# syntax=docker/dockerfile:1

FROM node:24.24.0-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS console
WORKDIR /web
RUN npm install --global pnpm@11.13.1
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

FROM base AS packages
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable

FROM packages AS training-packages
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable --extra cpu --extra train

FROM packages AS gpu-packages
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable --extra gpu --extra train

FROM packages AS test-packages
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-editable --extra cpu --extra train

# Everything the images share, without any build tool.
FROM base AS common
# Debian removes replaced versions, so a pinned one would stop building.
# hadolint ignore=DL3008
RUN apt-get update \
  && apt-get install --yes --no-install-recommends libgomp1 \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --create-home --uid 10001 bearing \
  && install --directory --owner bearing /work /work/data /work/artifacts
WORKDIR /work
ENV GIT_PYTHON_REFRESH=quiet PATH=/opt/venv/bin:$PATH BEARINGSENSE_DATA_DIR=/work/data BEARINGSENSE_ARTIFACTS_DIR=/work/artifacts
COPY configs ./configs

FROM common AS training
COPY --from=training-packages /opt/venv /opt/venv
USER 10001
CMD ["bearingsense", "--help"]

FROM common AS training-gpu
COPY --from=gpu-packages /opt/venv /opt/venv
USER 10001
CMD ["bearingsense", "--help"]

FROM common AS test
COPY --from=test-packages /opt/venv /opt/venv
COPY pyproject.toml README.md ./
COPY src ./src
COPY tests ./tests
COPY web/openapi.json ./web/openapi.json
USER 10001
CMD ["pytest", "-p", "no:cacheprovider"]

FROM common AS app
COPY --from=packages /opt/venv /opt/venv
COPY published ./published
COPY --from=console /web/dist ./web/dist
USER 10001
EXPOSE 8380
HEALTHCHECK --interval=5s --timeout=3s --start-period=30s --retries=12 \
  CMD ["python", "-c", "import urllib.request as r; r.urlopen('http://127.0.0.1:8380/api/health', timeout=2)"]
CMD ["bearingsense", "serve", "--host", "0.0.0.0"]
