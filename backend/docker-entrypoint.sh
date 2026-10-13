#!/bin/sh
set -e

# Apply database migrations before serving (never create_all).
alembic upgrade head

# Only nginx (on the private compose network) talks to the backend. nginx overwrites
# X-Forwarded-For with the one client address it trusts (see the frontend's nginx template),
# so trusting it here gives the real client IP to the rate limiters.
exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --proxy-headers \
    --forwarded-allow-ips "*" \
    "$@"
