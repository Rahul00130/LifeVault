# Budget engine

A budget has an inclusive date interval, currency, amount and optional category. Spending is computed from the signed cash ledger in that interval. Refunds reduce spending on their actual received date. A zero budget has no percentage. Budgets can overlap while the ledger is represented once in global spending totals.

Threshold preferences are stored with each budget under its owner-bound encryption metadata. Defaults are 50, 80, 90 and 100 percent. Values are unique, strictly ascending integers in 1?1000. Clear the editor value to restore defaults. A zero budget generates no percentage warning. Active-period threshold candidates have stable IDs based on owner, budget, period, currency, category and percentage.
