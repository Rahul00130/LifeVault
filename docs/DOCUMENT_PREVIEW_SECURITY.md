# Document preview security

Preview requires an active session, owned live document, matching version and authenticated ciphertext. Validated JPEG, PNG and WEBP are re-encoded to bounded PNG output. PDF preview renders only the first page through PDFium in a Windows Job Object with process, memory, CPU and wall-clock limits. The raster worker does not initialize interactive PDF form handling or annotations. Text and Office receive a preview-unavailable state and can be downloaded.

```mermaid
flowchart LR
  Session --> Ownership[Owner and live version checks]
  Ownership --> Verify[Authenticate entire ciphertext]
  Verify --> Private[Protected plaintext stage]
  Private --> Attachment[Stream private attachment]
  Private --> Pixels[Render bounded PNG]
  Attachment --> Cleanup[Release protected stage]
  Pixels --> Cleanup
```

Downloads force attachment and percent-encode the filename. Both paths use no-store, nosniff and a sandboxed content security policy. Raster parsers remain part of the attack surface. Keep dependencies current.
