# Replacement-host recovery kit

The ZIP is a source-only recovery kit. It contains no database, user files, authentication material, DPAPI keys, credentials, environment files, native executables or installed packages. The operator must provide the approved backup separately. No copy has been sent off this machine.

## Before the drill

1. On the source host record the kit SHA-256 in an independently protected change record. Review the included source and pin the approved Python and PostgreSQL installers, dependencies and hashes separately. The internal SHA256SUMS detects file changes but cannot prove origin.
2. Obtain backup and transfer approval before moving permanent material. Follow the backup and freeze steps in ACTIVATION_GATE.md. Store a complete encrypted snapshot, signed or independently protected inventory and two escrowed passphrases through separate channels. Do not transfer the original Windows profile or use its DPAPI blobs as a substitute for the exported key registry.
3. Use a clean second Windows computer under an independent user identity. Do not mount the source directories. Keep inbound traffic, SMTP, scheduled tasks, workers and ingress disabled. Validate Windows security policy, disk capacity, time and package trust. Stage approved dependencies offline.
4. Compare the ZIP digest via Get-FileHash -Algorithm SHA256 against the independently held value. Extract to a new private working directory and compare the individual SHA256SUMS entries. Do not execute any mismatched content.
5. From the kit root, with the approved Python 3.14 interpreter, create a new virtual environment. Replace the wheelhouse path with the verified local directory.

~~~powershell
py -3.14 -m venv .venv
./.venv/Scripts/python.exe -m pip install --no-index --find-links D:/approved/wheelhouse -r backend/requirements.txt
./.venv/Scripts/python.exe -m pip check
~~~

## Restore and validate

Provision the independent PostgreSQL 19 instance and restricted roles described in ACTIVATION_GATE.md. Use a fresh empty lifevault_test_restore_* target on 127.0.0.1 port 55434. Restrict staging to this user. Keep the encrypted snapshot and new absolute key and storage paths outside the kit and separate from one another. Use a private interactive terminal, inject LIFEVAULT_RESTORE_URL for the target, and run the verify and restore-staging commands in the activation plan. Do not enter secrets into the transcript or command line.

Record the restored database revision, registry version count, active version match, verified document count, application compatibility, role privileges, time elapsed, data loss interval and restart result. Confirm old and current keys recover controlled synthetic documents. If the source contains zero documents, also perform a separate populated synthetic drill. No success on an empty source demonstrates historical file recovery. Preserve the unmodified baseline. Rehearse upgrades on another restored copy. The source-only kit does not include the UI. Use the separately approved matching application build for UI and authorization checks. Do not route traffic to the restored host.

## Witness record

Record a change ID, approved backup ID, source and destination asset identifiers, independent operator, start and end UTC times, recovery targets and observed values, inventory match, negative authorization results, old and current key checks, exception list, retained evidence location, cleanup approval and sign-off. Never record private data or credentials. A same-machine test cannot close this requirement.
