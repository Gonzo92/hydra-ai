#!/data/data/com.termux/files/usr/bin/bash
# HYDRA Pocket measurement run, executed inside Termux.
#
# Collects every 30 s: PSS of each process group, `dumpsys meminfo` (raw plus
# used RAM), SoC and battery temperature, battery level and /healthz status.
# Reports AC4 timing from the boot marker written by boot.sh (fallback:
# /proc/uptime) and from the service marker written by start.sh, the first
# embedding time when embeddings are enabled, and optionally 20 requests to
# /v1/chat/completions (off by default: they may reach a real provider).
# The table is appended to docs/android-host/POC-RESULTS.md in the Termux
# copy of the repository.
#
# Usage: bash pocket/measure.sh [--duration MIN] [--interval SEC] [--requests N]
#                               [--cold-start] [--chat]
set -euo pipefail

# --------------------------------------------------------------------------
# Paths and knobs.
# --------------------------------------------------------------------------
TERMUX_HOME="${HOME:-/data/data/com.termux/files/home}"
TERMUX_PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
ENV_FILE="${HYDRA_ENV_FILE:-$TERMUX_HOME/.hydra/pocket.env}"
HYDRA_SRC="${HYDRA_SRC:-$TERMUX_HOME/hydra}"
RESULTS_FILE="${HYDRA_RESULTS_FILE:-$HYDRA_SRC/docs/android-host/POC-RESULTS.md}"
REPORT_DIR="${HYDRA_REPORT_DIR:-$TERMUX_HOME/.hydra/reports}"
STATE_DIR="${HYDRA_STATE_DIR:-$TERMUX_HOME/.hydra}"
LOG_DIR="${HYDRA_LOG_DIR:-$STATE_DIR/logs}"
BOOT_STAMP="${HYDRA_BOOT_STAMP:-$STATE_DIR/boot.stamp}"
SERVICE_STAMP="${HYDRA_SERVICE_STAMP:-$LOG_DIR/start.stamp}"
READY_STAMP="${HYDRA_READY_STAMP:-$LOG_DIR/ready.stamp}"
HTTPS_URL="${HYDRA_HTTPS_URL:-https://127.0.0.1:8443}"
PROOT_NAME="${PROOT_NAME:-hydra}"
PROOT_VENV="${HYDRA_VENV:-/opt/hydra-venv}"
CHAT_TIMEOUT="${HYDRA_CHAT_TIMEOUT:-120}"
ANDROID_BIN="${ANDROID_BIN:-/system/bin}"
DUMPSYS_BIN="$ANDROID_BIN/dumpsys"
GETPROP_BIN="$ANDROID_BIN/getprop"
BATTERY_BIN="$TERMUX_PREFIX/bin/termux-battery-status"
if command -v dumpsys >/dev/null 2>&1; then
    DUMPSYS_BIN="$(command -v dumpsys)"
fi
if command -v getprop >/dev/null 2>&1; then
    GETPROP_BIN="$(command -v getprop)"
fi
if command -v termux-battery-status >/dev/null 2>&1; then
    BATTERY_BIN="$(command -v termux-battery-status)"
fi

DURATION_MIN="${HYDRA_MEASURE_MINUTES:-60}"
INTERVAL="${HYDRA_MEASURE_INTERVAL:-30}"
REQUESTS="${HYDRA_MEASURE_REQUESTS:-20}"
COLD_START=0
CHAT=0

STAMP="$(date +%Y%m%d-%H%M%S)"
DUMPSYS_FILE="$REPORT_DIR/dumpsys-$STAMP.txt"

usage() {
    sed -n '2,19p' "$0"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --duration) DURATION_MIN="${2:?}"; shift 2 ;;
        --interval) INTERVAL="${2:?}"; shift 2 ;;
        --requests) REQUESTS="${2:?}"; shift 2 ;;
        --cold-start) COLD_START=1; shift ;;
        --chat) CHAT=1; shift ;;
        --skip-chat) CHAT=0; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done

mkdir -p "$REPORT_DIR"
# Do not leave the bearer-token header file behind on interrupt or error.
trap 'rm -f "$REPORT_DIR"/.api-auth-* 2>/dev/null || true' EXIT
[ -r "$ENV_FILE" ] || { echo "ERROR: missing env file $ENV_FILE" >&2; exit 1; }

