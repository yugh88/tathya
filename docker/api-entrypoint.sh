#!/bin/sh
# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# First start: build the Tonbo reference run from the public filings (about 30 s), then serve the API.
set -eu
cd /app
# Session-signing key: yours if you pass TATHYA_JWT_SECRET, otherwise a fresh random one each start (never stored).
if [ -z "${TATHYA_JWT_SECRET:-}" ]; then
  TATHYA_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  export TATHYA_JWT_SECRET
fi
if [ ! -f var/runs/latest.json ]; then
  echo "TATHYA: first start, building the Tonbo reference run from inputs/public ..."
  python -m tathya.cli ingest
  python -m tathya.cli outputs
fi
exec uvicorn tathya.api.app:app --host 0.0.0.0 --port 8000
