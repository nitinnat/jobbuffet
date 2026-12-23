import json
import re
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

import eligibility
import links
import pipeline
import score
import sponsors
import user

# what a daily research agent found on the wider web: jobs in three files and community tips in a fourth. Every field is
# untrusted text
job_files = tuple(Path(f'{name}.json') for name in ('boardsearch', 'marketsearch', 'startupsearch'))
notes_file = Path('community.json')
limits = dict(company=200, title=300, location=300, pay=200, visa=600, notes=2000, next=600, source=200, description=12000,
              insight=2000, action=1000, date=40, url=2000)
unprintable = re.compile(r'[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')
plain_id = re.compile(r'[\w.:-]{1,200}')
address = re.compile(r'https?://[^\s<>"\\]+', re.I)
# the visa wording describes the posting rather than quoting it, so a clause that only says what is unknown or asked is no stance
unsettled = re.compile(r"\bunconfirmed\b|\bunknown\b|\bunclear\b|\bconfirm\b|\bask(?:s|ed)? (?:about|whether|if)\b"
                       r"|(?:\bnot|n['’]t)\b (?:\w+ )?(?:say|said|state|mention|specif|address|confirm|clear)", re.I)
unreadable = 'Unreadable entry: it needs a company, a title and an http or https link'
formats = (('day', ('%Y-%m-%d', '%b %d, %Y', '%B %d, %Y')), ('month', ('%Y-%m', '%b %Y', '%B %Y')), ('year', ('%Y',)))
last_read = {}


def read(path):
    """The file's content. One caught half-written, or broken, keeps what was last read from it."""
    try:
        last_read[path.absolute()] = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (ValueError, RecursionError) as error:
        print('[research] could not read', path, type(error).__name__)
    return last_read.get(path.absolute())


def text(entry, name):
    value = entry.get(name)
    if not isinstance(value, str):
        return ''
    value = unprintable.sub(' ', value.encode('utf-8', 'ignore').decode())
    value = '\n'.join(filter(None, (' '.join(line.split()) for line in value.split('\n'))))
    value = value if name == 'description' else ' '.join(value.split())
    return value if len(value) <= limits[name] else value[:limits[name] - 1] + '…'


def link(entry):
    url = text(entry, 'url')
    try:
        parts = urlsplit(url)
    except ValueError:
        return ''
    return url if len(url) < limits['url'] and address.fullmatch(url) and parts.hostname and '@' not in parts.netloc else ''


def posted(value):
    try:
        return date.fromisoformat(value[:10]).isoformat() if isinstance(value, str) else ''
    except ValueError:
        return ''


def job(entry):
    """One entry as a feed row, or as a left-out row when it cannot be one."""
    entry = entry if isinstance(entry, dict) else {}
    found = {name: text(entry, name) for name in ('company', 'title', 'location', 'pay', 'notes', 'next', 'source', 'description')}
    url, visa = link(entry), text(entry, 'visa')
    named = entry.get('id')
    row = dict(found, url=url, id=named if isinstance(named, str) and plain_id.fullmatch(named) else derived(url or json.dumps(entry)))
    if not (url and found['company'] and found['title']):
        return left_out(row, visa, [unreadable])
    stated = '. '.join(part.strip() for part in re.split(r'[.;,]\s+|\.$', visa) if part.strip() and not unsettled.search(part))
    tags = entry.get('tags')
    return dict(
        row, pay=found['pay'] or 'See posting', visa='Unknown', visaText=sponsors.visa_text(stated),
        body=f"{found['description'] or found['notes']} | {stated}", posted=posted(entry.get('posted')), updated='', firstSeen='', lastSeen='',
        cities=[name for name, pattern in user.markets().items() if re.search(pattern, found['location'], re.I)],
        locations=[found['location']] if found['location'] else [], alternates=[], stage='Saved',
        tags=[tag[:60] for tag in tags if isinstance(tag, str)][:10] if isinstance(tags, list) else [],
        descriptionCut=len(found['description']) == limits['description'], researchVisa=visa, researchNotes=found['notes'],
        researchNext=found['next'], researchSource=found['source'])


def derived(value):
    return 'research-' + sha256(value.encode()).hexdigest()[:16]


def left_out(row, visa, reasons):
    return dict({name: row.get(name, '') for name in ('id', 'company', 'title', 'location', 'url')}, visa=visa, reasons=reasons)


def jobs():
    files = [read(path) for path in job_files]
    listed = [found.get('jobs') for found in files if isinstance(found, dict)]
    return [job(entry) for rows in listed if isinstance(rows, list) for entry in rows]


def role(row):
    return sponsors.normalize(row['company']), ' '.join(re.findall(r'\w+', row['title'].lower()))


