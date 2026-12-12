# Key backup and recovery

DPAPI registry files require the Windows owner and its DPAPI profile. Keep an independently encrypted portable copy in an approved backup location. Backup and restore read the passphrase from a hidden terminal prompt. Use a unique long recovery passphrase and store it separately.

```powershell
.\.venv\Scripts\python.exe .\scripts\document-keys.py backup --file D:\LifeVault-Backup\keys.lvkey
.\.venv\Scripts\python.exe .\scripts\document-keys.py restore --file D:\LifeVault-Backup\keys.lvkey --restore-directory D:\Verification\LifeVault-Keys
```

The backup uses versioned metadata, random salt, Scrypt (N=131072, r=8, p=1) and AES-256-GCM. Restore writes DPAPI-sealed values to a new protected registry. Existing registries are preserved. Keep registry backups, corresponding database backups and ciphertext snapshots together by restore point. Verify recovered old and current keys and authenticate sample ciphertext before replacing recovery configuration. A full disaster recovery drill with production-sized backups remains necessary before deployment.

For the Phase 05 live recovery gate, verify the isolated restored registry against the original active version, historical versions and encrypted key purposes before enabling live uploads. Preserve the active registry. Keep the portable backup offline and keep its recovery passphrase in an independently protected location.
