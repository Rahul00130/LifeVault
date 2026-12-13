# Financial architecture

Finance runs as an authenticated FastAPI module backed by schema `lifevault`. Finance reuses owner-scoped vault authorization and metadata encryption. A transaction locks the owner and the affected record before creating related cash postings. The calendar and analytics read the same records. Phase 08 has no bank connectivity or payment initiation.

See [cash ledger](FINANCIAL_SOURCE_OF_TRUTH.md), [API](FINANCIAL_API.md), [calculations](FINANCIAL_CALCULATIONS.md) and [security](FINANCIAL_SECURITY.md).

Phase 08.5 uses existing reminder records and rules for custom deadlines. Their schedule uses the account timezone and local noon. Finance analytics and hypothetical subscription projections remain separate from confirmed cash postings.
