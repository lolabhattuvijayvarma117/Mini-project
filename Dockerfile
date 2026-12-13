# Multi-stage production build: React SPA + FastAPI backend
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
COPY design_tokens.json ../design_tokens.json
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run scan-locales && npm run build

FROM python:3.12-slim
WORKDIR /app
RUN addgroup --system app && adduser --system --ingroup app appuser

COPY backend/requirements.txt ./backend/requirements.txt
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && pip install --no-cache-dir -r backend/requirements.txt \
    && apt-get purge -y --auto-remove gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/ ./backend/
COPY data/ ./data/
COPY scripts/build_places.py scripts/validate_passages.py scripts/build_index.py ./scripts/
RUN python scripts/build_places.py --output backend/data/places.sqlite \
    && python scripts/validate_passages.py \
    && HF_HUB_DISABLE_XET=1 python scripts/build_index.py \
    && rm -rf .cache/geonames /root/.cache/huggingface

COPY --from=frontend-build /app/frontend/dist ./frontend/dist
RUN chown -R appuser:app /app

USER appuser
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS:-127.0.0.1} --no-access-log"]
