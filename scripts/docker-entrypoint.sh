#!/usr/bin/env bash
set -euo pipefail

# Only run migrations for known application commands
if [ "$1" = 'api' ] || [ "$1" = 'worker' ]; then
    echo "Initializing database schema and extensions..."
    # We loop to wait for PostgreSQL to become ready
    for i in {1..30}; do
        if python3 -c "import sys; sys.path.insert(0,'.'); from app.db.session import init_db; init_db()"; then
            echo "Database initialized successfully."
            break
        fi
        echo "Waiting for database... ($i/30)"
        sleep 2
    done
fi

if [ "$1" = 'api' ]; then
    echo "Starting API server..."
    export KC_HOST="${KC_HOST:-0.0.0.0}"
    export KC_PORT="${KC_PORT:-8080}"
    exec python3 -m uvicorn app.main:app --host "$KC_HOST" --port "$KC_PORT" --log-level info
elif [ "$1" = 'worker' ]; then
    echo "Starting background worker..."
    exec python3 -m app.workers.processor
else
    exec "$@"
fi