# shellcheck disable=SC1090
set -a
. "$ENV_FILE"
set +a

# --------------------------------------------------------------------------
# Collection helpers.
# --------------------------------------------------------------------------
# Sum PSS (KiB) of every process whose command line contains the pattern.
# smaps_rollup exists on newer kernels (Linux 4.14+); older devices need
# smaps. VmRSS is the last-resort fallback because it double-counts shared pages.
pss_kb_for() {
    local pattern="$1" total=0 dir pid cmd pss
    for dir in /proc/[0-9]*; do
        pid="${dir#/proc/}"
        [ -r "$dir/cmdline" ] || continue
        cmd="$(tr '\0' ' ' <"$dir/cmdline" 2>/dev/null || true)"
        [ -n "$cmd" ] || continue
        case "$cmd" in
            *"$pattern"*) ;;
            *) continue ;;
        esac
        pss=""
        if [ -r "$dir/smaps_rollup" ]; then
            pss="$(awk '/^Pss:/ {print $2; exit}' "$dir/smaps_rollup" 2>/dev/null || true)"
        fi
        if [ -z "$pss" ] && [ -r "$dir/smaps" ]; then
            pss="$(awk '/^Pss:/ {s += $2} END {if (s > 0) print s}' "$dir/smaps" 2>/dev/null || true)"
        fi
        if [ -z "$pss" ]; then
            pss="$(awk '/^VmRSS:/ {print $2; exit}' "$dir/status" 2>/dev/null || true)"
        fi
        if [ -n "$pss" ]; then
            total=$((total + pss))
        fi
    done
    printf '%s' "$total"
}

to_mb() {
    local kb="${1:-0}"
    if [ -z "$kb" ]; then
        printf 'n/a'
        return
    fi
    printf '%s' "$((kb / 1024))"
}

healthz_code() {
    curl -ks --max-time 5 -o /dev/null -w '%{http_code}' "$HTTPS_URL/healthz" 2>/dev/null || true
}

read_stamp() {
    local value
    [ -r "$1" ] || return 1
    value="$(tr -dc '0-9' <"$1" 2>/dev/null || true)"
    [ -n "$value" ] || return 1
    printf '%s' "$value"
}

boot_epoch_from_uptime() {
    local up
    up="$(awk '{printf "%d", $1}' /proc/uptime 2>/dev/null || true)"
    [ -n "$up" ] || return 1
    printf '%s' "$(( $(date +%s) - up ))"
}

# AC4: boot marker -> ready marker. Only markers count. When ready.stamp is
# missing we report n/a with a reason; we never substitute "now" because that
# would report the time until this script started, not until the API was up.
measure_startup() {
    local now boot_epoch boot_source ready_epoch service_epoch uptime_seconds
    now="$(date +%s)"
    boot_epoch=""
    boot_source="boot.stamp"
    if boot_epoch="$(read_stamp "$BOOT_STAMP")"; then
        uptime_seconds="$(awk '{printf "%d", $1}' /proc/uptime 2>/dev/null || true)"
        if [ -n "$uptime_seconds" ] && [ $((now - boot_epoch)) -gt $((uptime_seconds + 120)) ]; then
            boot_source="/proc/uptime (stale boot.stamp)"
            boot_epoch="$(boot_epoch_from_uptime || true)"
        fi
    else
        boot_source="/proc/uptime (no boot.stamp)"
        boot_epoch="$(boot_epoch_from_uptime || true)"
    fi

    BOOT_TO_READY="n/a"
    SERVICE_TO_READY="n/a"
    STARTUP_SOURCE="$boot_source"

    ready_epoch="$(read_stamp "$READY_STAMP" || true)"
    if [ -z "$ready_epoch" ]; then
        STARTUP_SOURCE="$boot_source; brak ready.stamp"
        return 0
    fi
    if [ -z "$boot_epoch" ] || [ "$ready_epoch" -lt "$boot_epoch" ]; then
        STARTUP_SOURCE="$boot_source; ready.stamp nie pasuje do tego bootu"
        return 0
    fi
    BOOT_TO_READY="$((ready_epoch - boot_epoch))"
    if service_epoch="$(read_stamp "$SERVICE_STAMP")"; then
        if [ "$ready_epoch" -ge "$service_epoch" ] && [ "$service_epoch" -ge "$boot_epoch" ]; then
            SERVICE_TO_READY="$((ready_epoch - service_epoch))"
        fi
    fi
}

