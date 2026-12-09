#!/bin/bash
# HYDRA Pocket supervisor, run inside the PRoot Debian container by the
# Termux runit service. Order: PostgreSQL (must be up) -> uvicorn -> nginx;
# exits when either long-running process dies so runit restarts the service.
set -euo pipefail

# --------------------------------------------------------------------------
# Paths and knobs.
# --------------------------------------------------------------------------
ENV_FILE="${HYDRA_ENV_FILE:-/run/hydra-secrets/pocket.env}"
HYDRA_ROOT="${HYDRA_ROOT:-/opt/hydra}"
VENV="${HYDRA_VENV:-/opt/hydra-venv}"
LOG_DIR="${HYDRA_LOG_DIR:-/run/hydra-secrets/logs}"
TERMUX_PREFIX="${TERMUX_PREFIX:-/data/data/com.termux/files/usr}"
TERMUX_HOME="${TERMUX_HOME:-/data/data/com.termux/files/home}"
PGDATA="${PGDATA:-$TERMUX_HOME/.hydra/pgdata}"
PGLOG="${PGLOG:-$TERMUX_HOME/.hydra/postgres.log}"
PG_CTL="$TERMUX_PREFIX/bin/pg_ctl"
PG_ISREADY="$TERMUX_PREFIX/bin/pg_isready"
API_HOST="127.0.0.1"
API_PORT="8000"

log() { printf '[start] %s\n' "$*"; }
fail() {
    printf '[start] ERROR: %s\n' "$*" >&2
    # runit restarts us immediately; a short pause avoids a hot loop when the
    # failure is a permanent configuration problem.
    sleep "${HYDRA_FAIL_SLEEP:-10}"
    exit 1
}
trap 'printf "[start] failed at line %s\n" "$LINENO" >&2' ERR

# --------------------------------------------------------------------------
# Environment. Secrets come from the read-only bind of the env file created
# by the runit service; only pocket.env and the logs directory are visible in
# the container. Nothing is stored inside the container image.
# --------------------------------------------------------------------------
[ -r "$ENV_FILE" ] || fail "env file not readable: $ENV_FILE"
mkdir -p "$LOG_DIR"
# AC4: service-side start marker. measure.sh compares it with ready.stamp.
date +%s >"$LOG_DIR/start.stamp"
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

: "${DATABASE_URL:?DATABASE_URL is required}"
: "${HYDRA_ADMIN_PASSWORD:?HYDRA_ADMIN_PASSWORD is required on an empty database}"
: "${HYDRA_PROXY_TOKEN:?HYDRA_PROXY_TOKEN is required for nginx trust}"
: "${HYDRA_EXECUTION:=direct}"
export HYDRA_EXECUTION
: "${HYDRA_EMBED_ENABLED:=false}"
export HYDRA_EMBED_ENABLED
: "${HYDRA_REGISTRY:=$HYDRA_ROOT/registry/providers.yaml}"
export HYDRA_REGISTRY

# --------------------------------------------------------------------------
# 1. PostgreSQL on 127.0.0.1:5432.
#
# PostgreSQL is the native Termux build (Bionic); the container only speaks
# TCP to it. The runit service starts it before entering PRoot because the
# server refuses to run as root and PRoot reports uid 0. If that launch did
# not happen, try pg_ctl here only when we are not (fake) root; otherwise
# stop with a clear message instead of starting the API against no database.
# --------------------------------------------------------------------------
postgres_ready() {
    if [ -x "$PG_ISREADY" ] && "$PG_ISREADY" -h 127.0.0.1 -p 5432 -q >/dev/null 2>&1; then
        return 0
    fi
    (exec 3<>/dev/tcp/127.0.0.1/5432) >/dev/null 2>&1
}

if ! postgres_ready; then
    if [ "$(id -u)" -ne 0 ] && [ -x "$PG_CTL" ] && [ -d "$PGDATA" ]; then
        log "PostgreSQL is not running; starting it from $PGDATA"
        "$PG_CTL" -D "$PGDATA" -l "$PGLOG" -o "-k $TERMUX_PREFIX/tmp" start
    else
        fail "PostgreSQL is not reachable on 127.0.0.1:5432.
  It is started by the Termux runit service (native build). Starting it here
  is not possible: PostgreSQL refuses to run as root and PRoot reports uid 0.
  Check: pg_ctl -D $PGDATA -l $PGLOG start, or review the runit service log."
    fi
fi

