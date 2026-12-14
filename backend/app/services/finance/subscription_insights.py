"""Owner-scoped subscription projections and confirmed payment totals."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from app.models.finance import Expense, Subscription
from app.services.auth.store import AuthError
from .base import monthly


def subscription_insights(service, selected, horizon, *, include_items=True):
    with service.db() as db:
        today = service.today(db)
        rows = db.scalars(select(Subscription).where(
            Subscription.owner_id == service.owner, Subscription.deleted_at.is_(None)
        ).order_by(Subscription.created_at.desc(), Subscription.id).limit(251)).all()
        subscriptions = []
        totals = defaultdict(lambda: defaultdict(Decimal))
        categories = defaultdict(lambda: defaultdict(Decimal))
        eligible = set()
        for row in rows[:250]:
            details = service.details("subscriptions", row)
            estimate = monthly(row.amount, row.recurrence_rule, details.get("interval", 1))
            active = row.status == "active"
            if active:
                eligible.add(row.id)
                target = totals[row.currency]
                target["monthly"] += estimate
                target["annual"] += estimate * 12
                categories[details.get("category", "other")][row.currency] += estimate
                if row.id in selected:
                    target["hypothetical_monthly_savings"] += estimate
                    target["hypothetical_annual_savings"] += estimate * 12
                if row.renewal_on and 0 <= (row.renewal_on - today).days <= horizon:
                    target["upcoming_renewals"] += row.amount
            if include_items:
                subscriptions.append({**service.view(db, "subscriptions", row), "eligible": active,
                                      "price_history": details.get("history", []),
                                      "monthly_projection": str(estimate) if active else "0"})
        if set(selected) - eligible:
            raise AuthError(422, "finance_savings_selection_unavailable")
        from app.models.finance import SubscriptionPayment
        year_start = date(today.year, 1, 1)
        month_start = date(today.year, today.month, 1)
        for currency, year, month in db.execute(select(Expense.currency, func.sum(Expense.amount),
                func.sum(Expense.amount).filter(Expense.occurred_on >= month_start))
                .join(SubscriptionPayment, (SubscriptionPayment.id == Expense.subscription_payment_id)
                      & (SubscriptionPayment.owner_id == Expense.owner_id))
                .where(Expense.owner_id == service.owner, Expense.deleted_at.is_(None),
                       Expense.occurred_on.between(year_start, today), SubscriptionPayment.status == "completed")
                .group_by(Expense.currency)):
            totals[currency]["actual_annual"] = year
            totals[currency]["actual_monthly"] = month or Decimal(0)
        def output(values):
            return {key: str(amount.quantize(Decimal("0.0001"))) for key, amount in values.items()}
        return {"as_of": today, "upcoming_days": horizon, "items": subscriptions, "truncated": len(rows) > 250,
                "active_count": len(eligible),
                "currencies": {currency: output(values) for currency, values in totals.items()},
                "categories": {category: output(values) for category, values in categories.items()}}