def same_place(first, second):
    names = [' '.join(re.findall(r'\w+', (row.get('location') or '').lower())) for row in (first, second)]
    return names[0] == names[1] or bool(links.cities(first) & links.cities(second))


def merge(feed, excluded, status):
    """The scan's feed with the research jobs in it. A job both found stays the scan's record, marked with the research; its
    other URL joins the alternates, so decisions and leads made under either apply. One a rule excludes goes to `leftOut`."""
    merged, urls, roles, out = list(feed['jobs']), {}, {}, {}
    ids = {row['id'] for row in merged}
    ruled = {url: row['reasons'] for row in excluded for url in links.addresses(row)}
    closed = {url: row.get('archiveReason') or 'No longer listed' for row in merged if row.get('stale') for url in links.addresses(row)}

    def index(at):
        for url in links.addresses(merged[at]):
            urls.setdefault(url, at)
        roles.setdefault(role(merged[at]), []).append(at)

    for at, row in enumerate(merged):
        if not row.get('stale'):
            index(at)
    for row in jobs():
        if 'reasons' in row:
            out[row['id']] = row
            continue
        url, = links.addresses(row)
        at = urls.get(url)
        if at is None and role(row)[0]:
            at = next((at for at in roles.get(role(row), []) if same_place(merged[at], row)), None)
        marks = dict(researchId=row['id'], **{name: row[name] for name in ('researchVisa', 'researchNotes', 'researchNext', 'researchSource')})
        if at is not None:
            known = merged[at]
            other = score.canonical(row['url']) not in {score.canonical(known['url']), *score.copies(known)}
            merged[at] = {**marks, **known, 'alternates': [*(known.get('alternates') or []), *(
                [dict(id=row['id'], url=row['url'], location=row['location'])] if other else [])]}
            index(at)
            continue
        if row['id'] in ids:
            row['id'] = marks['researchId'] = derived(url)
        kept, dropped = ([], [dict(reasons=ruled[url])]) if url in ruled else eligibility.screen([row], status)
        if dropped:
            out[url] = left_out(row, row['researchVisa'], dropped[0]['reasons'])
            continue
        ids.add(row['id'])
        merged.append({**kept[0], **marks, **({'researchClosed': closed[url]} if url in closed else {})})
        index(len(merged) - 1)
    print('[research]', len(merged) - len(feed['jobs']), 'jobs added,', sum('researchId' in row for row in merged), 'marked,', len(out), 'left out')
    return dict(feed, jobs=merged, leftOut=list(out.values()))


def kept(leads, live):
    """Research jobs the user saved or applied to that have since left the agent's files, rebuilt from their leads."""
    shown = {name for row in live for name in (row['id'], score.key(row), *score.copies(row))}
    return [dict(dict.fromkeys(('company', 'title', 'location', 'url'), ''),
                 **{name: value for name, value in lead.items() if name not in (*score.derived, *pipeline.owned, 'version')})
            for lead in leads if lead.get('researchId')
            and not {lead['id'], (lead.get('link') or {}).get('id'), score.canonical(lead.get('url')), *score.copies(lead)} & shown]


def dated(value):
    for unit, patterns in formats:
        for pattern in patterns:
            try:
                return datetime.strptime(value, pattern).date(), unit
            except ValueError:
                pass
    return None, None


def age(day, unit, today):
    """How old a note is, no finer than the date it gives."""
    if not day:
        return 'Age unknown'
    days, months = (today - day).days, 12 * (today.year - day.year) + today.month - day.month
    if unit == 'day' and days < 60:
        return 'Today' if days <= 0 else f"{days} day{'s' * (days > 1)} old"
    if unit != 'year' and months < 24:
        return 'This month' if months <= 0 else f"{months} month{'s' * (months > 1)} old"
    years = today.year - day.year if unit == 'year' else months // 12
    return 'This year' if years <= 0 else f"{years} year{'s' * (years > 1)} old"


def notes(now=None):
    today, found = pipeline.local(now or datetime.now(timezone.utc)), []
    rows = read(notes_file)
    for entry in rows if isinstance(rows, list) else []:
        if not isinstance(entry, dict) or not (text(entry, 'title') and text(entry, 'insight')):
            continue
        written = text(entry, 'date')
        day, unit = dated(written)
        found.append((day or date.min, dict({name: text(entry, name) for name in ('title', 'insight', 'action', 'source')}, date=written,
                                            url=link(entry), age=age(day, unit, today))))
    return [note for _, note in sorted(found, key=lambda item: item[0], reverse=True)]


def get(url):
    return (dict(notes=notes()), 200) if url == '/community' else None
