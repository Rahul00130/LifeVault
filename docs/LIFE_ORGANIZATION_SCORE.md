# Life Organization Score

The score is the arithmetic mean of applicable completeness percentages rounded to a whole number from 0 to 100. Document categorization is the proportion of active documents in a recorded category. Warranty terms use assets with a recorded non-cancelled warranty. An explicit expiry date or lifetime term counts as complete. Each applicable factor has equal weight. An empty account returns insufficient information. This score describes organization completeness. It gives no medical, financial or security assurance and has no historical series.

Assets add a categorization factor if the account has non-archived, non-deleted asset records. The numerator is the number with a system or custom category. The denominator is the number of eligible asset records. The factor carries the same weight as each other applicable factor.

Additional factors use these denominators:

- Manufacturer and model uses non-archived assets with at least one of those fields recorded. Both fields count as complete.
- Current maintenance uses active schedules attached to non-archived assets. A schedule with a current or future due instant counts as organized.
- Recurring obligations use active subscriptions and non-cancelled recurring bills. A recorded current or future renewal or due date counts as organized.
- Confirmed deadline coverage uses eligible upcoming source candidates in the next 30 days. A source module enabled in reminder preferences with a rule that has not been disabled or emptied counts as configured. Infrastructure availability is independent of this factor.
- Past reminder resolution uses completed and overdue occurrences in the preceding 30 days. Completion counts as resolution of the reminder occurrence. Financial settlement is tracked by the underlying financial record.

Dashboard omits a factor whose denominator is zero or whose relevant source reports truncation. Partial source availability is reported alongside the available factor results.