read_temps() {
    local zone value type current max="" battery="" max_value=""
    for zone in /sys/class/thermal/thermal_zone*; do
        [ -r "$zone/temp" ] || continue
        value="$(cat "$zone/temp" 2>/dev/null || true)"
        case "$value" in
            ''|*[!0-9-]*) continue ;;
        esac
        current="$((value / 1000))"
        type="$(cat "$zone/type" 2>/dev/null || true)"
        if [ -z "$max_value" ] || [ "$current" -gt "$max_value" ]; then
            max_value="$current"
            max="$current"
        fi
        case "$type" in
            *battery*|*BATTERY*) battery="$current" ;;
        esac
    done
    printf '%s %s' "${max:-n/a}" "${battery:-n/a}"
}

# Sets BATT_LEVEL and BATT_SOURCE. dumpsys battery needs the DUMP permission,
# which Termux usually lacks on Android 12+; termux-battery-status (Termux:API)
# is the fallback. When neither works the value is n/a, never a guess.
read_battery() {
    local level
    BATT_LEVEL="n/a"
    BATT_SOURCE="none"
    if [ -x "$DUMPSYS_BIN" ]; then
        level="$("$DUMPSYS_BIN" battery 2>/dev/null \
            | awk -F': ' '/level:/ {gsub(/[^0-9]/, "", $2); print $2; exit}' || true)"
        case "$level" in
            ''|*[!0-9]*) ;;
            *)
                BATT_LEVEL="$level"
                BATT_SOURCE="dumpsys"
                return 0
                ;;
        esac
    fi
    if [ -x "$BATTERY_BIN" ]; then
        level="$("$BATTERY_BIN" 2>/dev/null \
            | sed -n 's/.*"percentage": *\([0-9][0-9]*\).*/\1/p' | head -n 1)"
        case "$level" in
            ''|*[!0-9]*) ;;
            *)
                BATT_LEVEL="$level"
                BATT_SOURCE="termux-api"
                return 0
                ;;
        esac
    fi
}

api_pid() {
    local dir pid cmd
    for dir in /proc/[0-9]*; do
        pid="${dir#/proc/}"
        [ -r "$dir/cmdline" ] || continue
        cmd="$(tr '\0' ' ' <"$dir/cmdline" 2>/dev/null || true)"
        case "$cmd" in
            *"$PROOT_VENV"*uvicorn*)
                printf '%s' "$pid"
                return 0
                ;;
        esac
    done
    return 0
}

getprop_value() {
    if [ -x "$GETPROP_BIN" ]; then
        "$GETPROP_BIN" "$1" 2>/dev/null || true
    fi
}

collect_dumpsys() {
    local out="$DUMPSYS_FILE" sample
    if [ ! -x "$DUMPSYS_BIN" ]; then
        printf '\n\n=== sample %s (%s) ===\ndumpsys not found at %s\n' \
            "$(date '+%H:%M:%S')" "$1" "$DUMPSYS_BIN" >>"$out"
        printf 'n/a'
        return
    fi
    sample="$("$DUMPSYS_BIN" meminfo 2>&1 || true)"
    printf '\n\n=== sample %s (%s) ===\n%s\n' "$(date '+%H:%M:%S')" "$1" "$sample" >>"$out"
    if printf '%s' "$sample" | grep -q 'Used RAM:'; then
        printf '%s' "$sample" | awk '/Used RAM:/ {gsub(/,/, "", $3); sub(/K/, "", $3); printf "%d", $3/1024; exit}'
    else
        printf 'n/a'
    fi
}

