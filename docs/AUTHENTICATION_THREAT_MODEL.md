# Authentication threat model

| Threat | Mitigation |
| --- | --- |
| Password disclosure from database | Argon2id salts and parameter-aware rehashing |
| Credential stuffing | Persistent IP and account-key throttling, dummy verification and optional second factor |
| Token disclosure from database | Independent keyed digests for opaque tokens and recovery codes |
| Refresh-token replay | Atomic rotation and token-family revocation |
| Cross-site mutations | Expected Origin, double-submit CSRF and restricted credentialed CORS |
| TOTP material disclosure | Independent AES-GCM key and user-bound metadata |
| Session theft | HttpOnly cookies, short access lifetimes, live revocation and security activity |
| Cross-account access | Authenticated identity resolves profile and session ownership |

Residual risks include phishing, compromised endpoints or Windows accounts, mail-provider compromise, traffic timing, limited local password screening, and deployment-specific distributed rate abuse. Protect host identity, keys, backups and SMTP consistently. Document vault encryption is a separate future phase.
