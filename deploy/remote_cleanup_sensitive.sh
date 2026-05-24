#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${1:-/opt/airu}"

FILES=(
  "airu_deploy_key"
  "airu_deploy_key.pub"
  "airu_ed_deploy"
  "airu_ed_deploy.pub"
  "airu_py_nopass"
  "airu_py_nopass.pub"
  "_sig_input.txt"
  "_sig_input.txt.sig"
  "_cfdomainpricing.html"
)

echo "[1/2] Cleaning sensitive deployment leftovers in ${APP_DIR}..."
for name in "${FILES[@]}"; do
  target="${APP_DIR}/${name}"
  if [ -e "${target}" ]; then
    rm -f "${target}"
    echo "[REMOVED] ${name}"
  fi
done

echo "[2/2] Sensitive file cleanup complete."
