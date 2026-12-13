# Recurrence and timezone rules

Manual reminders use an IANA timezone and local clock. Asia/Kolkata is the editable default. Positive offsets precede the due date. Negative offsets run after it. Monthly and yearly schedules clamp to the target month's last day while preserving the original anchor. An ambiguous local time uses the first fold. A spring-forward gap moves the local clock forward by the gap duration. Occurrence timestamps are stored in UTC. Automatic civil dates schedule at 09:00 in the source timezone.
