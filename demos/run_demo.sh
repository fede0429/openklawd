#!/usr/bin/env bash
set -euo pipefail

# Simple demo script to run the OpenClawD mock server and exercise authorize + invoke flows
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd $ROOT

echo "Starting mock server in background..."
python demos/openclawd_mock_server.py &
SERVER_PID=$!
sleep 1

# Wait for server
echo "Server PID: $SERVER_PID"

# Use curl to request an ephemeral token
echo "Requesting ephemeral token..."
RESP=$(curl -s -X POST "http://127.0.0.1:8001/tools/content_store_write/authorize" -H "Content-Type: application/json" -d '{"agent_id":"agent_demo","session_id":"sess_demo","ttl_seconds":300}')
TOKEN=$(echo $RESP | python -c "import sys, json; print(json.load(sys.stdin)['ephemeral_token'])")

echo "Token issued: ${TOKEN:0:40}..."

# Now invoke runtime with correct resource
echo "Invoking runtime (authorized)..."
curl -s -X POST "http://127.0.0.1:8001/runtime/demo/invoke" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"invocation_id":"inv1","agent_id":"agent_demo","tool_id":"content_store_write","action":"write","params":{"session_id":"sess_demo","path":"/files/sess_demo/prompt1.txt","payload":{"idea_text":"A rainy neon street market at night"}}}' | jq

# Attempt illegal invoke (resource mismatch)
echo "Invoking runtime (illegal resource)..."
curl -s -X POST "http://127.0.0.1:8001/runtime/demo/invoke" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"invocation_id":"inv2","agent_id":"agent_demo","tool_id":"content_store_write","action":"write","params":{"session_id":"sess_demo","path":"/files/other/prompt2.txt","payload":{"idea_text":"A rainy neon street market at night"}}}' | jq || true

# Show audit log
echo "Audit log:" && cat demo_audit.log || true

# Kill server
kill $SERVER_PID || true
echo "Demo complete"