first_embedding_seconds() {
    if [ "${HYDRA_EMBED_ENABLED:-false}" != "true" ]; then
        printf 'disabled'
        return
    fi
    local started now log="$REPORT_DIR/embedding-$STAMP.log"
    started="$(date +%s)"
    if proot-distro login "$PROOT_NAME" -- "$PROOT_VENV/bin/python" -c \
        'from fastembed import TextEmbedding; model = TextEmbedding(); list(model.embed(["pomiar"]))' \
        >"$log" 2>&1; then
        now="$(date +%s)"
        printf '%s' "$((now - started))"
    else
        printf 'failed (see %s)' "$log"
    fi
}

chat_requests() {
    local i code elapsed ok=0 total_time=0 max_time=0 body out
    local times="$REPORT_DIR/chat-times-$STAMP.txt"
    local auth_header="$REPORT_DIR/.api-auth-$STAMP"
    : >"$times"
    if [ "$CHAT" -eq 0 ]; then
        printf 'skipped (pass --chat to send real requests)'
        return
    fi
    if [ -z "${HYDRA_API_KEY:-}" ]; then
        printf 'skipped (HYDRA_API_KEY empty)'
        return
    fi
    # The bearer token goes through a header file, not through argv.
    (umask 077; printf 'Authorization: Bearer %s\n' "$HYDRA_API_KEY" >"$auth_header")
    for i in $(seq 1 "$REQUESTS"); do
        body="$REPORT_DIR/chat-$STAMP-$i.json"
        out="$(curl -ks --max-time "$CHAT_TIMEOUT" \
            -o "$body" -w '%{http_code} %{time_total}' \
            -H @"$auth_header" \
            -H 'Content-Type: application/json' \
            -d '{"model":"hydra-auto","messages":[{"role":"user","content":"Ping from measure.sh"}]}' \
            "$HTTPS_URL/v1/chat/completions" 2>/dev/null || true)"
        [ -n "$out" ] || out="000 0"
        read -r code elapsed <<<"$out"
        printf '%s %s\n' "$code" "$elapsed" >>"$times"
        if [ "$code" = "200" ] && grep -q '"content"' "$body" 2>/dev/null; then
            ok=$((ok + 1))
        fi
        if awk "BEGIN {exit !($elapsed > $max_time)}"; then
            max_time="$elapsed"
        fi
        total_time="$(awk "BEGIN {printf \"%.3f\", $total_time + $elapsed}")"
    done
    rm -f "$auth_header"
    awk -v ok="$ok" -v n="$REQUESTS" -v total="$total_time" -v max="$max_time" -v file="$times" \
        'BEGIN {printf "%d/%d HTTP 200 with content, avg %.2f s, max %.2f s, raw %s", ok, n, (n ? total / n : 0), max, file}'
}

# --------------------------------------------------------------------------
# Start.
# --------------------------------------------------------------------------
DEVICE_MODEL="$(getprop_value ro.product.model)"
ANDROID_RELEASE="$(getprop_value ro.build.version.release)"
DEVICE_MODEL="${DEVICE_MODEL:-unknown}"
ANDROID_RELEASE="${ANDROID_RELEASE:-unknown}"
MEM_TOTAL_MB="$(awk '/^MemTotal:/ {printf "%d", $2/1024}' /proc/meminfo 2>/dev/null || echo 'n/a')"

echo "[measure] device: $DEVICE_MODEL / Android $ANDROID_RELEASE / ${MEM_TOTAL_MB} MB RAM"
echo "[measure] duration ${DURATION_MIN} min, interval ${INTERVAL} s, results: $RESULTS_FILE"

if [ "$COLD_START" -eq 1 ]; then
    echo "[measure] cold-start mode: only boot/ready markers count; missing ready.stamp = n/a"
fi
measure_startup
BOOT_TO_READY_DISPLAY="$BOOT_TO_READY s"
if [ "$BOOT_TO_READY" = "n/a" ]; then
    BOOT_TO_READY_DISPLAY="n/a (brak znacznika; uruchom po restarcie z boot.sh)"
fi
SERVICE_TO_READY_DISPLAY="$SERVICE_TO_READY s"
if [ "$SERVICE_TO_READY" = "n/a" ]; then
    SERVICE_TO_READY_DISPLAY="n/a"
fi
echo "[measure] boot -> /healthz: $BOOT_TO_READY_DISPLAY (source: $STARTUP_SOURCE)"
echo "[measure] service start -> /healthz: $SERVICE_TO_READY_DISPLAY"

