# Document encryption architecture

LifeVault decrypts on the server for authorized processing. The owner Windows process and a compromised runtime remain within the plaintext and usable-key trust boundary. There are no public document file routes in Phase 04.

```mermaid
flowchart LR
  File --> Stream[AES-256-GCM stream]
  CSPRNG --> DEK[Fresh version DEK]
  DEK --> Stream
  Stream --> Objects[Private ciphertext]
  DEK --> Wrap[AES-256-GCM wrap]
  DPAPI --> KEK[Versioned KEK]
  KEK --> Wrap
  Wrap --> PostgreSQL
```

```mermaid
flowchart LR
  Session --> Account[Live account and session]
  Account --> Ownership[Owned available document and version]
  Ownership --> Key[Unwrap context-bound DEK]
  Key --> Tag[Verify complete ciphertext in private staging]
  Tag --> Recheck[Recheck account and ownership]
  Recheck --> Consumer[Internal authorized consumer]
```

Sensitive structured fields use a separate metadata key and AES-GCM. The format authenticates owner UUID, record UUID and field name. Values are bytes, so callers can explicitly serialize UTF-8 or structured data. Owner-scoped duplicate detection derives an owner-specific HMAC-SHA256 key from an independent fingerprint root and updates its digest in the file encryption loop. A database observer can compare equality within each owner. Rotating the fingerprint root requires recomputation through authorized processing.
