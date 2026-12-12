# KEK rotation

Stop other key administration operations while rotating. Use the same protected runtime configuration as the service. Back up the registry before rotating and again after generating the new key.

```powershell
.\.venv\Scripts\python.exe .\scripts\document-keys.py rotate
.\.venv\Scripts\python.exe .\scripts\document-keys.py rotate --apply
.\.venv\Scripts\python.exe .\scripts\document-keys.py rewrap --limit 100
.\.venv\Scripts\python.exe .\scripts\document-keys.py rewrap --apply --limit 100
```

```mermaid
flowchart LR
  Backup --> NewKEK[Create and activate a new KEK]
  NewKEK --> Batch[Lock and rewrap a batch]
  Batch --> Verify[Unwrap new metadata to verify]
  Verify --> Commit[Retire previous row and commit]
  Commit --> Batch
```

Repeat bounded batches until no rows require rewrapping. Mixed versions remain readable. An interrupted transaction rolls back metadata changes and can be retried. Existing ciphertext stays byte-for-byte unchanged. Old KEKs are retained. Before retirement, independently verify all live key references and retained backups. After suspected KEK exposure, rewrap alone leaves captured ciphertext and older wrapped DEKs exposed to the compromised key. Use an incident-managed document re-encryption and backup replacement process.

Run the key CLI with the usage action to inspect live and historical database reference counts by local key version. A zero live count is an eligibility signal and does not account for retained backups.
