# Lightweight Python 3.12 image (NO Node.js, NO local Whisper models)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install CPU-only PyTorch first (keeps cached layer intact on code changes)
COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt

# Create a non-root user and Hugging Face cache dir (owned by appuser so a
# mounted named volume inherits writable permissions on first creation).
# HF_HUB_DISABLE_XET=1 avoids stalled xet-read-token transfers on cold starts.
ENV HF_HOME=/home/appuser/.cache/huggingface \
    HF_HUB_DISABLE_XET=1
RUN useradd --create-home --shell /bin/sh appuser \
    && mkdir -p /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /home/appuser

# Copy application code, static frontend (3 files), and policy docs
COPY --chown=appuser:appuser app/ ./app/
COPY --chown=appuser:appuser documents/ ./documents/

USER appuser

EXPOSE 8000

# Ingest policies idempotently into Qdrant, then start FastAPI server
CMD ["sh", "-c", "python -m app.rag.ingestion && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
