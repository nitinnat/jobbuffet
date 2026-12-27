"""The offers side by side: every application at the Offer stage, and the ones typed by hand, which stay in insights-inputs.
An application's base is its `pay`, its deadline is `due`, and the rest is its `offer`."""
import re
from datetime import datetime, timezone
from math import prod
from uuid import uuid4

import db
import insights
import pipeline
import store
import user

route = re.compile(r'/offers/(add|edit|remove)')
# what turns pay by each unit into a year's, which only the person knows
units = dict(year=(), month=('payments',), day=('days', 'weeks'), hour=('hours', 'weeks'))
contract = ('day', 'hour')
extras = dict(bonus=0, signOn=0, equity=0, years=20, payments=24, days=7, hours=168, weeks=53)  # each one's most, 0 for money
most, text_limit = 10 ** 12, 300
signs = {'$': 'USD', 'US$': 'USD', 'CA$': 'CAD', 'C$': 'CAD', 'A$': 'AUD', 'AU$': 'AUD', 'NZ$': 'NZD', 'S$': 'SGD', 'HK$': 'HKD', '€': 'EUR', '£': 'GBP', '₹': 'INR'}
currencies = ('USD', 'EUR', 'GBP', 'CAD', 'AUD', 'AED', 'ARS', 'BDT', 'BRL', 'CHF', 'CLP', 'CNY', 'COP', 'CZK', 'DKK', 'EGP', 'HKD', 'HUF', 'IDR', 'ILS',
              'INR', 'JPY', 'KES', 'KRW', 'MXN', 'MYR', 'NGN', 'NOK', 'NZD', 'PHP', 'PKR', 'PLN', 'RON', 'SAR', 'SEK', 'SGD', 'THB', 'TRY', 'TWD', 'UAH', 'VND', 'ZAR')
# where a bare $ is not a US one
dollars = re.compile(r'\b(?:Canada|Toronto|Ontario|ON|Vancouver|BC|Montr[eé]al|Qu[eé]bec|QC|Calgary|Ottawa|Alberta|AB|Australia|Sydney|Melbourne|Brisbane|Perth|New Zealand|'
                     r'Auckland|Wellington|Singapore|Hong Kong|Taiwan|Taipei|(?<!New )Mexico|Argentina|Buenos Aires|Chile|Santiago|Colombia|Bogot[aá])\b')
# pay of this much with no unit is a year's in these currencies; in others it may be a month's
yearly, plain = 20_000, ('USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF')
digits = r"\d{1,3}(?:[.,'’\s]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
figure = re.compile(rf'({digits})\s?([kK])?')
stated = re.compile(rf'(?P<sign>[A-Z]{{0,2}}\$|[€£₹]|[A-Z]{{3}}(?=\s?\d))?\s?(?P<amount>(?:{digits})(?:\s?[kK])?)\s?(?P<code>[A-Z]{{3}}\b|[€£₹])?'
                    r'(?:\s*(?:base|salary))*\s*(?:(?:per|an?|/)?\s*(?P<per>year|yr|annum|annually|yearly|month|mo|monthly|day|daily|hour|hr|h|hourly))?(?:\s*(?:base|salary))*')
of = dict(yr='year', annum='year', annually='year', yearly='year', mo='month', monthly='month', daily='day', hr='hour', h='hour', hourly='hour')
marked = ('base', 'bonus', 'signOn', 'equity', 'recurring', 'first', 'net', 'adjusted')
totals = ('recurring', 'first', 'net', 'adjusted')


def number(value, name='amount'):
    """A figure as typed, in either style of thousands and decimals, or None for an empty one."""
    found = figure.fullmatch(str(value).strip())
    if value is None or not str(value).strip():
        return None
    if not found:
        raise ValueError(f'{name} must be a number')
    digits, thousands = found.groups()
    whole, part = re.fullmatch(r'(.*?)(?:[.,](\d{1,2}))?', digits).groups()
    amount = float(re.sub(r'\D', '', whole) + '.' + (part or '0')) * (1000 if thousands else 1)
    return int(amount) if amount == int(amount) else round(amount, 2)