EMBEDDING_SECONDS="$(first_embedding_seconds)"
echo "[measure] first embedding: $EMBEDDING_SECONDS"

CHAT_RESULT="$(chat_requests)"
echo "[measure] chat requests: $CHAT_RESULT"

read_battery
BATTERY_START="$BATT_LEVEL"
BATTERY_START_SOURCE="$BATT_SOURCE"
echo "[measure] battery at start: ${BATTERY_START}% (source: ${BATTERY_START_SOURCE})"

if [ ! -f "$RESULTS_FILE" ]; then
    mkdir -p "$(dirname "$RESULTS_FILE")"
    cat >"$RESULTS_FILE" <<'HEADER'
# POC-RESULTS — HYDRA Pocket (urządzenie testowe)

Pomiary wykonane na urządzeniu przez `pocket/measure.sh`. Pierwsze urządzenie
testowe to Samsung Galaxy S24 Ultra (12 GB, Android 14+); Galaxy S8 jest
opcjonalnym, słabszym testem. Każdy wiersz to jedna próbka; wartości pochodzą
z urządzenia, nie z szacunków. Pamięć to **PSS** (sumuje strony prywatne
i proporcjonalny udział stron współdzielonych; `smaps_rollup`, a gdy go brak —
`smaps`; `VmRSS` tylko jako ostatnia deska ratunku), żeby nie liczyć
`shared_buffers` PostgreSQL wielokrotnie. Próg AC14: szczyt PSS zestawu
< 1,5 GB — raportowana jest faktyczna wartość, nie tylko PASS/FAIL.
Próg AC13: 8 h bezczynności na zasilaniu, temperatura < 45 °C, spadek baterii
< 5%, brak restartu usługi. Embeddingi pozostają wyłączone w iteracji 1
(`HYDRA_EMBED_ENABLED=false`), także na urządzeniu z 12 GB.
HEADER
fi

printf '\n## Run %s\n\n' "$(date '+%Y-%m-%d %H:%M:%S')" >>"$RESULTS_FILE"
printf 'Urządzenie: %s, Android %s, RAM %s MB. Czas boot → /healthz: **%s** (%s). Czas start usługi → /healthz: **%s**. Pierwszy embedding: **%s**.\n\n' \
    "$DEVICE_MODEL" "$ANDROID_RELEASE" "$MEM_TOTAL_MB" "$BOOT_TO_READY_DISPLAY" \
    "$STARTUP_SOURCE" "$SERVICE_TO_READY_DISPLAY" "$EMBEDDING_SECONDS" >>"$RESULTS_FILE"
printf '%s\n' '| Czas | PSS suma (MB) | postgres (MB) | python (MB) | nginx (MB) | proot (MB) | dumpsys used (MB) | SoC max (°C) | bateria (°C) | bateria (%) | bateria źródło | /healthz |' >>"$RESULTS_FILE"
printf '|---|---|---|---|---|---|---|---|---|---|---|---|\n' >>"$RESULTS_FILE"

PEAK_TOTAL=0
SAMPLES=0
TEMP_MIN=""
TEMP_MAX=""
HEALTHZ_FAILURES=0
RESTARTS=0
PREV_API_PID="$(api_pid)"
END_AT=$(( $(date +%s) + DURATION_MIN * 60 ))
INTERRUPTED=0
trap 'INTERRUPTED=1' INT TERM

