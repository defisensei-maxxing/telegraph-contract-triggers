#!/usr/bin/env bash
# Google Cloud Shell: bash create.sh <commit>. Creates one small VM that installs itself at boot.
# Needs a reserved address called triggers-ip and a firewall rule that opens 80 and 443 for https-server.
set -euo pipefail
REF="${1:?commit needed}"; ZONE=europe-west2-b
gcloud compute instances create contract-triggers --zone=$ZONE --machine-type=e2-micro \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud --boot-disk-size=10GB \
  --address=triggers-ip --tags=https-server --no-service-account --no-scopes \
  --metadata=startup-script="curl -fsSL https://raw.githubusercontent.com/defisensei-maxxing/telegraph-contract-triggers/$REF/deploy/setup.sh | bash -s $REF" -q
