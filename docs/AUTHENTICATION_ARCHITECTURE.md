# Authentication architecture

Phase 03 adds verified email accounts, password and TOTP challenges, account settings, and server-revocable sessions. The React app uses credentialed same-origin requests through the Vite proxy in development. FastAPI validates input, applies persistent PostgreSQL throttling, and commits account and session changes before returning success. Registration and reset use generic public responses. Verification and reset tokens are single-use and stored as keyed digests.

```mermaid
sequenceDiagram
  Browser->>FastAPI: Register with CSRF and password
  FastAPI->>PostgreSQL: Commit account and verification digest
  FastAPI->>Mail: Send short-lived verification link
  Browser->>FastAPI: Exchange token from link
  FastAPI->>PostgreSQL: Consume token and verify account
  Browser->>FastAPI: Sign in, complete TOTP when enabled
  FastAPI-->>Browser: Set HttpOnly session cookies
```

The migration adds auth state and rate buckets to the existing Phase 02 account and session tables. See [Session security](SESSION_SECURITY.md), [API](AUTHENTICATION_API.md), and [Threat model](AUTHENTICATION_THREAT_MODEL.md).
