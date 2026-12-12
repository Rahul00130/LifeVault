# Document key management

Run the initializer in the Windows account that will run LifeVault. It prepares the registry and storage directories with an inherited owner-only file DACL from protected directory ACLs. DPAPI CurrentUser wraps independent 256-bit KEKs and separate metadata and fingerprint roots. Registry files are outside the workspace and separate from ciphertext. The service never generates replacement keys on startup.

```powershell
.\.venv\Scripts\python.exe .\scripts\document-keys.py init
.\.venv\Scripts\python.exe .\scripts\document-keys.py status
```

The default registry is under LocalAppData LifeVault document-keys. Configure that directory as DOCUMENT_KEY_ROOT in the protected runtime environment to require provider readiness. The application checks availability and reports up or down. Use a dedicated service owner and future key-provider implementation for production deployments. Registry administration should run serially under the owning identity.
