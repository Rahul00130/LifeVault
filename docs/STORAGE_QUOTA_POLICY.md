# Vault quota

Quota defaults to 512 MiB per user and counts ciphertext bytes for all encrypted versions, including pending and recycle-bin versions. Uploads acquire a database advisory lock keyed by owner around quota, duplicate and version publication operations. Competing requests receive a retryable conflict. Pending rows reserve capacity until reconciled. Downloads and uploads use bounded stream blocks.

Storage statistics include actual version, folder, document and favourite counts, category distribution and recycle-bin bytes. Unreferenced encrypted objects are operational storage discrepancies and are reported by the existing reconciliation command.
