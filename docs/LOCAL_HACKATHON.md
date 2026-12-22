# LifeVault on this Windows laptop

Open the Vault folder in VS Code. Use PowerShell from the project root under the same Windows account. PostgreSQL 19, Python in .venv and Node are already provisioned here. No Docker, domain, internet hosting or SMTP is needed.

## Daily use

~~~powershell
.\scripts\start-dev.ps1
~~~

Wait for **Ready: personal** and open [LifeVault](http://127.0.0.1:5173). Use this exact address. Keep port 8000 for the API. The launcher checks dependencies, database identity and permissions, starts the API, Vite, reminder scheduler and local delivery, and tests readiness through the frontend proxy. It returns to the prompt while a hidden supervisor runs. After a reboot, run the same command. Starting while already running reports the current workspace. Use one workspace at a time.

~~~powershell
.\scripts\stop-dev.ps1
~~~

This stops the supervised app and any private demo database, leaving your installed PostgreSQL service alone. Close old browser tabs or sign out when changing modes. Both modes share a browser origin, so a previous session may require signing in again. If a port is busy, stop the existing service you recognize rather than terminating an unknown process. Check the local status file at %LOCALAPPDATA%\LifeVault\local-control\status and the [readiness endpoint](http://127.0.0.1:5173/api/v1/ready).

## Local acceptance recheck

Open [Sign in](http://127.0.0.1:5173/login) after the readiness message. Repeating startup waits for the running launch. Stop before switching modes. Startup now checks each worker separately and checks the proxied readiness, CSRF endpoint and login HTML. Keep the login tab on 127.0.0.1.

On 20 December the personal database matched head 20261220_12 with 70 tables, two accounts, all reference codes and no unvalidated constraints. The pre-migration snapshot at 20261213_08 and one key version verified. That snapshot predates subsequent activity.

TypeScript, production build and ESLint passed. The focused backend run passed 39 of 42. Account roles, PDF redaction and the OCR asset draft passed when rerun separately. Six isolated database checks passed. Edge passed six of seven scenarios together. The vault workflow timed out awaiting a scheduled notification and passed alone, including the mark-read action. This is evidence of timing sensitivity. No test thresholds or security controls were relaxed. Browser tests used a disposable database with synthetic accounts. No personal password was used.

For a short demo, sign in as demo@example.invalid, show the dashboard and the Orchid extended warranty preview, then open Assets, Finance, Reminders and Analytics studio. Use Report builder with synthetic data only. Finish with Administration. Finance has no separate income ledger. Windows still could not validate Tesseract and reported ClamAV unsigned. Defender was inactive. Do not present synthetic document processing as live antivirus or image OCR.

See [Windows hosting](WINDOWS_HOST.md) for a separate empty installation. No public deployment was performed.

## Personal registration and administration

1. Start personal mode, choose Create account and enter your details. Your two existing accounts are preserved.
2. Run `.\scripts\local-mail.ps1` and type the address used to register. It opens the newest matching verification or reset link from the private local inbox. Complete the confirmation in the browser. If a link expires, request another. No email leaves the machine. In demo mode add `-Demo`.
3. Sign in. For desktop notifications, allow them in the browser and configure your notification preferences. In-app notifications work locally. Keep the app running for scheduled processing.
4. To make a verified personal account an administrator, run `.\scripts\grant-local-admin.ps1` in an interactive terminal. Type its email at the hidden prompt, confirm with GRANT, then sign in again. This is a privileged action for the laptop owner. Administrator membership was not assigned automatically to either existing account. The Administration page has status, counts, job monitoring, redacted activity and suspend/restore actions. It does not grant private document access.

## Hackathon mode

Stop personal mode first. Then run:

~~~powershell
.\scripts\start-dev.ps1 -Demo
.\scripts\demo-login.ps1
~~~

Open [Sign in](http://127.0.0.1:5173/login). Enter **demo@example.invalid** and paste the generated demo password. The copy command retrieves it from this Windows identity's DPAPI-protected file. Clear the clipboard after use. A second demo member, **family@example.invalid**, uses the same demo-only password. Use a separate private browser window for that account. Never reuse the demo password for personal accounts.

The demo uses a separate loopback PostgreSQL cluster on 55434, separate key registry, email capture, sessions and storage under %LOCALAPPDATA%\LifeVault\Hackathon. Its data persists across normal restarts. Relative dates are calculated on first seed. Changes remain until edited through the app. There is no automatic reset. Never enter private information into this workspace.

### Three-minute walkthrough

1. Open the seeded dashboard and show upcoming payments, the monthly budget and expenses. Switch themes.
2. Open All documents. Preview the warranty image and demonstrate redaction on a copy. Download the sample camera invoice from the demo ribbon and upload it. Use only supplied files. Repeated uploads can trigger duplicate detection.
3. Open Document understanding and review the laptop invoice fields. These PDFs have embedded text. The app extracts that text locally. Raster recognition and live malware scanning are not demonstrated.
4. Show the laptop, warranty, insurance, subscription and reminders. Search for Orchid and open Analytics studio or Report builder.
5. Show the family profiles and version-bound sharing controls. Invitations and access approval are real actions. Emergency access retains its one-hour minimum wait and owner review. Finish with Administration and show the live service indicators.

## Local safety and recovery

Real uploads and image OCR remain blocked because native executable trust is unresolved. A synthetic workspace accepts only exact generated sample bytes. Personal data never uses that admission path. No external scanner, OCR service or SMTP provider is enabled. The local server binds to loopback. It is not for network publication.

The protected rollback snapshot is %LOCALAPPDATA%\LifeVault\recovery-backups\local-20261220-013346. Recheck it with `.\scripts\verify-local-backup.ps1`. The corresponding Windows-protected recovery material is held separately under local-recovery-secrets. Preserve the Windows account, the encrypted archive, the key registry and the protected secrets. This is a local rollback point from before migration, not a continuously updated backup. It contains the original revision 20261213_08. Do not downgrade or restore over the working database. Restore to an isolated staging target using the existing snapshot tools and verify before any replacement.

The database was migrated to 20261220_12 and seeded after verification. Both existing user records matched their pre-migration values and all 70 original tables retained their rows. The historical deployment guides apply only to a future deployment and are not prerequisites for this local launcher.
