# Pose models: downloaded and checksum-verified at build time, never at runtime.
FROM python:3.12-slim AS models
COPY scripts/fetch_models.py /fetch_models.py
RUN python /fetch_models.py /models

FROM python:3.12-slim

# Lets a host's image clean-up spare Flex versions kept for a rollback (scripts/deploy.ps1
# keeps the last three).
LABEL flex.rollback="keep"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATA_DIR=/data \
    MODELS_DIR=/app/models \
    ORT_DISABLE_TELEMETRY=1 \
    MALLOC_ARENA_MAX=2
# MALLOC_ARENA_MAX: background tasks run on many pool threads, and glibc gave each its own
# heap that kept the large freed image and tensor buffers (see _session in app/pose/rtmpose.py).

RUN useradd --system --uid 10001 --home-dir /app flex \
    && mkdir -p /data \
    && chown flex:flex /data

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --from=models /models /app/models
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
# A Windows checkout can leave CRLF line ends, which make the script unrunnable.
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh

USER flex
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"

ENTRYPOINT ["docker-entrypoint.sh"]
