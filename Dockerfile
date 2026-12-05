# One container serves the whole demo: FastAPI for /api/* and the static UI for everything else.

# 1) Build the frontend as static files. Empty API URL = same origin as the backend.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY deploy/next.config.export.ts ./next.config.ts
ENV STATIC_EXPORT=1 NEXT_PUBLIC_API_URL="" NEXT_TELEMETRY_DISABLED=1
RUN npm run build

# 2) Python backend + the built UI.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    STATIC_DIR=/app/static DB_PATH=/tmp/mission_control.db
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/out /app/static
# Render (and most hosts) pass the port in $PORT.
CMD ["sh", "-c", "uvicorn app.hosted:app --host 0.0.0.0 --port ${PORT:-8000}"]
