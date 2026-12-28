#!/usr/bin/env bash
# Run as root on a fresh Ubuntu VM: bash setup.sh <commit>
# Also serves the six checks in docs/more-miners.md; run with MORE_MINERS= (empty) to leave them out.
# Serves the Miner at https://<ip-with-dashes>.sslip.io/contract-triggers
set -euo pipefail
REF="${1:?commit needed}"
D=/opt/contract-triggers; TMP=$(mktemp -d)
export DEBIAN_FRONTEND=noninteractive
command -v caddy >/dev/null || { apt-get update -q; apt-get install -yq caddy curl python3; }
curl -fsSL "https://codeload.github.com/defisensei-maxxing/telegraph-contract-triggers/tar.gz/$REF" | tar xz -C "$TMP" --strip-components=1
python3 "$TMP/miner/test_triggers.py"
python3 "$TMP/miner/test_reporting.py"
python3 "$TMP/miner/test_impact.py"
python3 "$TMP/miner/test_recon.py"
python3 "$TMP/miner/test_clauses.py"
python3 "$TMP/miner/test_checks.py"
python3 "$TMP/miner/test_forms.py"
python3 "$TMP/miner/test_page.py"
python3 "$TMP/miner/test_reader.py"
mkdir -p $D; cp "$TMP"/miner/*.py "$TMP"/miner/page.html "$TMP"/miner/incident.json $D/
id miner >/dev/null 2>&1 || useradd --system --no-create-home miner
install -d -o miner /var/log/contract-triggers
cat > /etc/systemd/system/contract-triggers.service <<EOF
[Unit]
Description=Contract trigger Miner
After=network.target
[Service]
User=miner
Environment=PORT=8090
Environment=MORE_MINERS=${MORE_MINERS-1}
# Optional: READER_KEY and READER_URL switch on the AI reader (docs/ai-reader.md). Root only, never in the repo.
EnvironmentFile=-/etc/contract-triggers.env
ExecStart=/usr/bin/python3 $D/server.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF
IP=$(curl -fsS -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip)
HOST="${IP//./-}.sslip.io"
printf '%s {\n  reverse_proxy 127.0.0.1:8090\n}\n' "$HOST" > /etc/caddy/Caddyfile
systemctl daemon-reload; systemctl enable contract-triggers caddy; systemctl restart contract-triggers caddy
sleep 2; curl -fsS http://127.0.0.1:8090/health; echo; echo "SETUP_DONE https://$HOST"
