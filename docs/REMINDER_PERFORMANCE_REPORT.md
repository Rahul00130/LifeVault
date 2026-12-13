# Reminder performance

Phase 09 instrumentation measured 6.37 seconds end to end for discovery and materialization of 120 synthetic reminders and 240 rules on a loaded Windows host. Code inspection identified an insert per occurrence, repeated decryption for each rule and source discovery even when no email attempt was ready.

Phase 09.5 batches conflict-safe occurrence inserts in groups of up to 250 and decrypts each manual reminder once per reconciliation. The worker checks for due attempts before discovering sources. It still revalidates source state when claiming a delivery and preserves existing ownership and locking.

On disposable PostgreSQL 17.12, three samples per configuration used the same synthetic rows and rolled back each sample. SQLAlchemy cursor executions fell from 240 to 1, 1,000 to 4 and 2,000 to 8. Median insertion times fell from 466.1 to 85.8 ms, 2,053.5 to 322.6 ms and 4,024.1 to 593.4 ms respectively. This insertion-only comparison excludes candidate discovery, rule loading, decryption and delivery. It is not an end-to-end capacity measurement.

## Scheduler service measurements

Three samples per operation used disposable PostgreSQL 17.12 and synthetic personal reminders with two rules each. Times below are medians in milliseconds. Reconciliation combines discovery and durable materialization. Publication processes a batch of at most 30 due items. Reconstruction creates a fresh service instance against persisted data and reconciles it.

| Reminders | Seeded rules | Discovery | Reconcile | Publish | Unread | Calendar | Reconstruction |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 | 240 | 98.5 | 678.1 | 822.7 | 10.4 | 376.1 | 506.5 |
| 500 | 1,000 | 356.8 | 2,587.0 | 784.6 | 9.1 | 667.5 | 2,484.5 |
| 1,000 | 2,000 | 88.4 | 2,381.4 | 474.2 | 14.2 | 1,049.4 | 2,804.6 |

Median SQL executions for reconciliation were 34, 35 and 35 respectively. Publication used 95, unread counts used two and calendar retrieval used two at all three sizes. The Python benchmark process peaked at 171.7 MiB Windows working set. The 2,000-rule seed exceeds the existing 1,000-manual-rule per-owner reconciliation cap, so that row measures bounded processing. The calendar query is capped at 250 rows. Samples exclude browser rendering, SMTP and worker process startup. The Phase 09 loaded-machine run provides historical context. The insertion-only benchmark above is the equivalent-workload before-and-after comparison.
