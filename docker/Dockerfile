# =============================================================================
# Enterprise Knowledge Chatbot - Production Dockerfile
# =============================================================================
# Multi-stage build optimized for:
# - Security: non-root runtime user
# - Image size: separate build and runtime stages
# - Cache efficiency: dependency layer caching
# - Signal handling: exec-form uvicorn command
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Builder - install Python dependencies into a virtual environment
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# -----------------------------------------------------------------------------
# Stage 2: Production - minimal runtime image
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS production

LABEL maintainer="Enterprise Knowledge Team"
LABEL description="Enterprise Knowledge Chatbot API"
LABEL version="2.0.0"

WORKDIR /app

# libgomp1 is required by numpy/scipy/sentence-transformers.
# curl is used by Docker health checks.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid appuser --shell /bin/bash --create-home appuser

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV ENVIRONMENT=production
ENV DEBUG=false
ENV HOST=0.0.0.0
ENV PORT=8000

COPY --chown=appuser:appuser app/ ./app/
COPY --chown=appuser:appuser pyproject.toml .

RUN mkdir -p data credentials downloads logs chroma_db && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s \
            --timeout=10s \
            --start-period=15s \
            --retries=3 \
            CMD curl -f http://localhost:8000/api/v1/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
