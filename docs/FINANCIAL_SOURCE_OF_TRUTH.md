# Financial source of truth

`expenses` is the cash ledger. Unpaid bills, insurance premiums and expected subscription costs are obligations or projections. Explicitly recorded payments and manual expenses enter the cash ledger. Refunds and reimbursements are linked credit entries. Voided payments remain in payment history. A payment-created posting is archived when voided. If payment matched a pre-existing asset cost, void removes the payment association and retains that cost. If a posting already has credits it cannot be voided until reconciled.

Asset and service costs are recorded by explicit user action. An exact same-owner source match for amount and currency can attach a payment to a previously recorded expense. Source identifiers prevent repeated posting. Historical asset lifecycle reports use their own asset measures. Finance analytics read cash postings only.

Custom deadlines, hypothetical cancellations and threshold candidates create no ledger postings. Calendar entries distinguish scheduled commitments from recorded cash activity.
