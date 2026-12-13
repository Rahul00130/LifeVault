# Bills and payments

A bill tracks the payable amount separately from confirmed payments. The outstanding balance floors at zero, with overpayment shown separately. Each payment has a replay key. Recording a payment describes a payment that already occurred. Voiding corrects a recorded posting while preserving payment history.

Recurring bills use a stored calendar anchor. Generation creates a separate dated obligation. The owner may skip, pause, resume, reschedule or cancel the recurrence. Variable obligations require an explicit amount when generated.
