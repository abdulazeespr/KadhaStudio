# One file, two targets: `api` (no FFmpeg, Node or Chrome, RND-2) and `worker` (all three).
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY assets ./assets
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev
RUN useradd --system --uid 10001 kadha && mkdir -p /app/.data && chown kadha /app/.data
USER kadha

FROM base AS api
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn kadha_studio.api.main:create_app --factory --host 0.0.0.0 --port 8000"]

# Remotion project (ADR 0004): bundled once and Chrome Headless Shell fetched at build time,
# never per job. `renderer-src` is an extra build context (apps/renderer) given by Compose.
FROM node:24-trixie-slim AS renderer
WORKDIR /app/renderer
COPY --from=renderer-src package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY --from=renderer-src . .
RUN npm run bundle && npx remotion browser ensure

FROM base AS worker
USER root
# FFmpeg, plus the shared libraries Chrome Headless Shell needs on Debian 13.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg libstdc++6 \
        libnss3 libnspr4 libdbus-1-3 libatk1.0-0t64 libatk-bridge2.0-0t64 libcups2t64 \
        libgbm1 libasound2t64 libxrandr2 libxkbcommon0 libxfixes3 libxcomposite1 \
        libxdamage1 libpango-1.0-0 libcairo2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=renderer /usr/local/bin/node /usr/local/bin/node
COPY --from=renderer --chown=kadha /app/renderer /app/renderer
ENV REMOTION_BUNDLE_DIR=/app/renderer/build
USER kadha
EXPOSE 8001
HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8001/health').status==200 else 1)"
CMD ["uvicorn", "kadha_studio.worker.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
