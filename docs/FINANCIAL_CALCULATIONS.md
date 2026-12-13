# Financial calculations

Database amounts use fixed-point `NUMERIC(19,4)`. API monetary amounts are transmitted as decimal strings. Each currency remains independent. Net spending sums gross postings less linked refunds and reimbursements. Outstanding bills use confirmed, non-void payments. Monthly subscription estimates divide monthly-or-longer cycles by their months. Day-based cycles use an annualized 365-day basis. Chart rendering uses numeric approximations for display and retains exact daily figures in the accessible table.

Subscription commitments normalize weekly and custom-day cadences against 365 days. Annualized projection is twelve times the monthly projection. Actual year-to-date and month-to-date subscription payments use completed payment cash postings. Hypothetical cancellation savings sum selected active subscriptions separately by currency.
