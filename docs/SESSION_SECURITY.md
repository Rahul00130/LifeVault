# Session security

Access tokens are short-lived signed JWTs in HttpOnly cookies. The API checks the live account and session row on protected requests. Refresh tokens are opaque, stored as keyed digests, and rotated transactionally. Reusing a consumed refresh token revokes its session family. The browser serializes refresh requests across compatible tabs with Web Locks.

The browser holds the CSRF value in memory. Mutation requests require a trusted Origin and matching CSRF cookie and header. Production config requires HTTPS and secure cookies. Native HTTP is limited to loopback development. Password resets and changes revoke active sessions.

The auth initializer creates three independent 32-byte keys. Keep protected backups outside the workspace. Replacing a signing key expires old JWTs. Replacing the digest key invalidates existing opaque refresh, email, and recovery credentials. Replacing the AES key requires an explicit migration or authenticator re-enrollment. The ciphertext stores a format version. A multi-key rotation workflow is future work.
