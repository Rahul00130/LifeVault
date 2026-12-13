# Reminder architecture

Native dedicated scheduler and delivery processes use APScheduler interval triggers and separate PostgreSQL session advisory locks. PostgreSQL holds rules, occurrences, outbox attempts, and receipt state. FastAPI startup does not run background scheduling. Static triggers are rebuilt on restart. Runtime privileges do not allow writing a trusted serialized APScheduler job store.
