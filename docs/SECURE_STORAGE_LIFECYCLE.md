# Secure storage lifecycle

```mermaid
flowchart LR
  Source --> Cipher[Write ciphertext to private staging]
  Cipher --> Pending[Commit pending version and wrapped key]
  Pending --> Publish[Publish using no-replace rename]
  Publish --> Available[Commit version available]
```

```mermaid
flowchart LR
  Pending[Pending version after interruption] --> Inspect[Dry-run reconciliation]
  Inspect --> Missing[Missing file requires operator review]
  Inspect --> Invalid[Invalid file remains pending]
  Inspect --> Valid[Valid full tag]
  Valid --> Apply[Explicit apply marks available]
```

Use `scripts/document-keys.py reconcile` for a bounded, count-only dry run. `--apply` only completes authenticated pending objects. The command reports bounded unreferenced candidates and never automatically deletes them. Review and back up isolated orphan files before operator cleanup. Use a quiescent service window for stale staging cleanup and confirm file age and directory ownership. Preserve records for missing ciphertext pending investigation. Plaintext staging uses temporary files in an owner-only directory, with context-managed cleanup. Crash and SSD behavior limit deletion guarantees. The filesystem and database do not form a single atomic transaction.
