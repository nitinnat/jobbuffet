import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import db
import discover
import importer
import paths
import people
import pipeline
import referrals
import resume
import score
import scored
import sponsors
import store

route = re.compile(r'/companies/([^/?]+)(?:/(contacts|drafts))?')
# board address per platform, filled with the slug's parts ('tenant.wd12/Site' for Workday, the country for Amazon)
boards = dict(Greenhouse='https://job-boards.greenhouse.io/{}', Ashby='https://jobs.ashbyhq.com/{}', Lever='https://jobs.lever.co/{}',
              SmartRecruiters='https://jobs.smartrecruiters.com/{}', Workable='https://apply.workable.com/{}',
              Workday='https://{}.myworkdayjobs.com/{}', Amazon='https://www.amazon.jobs/en/search?country={}')
facts = ('tier', 'filings', 'aiFilings', 'medianWage', 'regions', 'period', 'approvals')
note_limit = 4000


def read(name, default=None):
    file = Path(name)
    return json.loads(file.read_text()) if file.exists() else default


def load():
    """Every company's saved state. Its contacts are the rows of its contacts table, or the empty list it was saved with."""
    with db.reading():
        saved, contacts = db.keyed('companies'), db.lists('contacts', '_company')
    return {key: row | ({'contacts': contacts[key]} if key in contacts else {}) for key, row in saved.items()}


def save(key, row, contacts=None):
    """Writes one company. Given `contacts`, they replace the company's stored list; an empty list is also kept in the row, so
    a company saved with no contacts and one saved with an empty list load back as they were."""
    with db.transaction():
        kept = {name: value for name, value in row.items() if name != 'contacts'}
        db.put('companies', kept | dict(contacts=[]) if row.get('contacts') == [] else kept, _id=key)
        if contacts is not None:
            db.fill('contacts', contacts, _company=key)


def keys(sponsor_rows=None):
    lookup = sponsors.index(sponsor_rows)

    def key(company):
        name = sponsors.normalize(company or '')
        return sponsors.normalize(lookup[name]['name']) if name in lookup else name
    return key


def build(sponsor_rows, jobs, decisions, leads, saved, careers=(), sources=(), schools=(), now=None, queue=None):
    now = now or datetime.now(timezone.utc)
    key = keys(sponsor_rows)
    rows = {}

    def row(company):
        return rows.setdefault(key(company), dict(
            key=key(company), name=company, **dict.fromkeys(facts), policy=None, openRoles=dict(count=0, best=[], roles=[]),
            leads=[], contacts=[], target=False, note='', version=0,
            careersUrl=None, boardUrl=None, lastActivity=None))

    for sponsor in sponsor_rows:
        row(sponsor['name']).update({fact: sponsor.get(fact) for fact in facts}, policy=sponsor.get('note'))
    live = [job for job in jobs if not job.get('stale') and key(job.get('company'))]
    for job in live:
        row(job['company'])
    if queue is None:
        queue = score.ranked(list(score.open_roles(live, decisions, leads, now)))
    for job in (job for job in queue if key(job.get('company'))):
        row(job['company'])['openRoles']['roles'].append(
            {field: job.get(field) for field in ('id', 'title', 'score', 'posted', 'url', 'location', 'similar', 'similarTo')})
    for lead in leads:
        if key(lead.get('company')):
            item = row(lead['company'])
            item['leads'].append({field: lead.get(field) for field in ('id', 'title', 'stage', 'appliedAt', 'url')})
            item['lastActivity'] = max([item['lastActivity'] or '', *((event.get('at') or '')[:10] for event in lead.get('events') or [])]) or None
    for name, state in saved.items():
        if name in rows:
            rows[name].update(target=state.get('target', False), note=state.get('note', ''), version=state.get('version', 0),
                              contacts=state.get('contacts', []),
                              lastActivity=max(rows[name]['lastActivity'] or '', state.get('updated', '')[:10]) or None)
    for link in careers:
        if key(link['name']) in rows:
            rows[key(link['name'])]['careersUrl'] = link['url']
    for source in sources:
        if key(source['name']) in rows and source['platform'] in boards:
            rows[key(source['name'])]['boardUrl'] = boards[source['platform']].format(*source['slug'].split('/'))
    lookup = sponsors.index(sponsor_rows)
    for item in rows.values():
        sponsor, item['dol'] = sponsors.record(item['name'], lookup)
        if sponsor and not item['tier']:
            item.update(tier=sponsor['tier'], period=sponsor['period'])
        item['openRoles'].update(count=len(item['openRoles']['roles']), best=item['openRoles']['roles'][:3])
        item['referral'] = referrals.summary(item['name'], item['contacts'], schools)
    return sorted(rows.values(), key=lambda item: item['name'].lower())


