# Cryptographic threat model

| Scenario | Control and residual risk |
| --- | --- |
| Encrypted objects or database dump copied | Document bytes and wrapped DEKs require a usable KEK. Operational size, MIME type, timestamps, identifiers and within-owner fingerprint equality remain visible. |
| Unauthorized database or storage access | Version, owner and document AAD bind files and wrapped keys. An attacker with write access can still delete data, cause denial of service or restore an older consistent snapshot. |
| Tampering, relocation or stream reordering | Full-file tag verification authenticates header, ciphertext and context before any caller receives plaintext. |
| Nonce reuse | Each file obtains a fresh independent DEK and random 96-bit nonce. Shared metadata and wrapping keys use random 96-bit nonces. Monitor volume and rotate keys conservatively before high-scale use. |
| Path traversal, symlinks and hardlinks | Generated UUID file names, ordinary directory checks, private Windows ACLs, and regular single-link object checks protect against external identities. Filesystem checks assume a trusted owner and directory permissions. |
| Interrupted writes or rotation | Pending database rows remain unreadable. Reconciliation authenticates published pending objects. Old KEKs remain available after rotation. |
| Key loss or restoration | Verify an encrypted portable key backup and consistent database/ciphertext backups. Loss of all usable keys and recovery copies makes documents unrecoverable. |
| Insider, runtime or Windows owner compromise | A capable operator or compromised running process can obtain plaintext and usable keys. DPAPI protects keys at rest in its Windows account context. |
| Plaintext persistence | Private temporary staging is closed after use. OS caches, crash artifacts, SSDs and journaled filesystems can retain traces. Consider OS full-disk encryption. |

Account keys are unrelated to document keys. The document engine provides server-side encryption. There is no independent security certification.