log "waiting for PostgreSQL"
for _ in $(seq 1 60); do
    if postgres_ready; then
        break
    fi
    sleep 1
done
postgres_ready || fail "PostgreSQL did not become ready within 60 s"

# --------------------------------------------------------------------------
# 1b. Clear leftovers from a crashed run.
#
# PRoot is not a PID namespace, so a killed service can leave uvicorn and nginx
# running in the container. They keep 8000/8443 bound and make every restart
# fail with "Address already in use". Only HYDRA's own processes match these
# patterns, and they are never started before this point.
# --------------------------------------------------------------------------
stop_stale() {
    # pkill -f hangs inside PRoot (the helper itself ends up stopped), so walk
    # /proc and signal the PIDs directly. /proc here is the real one bound by
    # proot-distro.
    local pid cmd pids=""
    for pid in /proc/[0-9]*; do
        pid="${pid#/proc/}"
        cmd="$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)" || continue
        case "$cmd" in
            *uvicorn*app.main:app*|*nginx:\ *) pids="$pids $pid" ;;
        esac
    done
    if [ -n "$pids" ]; then
        log "clearing stale processes:$pids"
        # shellcheck disable=SC2086
        kill -9 $pids 2>/dev/null || true
        sleep 2
    fi
    for pid in /proc/[0-9]*; do
        pid="${pid#/proc/}"
        cmd="$(tr '\0' ' ' <"/proc/$pid/cmdline" 2>/dev/null)" || continue
        case "$cmd" in
            *uvicorn*app.main:app*|*nginx:\ *)
                fail "a stale process survived cleanup: $pid $cmd" ;;
        esac
    done
    return 0
}
stop_stale

ACTIVE_PID=""
API_PID=""
NGINX_PID=""
READY_WATCH_PID=""
cleanup() {
    set +e
    log "stopping child processes"
    for pid in "$API_PID" "$NGINX_PID" "$READY_WATCH_PID"; do
        if [ -n "$pid" ]; then
            kill "$pid" 2>/dev/null
        fi
    done
    wait 2>/dev/null
}
# Install the trap before starting any child so an early nginx -t failure
# cannot leave the API running.
trap cleanup EXIT INT TERM

# --------------------------------------------------------------------------
# 2. API (uvicorn). Binds loopback only; nginx is the sole LAN entry point.
# --------------------------------------------------------------------------
[ -x "$VENV/bin/uvicorn" ] || fail "uvicorn not found in $VENV; run pocket/install.sh"
[ -d "$HYDRA_ROOT/api" ] || fail "API sources not found at $HYDRA_ROOT/api"

log "starting uvicorn on $API_HOST:$API_PORT"
(
    cd "$HYDRA_ROOT/api"
    export PYTHONUNBUFFERED=1
    exec "$VENV/bin/uvicorn" app.main:app \
        --host "$API_HOST" \
        --port "$API_PORT" \
        --proxy-headers \
        --log-level info
) >>"$LOG_DIR/api.log" 2>&1 &
API_PID=$!

# --------------------------------------------------------------------------
# 3. nginx on 8443 (TLS, self-signed). Fails fast on an invalid config.
# --------------------------------------------------------------------------
command -v nginx >/dev/null 2>&1 || fail "nginx not installed; run pocket/install.sh"
nginx -t >>"$LOG_DIR/nginx.log" 2>&1 || fail "nginx -t failed; see $LOG_DIR/nginx.log"

log "starting nginx on 0.0.0.0:8443"
nginx -g 'daemon off;' >>"$LOG_DIR/nginx.log" 2>&1 &
NGINX_PID=$!

# AC4: write ready.stamp once /healthz answers 200 through nginx. It runs in
# the background so a slow API does not delay nginx supervision.
if command -v curl >/dev/null 2>&1; then
    (
        for _ in $(seq 1 180); do
            if curl -ksf --max-time 2 -o /dev/null "https://127.0.0.1:8443/healthz"; then
                date +%s >"$LOG_DIR/ready.stamp"
                break
            fi
            sleep 1
        done
    ) &
    READY_WATCH_PID=$!
else
    log "curl not found in the container; ready.stamp will not be written"
fi

# --------------------------------------------------------------------------
# 4. Supervise: when either process exits, stop the other and exit non-zero.
# --------------------------------------------------------------------------
log "running: api pid=$API_PID nginx pid=$NGINX_PID"
set +e
wait -n "$API_PID" "$NGINX_PID"
STATUS=$?
set -e
log "a child process exited with status $STATUS; shutting the service down"
exit 1