def read(text, location=''):
    """The base, currency and unit that a pay text states as one figure. What it leaves open is None, and a range is no offer."""
    found = stated.fullmatch((text or '').strip())
    if not found:
        return None
    sign, code = found['sign'], found['code']
    named = [signs.get(name, name) for name in (sign, code) if name]
    if any(name not in currencies for name in named):
        return None
    currency = named[-1] if named else None
    if sign == '$' and not code and dollars.search(location or ''):
        currency = None
    base = number(found['amount'])
    per = of.get(found['per'], found['per']) or ('year' if base >= yearly and currency in plain else None)
    return dict(base=base, currency=currency, per=per)


def written(base, currency, per, location=''):
    """A pay text that read() takes back as it was."""
    sign = 'US$' if currency == 'USD' and dollars.search(location or '') else {'USD': '$', 'EUR': '€', 'GBP': '£', None: ''}.get(currency, f'{currency} ')
    text = f'{sign}{base:,.2f}'.removesuffix('.00')
    return text if per is None or per == 'year' and base >= yearly and currency in plain else f'{text} per {per}'


def lived(location):
    """The reference place a location names, when it names only that one."""
    parts = [part.strip() for part in re.split(r'[;/|]|\bor\b', location or '') if part.strip()]
    found = {next((key for key, place in insights.reference['places'].items()
                   if re.match(rf"{re.escape(place['label'].removesuffix(' City'))}(?: City)?(?:$|,\s*{place['state']}\b|\s*\()", part, re.I)), None) for part in parts}
    return found.pop() if len(found) == 1 else None


def of_lead(lead):
    """Its recorded offer. Pay counts as the offer's once an offer message or the person gave it; until then it is the posting's."""
    kept, pay = lead.get('offer') or {}, lead.get('pay') or ''
    letters = [event for event in lead.get('events', []) if event['type'] == 'offer']
    own = 'pay' in lead.get('edits', []) or any(event.get('after', {}).get('pay') == pay for event in letters)
    found = read(pay, lead.get('location'))
    base = found if own and found else dict(base=None, currency=None, per=None)
    return dict.fromkeys(extras) | dict(place=lived(lead.get('location'))) | kept | base | dict(
        id=lead['id'], lead=True, version=lead.get('version', 0), company=lead['company'], title=lead['title'], due=lead.get('due') or None,
        recorded=pay if base['base'] is None else None, single=found, message=next((event['note'] for event in reversed(letters) if event.get('note')), None))


def by_hand():
    """Those typed without an application. Ones from before they had names are called Offer A and Offer B, and an empty form is none."""
    return [dict(dict.fromkeys(extras), id=f'offer-{n}', company=f'Offer {chr(65 + n)}', title='', currency='USD', per='year', due=None, place=None) | row
            for n, row in enumerate(insights.load()['offers']) if 'id' in row or any(row.get(name) for name in ('base', 'bonus', 'equity', 'signOn'))]


def figured(row):
    """The row with what follows from it. A year's pay leaves out what is not known and names it in `without`."""
    needs = [name for name in units.get(row['per'], ()) if row[name] is None]
    known = row['base'] is not None and row['per'] and not needs
    base = prod((row['base'], *(row[name] for name in units[row['per']]))) if known else None
    vested = row['equity'] is not None and (row['years'] or row['equity'] == 0)
    result = dict(base=base, bonus=row['bonus'], signOn=row['signOn'], equity=row['equity'] / (row['years'] or 1) if vested else None)
    if base:
        found = insights.offer(dict(row, base=base, equity=row['equity'] if vested else None, place=row['place'] if row['currency'] == 'USD' else None))
        result |= found | dict(first=None if row['signOn'] is None else found['first'])
    without = [name for name, known in (('bonus', row['bonus'] is not None), ('equity', vested)) if not known]
    wanted = {name: base - line for name, line in user.current()['pay'].items() if base and line and row['currency'] == 'USD'}
    return dict(row, needs=needs, without=without, result=result, against=wanted)


def highest(rows):
    """The ids with the highest value of each line, among offers paid in the same currency and way, whose totals count the same parts."""
    found = {}
    for name in marked:
        groups = {}
        for row in rows:
            if row['currency'] and row['per'] and row['result'].get(name) is not None:
                groups.setdefault((row['currency'], row['per'] in contract), []).append(row)
        found[name] = [row['id'] for group in groups.values() if len({row['result'][name] for row in group}) > 1
                       and (name not in totals or len({tuple(row['without']) for row in group}) == 1)
                       for row in group if row['result'][name] == max(row['result'][name] for row in group)]
    return found


