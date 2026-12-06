# Login Rate Limiting

`POST /api/auth/login` is protected by **token buckets** (`app/core/token_bucket.py`,
`app/services/login_limiter.py`):

| Bucket | Key | Capacity | Refill |
|---|---|---|---|
| Per account (primary) | submitted email, `.strip().lower()` | 50 attempts | +1 every 1.2 s (≈41.7/min) |
| Per client IP (defence in depth) | client address (IPv6 grouped by /64) | 100 attempts | +1 every 3 s |

- Every login request that reaches credential verification takes one token **before** the
  database lookup or bcrypt runs — successful logins included. Tokens regenerate gradually
  (`floor(elapsed / 1.2 s)`, monotonic clock); there is no fixed-window reset and no lockout
  state, so a legitimate user waits at most ~1.2 s once a burst is spent.
- Empty bucket → `429 {"detail": "Too many login attempts. Please try again shortly."}` with
  `Retry-After` in whole seconds (exposed to the frontend via CORS). The response is identical
  for existing and unknown accounts; bad credentials still get the generic 401. Unknown emails
  also cost a bcrypt check, so response time does not reveal whether an account exists.
- Identifiers are stored and logged only as truncated HMAC-SHA256 digests; at most one
  `login rate limit triggered` log line per bucket per minute.
- **Storage:** `RATE_LIMIT_BACKEND=memory` (default) is atomic within one process — correct for
  the current single-worker Render service. Running several workers/instances? Set
  `RATE_LIMIT_BACKEND=redis` + `REDIS_URL`: the whole bucket update is one Lua script (atomic in
  Redis, using the Redis server clock). If Redis is unreachable it falls back to in-process buckets.
- **Client IP behind a proxy:** set `CLIENT_IP_HEADER` to a header your edge proxy overwrites
  (Render sits behind Cloudflare: `CF-Connecting-IP`). In production the IP bucket stays off until
  this is set, because keying on the proxy's address would throttle every user together.
  `X-Forwarded-For` is never trusted implicitly (its leftmost entries are client-controlled).

The login screen shows a single toast — *"Too many login attempts. Please wait a moment before
trying again."* — and disables the button for the `Retry-After` window. It never retries or
resends the password on its own.

---

[← Back to README](../README.md)
