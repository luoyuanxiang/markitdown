# Build context is the repository root:
#   docker build -f packages/markitdown-web/Dockerfile -t markitdown-web:latest .

FROM node:22-alpine AS frontend
WORKDIR /build
COPY packages/markitdown-web/web/package.json packages/markitdown-web/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY packages/markitdown-web/web/ ./
RUN npm run build

FROM python:3.13-slim-trixie AS runtime
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    MDW_STATIC_DIR=/app/static \
    EXIFTOOL_PATH=/usr/bin/exiftool \
    FFMPEG_PATH=/usr/bin/ffmpeg \
    ORT_DISABLE_TELEMETRY=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libimage-exiftool-perl \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    libharfbuzz-subset0 \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY packages/markitdown /app/packages/markitdown
COPY packages/markitdown-ocr /app/packages/markitdown-ocr
COPY packages/markitdown-web/pyproject.toml /app/packages/markitdown-web/pyproject.toml
COPY packages/markitdown-web/src /app/packages/markitdown-web/src

RUN pip --no-cache-dir install \
    "/app/packages/markitdown[all]" \
    "/app/packages/markitdown-ocr[llm]" \
    /app/packages/markitdown-web

COPY --from=frontend /build/dist /app/static

USER nobody:nogroup
EXPOSE 8080
CMD ["uvicorn", "markitdown_web.main:app", "--host", "0.0.0.0", "--port", "8080"]
