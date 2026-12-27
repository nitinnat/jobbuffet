"""Named sets of Find's filters. What one finds, and what in it is new, is decided in web/src/search.js for both Find and Today."""
import re
from datetime import datetime, timezone
from time import time_ns

import db
import importer
import store

route = re.compile(r'/searches(?:/([0-9a-f]{16}))?')
config = dict(most=20, name=60, text=200, pay=2000)
text = lambda value: isinstance(value, str) and 0 < len(value.strip()) <= config['text']
one = lambda *values: lambda value: isinstance(value, str) and value in values
# the filters as Find's address holds them, without the ones left at their default; pay is in thousands
filters = dict(q=text, market=text, family=text, company=text, tier=one('strong', 'some', 'thin', 'none', 'unknown'), fit=one('strong', 'good', 'stretch', 'poor', 'unread'), pay=lambda value: type(value) is int and 1 <= value <= config['pay'],
               sort=one('age', 'fit'), view=one('lead'),
               research=lambda value: type(value) is int and value == 1)


def load():
    return importer.document('searches', [])


def named(value):
    if not isinstance(value, str) or not 0 < len(name := ' '.join(value.split())) <= config['name']:
        raise ValueError('name')
    return name


def filtered(value):
    if not isinstance(value, dict) or not set(value) - {'sort'} or any(name not in filters or not filters[name](item) for name, item in value.items()):
        raise ValueError('filters')
    return value


def looked(value):
    """The scan the person last saw this search's matches from; None before the first scan ends."""
    if value is not None and not (at := datetime.fromisoformat(value)) <= datetime.now(timezone.utc):
        raise ValueError('seen')
    return value and at.astimezone(timezone.utc).isoformat()


fields = dict(name=named, filters=filtered, seen=looked)


def get(url):
    return (load(), 200) if url == '/searches' else None


@store.locked
def post(url, item):
    """Adds a search, or changes the fields given of one. Undoing a deletion adds it again under its old id, which is its place."""
    found, rows = route.fullmatch(url)[1], load()
    known = next((row for row in rows if row['id'] == found), None)
    if found and not known:
        return dict(error='not_found'), 404
    if known and item.get('deleted') is True:
        rows.remove(known)
    else:
        if set(item) - {*fields, *(() if known else ('id',))} or not known and not set(fields) <= set(item) or 'filters' in item and 'seen' not in item:
            raise ValueError('fields')
        values = {name: fields[name](value) for name, value in item.items() if name in fields}
        if any(row is not known and row['name'].lower() == values.get('name', '').lower() for row in rows):
            return dict(error='name', reason='Another saved search has this name.'), 422
        if known:
            # a look from a page that shows an older scan never brings back what was already seen
            if set(values) == {'seen'}:
                values['seen'] = max(values['seen'] or '', known['seen'] or '') or None
            known.update(values)
        else:
            if len(rows) >= config['most']:
                return dict(error='full', reason=f"You have {config['most']} saved searches. Delete one first."), 422
            key = item.get('id', f'{time_ns():016x}')
            if not isinstance(key, str) or not route.fullmatch(f'/searches/{key}') or any(row['id'] == key for row in rows):
                raise ValueError('id')
            rows = sorted([*rows, dict(values, id=key)], key=lambda row: row['id'])
    db.put_document('searches', rows)
    print('[searches]', len(rows), 'saved')
    return rows, 200
