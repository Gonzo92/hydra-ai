#!/data/data/com.termux/files/usr/bin/bash
# HYDRA Pocket installer, run inside Termux (not inside PRoot).
#
# Idempotent: installs Termux packages, the Debian 12 PRoot container, the
# Python venv with wheels only, nginx with a self-signed certificate, and
# makes the project visible at /opt/hydra inside the container. Re-running it
# updates the code copy and leaves an existing env file untouched.
#
# Usage: bash pocket/install.sh
set -euo pipefail

# --------------------------------------------------------------------------
# Paths and knobs. Override with env vars if your layout differs.
# --------------------------------------------------------------------------
TERMUX_PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
TERMUX_HOME="${HOME:-/data/data/com.termux/files/home}"
HYDRA_SRC="${HYDRA_SRC:-$TERMUX_HOME/hydra}"
PROOT_NAME="${PROOT_NAME:-hydra}"
RUNTIME_DIR="${PROOT_RUNTIME_DIR:-$TERMUX_PREFIX/var/lib/proot-distro}"
SECRETS_DIR="${HYDRA_SECRETS_DIR:-$TERMUX_HOME/.hydra}"
LOG_DIR="${HYDRA_LOG_DIR:-$SECRETS_DIR/logs}"
ENV_FILE="$SECRETS_DIR/pocket.env"
SERVICE_DIR="$TERMUX_PREFIX/var/service/$PROOT_NAME"
POSTGRES_SERVICE_DIR="$TERMUX_PREFIX/var/service/postgres"
PROOT_HYDRA_ROOT="/opt/hydra"
PROOT_VENV="/opt/hydra-venv"

TERMUX_PACKAGES=(
    proot-distro
    termux-services
    termux-api
    postgresql
    openssl
    curl
    rsync
    iproute2
    procps
)

log() { printf '[install] %s\n' "$*"; }
fail() { printf '[install] ERROR: %s\n' "$*" >&2; exit 1; }
trap 'printf "[install] failed at line %s\n" "$LINENO" >&2' ERR

# Temporary files that may contain secrets (sed scripts with generated
# passwords). Removed on success, error and interrupt alike.
TEMP_SECRET_FILES=()
cleanup_temp_files() {
    local file
    for file in "${TEMP_SECRET_FILES[@]:-}"; do
        if [ -n "$file" ]; then
            rm -f "$file"
        fi
    done
}
trap cleanup_temp_files EXIT INT TERM

# --------------------------------------------------------------------------
# Preconditions.
# --------------------------------------------------------------------------
[ -d "$TERMUX_PREFIX" ] || fail "Termux prefix not found at $TERMUX_PREFIX; run this inside Termux."
command -v pkg >/dev/null 2>&1 || fail "pkg not found; run this inside Termux."
[ -f "$HYDRA_SRC/api/requirements.txt" ] || fail "project not found at $HYDRA_SRC (set HYDRA_SRC)."

find_rootfs() {
    local candidate
    for candidate in \
        "$RUNTIME_DIR/containers/$PROOT_NAME/rootfs" \
        "$RUNTIME_DIR/installed-rootfs/$PROOT_NAME"
    do
        if [ -d "$candidate" ]; then
            printf '%s' "$candidate"
            return 0
        fi
    done
    return 1
}

# --------------------------------------------------------------------------
# 1. Termux packages.
# --------------------------------------------------------------------------
log "installing Termux packages"
pkg update -y >/dev/null 2>&1 || log "pkg update failed; continuing with cached indexes"
pkg install -y "${TERMUX_PACKAGES[@]}"

# --------------------------------------------------------------------------
# 2. PRoot Debian 12 container named "$PROOT_NAME".
# --------------------------------------------------------------------------
if ! find_rootfs >/dev/null; then
    log "installing Debian 12 container as '$PROOT_NAME'"
    proot-distro install debian:12 --name "$PROOT_NAME"
fi
ROOTFS="$(find_rootfs)" || fail "container '$PROOT_NAME' not found after install"
log "container rootfs: $ROOTFS"

