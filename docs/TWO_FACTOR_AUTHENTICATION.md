# Two-factor authentication

From Account Security, reauthenticate with the current password, scan the generated QR code locally in an authenticator app, then enter its six-digit code. A successful confirmation enables TOTP and shows the one-time recovery codes. Store those separately in a trusted password manager. Replacing recovery codes invalidates the prior set.

TOTP secrets are encrypted with AES-256-GCM using unique random nonces and user-bound associated data. A used TOTP time step cannot be replayed. Recovery codes are keyed digests and each can be consumed once. QR rendering is local and its response is marked no-store.
