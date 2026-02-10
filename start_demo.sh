#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

echo "== OpenClawD Demo Starter =="

# 1) Environment checks
command -v docker >/dev/null 2>&1 || { echo "ERROR: docker not installed or not in PATH."; exit 1; }
command -v docker-compose >/dev/null 2>&1 || { echo "ERROR: docker-compose not installed or not in PATH."; exit 1; }
command -v openssl >/dev/null 2>&1 || { echo "WARNING: openssl not found. Keys may not be generated automatically."; }

# 2) Ensure tmp_keys exists and keys are present
mkdir -p tmp_keys
PRIV_KEY="tmp_keys/demo_priv.pem"
PUB_KEY="tmp_keys/demo_pub.pem"
if [ ! -f "$PRIV_KEY" ] || [ ! -f "$PUB_KEY" ]; then
  if command -v openssl >/dev/null 2>&1; then
    echo "Generating demo RSA keypair in tmp_keys/ (for demo only) ..."
    openssl genrsa -out "$PRIV_KEY" 2048 >/dev/null 2>&1
    openssl rsa -in "$PRIV_KEY" -pubout -out "$PUB_KEY" >/dev/null 2>&1
    chmod 600 "$PRIV_KEY" || true
    echo "Keys generated: $PRIV_KEY, $PUB_KEY"
  else
    echo "ERROR: No keys and openssl not available. Please create tmp_keys/demo_priv.pem and demo_pub.pem manually.";
    exit 1
  fi
else
  echo "Found existing keys in tmp_keys/"
fi

# Ensure audit log exists and is writable
touch demo_audit.log
chmod 666 demo_audit.log || true

# 3) Start containers
echo "Starting demo services via docker-compose..."
docker-compose up -d --build

# 4) Health check for mock server
HEALTH_URL="http://127.0.0.1:8001/"
echo "Waiting for mock server to become healthy at $HEALTH_URL"
MAX_WAIT=60
i=0
while [ $i -lt $MAX_WAIT ]; do
  if curl -sSf "$HEALTH_URL" >/dev/null 2>&1; then
    echo "Mock server is reachable."
    break
  fi
  i=$((i+1))
  sleep 1
done
if [ $i -ge $MAX_WAIT ]; then
  echo "ERROR: mock server did not become available after $MAX_WAIT seconds. Check 'docker-compose logs mock' for details.";
  exit 1
fi

# 5) Run demo (interactive pauses included in run_demo.sh)
echo "Running demo script (this will perform authorized and unauthorized invokes)..."
chmod +x demos/run_demo.sh
./demos/run_demo.sh

# 6) Post-demo: ask to show audit log
read -p "Demo finished. Show audit log now? (y/N) " show
if [ "${show,,}" = "y" ]; then
  echo "=== demo_audit.log ==="
  cat demo_audit.log || true
fi

echo "Demo complete. To stop containers: docker-compose down"
