# Recycle bin and retention

Items moved to the recycle bin remain encrypted and count toward quota. The owner can restore them or explicitly confirm permanent deletion. Automated expiry is outside this phase. The default retention is manual until an owner action.

```mermaid
flowchart LR
  Available --> Trash[Soft delete]
  Trash --> Available
  Trash --> Confirm[Explicit permanent confirmation]
  Confirm --> Commit[Delete database records transactionally]
  Commit --> Files[Remove published ciphertext]
  Files --> Reconcile[Report cleanup pending when needed]
```

A restored document returns to vault root if its former folder was removed. A folder with undeleted contents or child folders cannot be deleted. Permanent deletion removes references through existing constraints and cascades or reports a dependency conflict. Windows, SSD and backup retention limit physical erasure.
