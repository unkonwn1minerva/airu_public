#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/airu}"
DEPLOY_MODE="${AIRU_DEPLOY_MODE:-quick}"

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
else
  SUDO="sudo"
fi

need_apt=0
for cmd in curl git ufw; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    need_apt=1
    break
  fi
done

echo "[1/5] Preparing base packages and firewall..."
if [ "${need_apt}" -eq 1 ]; then
  ${SUDO} apt-get update
  ${SUDO} apt-get install -y curl git ca-certificates ufw
fi
if command -v ufw >/dev/null 2>&1; then
  ${SUDO} ufw allow OpenSSH >/dev/null 2>&1 || true
  ${SUDO} ufw allow 80 >/dev/null 2>&1 || true
  ${SUDO} ufw allow 443 >/dev/null 2>&1 || true
  ${SUDO} ufw --force enable >/dev/null 2>&1 || true
fi

echo "[2/5] Installing Docker if missing..."
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi

echo "[3/5] Ensuring docker compose plugin..."
if ! docker compose version >/dev/null 2>&1; then
  ${SUDO} apt-get install -y docker-compose-plugin
fi

echo "[4/5] Validating deployment files..."
if [ ! -d "${APP_DIR}" ]; then
  echo "[ERROR] App directory not found: ${APP_DIR}"
  exit 1
fi
cd "${APP_DIR}"

if [ ! -f ".env.production" ]; then
  echo "[ERROR] Missing ${APP_DIR}/.env.production"
  exit 1
fi

if [ ! -f "docker-compose.prod.yml" ]; then
  echo "[ERROR] Missing ${APP_DIR}/docker-compose.prod.yml"
  exit 1
fi

echo "[5/5] Starting AIRU 24/7 stack..."
if [ "${DEPLOY_MODE}" = "full" ]; then
  docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
else
  docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build airu-web caddy
fi
docker compose -f docker-compose.prod.yml ps
echo "[DONE] AIRU deployment finished."
