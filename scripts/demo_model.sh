#!/usr/bin/env bash
# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# `make demo-model`: the reviewer app with the fine-tuned model ON, on this Mac (Apple Silicon), for a live demo.
#   model  mlx_lm.server, fused MLX 4-bit weights   127.0.0.1:$MODEL_PORT  (loopback only; nothing leaves the machine)
#   api    TATHYA API, TATHYA_LLM_PROVIDER=local     127.0.0.1:$API_PORT
#   web    Next.js dev server, one-click demo roles  http://localhost:$WEB_PORT
# Its own data folder (build/demo_model/var, an APFS clone of var/ on first start), so corrections and approvals made
# in the demo never touch var/ or an API already running on :8000. RESET=1 re-clones it. Ctrl-C stops all three.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
MODEL_PORT=${MODEL_PORT:-8081}; API_PORT=${API_PORT:-18000}; WEB_PORT=${WEB_PORT:-13000}
DEMO=$ROOT/build/demo_model; DVAR=$DEMO/var; LOGS=$DEMO/logs
FUSED=$ROOT/models/tathya-qwen2.5-7b-au-mlx

for p in "$MODEL_PORT" "$API_PORT" "$WEB_PORT"; do
  if lsof -nP -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "port $p is in use; pick others, e.g. MODEL_PORT=8091 API_PORT=18100 WEB_PORT=13100 make demo-model" >&2; exit 1
  fi
done
[ -f "$FUSED/model.safetensors" ] || { echo "missing $FUSED (make export-models)" >&2; exit 1; }
[ -f "$ROOT/var/runs/latest.json" ] || { echo "no reference run in var/ (make ingest && make outputs)" >&2; exit 1; }

if [ "${RESET:-0}" = 1 ]; then rm -rf "$DVAR"; fi
mkdir -p "$LOGS"
if [ ! -d "$DVAR" ]; then
  echo "TATHYA demo: cloning var/ into build/demo_model/var (APFS clone, no extra disk) ..."
  mkdir -p "$DVAR"
  for d in "$ROOT"/var/*; do
    case "$(basename "$d")" in silver|train|first_runs|llm_cache*|m365-schemas) continue ;; esac
    cp -cR "$d" "$DVAR/"
  done
fi

PIDS=()
stop() { trap - INT TERM EXIT; echo; echo "TATHYA demo: stopping"; for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null || true; done; wait 2>/dev/null || true; }
trap stop INT TERM EXIT

wait_for() { # url, seconds, name
  for _ in $(seq 1 "$2"); do curl -fsS -o /dev/null "$1" 2>/dev/null && return 0; sleep 1; done
  echo "$3 did not come up; see $LOGS" >&2; return 1
}

echo "TATHYA demo: starting the fine-tuned model on 127.0.0.1:$MODEL_PORT ..."
finetune/.venv/bin/python -m mlx_lm server --model "$FUSED" --host 127.0.0.1 --port "$MODEL_PORT" >"$LOGS/model.log" 2>&1 &
PIDS+=($!)
wait_for "http://127.0.0.1:$MODEL_PORT/v1/models" 180 "model server"
# first request loads the weights; do it now, not in front of the panel
curl -fsS -m 300 "http://127.0.0.1:$MODEL_PORT/v1/chat/completions" -H 'Content-Type: application/json' \
  -d '{"model":"default_model","max_tokens":4,"messages":[{"role":"user","content":"ok"}]}' >/dev/null

echo "TATHYA demo: starting the API on 127.0.0.1:$API_PORT (model ON) ..."
(
  cd backend
  TATHYA_VAR=$DVAR TATHYA_PUBLIC_DEMO=1 TATHYA_LLM_PROVIDER=local \
  TATHYA_LOCAL_URL="http://127.0.0.1:$MODEL_PORT/v1" TATHYA_LOCAL_REQUEST_MODEL=default_model \
  TATHYA_ENV_LABEL="Local · fine-tuned model on" TATHYA_CORS="http://localhost:$WEB_PORT" \
  TATHYA_JWT_SECRET="${TATHYA_JWT_SECRET:-$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')}" \
  exec .venv/bin/uvicorn tathya.api.app:app --host 127.0.0.1 --port "$API_PORT"
) >"$LOGS/api.log" 2>&1 &
PIDS+=($!)
wait_for "http://127.0.0.1:$API_PORT/api/health" 90 "API"

echo "TATHYA demo: starting the web app on localhost:$WEB_PORT ..."
(
  cd frontend
  NEXT_PUBLIC_API_URL="http://localhost:$API_PORT" NEXT_PUBLIC_DEMO_MODE=1 NEXT_TELEMETRY_DISABLED=1 \
  exec npx next dev -p "$WEB_PORT"
) >"$LOGS/web.log" 2>&1 &
PIDS+=($!)
wait_for "http://localhost:$WEB_PORT/login" 120 "web app"
for r in / /login /health; do curl -fsS -o /dev/null -m 120 "http://localhost:$WEB_PORT$r" || true; done # compile now

echo
echo "  TATHYA with the fine-tuned model is ready:  http://localhost:$WEB_PORT"
echo "  Sign in as a demo role, open a deal, then Ask TATHYA. Logs: build/demo_model/logs. Ctrl-C stops all."
wait
