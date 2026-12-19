from datetime import datetime, date, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))


def freshness(reported_date: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(IST)
    d = date.fromisoformat(reported_date)
    start = datetime(d.year, d.month, d.day, tzinfo=IST)
    hours = (now - start).total_seconds() / 3600
    if hours <= 24: label = "recent"
    elif hours <= 48: label = "delayed"
    else: label = "stale"
    return {"label": label, "age_hours": round(hours, 1)}