def get(now=None):
    found = scored.current(now)
    rows = build(read(sponsors.output()), found['feed']['jobs'], found['decisions'], found['leads'], load(), read(paths.config('careers.json')),
                 discover.listed(), importer.document('preferences', {}).get('schools', ()), now, found['queue'])
    network = people.colleagues(people.network())
    for row in rows:
        known = people.known(row['name'], found=network)
        row['known'] = dict(known, people=known['people'][:people.shortlist])
    return rows


def attach(jobs, named=True):
    key, saved, schools = keys(), load(), importer.document('preferences', {}).get('schools', ())
    for job in jobs:
        job['referral'] = dict(referrals.summary(job['company'], saved.get(key(job.get('company')), {}).get('contacts', []), schools),
                               key=key(job.get('company')))
        if not named:
            del job['referral']['name']
    return jobs


def fetch(url):
    address = urlsplit(url)
    match = route.fullmatch(address.path)
    if not match or match[2] != 'drafts':
        return None
    query = {name: values[0] for name, values in parse_qs(address.query).items()}
    company = next((row for row in get() if row['key'] == keys()(unquote(match[1]))), None)
    contact = company and next((row for row in company['contacts'] if row['id'] == query.get('contact')), None)
    role = company and next((row for row in company['openRoles']['roles'] + company['leads'] if row['id'] == query.get('role')), None)
    if not contact or not role:
        return dict(error='unknown company, contact or role'), 404
    if not (numbers := resume.versions()):
        return dict(error='no résumé on record to describe you from'), 404
    return referrals.drafts(dict(contact, kind=people.kind_of(contact)), role, company['name'], resume.read(numbers[0])['document']), 200


@store.locked
def post(url, item, now=None):
    now = now or datetime.now(timezone.utc)
    match = route.fullmatch(url)
    key = keys()(unquote(match[1]))
    current = load().get(key, {})
    if not key or not isinstance(item, dict):
        return dict(error='unknown company'), 422
    if match[2] == 'drafts':
        if not isinstance(item.get('text'), str) or len(item['text']) > note_limit:
            return dict(error=f'text of at most {note_limit} characters is required'), 422
        return dict(gate=referrals.gate(item['text'])), 200
    if item.get('version', 0) != current.get('version', 0):
        return dict(error='changed elsewhere'), 409
    if match[2] == 'contacts':
        try:
            changes = dict(contacts=referrals.edited(current.get('contacts', []), item, pipeline.local(now)))
        except LookupError as error:
            return dict(error=str(error)), 404
        except ValueError as error:
            return dict(error=str(error)), 422
    else:
        changes = {field: item[field] for field in ('target', 'note') if field in item}
    if not isinstance(changes.get('target', False), bool) or not isinstance(changes.get('note', ''), str) or len(changes.get('note', '')) > note_limit:
        return dict(error=f'target must be true or false and note text of at most {note_limit} characters'), 422
    if 'note' in changes:
        changes['note'] = changes['note'].strip()
    saved = current | changes | dict(version=current.get('version', 0) + 1, updated=now.isoformat())
    save(key, saved, changes.get('contacts'))
    print('[companies.post]', key, 'target', saved.get('target', False), 'note', len(saved.get('note', '')),
          'contacts', len(saved.get('contacts', [])), 'version', saved['version'])
    return saved, 200
