#!/usr/bin/env bash
# Bootstrap + run Knowledge Cloud: Postgres -> migrations -> worker -> API server.
# Idempotent: safe to run repeatedly.
set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PGDATA="${PGDATA:-/agent/workspace/.pgdata}"
PGPORT="${KC_PGPORT:-5433}"
PGSOCK="${KC_PGHOST:-/tmp}"
DBNAME="${KC_PGDATABASE:-knowledge_cloud}"
DBUSER="${KC_PGUSER:-agent}"
APP_PORT="${KC_PORT:-8080}"
APP_HOST="${KC_HOST:-127.0.0.1}"

cd "$APP_DIR"

log() { printf '\033[36m[kc]\033[0m %s\n' "$*"; }

# --- 1. PostgreSQL --------------------------------------------------------
if [ ! -d "$PGDATA/base" ]; then
  log "initialising Postgres cluster at $PGDATA"
  initdb -D "$PGDATA" -U "$DBUSER" --auth=trust >/dev/null
fi

if ! pg_ctl -D "$PGDATA" status >/dev/null 2>&1; then
  log "starting Postgres on port $PGPORT"
  pg_ctl -D "$PGDATA" -o "-p $PGPORT -k $PGSOCK" -l /tmp/pg.log start >/dev/null
  sleep 3
else
  log "Postgres already running"
fi

if ! psql -h "$PGSOCK" -p "$PGPORT" -U "$DBUSER" -d postgres -tAc \
     "SELECT 1 FROM pg_database WHERE datname='$DBNAME'" | grep -q 1; then
  log "creating database $DBNAME"
  psql -h "$PGSOCK" -p "$PGPORT" -U "$DBUSER" -d postgres -c "CREATE DATABASE $DBNAME" >/dev/null
fi

# --- 2. Schema + extension ------------------------------------------------
log "applying schema (tables, pgvector, HNSW index)"
python3 -c "import sys; sys.path.insert(0,'.'); from app.db.session import init_db; init_db()" || exit 1

# --- 3. Stop previous processes ------------------------------------------
for pat in "uvicorn app.main" "app.workers.processor"; do
  pids=$(pgrep -f "$pat" || true)
  if [ -n "$pids" ]; then
    log "stopping existing: $pat"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
  fi
done
sleep 2

# --- 4. Worker ------------------------------------------------------------
log "starting background worker"
setsid nohup python3 -m app.workers.processor > /tmp/kc_worker.log 2>&1 < /dev/null &

# --- 5. API server --------------------------------------------------------
log "starting API server on http://$APP_HOST:$APP_PORT"
setsid nohup python3 -m uvicorn app.main:app \
  --host "$APP_HOST" --port "$APP_PORT" --log-level info \
  > /tmp/kc_server.log 2>&1 < /dev/null &

# --- 6. Wait for health --------------------------------------------------
for i in $(seq 1 40); do
  sleep 2
  if curl -sf --max-time 5 "http://$APP_HOST:$APP_PORT/api/health" >/dev/null 2>&1; then
    log "healthy after ${i} checks"
    curl -s "http://$APP_HOST:$APP_PORT/api/health"; echo
    log "dashboard:  http://$APP_HOST:$APP_PORT/"
    log "API docs:   http://$APP_HOST:$APP_PORT/api/docs"
    exit 0
  fi
done

log "server did not become healthy; last log lines:"
tail -25 /tmp/kc_server.log
exit 1
