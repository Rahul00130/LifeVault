> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

> **19 December 2026** Use the coordinated snapshot runbook before deployment. An isolated registry export alone cannot recover document records. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Key backup and recovery

DPAPI registry files require the Windows owner and its DPAPI profile. Keep an independently encrypted portable copy in an approved backup location. Backup and restore read the passphrase from a hidden terminal prompt. Use a unique long recovery passphrase and store it separately.

```powershell
.\.venv\Scripts\python.exe .\scripts\document-keys.py backup --file D:\LifeVault-Backup\keys.lvkey
.\.venv\Scripts\python.exe .\scripts\document-keys.py restore --file D:\LifeVault-Backup\keys.lvkey --restore-directory D:\Verification\LifeVault-Keys
```

The backup uses versioned metadata, random salt, Scrypt (N=131072, r=8, p=1) and AES-256-GCM. Restore writes DPAPI-sealed values to a new protected registry. Existing registries are preserved. Keep registry backups, corresponding database backups and ciphertext snapshots together by restore point. Verify recovered old and current keys and authenticate sample ciphertext before replacing recovery configuration. A full disaster recovery drill with production-sized backups remains necessary before deployment.

For the Phase 05 live recovery gate, verify the isolated restored registry against the original active version, historical versions and encrypted key purposes before enabling live uploads. Preserve the active registry. Keep the portable backup offline and keep its recovery passphrase in an independently protected location.

## Phase 05.5

For a temporary same-drive drill, use the existing backup and restore commands with a dedicated owner-private path. Run `document-keys.py verify-recovery --file <backup> --restore-directory <separate-restore>` to compare authenticated backup provenance and all restored key purposes and decrypt a synthetic file. The command performs verification only by default. Use `--apply` to record authenticated restore verification for the current registry. A local backup verifies the restore procedure and remains vulnerable to loss of the same drive. Confirm independent offline storage explicitly because a different drive letter alone does not prove physical independence. Rotation invalidates the prior receipt. Preserve the encrypted backup and obtain explicit approval before removing the verified isolated registry.

## Backup prompt errors

Use 24 to 256 characters and re-enter the exact same passphrase. Spaces and case count. The CLI validates hidden input before key export and gives a specific error for a mismatch, invalid length, invalid terminal input, or an unusable destination. It preserves existing backup files. Run as the Windows owner and select an existing protected folder outside the workspace, live registry, and document storage.

The Phase 05.5 local recovery drill verified the authenticated portable backup and isolated restoration, matching key material and synthetic cryptographic usability under the Windows owner. The verification receipt is valid for the current registry. Keep the encrypted backup. Remove the isolated copies only when explicitly approved. Retain an independent offline copy for protection against host or disk loss.

The owner approved cleanup after verification. The isolated restore was removed, the backup was preserved byte-for-byte, and the receipt remained valid against the live registry.
