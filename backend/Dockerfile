FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app/backend

# Install runtime dependencies only.
COPY backend/requirements.txt ./requirements.txt

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application source and the required model artifact.
COPY backend/app ./app
COPY models/isolation_forest.joblib /app/models/isolation_forest.joblib

# Persistent runtime data directory.
RUN mkdir -p /app/data \
    && useradd --system --uid 10001 --create-home appuser \
    && chown -R appuser:appuser /app

ENV BROODERWATCH_ENVIRONMENT=production \
    BROODERWATCH_LOG_LEVEL=INFO \
    BROODERWATCH_STORAGE_ROOT=/app/data \
    BROODERWATCH_MODEL_ARTIFACT_PATH=/app/models/isolation_forest.joblib

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
