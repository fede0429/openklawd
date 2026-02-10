#!/usr/bin/env python3
"""
Lightweight demo stub that exercises the OpenClawD flow locally:
- Provides /tools/{tool_id}/authorize to issue ephemeral token
- Provides /runtime/{runtime_id}/invoke to validate token and invoke generate_prompt.py
- Demonstrates successful call and an attempted illegal call (resource mismatch)

Usage: python demos/openclawd_mock_server.py
"""
import uvicorn
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
import subprocess
import json
import os
import time
import argparse

# import tool auth lib
import sys
sys.path.insert(0, os.path.abspath('docs/security'))
from tool_auth_lib import load_public_key, verify_ephemeral_token, TokenValidationError

# token issuance helper (uses PyJWT and local private key)
import jwt

app = FastAPI()

# Load or generate demo keypair
KEY_DIR = os.path.join(os.path.dirname(__file__), '..', 'tmp_keys')
os.makedirs(KEY_DIR, exist_ok=True)
PRIV_PATH = os.path.join(KEY_DIR, 'demo_priv.pem')
PUB_PATH = os.path.join(KEY_DIR, 'demo_pub.pem')

if not os.path.exists(PRIV_PATH):
    # generate key using openssl if available
    print('Generating demo RSA keypair...')
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = key.private_bytes(encoding=serialization.Encoding.PEM, format=serialization.PrivateFormat.TraditionalOpenSSL, encryption_algorithm=serialization.NoEncryption())
    pub_pem = key.public_key().public_bytes(encoding=serialization.Encoding.PEM, format=serialization.PublicFormat.SubjectPublicKeyInfo)
    with open(PRIV_PATH, 'wb') as f:
        f.write(priv_pem)
    with open(PUB_PATH, 'wb') as f:
        f.write(pub_pem)
else:
    with open(PRIV_PATH, 'rb') as f:
        priv_pem = f.read()
    with open(PUB_PATH, 'rb') as f:
        pub_pem = f.read()

# load public key into auth lib
load_public_key(pub_pem.decode('utf-8'))

class AuthorizeRequest(BaseModel):
    agent_id: str
    session_id: str
    requested_permissions: list = []
    resource_patterns: list = []
    ttl_seconds: int = 300

@app.post('/tools/{tool_id}/authorize')
def authorize_tool(tool_id: str, req: AuthorizeRequest):
    now = int(time.time())
    payload = {
        'iss': 'openclawd-toolmgr',
        'jti': f'tok_{now}_{int(time.time()*1000)}',
        'iat': now,
        'exp': now + req.ttl_seconds,
        'sub': req.agent_id,
        'session_id': req.session_id,
        'tool_id': tool_id,
        'permissions': req.requested_permissions,
        'resource_patterns': req.resource_patterns or [f'/files/{req.session_id}/*'],
        'scopes': ['session'],
        'issued_by': 'toolmgr_demo',
    }
    token = jwt.encode(payload, priv_pem, algorithm='RS256')
    return {'ephemeral_token': token, 'token_body': payload, 'invoke_endpoint': '/runtime/demo/invoke'}

class InvokeRequest(BaseModel):
    invocation_id: str
    agent_id: str
    tool_id: str
    action: str
    params: dict

@app.get('/health')
def health_check():
    from datetime import datetime
    return {'status': 'healthy', 'timestamp': datetime.utcnow().isoformat()}


@app.post('/runtime/{runtime_id}/invoke')
def runtime_invoke(runtime_id: str, req: InvokeRequest, authorization: str = None):
    # Expect Authorization: Bearer <token>
    if not authorization:
        raise HTTPException(status_code=401, detail='missing authorization')
    if isinstance(authorization, str) and authorization.startswith('Bearer '):
        token = authorization.split(' ',1)[1]
    else:
        token = authorization
    requested_resource = req.params.get('path', '')
    try:
        claims = verify_ephemeral_token(token, expected_agent_id=req.agent_id, expected_session_id=req.params.get('session_id',''), expected_tool_id=req.tool_id, requested_resource=requested_resource)
    except TokenValidationError as e:
        raise HTTPException(status_code=403, detail=str(e))

    # authorized -> run generate_prompt.py with payload from params
    # create input payload
    payload = req.params.get('payload') or {'idea_text': req.params.get('idea_text','')}
    script_path = os.path.abspath('docs/skills/video-prompt-expert/scripts/generate_prompt.py')
    p = subprocess.Popen([sys.executable, script_path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    inp = json.dumps(payload, ensure_ascii=False)
    out, err = p.communicate(inp)
    if p.returncode != 0:
        raise HTTPException(status_code=500, detail=f'script error: {err}')
    result = json.loads(out)
    # For demo, write audit line to file
    audit = {
        'timestamp': int(time.time()),
        'invocation_id': req.invocation_id,
        'agent_id': req.agent_id,
        'session_id': req.params.get('session_id',''),
        'tool_id': req.tool_id,
        'claims_jti': claims.get('jti')
    }
    with open('demo_audit.log','a',encoding='utf-8') as f:
        f.write(json.dumps(audit, ensure_ascii=False) + '\n')
    return {'ok': True, 'result': result, 'audit': audit}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8001, type=int)
    args = parser.parse_args()
    print('Starting OpenClawD demo stub server on http://%s:%d' % (args.host, args.port))
    uvicorn.run(app, host=args.host, port=args.port)

if __name__ == '__main__':
    main()
