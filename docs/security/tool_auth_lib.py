"""
Tool Auth Library

Provides helper functions to verify ephemeral tool authorization tokens and to be used as middleware/dependency in web frameworks.

NOTE: This module is designed for demo/MVP use. In production, wire key management (JWKS), distributed replay cache (Redis), and stricter logging.
"""
import time
import fnmatch
import jwt
from typing import Dict, Any

# Public key loader: in MVP, public key is provided via env or config
TOOLMGR_PUBKEY = None

REPLAY_CACHE = {}  # in-memory jti->exp; replace with Redis in prod

# Redis-backed cache interface (optional)
class ReplayCacheBackend:
    def set_if_not_exists(self, key: str, ttl: int) -> bool:
        raise NotImplementedError()

class InMemoryReplayCache(ReplayCacheBackend):
    def set_if_not_exists(self, key: str, ttl: int) -> bool:
        now = int(time.time())
        if key in REPLAY_CACHE and REPLAY_CACHE[key] > now:
            return False
        REPLAY_CACHE[key] = now + ttl
        return True

# Simple Redis implementation (requires redis-py)
try:
    import redis
    class RedisReplayCache(ReplayCacheBackend):
        def __init__(self, url='redis://localhost:6379/0'):
            self.r = redis.from_url(url)
        def set_if_not_exists(self, key: str, ttl: int) -> bool:
            # SET key value NX EX ttl
            return self.r.set(key, 1, nx=True, ex=ttl)
except Exception:
    RedisReplayCache = None

class TokenValidationError(Exception):
    pass


def load_public_key(pem_str: str):
    global TOOLMGR_PUBKEY
    TOOLMGR_PUBKEY = pem_str


def cleanup_replay_cache():
    now = int(time.time())
    to_del = [k for k, v in REPLAY_CACHE.items() if v <= now]
    for k in to_del:
        del REPLAY_CACHE[k]


def verify_ephemeral_token(token_jws: str, expected_agent_id: str, expected_session_id: str, expected_tool_id: str, requested_resource: str) -> Dict[str, Any]:
    """Verify token signature and claims.

    Raises TokenValidationError on any failure. Returns decoded payload on success.
    """
    if not TOOLMGR_PUBKEY:
        raise TokenValidationError('public key not configured')

    try:
        payload = jwt.decode(token_jws, TOOLMGR_PUBKEY, algorithms=["RS256"], options={"verify_aud": False})
    except Exception:
        raise TokenValidationError('invalid token signature or format')

    now = int(time.time())
    if payload.get('iat', 0) > now:
        raise TokenValidationError('token used before issued')
    if payload.get('exp', 0) <= now:
        raise TokenValidationError('token expired')

    jti = payload.get('jti')
    if not jti:
        raise TokenValidationError('missing jti')
    if jti in REPLAY_CACHE:
        raise TokenValidationError('token replay detected')

    if payload.get('session_id') != expected_session_id:
        raise TokenValidationError('session mismatch')
    if payload.get('tool_id') != expected_tool_id:
        raise TokenValidationError('tool mismatch')
    if payload.get('sub') != expected_agent_id:
        raise TokenValidationError('agent mismatch')

    resource_patterns = payload.get('resource_patterns', [])
    allowed = any(fnmatch.fnmatch(requested_resource, patt) for patt in resource_patterns)
    if not allowed:
        raise TokenValidationError('resource not allowed by token')

    # mark jti to prevent replay
    REPLAY_CACHE[jti] = payload.get('exp')
    cleanup_replay_cache()
    return payload


# Small helper to be used in FastAPI dependency
from fastapi import Request, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
security = HTTPBearer()


def fastapi_token_dependency(expected_agent_id_getter, expected_session_id_getter, expected_tool_id_getter, requested_resource_getter):
    async def _dep(credentials: HTTPAuthorizationCredentials = None, request: Request = None):
        if credentials is None:
            raise HTTPException(status_code=401, detail='missing auth')
        token = credentials.credentials
        expected_agent_id = expected_agent_id_getter(request)
        expected_session_id = expected_session_id_getter(request)
        expected_tool_id = expected_tool_id_getter(request)
        requested_resource = requested_resource_getter(request)
        try:
            payload = verify_ephemeral_token(token, expected_agent_id, expected_session_id, expected_tool_id, requested_resource)
        except TokenValidationError as e:
            raise HTTPException(status_code=403, detail=str(e))
        return payload
    return _dep

# Exported helpers
__all__ = [
    'load_public_key',
    'verify_ephemeral_token',
    'fastapi_token_dependency',
    'TokenValidationError'
]
