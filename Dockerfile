# One container: FastAPI serves the API and the built page.
FROM node:26-slim AS page
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY config /app/config
COPY frontend ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never APP_ROOT=/app DATA_DIR=/data \
    SPLIT_WORKERS=2
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend ./backend
RUN uv sync --locked --no-dev
COPY config ./config
COPY data ./data
COPY scripts ./scripts
COPY --from=page /app/frontend/dist ./frontend/dist
# Runs as root: Railway mounts the volume at /data as root.
CMD ["sh", "-c", "exec .venv/bin/uvicorn reviewer_zero.api.main:app --host 0.0.0.0 --port ${PORT:-8080} --no-access-log --no-server-header"]
