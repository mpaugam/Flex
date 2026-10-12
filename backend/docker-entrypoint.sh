#!/bin/sh
set -e

# Apply database migrations before serving (never create_all).
alembic upgrade head

# Only nginx (on the private compose network) talks to the backend, so trusting its
# X-Forwarded-* headers is safe and gives the real client IP to the login rate limiter.
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --proxy-headers \
    --forwarded-allow-ips "*" \
    "$@"
