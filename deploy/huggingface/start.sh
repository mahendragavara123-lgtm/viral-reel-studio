#!/bin/sh
# One container, three processes: Redis (queue), the render worker (auto-restarted), and the API (foreground).
set -e
mkdir -p "$STORAGE_DIR" "$WORK_DIR" /data/redis
redis-server --dir /data/redis --save "" --appendonly no --bind 127.0.0.1 --port 6379 &
redis_pid=$!
until redis-cli -h 127.0.0.1 ping >/dev/null 2>&1; do
  kill -0 "$redis_pid" 2>/dev/null || { echo "FATAL: redis-server failed to start" >&2; exit 1; }
  sleep 0.2
done
# make sure the Redis answering is the one we just started (not something else already on the port)
[ "$(redis-cli -h 127.0.0.1 info server | tr -d '\r' | sed -n 's/^process_id://p')" = "$redis_pid" ] \
  || { echo "FATAL: port 6379 is used by another process; our redis-server could not start" >&2; exit 1; }

alembic upgrade head

( while true; do python -m app.worker || echo "worker exited ($?), restarting in 3s"; sleep 3; done ) &

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" --proxy-headers --forwarded-allow-ips='*'
