#!/data/data/com.termux/files/usr/bin/bash
# HYDRA Pocket autostart. Copy to ~/.termux/boot/ (Termux:Boot) with mode 700.
# Takes a wake lock and brings the runit service up after a reboot.
set -euo pipefail

TERMUX_PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
TERMUX_HOME="${HOME:-/data/data/com.termux/files/home}"
PROOT_NAME="${PROOT_NAME:-hydra}"
STATE_DIR="$TERMUX_HOME/.hydra"
LOG_DIR="$STATE_DIR/logs"
LOG_FILE="$LOG_DIR/boot.log"
export SVDIR="$TERMUX_PREFIX/var/service"

mkdir -p "$LOG_DIR"
exec >>"$LOG_FILE" 2>&1

# AC4: this is the boot marker. measure.sh subtracts it from ready.stamp.
date +%s >"$STATE_DIR/boot.stamp"
echo "--- $(date '+%Y-%m-%d %H:%M:%S') boot.sh ---"

if [ -x "$TERMUX_PREFIX/bin/termux-wake-lock" ]; then
    "$TERMUX_PREFIX/bin/termux-wake-lock"
else
    echo "termux-wake-lock not found; install termux-api and the Termux:API app"
fi

# termux-services owns runsvdir. Start it through service-daemon so a later
# shell does not start a second supervisor; fall back to an explicit detached
# runsvdir when the daemon did not survive the shell that started it.
supervisor_running() {
    pgrep -f "runsvdir $SVDIR" >/dev/null 2>&1
}

start_supervisor() {
    supervisor_running && return 0
    if [ -x "$TERMUX_PREFIX/bin/service-daemon" ]; then
        echo "starting service-daemon"
        "$TERMUX_PREFIX/bin/service-daemon" start || true
        sleep 2
    else
        echo "service-daemon not found; is termux-services installed?"
    fi
    supervisor_running && return 0
    echo "service-daemon did not stay up; starting runsvdir detached"
    setsid nohup "$TERMUX_PREFIX/bin/runsvdir" "$SVDIR" >>"$LOG_FILE" 2>&1 &
    sleep 2
    supervisor_running
}

if ! "$TERMUX_PREFIX/bin/sv" up postgres >/dev/null 2>&1; then
    start_supervisor || echo "no runsvdir supervisor for $SVDIR"
fi

# PostgreSQL first: the API needs a database to answer /health.
"$TERMUX_PREFIX/bin/sv" up postgres || echo "sv up postgres failed; see the service log"
"$TERMUX_PREFIX/bin/sv" up "$PROOT_NAME" || echo "sv up $PROOT_NAME failed; see the service log"
echo "boot.sh finished"
