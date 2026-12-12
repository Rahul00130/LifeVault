# Document vault architecture

The authenticated React application uses same-origin versioned Vault routes. The HTTP boundary reuses access-cookie authentication and CSRF protection. The owner-scoped service validates folder, tag and category references and uses the existing document encryption boundary.

```mermaid
flowchart LR
  Browser --> Multipart[Bounded multipart intake]
  Multipart --> Staging[Owner-private upload directory]
  Staging --> Scanner[Local scanner]
  Scanner --> Validate[Signature and structure validation]
  Validate --> Quota[Owner-serialized quota and duplicate check]
  Quota --> Envelope[Phase 04 envelope encryption]
  Envelope --> Pending[Commit pending version and wrapped key]
  Pending --> Publish[Publish ciphertext without overwrite]
  Publish --> Ready[Mark available]
```

Library pages are owner-scoped and paginated. Name and title search decrypt up to 500 metadata candidates after database filters. A broader search asks the owner to narrow the filters. Recent uses the document modification timestamp. The API exposes no raw content fingerprints, storage paths or plaintext keys.