while [ "$(date +%s)" -lt "$END_AT" ] && [ "$INTERRUPTED" -eq 0 ]; do
    PG_KB="$(pss_kb_for postgres)"
    PY_KB="$(pss_kb_for "$PROOT_VENV")"
    NGINX_KB="$(pss_kb_for nginx)"
    PROOT_KB="$(pss_kb_for proot)"
    TOTAL_KB=$((PG_KB + PY_KB + NGINX_KB + PROOT_KB))
    TOTAL_MB=$((TOTAL_KB / 1024))
    if [ "$TOTAL_MB" -gt "$PEAK_TOTAL" ]; then
        PEAK_TOTAL="$TOTAL_MB"
    fi

    DUMPSYS_MB="$(collect_dumpsys "$(date '+%Y-%m-%d %H:%M:%S')")"
    read -r SOC_TEMP BATT_TEMP <<<"$(read_temps)"
    HZ_CODE="$(healthz_code)"
    read_battery

    if [ "$HZ_CODE" != "200" ]; then
        HEALTHZ_FAILURES=$((HEALTHZ_FAILURES + 1))
    fi
    CUR_API_PID="$(api_pid)"
    if [ -n "$PREV_API_PID" ] && [ -n "$CUR_API_PID" ] && [ "$CUR_API_PID" != "$PREV_API_PID" ]; then
        RESTARTS=$((RESTARTS + 1))
    fi
    if [ -n "$CUR_API_PID" ]; then
        PREV_API_PID="$CUR_API_PID"
    fi

    if [ "$SOC_TEMP" != "n/a" ]; then
        if [ -z "$TEMP_MIN" ] || [ "$SOC_TEMP" -lt "$TEMP_MIN" ]; then TEMP_MIN="$SOC_TEMP"; fi
        if [ -z "$TEMP_MAX" ] || [ "$SOC_TEMP" -gt "$TEMP_MAX" ]; then TEMP_MAX="$SOC_TEMP"; fi
    fi

    printf '| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |\n' \
        "$(date '+%H:%M:%S')" \
        "$TOTAL_MB" \
        "$(to_mb "$PG_KB")" \
        "$(to_mb "$PY_KB")" \
        "$(to_mb "$NGINX_KB")" \
        "$(to_mb "$PROOT_KB")" \
        "$DUMPSYS_MB" "$SOC_TEMP" "$BATT_TEMP" "$BATT_LEVEL" "$BATT_SOURCE" "$HZ_CODE" >>"$RESULTS_FILE"

    SAMPLES=$((SAMPLES + 1))
    sleep "$INTERVAL" || true
done

read_battery
BATTERY_END="$BATT_LEVEL"
BATTERY_END_SOURCE="$BATT_SOURCE"
BATTERY_DELTA="n/a"
if [ "$BATTERY_START" != "n/a" ] && [ "$BATTERY_END" != "n/a" ]; then
    BATTERY_DELTA="$((BATTERY_START - BATTERY_END))"
fi

{
    printf '\n**Podsumowanie runu %s** (%s próbek, interwał %s s)\n\n' \
        "$(date '+%Y-%m-%d %H:%M:%S')" "$SAMPLES" "$INTERVAL"
    printf -- '- szczyt PSS zestawu: **%s MB** (próg AC14: < 1500 MB)\n' "$PEAK_TOTAL"
    printf -- '- temperatura SoC: min %s °C, max %s °C (próg AC13: < 45 °C)\n' "${TEMP_MIN:-n/a}" "${TEMP_MAX:-n/a}"
    printf -- '- bateria: start %s%% (%s), koniec %s%% (%s), spadek **%s pp** (próg AC13: < 5)\n' \
        "$BATTERY_START" "$BATTERY_START_SOURCE" "$BATTERY_END" "$BATTERY_END_SOURCE" "$BATTERY_DELTA"
    printf -- '- restarty API (zmiana PID uvicorna): **%s** (próg AC13: 0)\n' "$RESTARTS"
    printf -- '- próbki z /healthz != 200: **%s** z %s\n' "$HEALTHZ_FAILURES" "$SAMPLES"
    printf -- '- czas boot → /healthz: **%s** (próg AC4: < 180 s; źródło: %s)\n' \
        "$BOOT_TO_READY_DISPLAY" "$STARTUP_SOURCE"
    printf -- '- czas start usługi → /healthz: **%s** (próg AC4: < 60 s)\n' "$SERVICE_TO_READY_DISPLAY"
    printf -- '- pierwszy embedding: %s\n' "$EMBEDDING_SECONDS"
    printf -- '- %s requestów /v1/chat/completions: %s\n' "$REQUESTS" "$CHAT_RESULT"
    printf -- '- surowe dumpsys: %s\n\n' "$DUMPSYS_FILE"
} >>"$RESULTS_FILE"

echo "[measure] done: $RESULTS_FILE"
echo "[measure] dumpsys: $DUMPSYS_FILE"
