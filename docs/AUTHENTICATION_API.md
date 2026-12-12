# Authentication API

Use the FastAPI OpenAPI documentation at `/docs` for the current request and response schemas. Browser clients bootstrap CSRF through `GET /api/v1/auth/csrf`. State-changing requests send the returned token in `X-CSRF-Token` together with cookies and the allowed Origin.

| Area | Supported operations |
| --- | --- |
| Registration | Register, verify, resend verification |
| Sessions | Sign in, complete second factor, refresh, sign out, list and revoke sessions |
| Passwords | Request reset, reset, change with current password |
| TOTP | Prepare setup, confirm, disable, rotate recovery codes |
| User | Read and update own account, view own security activity |

An unauthenticated or revoked browser session receives HTTP 401. Rate-limited requests receive 429. Authentication responses use no-store and safe error messages. API client source is in `frontend/src/services/auth.ts`.

### Endpoint inventory

All paths below are relative to `/api/v1`.

| Method | Path |
| --- | --- |
| GET | `/auth/csrf`, `/auth/me`, `/auth/sessions` |
| POST | `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all`, `/auth/logout-others` |
| POST | `/auth/verify-email`, `/auth/resend-verification`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/change-password` |
| POST | `/auth/2fa/setup`, `/auth/2fa/confirm`, `/auth/2fa/challenge`, `/auth/2fa/disable`, `/auth/2fa/recovery-codes/regenerate` |
| DELETE | `/auth/sessions/{session_id}` |
| GET | `/users/me/profile`, `/users/me/security-activity` |
| PATCH | `/users/me/profile` |
