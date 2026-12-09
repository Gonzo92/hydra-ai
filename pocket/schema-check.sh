#!/data/data/com.termux/files/usr/bin/bash
# Applies api/app/schema.sql to the native Termux PostgreSQL and records every
# error. Run inside Termux; psql from the Termux postgresql package is used.
#
# Primary pass uses -v ON_ERROR_STOP=1 (AC2). If it fails, a second diagnostic
# pass without ON_ERROR_STOP counts all semantic errors so the runbook has a
# complete list instead of only the first one.
set -euo pipefail

# --------------------------------------------------------------------------
# Paths and knobs.
# --------------------------------------------------------------------------
TERMUX_HOME="${HOME:-/data/data/com.termux/files/home}"
ENV_FILE="${HYDRA_ENV_FILE:-$TERMUX_HOME/.hydra/pocket.env}"
HYDRA_SRC="${HYDRA_SRC:-$TERMUX_HOME/hydra}"
SCHEMA_FILE="${HYDRA_SCHEMA_FILE:-$HYDRA_SRC/api/app/schema.sql}"
REPORT_DIR="${HYDRA_REPORT_DIR:-$TERMUX_HOME/.hydra/reports}"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$REPORT_DIR/schema-check-$STAMP.log"
DIAG_LOG="$REPORT_DIR/schema-check-$STAMP-all-errors.log"
SUMMARY="$REPORT_DIR/schema-check-$STAMP.summary.txt"

mkdir -p "$REPORT_DIR"
[ -r "$ENV_FILE" ] || { echo "ERROR: env file not readable: $ENV_FILE" >&2; exit 1; }
[ -r "$SCHEMA_FILE" ] || { echo "ERROR: schema not found: $SCHEMA_FILE" >&2; exit 1; }

# shellcheck disable=SC1090
set -a
. "$ENV_FILE"
set +a
: "${DATABASE_URL:?DATABASE_URL is required}"

count_errors() {
    # Matches both server-side "psql:file:line: ERROR: ..." and client-side
    # "psql: error: connection ... failed" lines. Case-insensitive.
    grep -cEi '(^|: )(error|fatal|panic):' "$1" 2>/dev/null || true
}

echo "[schema] primary pass with ON_ERROR_STOP=1"
set +e
psql -w -h 127.0.0.1 -p 5432 -U hydra -d hydra \
    -v ON_ERROR_STOP=1 -f "$SCHEMA_FILE" >"$LOG" 2>&1
PRIMARY_RC=$?
set -e

ERRORS="$(count_errors "$LOG")"
: "${ERRORS:=0}"

if [ "$PRIMARY_RC" -ne 0 ]; then
    echo "[schema] primary pass failed; running the diagnostic pass for a full error list"
    set +e
    psql -w -h 127.0.0.1 -p 5432 -U hydra -d hydra -f "$SCHEMA_FILE" >"$DIAG_LOG" 2>&1
    set -e
    ERRORS="$(count_errors "$DIAG_LOG")"
    : "${ERRORS:=0}"
fi

{
    echo "schema-check"
    echo "date: $(date '+%Y-%m-%d %H:%M:%S')"
    echo "schema_file: $SCHEMA_FILE"
    echo "primary_exit_code: $PRIMARY_RC"
    echo "error_count: $ERRORS"
    echo "postgres_version: $(psql -w -h 127.0.0.1 -p 5432 -U hydra -d hydra -tAc 'SELECT version()' 2>/dev/null || echo 'unavailable')"
    echo "public_tables: $(psql -w -h 127.0.0.1 -p 5432 -U hydra -d hydra -tAc \
        "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'" 2>/dev/null || echo 'unavailable')"
    echo "log: $LOG"
    if [ -f "$DIAG_LOG" ]; then
        echo "diagnostic_log: $DIAG_LOG"
    fi
} | tee "$SUMMARY"

if [ "$PRIMARY_RC" -ne 0 ] || [ "$ERRORS" -ne 0 ]; then
    echo "[schema] FAILED: $ERRORS error line(s); first lines from the log:" >&2
    grep -Ei '(^|: )(error|fatal|panic):' "$LOG" "${DIAG_LOG:-/dev/null}" 2>/dev/null | head -n 20 >&2 || true
    echo "[schema] report: $SUMMARY" >&2
    exit 1
fi

echo "[schema] OK: 0 errors"
echo "[schema] report: $SUMMARY"
