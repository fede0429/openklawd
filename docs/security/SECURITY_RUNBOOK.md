# OpenClawD Security Runbook (MVP → Production)

Purpose

This runbook provides operational guidance for deploying the OpenClawD security components in production. It focuses on key areas required for the 4-week MVP and for maturing to a production posture: key management & rotation, replay cache (REPLAY_CACHE) replacement with Redis, sandbox logging & redaction, and emergency revocation.

Scope & Assumptions
- This guide targets the Control Plane (Tool Manager / Orchestrator) and Runtime Plane (Sandbox Adapters).
- Assumes a Kubernetes-based deployment for production (adapt to your infra if not).

1) Key Management & Rotation

Goal: Sign ephemeral tokens with a short-lived signing key while supporting periodic rotation without invalidating in-flight tokens unexpectedly.

Recommended approach
- Use a KMS-backed asymmetric key for signing (e.g., AWS KMS, GCP KMS, or HashiCorp Vault Transit).
- Store public keys in a JWKS endpoint (e.g., https://auth.example.com/.well-known/jwks.json). Runtimes fetch this on startup and cache with TTL.
- Rotation strategy:
  - Key rollover frequency: monthly for production; weekly for high-security tenants
  - Use key-id (kid) in JWT header. Tool Manager signs with new key and publishes new public key in JWKS.
  - Runtime accepts tokens signed by any currently valid key in JWKS.
  - Maintain previous key for a grace period equal to maximum token TTL (e.g., if token TTL is 5 minutes, maintain previous key for 5 minutes after rotation).

Operational steps
- Provision key in KMS and configure Tool Manager to use it (via KMS client or local PEM rotated by automation).
- On rotate:
  1. Add new key to JWKS
  2. Start using new key for signing
  3. After grace TTL, remove old key from JWKS

Emergency rotation
- If key compromise suspected, immediately remove compromised key from JWKS and mark all previously issued tokens with that key as invalid in central denylist (see Revocation).

2) REPLAY_CACHE → Redis (production replacement)

Goal: Use a distributed cache to track used jti/nonces to prevent token replay across multiple orchestrator/runtime instances.

Requirements
- Low-latency key-value store with TTL support (Redis recommended)
- Atomic set-if-not-exists (SETNX) pattern for jti

Suggested implementation
- When verifying token, perform Redis SETNX(jti, exp) with TTL=(exp-now). If SETNX returns false, token replay detected.
- Consider storing a hash of (jti, session_id) to avoid collisions.
- For high scale, shard Redis or use cluster mode.

Example (pseudo)
- redis.set(name=f"jti:{jti}", value=1, ex=exp-now, nx=True)  # returns True if set
- If returns False -> replay

Redis configuration example
- Use a dedicated Redis instance/cluster reachable only from Control Plane and Runtime Plane.
- Example connection URL: redis://:password@redis-host:6379/1
- In Python, use redis-py: r = redis.from_url('redis://:password@redis-host:6379/1')

Integration with tool_auth_lib
- tool_auth_lib provides a RedisReplayCache class (docs/security/tool_auth_lib.py). Instantiate it in orchestrator startup:

```py
from tool_auth_lib import RedisReplayCache, load_public_key
cache = RedisReplayCache(url='redis://:password@redis-host:6379/1')
# When verifying token:
if not cache.set_if_not_exists(f'jti:{jti}', exp-now):
    raise TokenValidationError('token replay detected')
```

Security notes
- Redis should be configured with AUTH and TLS in production.
- Use a separate Redis DB index for replay cache and set eviction policies to prevent growth.

3) Sandbox Logging & Redaction

Goal: Capture execution traces for audit while preventing leakage of sensitive data (PII, API keys, secrets) in logs.

Logging Principles
- Minimal logging inside sandbox: return structured results (success/error, sanitized output) to the orchestrator; avoid writing raw prompts/completions to stdout when possible.
- Redaction at ingress: Orchestrator applies redaction rules before storing logs in Audit Vault.

Redaction techniques
- Regex-based redaction for common secrets patterns (API keys, tokens, email addresses, credit card numbers)
- ML-based PII detector for more robust classification (optional)
- Configurable allowlist for fields that should never be logged in plaintext

Audit Vault storage
- Store logs in append-only storage (e.g., object store + signed index) with encryption at rest and access controls
- Sensitive fields must be stored encrypted with KMS and require elevated audit to decrypt

4) Token Revocation & Emergency Abort

Approaches
- Short TTLs reduce need for revocation; however, for immediate revocation:
  - Maintain a denylist in Redis keyed by jti or session_id. Runtime checks denylist before accepting token.
  - Orchestrator can mark session as revoked and actively abort active executions (send cancel to runtime).

Emergency steps
1. Add compromised token jti or session_id to denylist
2. Remove compromised public key from JWKS (if key compromised)
3. Notify security ops and run forensics on Audit Vault

5) Runtime Attestation & Environment Integrity

Goal: Ensure runtime adapters execute in an expected environment and have not been tampered with.

Options
- Use container image digests (sha256) in token attestation claim; runtime validates running image digest matches expected digest
- Use platform attestation services (e.g., GKE/AKS node attestation or confidential VMs) for high security

6) Monitoring & Alerts

Create alerts for
- High rate of rejected tokens (possible attack)
- Repeated attempts to access denied resources
- Rapid key rotations or JWKS changes
- High percentage of redacted logs (possible data exfil)

7) Developer & QA Checklist (for CI/CD)

Pre-deploy checks
- Static scanning of scripts/ (no hard-coded secrets)
- Tests run: generate_prompt pytest, middleware pytest
- Keys available in KMS or test key injected in CI

Post-deploy checks
- Smoke test: create session -> authorize tool -> runtime invoke -> check audit log for signed entries
- Latency test for Redis denylist lookups under load

8) Incremental hardening roadmap (post-MVP)
- Integrate JWKS + key rotation automation
- Add hardware-backed key signing (HSM)
- Automated redaction ML model and PII detector
- Human approval workflow for high-risk tool authorizations

References
- RFC7519 JWT
- Open Policy Agent (OPA) for policy enforcement
- HashiCorp Vault / AWS KMS for key management

