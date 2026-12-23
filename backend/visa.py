import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pipeline

config = dict(protection_days=180, grace_days=60)
path = Path('preferences.json')
fields = ('i140ApprovedOn', 'lastDayEmployed')


def parsed(value):
    return date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None


def clean(item, now, fields=fields):
    """Dates posted to /preferences: YYYY-MM-DD or empty, and an approval cannot be in the future."""
    for field in fields:
        if field not in item:
            continue
        value = item[field] or None
        if value is not None and (not isinstance(value, str) or len(value) != 10 or not 2000 <= date.fromisoformat(value).year <= 2100):
            raise ValueError(field + ' must be YYYY-MM-DD')
        item[field] = value
    if (approved := parsed(item.get('i140ApprovedOn'))) and approved > pipeline.local(now):
        raise ValueError('i140ApprovedOn must not be in the future')
    return item


def facts(preferences, now):
    today = pipeline.local(now)
    result = dict(today=today.isoformat(), version=preferences.get('version', 0), approvedOn=None, lastDayEmployed=None,
                  protection=None, grace=None)
    if approved := parsed(preferences.get('i140ApprovedOn')):
        total = config['protection_days']
        elapsed = (today - approved).days
        result.update(approvedOn=approved.isoformat(), protection=dict(
            day=elapsed, of=total, date=(approved + timedelta(days=total)).isoformat(),
            remaining=max(0, total - elapsed), protected=elapsed >= total))
    if last := parsed(preferences.get('lastDayEmployed')):
        total = config['grace_days']
        elapsed = (today - last).days
        result.update(lastDayEmployed=last.isoformat(), grace=dict(
            day=min(max(0, elapsed), total), of=total, ends=(last + timedelta(days=total)).isoformat(),
            remaining=min(max(0, total - elapsed), total), state='upcoming' if elapsed < 1 else 'over' if elapsed > total else 'running'))
    return result


def get(now=None):
    return facts(json.loads(path.read_text()) if path.exists() else {}, now or datetime.now(timezone.utc))
