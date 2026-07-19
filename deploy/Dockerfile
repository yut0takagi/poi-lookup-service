# POI Lookup Service — Cloud Run friendly image.
# Runs the app from source (WORKDIR /app) so data/ and static/ resolve via
# Path(__file__).parent.parent, matching local dev.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

# Install dependencies first for better layer caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Application source and runtime data.
COPY app ./app
COPY data ./data
COPY static ./static

# Drop privileges.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/exports \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

# Cloud Run injects $PORT; default 8080 for local `docker run`.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 2"]
