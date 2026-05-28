FROM node:20-alpine AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY --from=frontend /build/dist /app/frontend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    MCP_TRANSPORT=streamable-http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8765 \
    QDRANT_URL=http://qdrant:6333 \
    RAW_STORE_DIR=/app/archive/raw \
    ATTACHMENTS_DIR=/app/archive/attachments \
    FASTEMBED_CACHE_PATH=/cache/fastembed

EXPOSE 8765

CMD ["python", "-m", "noteboker"]
