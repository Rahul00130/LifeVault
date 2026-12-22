> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# Phase 13–15 release recheck · 20 December 2026

**Decision — hold permanent activation.** The [ordered activation plan](ACTIVATION_GATE.md) and [previous evidence](FINAL_ACCEPTANCE_TESTS.md) have distinct scopes. This review used synthetic data and read-only aggregate queries. No live activation, database modification on port 5432, certificate installation, trust override or mail delivery was performed.

## Permanent baseline

On 19 December 2026 the restricted runtime role could not read the Alembic table. The migration login in a read-only transaction confirmed revision 20261213_08 and 70 visible lifevault tables. A read-only impact check counted three notification channels, zero document versions, zero unrevoked document grants, external links or emergency grants and zero pending or approved emergency requests. Recheck after freezing writes. Empty document tables do not establish an empty database or a recoverable backup.

Pending upgrades in order are 20261216_09, 20261216_10 and 20261218_11. They introduce version binding and revoke incompatible legacy access. No new migration was added. The permanent backup, migration, seed and activation remain unexecuted.

## Publisher and detection evidence

| Evidence | Result | Remaining gate |
| --- | --- | --- |
| [ClamAV 1.5.5 release](https://github.com/Cisco-Talos/clamav/releases/tag/clamav-1.5.5) | Portable ZIP and alternate x64 MSI matched the release SHA-256 values. All 197 archive files matched installed bytes. MSI was inspected without installation. | Windows reported NotSigned for clamscan.exe, sigtool.exe and MSI. OpenPGP rejected the ZIP signature from key ID 707f0db480836771 for SHA-1. Obtain a publisher-signed distribution accepted by policy. |
| [Cisco signing root](https://www.cisco.com/security/pki/) | All three original detached CVD signatures contained the same root bytes published by Cisco over HTTPS. Windows SignedCms with detached content rejected all three chains for an untrusted root. | Root comparison alone cannot establish system trust. No root was added. |
| [Definition management](https://docs.clamav.net/manual/Usage/SignatureManagement.html) | DNS advertised main 63, daily 28216 and bytecode 339. FreshClam refreshed a temporary copy from daily 28215 to daily.cld 28216 built 19 December 06:27 UTC. SigTool reported Verification OK for all three files. | Installed daily remained 28215. Refresh and reverify the actual service directory after approval, monitor daily age and require a successful fresh scan. Vendor tool results remain conditional on executable trust. |
| Native detection | Two pytest cases passed in 250.49 s. Clean synthetic TXT, PNG and PDF were accepted. The [official EICAR test file](https://www.eicar.org/download-anti-malware-testfile/) matched its expected digest and was detected without execution. | Isolated checks only. No live uploads. |
| [Tesseract 5.5.3](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3) | Installer SHA-256 matched the official asset. Prior review compared 56 installed files. This review rehashed the executable and checked its and the installer's Windows signatures. | Both showed Universität Mannheim with a certificate validity error. Obtain a build with a valid signer and timestamp chain and repeat package and OCR checks. |
| [tessdata_fast 4.1.0](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) | Both installed models matched fresh upstream downloads. English and mixed English/Hindi invoice tests passed in 71.45 s. | Model integrity is established relative to the official tagged bytes. No separate model publisher signature was established. |

The GitHub attestations endpoints returned HTTP 404 for both primary release artifacts. This supplied no independent verification. Never turn a working detection or OCR result into a trust exception.

### SHA-256 inventory

~~~text
ClamAV x64 ZIP    90169f5e551010bfbd0208b50d9b2fa8988ef396cccbd46b0cc8cae03e22a4a4
ClamAV x64 MSI    58876d43d212bef67c104c8d1a1caf59834e03bc3571a7bb418a27d196726d79
clamscan.exe      0662897fc4a4bdc2e27edc0a2740b78b94a5e78588af5cc60f6d04fe02d96be0
Tesseract setup   bee9e3434bd94fd65387d9be28cd467a41f61b1275383b55b0f59a1331270ae4
tesseract.exe     c66f0f12ed76f6aa455dac97684bbc86756d6a732380bee09122454cfda3f420
eng.traineddata   7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2
hin.traineddata   4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825
~~~

## Regression and operational checks

* **Final full suite — 212 passed, 5 opt-in skips, 0 failures, 0 errors in 2,565.52 seconds.** The clean rerun used a fresh isolated PostgreSQL 19 cluster on 55432 with separate roles and a rotation database. All five opt-in cases passed separately, giving 217 distinct passing cases across runs. This includes the production control change, authorization, owner isolation, expiry, revocation, tampering, CSRF, MFA and concurrency tests. No competing browser or build workload ran during the successful suite. Investigate Windows ACL subprocess availability and response times under expected concurrency before capacity sign-off.
* **Two-instance migration rehearsal passed.** From the repository root run `.venv/Scripts/python.exe scripts/rehearse_recovery.py` on Windows with both 55432 and 55434 free. It creates two fresh SCRAM-protected clusters with independent credentials. It seeded 20261213_08 on the source, verified synthetic encrypted backup and both key generations, restored into two empty target databases and upgraded one copy through 09, 10 and 11. Reseeding and comparison of document identifiers, owners, object references, sizes and nonces passed. The second restored baseline remained at 08. Both clusters stopped. Synthetic temporary directories are retained for controlled disposal. There was no second Windows machine or independent DPAPI identity. No permanent backup has been certified.
* Backend first pass with competing workloads took 4,090.23 s. 196 passed, 5 skipped and 16 setup errors. Fifteen traces ended at Windows ACL verification unavailability and one sharing fixture returned HTTP 503 instead of 201. No ACL check or timeout was relaxed. The five opt-in skips were coordinated restore, two native ClamAV cases and two native OCR cases. All ran successfully in dedicated sessions.
* Offline production CLI with generated process-only inputs accepted the valid case and rejected overlapping key and control paths, a maintenance credential and enabled reminder SMTP. No control directory was created. The actual deployment configuration and external dependencies have not been approved or validated.
* TypeScript and ESLint passed before and after adding Playwright config coverage. Vite built 2,555 modules. Main bundle 468.75 kB, 146.99 kB gzip. Rollup removed misplaced dependency annotations. No production throughput or latency certification follows from these measurements.
* Existing dist differed from the new build. For reproducible acceptance build from frontend with `npm run build -- --outDir ../.cache/build-<UUID>` using a fresh lowercase UUID. Set LIFEVAULT_ACCEPTANCE_BUILD to the matching build directory name. Set LIFEVAULT_BROWSER_PORT to the actual isolated cluster port. The first preflight refused a port mismatch. Both later browser runs used the fresh build, test-only API, private mail and synthetic scanner. Reference and notification prechecks passed six tests.
* First Edge run passed five cases and timed out awaiting upload. The response wait now starts after the screenshot. First and version uploads use the same 60-second budget as PDF upload and still require POST 201. The next full run passed all six together in 6.3 minutes without retries. Responsive checks passed at 360, 390, 768, 1024, 1366 and 1920 pixels. No theme changes.
* Local recovery first failed during storage preparation. A fresh isolated run passed in 332.82 s. The drill authenticated encrypted database chunks, ciphertext and key registry, checked historical and current keys, unwrapped the restored document key, compared all 8,192 synthetic bytes and rejected reused paths, modified ciphertext and a modified manifest. The duration includes setup and negative tests. It is not a production recovery objective.

## Roadmap checklist

| Area | Evidence and scope | Outstanding work |
| --- | --- | --- |
| Foundation, database, native setup | Isolated migration and seeding, health, failure and retry, light and dark theme persistence | Permanent maintenance, service identity, proxy and alert validation |
| Accounts and activity | Browser registration, verification, recovery, profile, MFA and session rotation. Backend authorization and audit tests | Live authentication mail and operational abuse monitoring |
| Document vault and encryption | Upload, download, version history, organization, recycle bin, private key and recovery checks | Trusted scanner, permanent storage and independent backup proof |
| OCR and document intelligence | Synthetic workflow, native bilingual OCR, classification, review, masking and redaction tests | Trusted executable, visual review of allowed use cases. General handwriting remains unsupported |
| Assets, warranty, insurance and services | Asset, warranty, claim and service workflows. Domain tests cover ownership and persistence | No provider submission. Verify operator workflows before real records |
| Finance, subscriptions, bills and payments | Browser and backend domain coverage including exact amounts and replay checks | No external payment execution certified |
| Scheduler, reminders, calendar and notifications | Isolated scheduler, delivery and reminder checks | Worker supervision, browser permission behavior on deployment devices and external delivery sign-off |
| Dashboard, search, analytics and reports | Responsive dashboard, privacy, search and report exports | Representative load and accessibility review |
| Family, links and emergency access | Test-only sharing routes, browser invitation flow and scoped backend tests | Production routes remain excluded. Separate review and implementation required for live sharing |
| Operations, backup and deployment | Local drills, security activity and configuration checks | No dedicated administrator dashboard found in the route inventory. Independent machine, production monitoring and rollback rehearsal remain open |

Route and source review included the frontend pages, navigation flags, backend router registration, feature guards and searches for explicit unfinished code. The browser tests exercise selected paths. They cannot certify every button, screen reader combination, data volume or external integration. Server-side encryption permits authorized processing. Keep real documents out while gates remain open.
