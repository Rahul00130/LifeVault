# LifeVault database migrations

Alembic owns the lifevault schema. Use the distinct migration login and database URL from the [migration guide](../../docs/MIGRATION_GUIDE.md). Upgrade from repository root with:

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
```

Initial revision `20261211_01` is a frozen PostgreSQL snapshot reviewed against the ORM metadata and tested in an isolated cluster. Destructive rollback is restricted to disposable `lifevault_test_` databases.
