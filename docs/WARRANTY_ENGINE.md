# Warranty engine

Expiry is inclusive in the account's configured IANA timezone. A warranty expiring today has zero days remaining and is expiring soon. A start in the future is upcoming. Other statuses include active, lifetime, unknown expiry, expired and cancelled.

An explicit date takes precedence. Calendar-month calculation requires a confirmed start and an explicitly provided month count. The target day clamps to the last day of the target month, including leap years. The stored source distinguishes explicit from calculated dates. There is no implicit warranty duration.

Warning thresholds are 7, 15, 30, 60 and 90 days. The dashboard filters actual status and expiry month and exposes counts and provider summaries. Removed warranties remain in the database for claim history.