def view():
    profile, places = user.current(), insights.reference['places']
    rows = [figured(row) for row in (*(of_lead(lead) for lead in pipeline.load() if lead.get('stage') == 'Offer'), *by_hand())]
    rows.sort(key=lambda row: row['due'] or '9999')
    return dict(offers=rows, highest=highest(rows), pay=profile['pay'], currencies=currencies, units=units,
                places={key: place['label'] for key, place in places.items()}, baseline=places[profile['baseline']]['label'] if profile['baseline'] in sum(user.places().values(), []) else None)


def clean(item):
    """The fields given, checked. An empty one is None."""
    names = dict(bonus='Annual bonus', signOn='Sign-on', equity='Equity grant', years='Vesting years', base='Base pay', payments='Payments a year',
                 days='Days a week', hours='Hours a week', weeks='Weeks a year')
    found = {}
    for name in (*extras, 'base'):
        if name in item:
            found[name] = value = number(item[name], names[name])
            limit = extras.get(name) or most
            if value is not None and not (0 <= value <= limit and (value or not extras.get(name))):
                raise ValueError(f'{names[name]} must be {"more than 0 and " if extras.get(name) else ""}at most {limit:,}')
    for name, choices in (('currency', currencies), ('per', units), ('place', insights.reference['places'])):
        if name in item:
            found[name] = item[name] or None
            if found[name] is not None and found[name] not in choices:
                raise ValueError(f'unknown {name}')
    if 'due' in item:
        found['due'] = item['due'] or None
        if found['due'] and not pipeline.plan_day(found['due']):
            raise ValueError('Answer by must be a date')
    for name in ('company', 'title'):
        if name in item:
            found[name] = str(item[name] or '').strip()[:text_limit]
    if 'company' in found and not found['company']:
        raise ValueError('Company is empty')
    return found


def edit(leads, lead, changes, now):
    """Saves the fields on the application, as an edit of its details would."""
    held, item = of_lead(lead), {}
    pay = {name: changes.get(name, held[name]) for name in ('base', 'currency', 'per')}
    if {'base', 'currency', 'per'} & set(changes) and (pay['base'] is not None or held['base'] is not None):
        item['pay'] = '' if pay['base'] is None else written(**pay, location=lead.get('location'))
    if 'due' in changes:
        item['due'] = changes['due'] or ''
    if kept := {name: value for name, value in changes.items() if name in (*extras, 'place')}:
        lead['offer'] = lead.get('offer', {}) | kept
    lead.update(pipeline.edited(lead, item, now), version=lead.get('version', 0) + 1)
    if 'pay' in item:
        # the same figure the posting gave is the offer's once it was confirmed
        lead['edits'] = sorted({*lead.get('edits', []), 'pay'})
    pipeline.save(leads)


def get(url):
    return (view(), 200) if url == '/offers' else None


@store.locked
def post(url, item):
    action, leads = route.fullmatch(url)[1], pipeline.load()
    try:
        changes = clean(item)
    except ValueError as error:
        return dict(error=str(error)), 422
    lead = next((lead for lead in leads if lead['id'] == item.get('id')), None)
    rows = by_hand()
    row = next((row for row in rows if row['id'] == item.get('id')), None)
    if action == 'add':
        rows.append(dict(dict.fromkeys(extras), base=None, currency=None, per=None, place=None, due=None, title='', company='') | changes | dict(id=uuid4().hex[:12]))
        if not rows[-1]['company']:
            return dict(error='Company is empty'), 422
    elif action == 'edit' and lead:
        if item.get('version') != lead.get('version', 0):
            return dict(error='changed elsewhere'), 409
        edit(leads, lead, changes, datetime.now(timezone.utc))
        print('[offers.post] edit', lead['id'], sorted(changes))
        return view(), 200
    elif not row:
        return dict(error='unknown offer'), 404
    elif action == 'edit':
        row.update(changes)
    else:
        rows.remove(row)
    db.put_document('insights-inputs', insights.load() | dict(offers=rows))
    print('[offers.post]', action, len(rows), 'by hand')
    return view(), 200
