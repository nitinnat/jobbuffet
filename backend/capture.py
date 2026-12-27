import re
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import db
import discover
import eligibility
import immigration
import pipeline
import score
import sponsors
import store
import user

config = dict(text=20000, field=300, url=2048, title=300, body=256 * 1024, pending=20, hours=24)
inbox = '/capture'
# each cross-origin inbox, the box its pending captures are kept in and the app address they land on
boxes = {inbox: ('posting', '/#capture?id='), '/capture/people': ('people', '/#people?capture=')}
route = re.compile(r'/capture/(?:read|claim|save)')
fields = ('company', 'title', 'url', 'location', 'pay')
web_url = re.compile(r'https?://[^\s\x00-\x1f\x7f]+', re.I)
labelled = {
    'title': r'job title|title|role|position',
    'company': r'company(?: name)?|employer|organi[sz]ation',
    'location': r'locations?|office|work location',
    'pay': r'salary(?: range)?|pay(?: range)?|base pay(?: range)?|compensation|base salary',
}
figure = r'\d{2,3}(?:,\d{3}(?:\.\d\d)?|(?:\.\d+)?\s?[kK])(?:\s?/\s?(?:yr|year))?'
pay_range = re.compile(rf'\$\s?({figure})\s*(?:-|–|—|to)\s*\$?\s?({figure})')
title_word = re.compile(r'\b(?:engineer|scientist|developer|architect)s?\b|technical staff', re.I)
boards = re.compile(r'(?:(?:job-)?boards\.greenhouse\.io|jobs\.lever\.co|jobs\.ashbyhq\.com|apply\.workable\.com)/([\w-]+)', re.I)
about = re.compile(r'^(?i:about) ((?!(?i:the|this|you|us|our)\b)[A-Z][\w&.\'’ -]{1,40}?)\s*:?\s*$', re.M)
states = 'A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]'
# a whole line, or a part of one, that is only a place: "Portland, OR", "Remote (US)", "Hybrid"
spot = re.compile(rf"(?:[A-Z][\w.'’ -]{{1,40}}, (?:{states})|(?i:fully remote|remote|hybrid|on-?site))"
                   r"(?:\s*[(,/–-].{0,40}|\s+(?i:in|within|us|usa|united states)\b.{0,30})?")
divided = re.compile(r'\s+[-–—|·•]\s+')
page_titles = [
    re.compile(r'^(?P<title>.+?) \| (?P<company>[^|]+?) \| LinkedIn$'),
    re.compile(r'^Job Application for (?P<title>.+) at (?P<company>.+)$'),
    re.compile(r'^(?P<title>.+?) @ (?P<company>.+)$'),
]


def text(item, key, limit, required=False):
    value = item.get(key, '')
    if not isinstance(value, str) or len(value) > limit or required and not value.strip():
        raise ValueError(f'{key} must be text of at most {limit} characters')
    return value.strip()


def link(value, required=False):
    if (value or required) and not (len(value) <= config['url'] and web_url.fullmatch(value) and urlsplit(value).hostname):
        raise ValueError('url must be an http or https address')
    return value


def found(value, source):
    return dict(value=' '.join(value.split())[:config['field']], source=' '.join(source.split())[:160])


def line_of(posting, start):
    return posting[posting.rfind('\n', 0, start) + 1:(posting.find('\n', start) + 1 or len(posting) + 1) - 1]


def pay(match):
    return ' – '.join('$' + re.sub(r'\s|\.00\b|/(?:yr|year)', '', part).upper() for part in match.groups())


def extract(posting, url='', page=''):
    """Company, title, location and pay with the line each came from: labelled lines first, then the page title and
    the posting URL, then unlabelled patterns."""
    result = {}
    for key, label in labelled.items():
        if match := re.search(rf'^[ \t*•-]*(?:{label})\s*[:\-–]\s*(\S.{{1,150}}?)\s*$', posting, re.I | re.M):
            value = pay_range.search(match[1]) if key == 'pay' else None
            result[key] = found(pay(value) if value else match[1], match[0])
    named = next((match for pattern in page_titles if (match := pattern.match(re.sub(r'^\(\d+\)\s*', '', page.strip())))), None)
    for key in ('title', 'company'):
        if named and key not in result:
            result[key] = found(named[key], 'Page title: ' + page)
    if 'company' not in result and (slug := boards.search(url)):
        known = sponsors.index().get(sponsors.normalize(slug[1]))
        result['company'] = found(known['name'] if known else slug[1].replace('-', ' ').title(), 'Posting URL: ' + url)
    if 'company' not in result and (match := about.search(posting)):
        result['company'] = found(match[1], match[0])
    heads = [line.strip() for line in posting.splitlines() if line.strip()][:5]
    if 'title' not in result and (head := next((line for line in heads if len(line) <= 100 and not re.search(r'[/›>|]|\.$', line)
                                                and (title_word.search(line) or discover.leadership.search(line))), None)):
        result['title'] = found(head, head)
    if 'pay' not in result and (match := pay_range.search(posting)):
        result['pay'] = found(pay(match), line_of(posting, match.start()))
    known = [pattern for pattern in user.named_places() if pattern != user.markets().get('Remote')]
    for head in heads:
        first, *rest = [part.strip() for part in divided.split(head)]
        where = next((part for part in rest if spot.fullmatch(part) or any(re.fullmatch(pattern, part, re.I) for pattern in known)), None)
        if spot.fullmatch(first):
            result.setdefault('location', found(head, head))
        elif where and len(first) <= 60 and not any(re.fullmatch(label, first, re.I) for label in labelled.values()):
            result.setdefault('location', found(where, head))
            if not title_word.search(first) and first != result.get('title', {}).get('value'):
                result.setdefault('company', found(first, head))
    if 'location' not in result:
        lines = (line for line in posting.splitlines() if len(line) <= 120)
        if place := next((line for line in lines if any(re.search(pattern, line, re.I) for pattern in user.named_places())), None):
            result['location'] = found(place if len(place) <= 60 else next(
                re.search(pattern, place, re.I)[0] for pattern in user.named_places() if re.search(pattern, place, re.I)), place)
    return result


