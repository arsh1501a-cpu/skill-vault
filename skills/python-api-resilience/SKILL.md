---
name: python-api-resilience
description: Harden Python HTTP clients against SSRF, unbounded payloads, hanging sockets, and HTTP 429 rate-limit loops.
metadata:
  importPatterns:
    - 'urllib.request'
    - 'requests'
    - 'httpx'
  promptSignals:
    allOf:
      - [python, retry]
      - [ssrf, validation]
      - [rate, limit, backoff]
---
# Python HTTP & API Resilience Guidelines

## Core Safeguards
1. Always set explicit `timeout=` bounds on every outbound request (`urllib`, `requests`, `httpx`). Never leave default infinite waits in production paths.
2. Cap response sizes when reading untrusted streams (chunked read loop with `max_bytes` check instead of unbounded `.read()`).
3. Validate redirect destinations before following hops when fetching user-supplied URLs, and strip `Authorization` / `Cookie` headers on redirects.
4. Respect `Retry-After` headers on `HTTP 429` / `503` responses with bounded exponential backoff plus jitter (`<= 5` attempts max), never tight retry loops.
