# Notification architecture

Occurrence publication commits an encrypted per-channel notification and its external outbox attempt in one transaction. Stable keys prevent duplicate publication. In-app rows appear immediately after this transaction and browsers poll the authenticated inbox. Email workers claim bounded attempts. Browser tabs claim a desktop event before presenting it and acknowledge successful construction of the notification.
