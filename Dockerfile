FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AIHH_HOST=0.0.0.0 \
    AIHH_PORT=8787 \
    AIHH_DATA_DIR=/data \
    AIHH_OCR_LANGUAGES=rus+eng

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-rus \
        poppler-utils \
        libheif-examples \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN pip install --no-cache-dir "fastapi>=0.110" "psycopg[binary]>=3.1" "pypdf>=5.0" "python-multipart>=0.0.9" "uvicorn>=0.29"

COPY backend ./backend
COPY frontend ./frontend
COPY scripts ./scripts
COPY samples ./samples
COPY docs ./docs
COPY migrations ./migrations
COPY README.md pyproject.toml ./

RUN mkdir -p /data

EXPOSE 8787
VOLUME ["/data"]

CMD ["uvicorn", "backend.health_helper.api:app", "--host", "0.0.0.0", "--port", "8787"]