# --------------------------------------------------------------------------
# 3. Secrets file. Created once, never overwritten. Mode 600.
# --------------------------------------------------------------------------
ensure_env_file() {
    mkdir -p "$SECRETS_DIR"
    chmod 700 "$SECRETS_DIR"
    if [ -f "$ENV_FILE" ]; then
        chmod 600 "$ENV_FILE"
        log "keeping existing env file: $ENV_FILE"
        return 0
    fi

    local template="$HYDRA_SRC/pocket/pocket.env.example"
    [ -f "$template" ] || fail "missing template: $template"

    local db_password admin_password proxy_token api_key secret_key session_secret
    # CR is stripped so the values are clean even if openssl emits CRLF.
    db_password="$(openssl rand -hex 16 | tr -d '\r\n')"
    admin_password="$(openssl rand -hex 18 | tr -d '\r\n')"
    proxy_token="$(openssl rand -hex 24 | tr -d '\r\n')"
    api_key="$(openssl rand -hex 24 | tr -d '\r\n')"
    secret_key="$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '\r\n')"
    session_secret="$(openssl rand -hex 32 | tr -d '\r\n')"

    (umask 077; cp "$template" "$ENV_FILE")
    # Secrets reach sed through a temporary script (mode 600, removed at once),
    # never through argv, which any local process can read in /proc.
    local sed_script="$SECRETS_DIR/.env-render.sed"
    TEMP_SECRET_FILES+=("$sed_script")
    (
        umask 077
        {
            printf 's|CHANGE_ME_DB_PASSWORD|%s|\n' "$db_password"
            printf 's|CHANGE_ME_ADMIN_PASSWORD|%s|\n' "$admin_password"
            printf 's|CHANGE_ME_PROXY_TOKEN|%s|\n' "$proxy_token"
            printf 's|CHANGE_ME_API_KEY|%s|\n' "$api_key"
            printf 's|CHANGE_ME_SECRET_KEY|%s|\n' "$secret_key"
            printf 's|CHANGE_ME_SESSION_SECRET|%s|\n' "$session_secret"
        } >"$sed_script"
    )
    sed -i -f "$sed_script" "$ENV_FILE"
    rm -f "$sed_script"
    chmod 600 "$ENV_FILE"
    log "generated secrets in $ENV_FILE (mode 600)"
    log "read HYDRA_ADMIN_PASSWORD from that file to log in to the dashboard"
}

ensure_env_file
mkdir -p "$LOG_DIR"
chmod 700 "$LOG_DIR"

# psql reads the password from ~/.pgpass instead of a URL on the command line.
# The file is mode 600 and regenerated from DATABASE_URL on every install.
DB_PASSWORD="$(sed -n 's|^DATABASE_URL=postgresql://hydra:\([^@]*\)@.*|\1|p' "$ENV_FILE" | head -n 1)"
if [ -n "$DB_PASSWORD" ]; then
    (umask 077; printf '127.0.0.1:5432:hydra:hydra:%s\n' "$DB_PASSWORD" >"$TERMUX_HOME/.pgpass")
    chmod 600 "$TERMUX_HOME/.pgpass"
fi

# --------------------------------------------------------------------------
# 4. Copy the project into the container. The Termux copy stays the source
#    of truth; /opt/hydra is refreshed on every run.
# --------------------------------------------------------------------------
log "syncing project to $PROOT_HYDRA_ROOT"
mkdir -p "$ROOTFS$PROOT_HYDRA_ROOT"
rsync -a --delete \
    --exclude '.git/' \
    --exclude 'android/' \
    --exclude 'node_modules/' \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    --exclude '.env' \
    --exclude 'secrets/' \
    --exclude 'certs/' \
    --exclude 'data/' \
    "$HYDRA_SRC/" "$ROOTFS$PROOT_HYDRA_ROOT/"

