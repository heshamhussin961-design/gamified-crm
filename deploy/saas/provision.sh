#!/usr/bin/env bash
# Canonical dedicated-company provisioner. No shared production auth or API keys.
set -euo pipefail
umask 077
exec python3 "$(dirname -- "$0")/provision.py" "$@"
