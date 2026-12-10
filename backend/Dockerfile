FROM python:3.11-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock && useradd --create-home appuser \
    && mkdir -p /app/storage/products /app/storage/documents && chown -R appuser:appuser /app/storage

FROM base AS api
COPY --chown=appuser:appuser . .
USER appuser
EXPOSE 8000
CMD ["sh", "-c", "python -m app.db.schema && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]

FROM base AS document-worker
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara tesseract-ocr-osd \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
ENV OMP_THREAD_LIMIT=1
COPY --chown=appuser:appuser . .
USER appuser
CMD ["python", "-m", "app.modules.documents.worker"]