chmod +x "$HYDRA_SRC"/pocket/*.sh "$HYDRA_SRC/pocket/service/run" \
    "$HYDRA_SRC/pocket/service/postgres/run" 2>/dev/null || true

# Mount points for the two paths the runit service binds: the env file and the
# logs directory only. The PostgreSQL data directory stays outside the
# container.
SECRETS_GUEST="$ROOTFS/run/hydra-secrets"
mkdir -p "$SECRETS_GUEST/logs"
: >"$SECRETS_GUEST/pocket.env"
chmod 600 "$SECRETS_GUEST/pocket.env"

# --------------------------------------------------------------------------
# 5. Provision inside PRoot: apt packages, venv, wheels-only pip, TLS cert.
#    Written to a temporary script so the same code path runs with one login.
# --------------------------------------------------------------------------
PROVISION="$ROOTFS/opt/hydra-pocket-provision.sh"
cat >"$PROVISION" <<'PROVISION_EOF'
#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
export PIP_DISABLE_PIP_VERSION_CHECK=1

echo "[provision] apt packages"
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    python3 python3-venv python3-pip postgresql-client nginx openssl curl ca-certificates

if [ ! -x /opt/hydra-venv/bin/python ]; then
    echo "[provision] creating venv at /opt/hydra-venv"
    python3 -m venv /opt/hydra-venv
fi

echo "[provision] installing wheels only (no compiler on the device)"
# http-ece (a pywebpush dependency) is published as an sdist only, so a
# wheels-only install cannot resolve it from PyPI. pocket/wheels/ carries a
# locally built, pure-Python wheel of the same release; --find-links lets pip
# use it without ever compiling on the device.
/opt/hydra-venv/bin/pip install --no-input --only-binary=:all: \
    --find-links /opt/hydra/pocket/wheels \
    -r /opt/hydra/api/requirements.txt

# FastEmbed 0.9.1 accepts onnxruntime >=1.17 on Python 3.11 (it only rejects
# 1.20.0, 1.24.0 and 1.24.1), so this pin is a conservative, deliberate choice
# rather than a resolver requirement. Do not describe it as the only allowed
# version; revisit it only with a measured reason.
/opt/hydra-venv/bin/pip install --no-input --only-binary=:all: "onnxruntime==1.23.2"

# AC15: pytest is not part of api/requirements.txt, so install it explicitly.
/opt/hydra-venv/bin/pip install --no-input --only-binary=:all: "pytest>=8,<9"

echo "[provision] import check (AC3)"
/opt/hydra-venv/bin/python -c \
    "import psycopg, cryptography, argon2, fastapi, uvicorn; print('imports ok')"

echo "[provision] TLS certificate"
mkdir -p /etc/nginx/certs
if [ ! -s /etc/nginx/certs/hydra.crt ]; then
    openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
        -subj "/CN=hydra-pocket" \
        -addext "subjectAltName=DNS:localhost,DNS:hydra-pocket,IP:127.0.0.1" \
        -keyout /etc/nginx/certs/hydra.key \
        -out /etc/nginx/certs/hydra.crt
    chmod 600 /etc/nginx/certs/hydra.key
fi

echo "[provision] static dashboard and SPA"
mkdir -p /usr/share/nginx/html /usr/share/nginx/webapp
cp -a /opt/hydra/dashboard/. /usr/share/nginx/html/
cp -a /opt/hydra/webapp/. /usr/share/nginx/webapp/
PROVISION_EOF

log "provisioning container (apt + pip; first run downloads several hundred MB)"
proot-distro login "$PROOT_NAME" -- bash /opt/hydra-pocket-provision.sh
rm -f "$PROVISION"

# --------------------------------------------------------------------------
# 6. Render nginx site config with the proxy token. The token is never
#    passed on a command line and never written to the repository.
# --------------------------------------------------------------------------
log "rendering nginx site config"
PROXY_TOKEN="$(sed -n 's|^HYDRA_PROXY_TOKEN=||p' "$ENV_FILE" | head -n 1)"
[ -n "$PROXY_TOKEN" ] || fail "HYDRA_PROXY_TOKEN missing in $ENV_FILE"

SITES_AVAILABLE="$ROOTFS/etc/nginx/sites-available"
SITES_ENABLED="$ROOTFS/etc/nginx/sites-enabled"
mkdir -p "$SITES_AVAILABLE" "$SITES_ENABLED"
# The token goes through a temporary sed script (mode 600, removed at once),
# not through argv.
RENDER_SCRIPT="$SECRETS_DIR/.nginx-render.sed"
TEMP_SECRET_FILES+=("$RENDER_SCRIPT")
(umask 077; printf 's|__HYDRA_PROXY_TOKEN__|%s|\n' "$PROXY_TOKEN" >"$RENDER_SCRIPT")
sed -f "$RENDER_SCRIPT" \
    "$HYDRA_SRC/pocket/nginx/pocket.conf" >"$SITES_AVAILABLE/pocket.conf"
rm -f "$RENDER_SCRIPT"
chmod 600 "$SITES_AVAILABLE/pocket.conf"
ln -sfn ../sites-available/pocket.conf "$SITES_ENABLED/pocket.conf"
rm -f "$SITES_ENABLED/default"

# --------------------------------------------------------------------------
# 7. runit service entries for termux-services: the hub and PostgreSQL.
#    The 'down' file keeps a service off until PostgreSQL is initialised
#    (runbook section 4). When the data directory already exists - a re-run on
#    an installed device - both services are enabled so that a reboot comes
#    back up without a manual start (AC12).
# --------------------------------------------------------------------------
log "installing runit services (hub, postgres)"
mkdir -p "$SERVICE_DIR" "$POSTGRES_SERVICE_DIR"
ln -sfn "$HYDRA_SRC/pocket/service/run" "$SERVICE_DIR/run"
ln -sfn "$HYDRA_SRC/pocket/service/postgres/run" "$POSTGRES_SERVICE_DIR/run"
chmod +x "$HYDRA_SRC/pocket/service/run" "$HYDRA_SRC/pocket/service/postgres/run"
if [ -f "$SECRETS_DIR/pgdata/PG_VERSION" ]; then
    log "PostgreSQL data found: enabling both services for autostart"
    rm -f "$SERVICE_DIR/down" "$POSTGRES_SERVICE_DIR/down"
else
    touch "$SERVICE_DIR/down" "$POSTGRES_SERVICE_DIR/down"
fi

# Termux:Boot only sees scripts that sit in ~/.termux/boot with mode 700. The
# app itself must be opened once after installation, otherwise Android keeps it
# in "not launched" state and never delivers the boot broadcast.
BOOT_DIR="$TERMUX_HOME/.termux/boot"
mkdir -p "$BOOT_DIR"
cp "$HYDRA_SRC/pocket/boot.sh" "$BOOT_DIR/hydra.sh"
chmod 700 "$BOOT_DIR/hydra.sh"
log "installed autostart script: $BOOT_DIR/hydra.sh (open Termux:Boot once)"

# --------------------------------------------------------------------------
# 8. Final validation and next steps.
# --------------------------------------------------------------------------
log "validating nginx config inside the container"
proot-distro login "$PROOT_NAME" -- nginx -t

cat <<EOF

[install] done.

Next steps (details in docs/android-host/POC-RUNBOOK.md):
  1. Initialise PostgreSQL (once):  initdb + tuning + role/database.
  2. Check the schema:              bash pocket/schema-check.sh
  3. Re-run this installer after initdb (it enables both services), or:
     rm $POSTGRES_SERVICE_DIR/down $SERVICE_DIR/down && sv up postgres && sv up $PROOT_NAME
  4. Verify:                        bash pocket/healthcheck.sh
  5. Backend tests (AC15):          proot-distro login $PROOT_NAME -- bash -lc 'cd /opt/hydra/api && /opt/hydra-venv/bin/python -m pytest tests -q -rs'
  6. Export the TLS certificate for client pinning (runbook step 8).

Secrets: $ENV_FILE (mode 600). Do not copy it into the repository.
EOF
