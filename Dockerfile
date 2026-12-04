FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TESSERACT_CMD=/usr/bin/tesseract \
    OMP_THREAD_LIMIT=1 \
    APP_DATA_DIR=/tmp/screenshot-action-inbox \
    FRONTEND_DIR=/app/frontend-dist \
    PORT=10000
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/samples ./samples
COPY backend/start.py ./start.py
COPY --from=frontend /frontend/dist ./frontend-dist
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 10000
CMD ["python", "start.py"]
