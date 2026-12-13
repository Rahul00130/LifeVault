"""Civil time scheduling with explicit DST fold and gap behavior."""
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo


def civil_time(day, clock, timezone):
    zone = ZoneInfo(timezone)
    local = datetime.combine(day, clock)
    # First fold wins. Move a nonexistent clock time forward by the DST gap.
    provisional = local.replace(tzinfo=zone, fold=0)
    return provisional.astimezone(UTC)


def occurrence(anchor, unit, interval, index):
    if unit in ("daily", "weekly"):
        return anchor + timedelta(days=index * interval * (7 if unit == "weekly" else 1))
    months = anchor.year * 12 + anchor.month - 1 + index * interval * (12 if unit == "yearly" else 1)
    year, month = divmod(months, 12)
    month += 1
    return date(year, month, min(anchor.day, monthrange(year, month)[1]))


def occurrences(anchor, unit, interval, start, stop):
    if not unit:
        if start <= anchor <= stop:
            yield anchor
        return
    if unit in ("daily", "weekly"):
        index = max(0, (start-anchor).days // (interval * (7 if unit == "weekly" else 1)))
    else:
        months = (start.year-anchor.year)*12 + start.month-anchor.month
        index = max(0, months // (interval * (12 if unit == "yearly" else 1)))
    for number in range(index, index+400):
        value = occurrence(anchor, unit, interval, number)
        if value > stop:
            break
        if value >= start:
            yield value


def quiet_until(now, timezone, start, end, days):
    if start is None or end is None or start == end:
        return None
    local = now.astimezone(ZoneInfo(timezone))
    day, clock = local.date(), local.time()
    if start < end:
        if day.weekday() not in days or not start <= clock < end:
            return None
    elif clock >= start:
        if day.weekday() not in days:
            return None
        day += timedelta(days=1)
    elif clock < end:
        if (day-timedelta(days=1)).weekday() not in days:
            return None
    else:
        return None
    return civil_time(day, end, timezone)
