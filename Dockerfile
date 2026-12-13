FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CITYCARE_DATABASE_PATH=/var/lib/citycare/citycare.sqlite3
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt \
    && groupadd --system citycare \
    && useradd --system --gid citycare citycare \
    && install -d -o citycare -g citycare /var/lib/citycare
COPY backend/ backend/
COPY prompts/ prompts/
COPY data/routing_rules.csv data/routing_rules.csv
COPY data/demo/workflow_qa.sqlite3 data/demo/workflow_qa.sqlite3
COPY evaluation/evaluation_manifest.csv evaluation/model_connection_checks.csv evaluation/
COPY evaluation/operations/ evaluation/operations/
COPY --from=frontend /build/dist frontend/dist
USER citycare
EXPOSE 8000
VOLUME /var/lib/citycare
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2).close()"]
CMD ["uvicorn", "backend.serve:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