def lead(values, posting, today):
    body = ' '.join(posting.split())
    details, cut = discover.trimmed(discover.tidy(posting)) if posting else ('', False)
    host = (urlsplit(values['url']).hostname or '').removeprefix('www.')
    job = dict(company=values['company'], title=values['title'], url=values['url'], location=values['location'],
               pay=values['pay'] or 'See posting', cities=[name for name, pattern in user.markets().items()
                                                           if re.search(pattern, values['location'], re.I)],
               visa='Conditional' if re.search('we (?:do )?sponsor visas', body, re.I) else 'Unknown',
               visaText=sponsors.visa_text(body), description=details, descriptionCut=cut, notes='',
               source=('LinkedIn' if host.endswith('linkedin.com') else host) if posting else 'Added by hand',
               posted=today.isoformat(), next=immigration.next_step())
    if note := eligibility.caution(job['title'], job['location'], body):
        job['caution'] = note
    return job, eligibility.check(job['company'], job['title'], job['location'], body)[1]


def checked(item):
    values = {key: text(item, key, config['field']) for key in fields}
    link(values['url'])
    return values, text(item, 'description', config['text'])


def read(item, now):
    values, posting = checked(item)
    extracted = extract(posting, values['url'], text(item, 'page', config['title']))
    values = {key: values[key] or extracted.get(key, {}).get('value', '') for key in fields}
    job, reasons = lead(values, posting, now.date())
    rated = score.attach(sponsors.attach([job]))[0] if values['title'] else None
    print('[capture.read] chars', len(posting), 'found', sorted(extracted), 'reasons', len(reasons))
    return dict(found=extracted, reasons=reasons, caution=job.get('caution', ''),
                score=rated and rated['score'], factors=rated and rated['factors'], sponsor=rated and rated['sponsor']), 200


@store.locked
def save(item, now):
    values, posting = checked(item)
    if not (values['company'] and values['title']):
        raise ValueError('company and title are required')
    link(values['url'], required=True)
    leads = pipeline.load()
    key = score.canonical(values['url'])
    if existing := next((row for row in leads if row.get('url') and score.canonical(row['url']) == key), None):
        print('[capture.save] already saved', existing['id'])
        return existing, 200
    job, reasons = lead(values, posting, now.date())
    if reasons and item.get('override') is not True:
        return dict(reasons=reasons), 422
    job = pipeline.validate(pipeline.edited(None, dict(job, id='cap-' + uuid4().hex[:12], stage='Saved'), now))
    job['version'] = 1
    leads.insert(0, job)
    pipeline.save(leads)
    print('[capture.save] created', job['id'], 'chars', len(posting), 'screened', len(reasons))
    return job, 200


def pending(now, box):
    rows = db.rows('captures', 'WHERE _box = ? ORDER BY _order', box)
    return [row for row in rows if datetime.fromisoformat(row['at']) > now - timedelta(hours=config['hours'])]


def keep(rows, box):
    db.fill('captures', rows[:config['pending']], _box=box)


@store.locked
def taken(item, now, box='posting'):
    row = next((row for row in pending(now, box) if row['id'] == item.get('id')), None)
    if row:
        with db.transaction() as connection:
            connection.execute('DELETE FROM captures WHERE _box = ? AND id = ?', (box, row['id']))
    return row


@store.locked
def claim(item, now):
    row = taken(item, now)
    return (dict(url=row['url'], page=row['page'], description=row['text']), 200) if row else (dict(error='no such capture'), 404)


def receive(headers, read, now=None, box=inbox):
    """The bookmarklet's cross-origin form post. It can only add a pending capture, which the owner opens and confirms
    in the app; it never writes a lead and its reply is a redirect, so the sending page reads nothing back."""
    now = now or datetime.now(timezone.utc)
    if (headers.get('Content-Type') != 'application/x-www-form-urlencoded' or headers.get('Sec-Fetch-Mode', 'navigate') != 'navigate'
            or headers.get('Sec-Fetch-Dest', 'document') != 'document'):
        return 403, None
    try:
        form = parse_qs(read().decode(), keep_blank_values=True, strict_parsing=True, max_num_fields=3)
        if set(form) != {'url', 'page', 'text'} or any(len(values) != 1 for values in form.values()):
            raise ValueError('url, page and text once each')
        # form encoding sends each newline as CRLF, so a page trimmed to the limit can arrive longer than it
        item = {key: values[0].replace('\r\n', '\n') for key, values in form.items()}
        item['text'] = item['text'].strip()[:config['text']]
        row = dict(id=token_urlsafe(12), at=now.isoformat(), url=link(text(item, 'url', config['url']), required=True),
                   page=text(item, 'page', config['title']), text=text(item, 'text', config['text'], required=True))
    except ValueError as error:
        print('[capture.receive] rejected', error)
        return 422, None
    name, landing = boxes[box]
    with store.lock:
        keep([row, *pending(now, name)], name)
    print('[capture.receive] pending', box, row['id'], 'chars', len(row['text']))
    return 303, landing + row['id']


def post(url, item, now=None):
    if not isinstance(item, dict):
        raise ValueError('body must be an object')
    now = now or datetime.now(timezone.utc)
    return dict(read=lambda: read(item, now), claim=lambda: claim(item, now), save=lambda: save(item, now))[url.rpartition('/')[2]]()
