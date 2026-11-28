#!/data/data/com.termux/files/usr/bin/bash
# HYDRA Pocket health check, run inside Termux.
# Checks: PostgreSQL readiness, /healthz through nginx, nginx config, schema
# table count. Exits non-zero if any check fails.
set -euo pipefail

# --------------------------------------------------------------------------
# Paths and knobs.
# --------------------------------------------------------------------------
TERMUX_PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
TERMUX_HOME="${HOME:-/data/data/com.termux/files/home}"
ENV_FILE="${HYDRA_ENV_FILE:-$TERMUX_HOME/.hydra/pocket.env}"
PROOT_NAME="${PROOT_NAME:-hydra}"
HTTPS_URL="${HYDRA_HTTPS_URL:-https://127.0.0.1:8443}"
SCHEMA_FILE="$TERMUX_HOME/hydra/api/app/schema.sql"
if [ -n "${HYDRA_EXPECTED_TABLES:-}" ]; then
    EXPECTED_TABLES="$HYDRA_EXPECTED_TABLES"
elif [ -r "$SCHEMA_FILE" ]; then
    EXPECTED_TABLES="$(grep -c 'CREATE TABLE' "$SCHEMA_FILE" || true)"
else
    EXPECTED_TABLES=30
fi
PG_ISREADY="$TERMUX_PREFIX/bin/pg_isready"

FAILED=0
TMP_DIR="$(mktemp -d "${TMPDIR:-$TERMUX_PREFIX/tmp}/hydra-health.XXXXXX")"
trap 'rm -rf "$TMP_DIR"' EXIT

pass() { printf '[ok]   %s\n' "$*"; }
bail() { printf '[FAIL] %s\n' "$*"; FAILED=1; }

[ -r "$ENV_FILE" ] || { echo "[FAIL] env file not readable: $ENV_FILE"; exit 1; }
# shellcheck disable=SC1090
set -a
. "$ENV_FILE"
set +a

# 1. PostgreSQL accepts connections on loopback.
if "$PG_ISREADY" -h 127.0.0.1 -p 5432 -q >/dev/null 2>&1; then
    pass "PostgreSQL accepts connections on 127.0.0.1:5432"
else
    bail "PostgreSQL is not accepting connections on 127.0.0.1:5432"
fi

# 2. /healthz through nginx (TLS with the self-signed certificate).
HTTP_CODE="$(curl -ks --max-time 5 -o "$TMP_DIR/healthz" -w '%{http_code}' "$HTTPS_URL/healthz" || true)"
if [ "$HTTP_CODE" = "200" ]; then
    pass "/healthz returns 200 via $HTTPS_URL"
else
    bail "/healthz returned '$HTTP_CODE' via $HTTPS_URL"
fi

# 3. nginx configuration parses inside the container.
if proot-distro login "$PROOT_NAME" -- nginx -t >"$TMP_DIR/nginx-t.log" 2>&1; then
    pass "nginx -t succeeds inside '$PROOT_NAME'"
else
    bail "nginx -t failed inside '$PROOT_NAME' (see output below)"
    sed 's/^/       /' "$TMP_DIR/nginx-t.log"
fi

# 4. Schema is present: table count in the public schema.
if TABLES="$(psql -w -h 127.0.0.1 -p 5432 -U hydra -d hydra -tAc \
        "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'" 2>"$TMP_DIR/psql.log")"; then
    TABLES="$(printf '%s' "$TABLES" | tr -d '[:space:]')"
    if [ "$TABLES" = "$EXPECTED_TABLES" ]; then
        pass "schema version: $TABLES/$EXPECTED_TABLES tables in public schema"
    else
        bail "schema tables: $TABLES (expected $EXPECTED_TABLES); run pocket/schema-check.sh"
    fi
else
    bail "cannot query the schema (psql failed; see below)"
    sed 's/^/       /' "$TMP_DIR/psql.log"
fi

if [ "$FAILED" -ne 0 ]; then
    echo "health check: FAILED"
    exit 1
fi
echo "health check: OK"
