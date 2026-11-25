#!/usr/bin/env bash
# Generate a self-signed TLS certificate for the LAN. Run on the Pi.
set -euo pipefail

DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CERT_DIR="$DEST/certs"
IP="${HYDRA_TLS_IP:-192.168.68.68}"
HOSTNAME_LOCAL="${HYDRA_TLS_HOST:-omarchy.local}"

mkdir -p "$CERT_DIR"
chmod 700 "$CERT_DIR"

if [ -f "$CERT_DIR/hydra.crt" ] && [ -f "$CERT_DIR/hydra.key" ]; then
  echo "certificate already exists, leaving it untouched"
  openssl x509 -in "$CERT_DIR/hydra.crt" -noout -subject -enddate
  exit 0
fi

openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
  -keyout "$CERT_DIR/hydra.key" \
  -out "$CERT_DIR/hydra.crt" \
  -subj "/CN=$IP/O=HYDRA" \
  -addext "subjectAltName=IP:$IP,DNS:$HOSTNAME_LOCAL,DNS:localhost,IP:127.0.0.1"

chmod 600 "$CERT_DIR/hydra.key"
chmod 644 "$CERT_DIR/hydra.crt"

echo "generated:"
openssl x509 -in "$CERT_DIR/hydra.crt" -noout -subject -enddate
echo "fingerprint:"
openssl x509 -in "$CERT_DIR/hydra.crt" -noout -fingerprint -sha256
