# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# API image: FastAPI + the deterministic pipeline. On first start it rebuilds the Tonbo reference run from the public
# filings in inputs/public (same as `make ingest outputs` and the AWS host). Build context: the repository root.
FROM python:3.12-slim
ARG COMMIT=unknown
LABEL org.opencontainers.image.title="TATHYA API" \
      org.opencontainers.image.description="Cited, computed, compliant IPO appraisal drafts (decision support only)" \
      org.opencontainers.image.authors="Yugh Juneja" \
      org.opencontainers.image.vendor="Yugh Juneja" \
      org.opencontainers.image.source="https://github.com/yugh88/tathya" \
      org.opencontainers.image.licenses="LicenseRef-TATHYA-Proprietary" \
      org.opencontainers.image.revision="${COMMIT}" \
      com.tathya.copyright="Copyright (c) 2026 Yugh Juneja. All rights reserved. See LICENSE and NOTICE."
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN useradd --system --create-home --uid 10001 tathya
WORKDIR /app
COPY backend/requirements.lock backend/requirements.lock
RUN pip install -r backend/requirements.lock
COPY . .
RUN pip install --no-deps -e backend && mkdir -p /app/var && chown -R tathya:tathya /app/var
USER tathya
ENV TATHYA_PUBLIC_DEMO=1 TATHYA_LLM_PROVIDER=none TATHYA_ENV_LABEL="Docker (local)" TATHYA_COMMIT=${COMMIT} \
    TATHYA_CORS=http://localhost:3000 PYTHONPATH=/app/backend
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=120s --retries=5 \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)" || exit 1
ENTRYPOINT ["sh", "/app/docker/api-entrypoint.sh"]
