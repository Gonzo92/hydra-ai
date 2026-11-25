#!/usr/bin/env bash
# Install the nightly backup timer. Run on the Pi with sudo.
set -euo pipefail

DEST="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

install -m 0644 "$DEST/scripts/hydra-backup.service" /etc/systemd/system/hydra-backup.service
install -m 0644 "$DEST/scripts/hydra-backup.timer" /etc/systemd/system/hydra-backup.timer

systemctl daemon-reload
systemctl enable --now hydra-backup.timer

systemctl list-timers hydra-backup.timer --no-pager --no-legend
echo "--- one verification run ---"
systemctl start hydra-backup.service
sleep 2
systemctl is-active hydra-backup.service || true
journalctl -u hydra-backup.service -n 8 --no-pager
ls -lh "$DEST/backups" | tail -3
