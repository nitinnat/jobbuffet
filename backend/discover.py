import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from threading import Thread
from time import sleep
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import careers
import db
import eligibility
import immigration
import paths
import score
import sponsors
import user

boards = json.loads(paths.config('sources.json').read_text())
platforms = {
    'Greenhouse': ('gh', 'https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true'),
    'Ashby': ('ashby', 'https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true'),
    'Lever': ('lever', 'https://api.lever.co/v0/postings/{}?mode=json'),
    'SmartRecruiters': ('sr', 'https://api.smartrecruiters.com/v1/companies/{}/postings'),
    'Workable': ('wk', 'https://apply.workable.com/api/v1/widget/accounts/{}?details=true'),
    'Workday': ('wd', None),
    'Amazon': ('amzn', None),
}
leadership = re.compile(r'\b(?:founding|lead|head of|director|vp of|engineering manager|manager,? (?:software |machine learning |ai |ml )?engineering)\b',re.I)

def plain(raw):
    return ' '.join(html.unescape(re.sub('<[^>]*>', ' ',html.unescape(raw))).split())


def tidy(text):
    return '\n'.join(filter(None, (' '.join(line.split()) for line in text.split('\n'))))


def lines(raw):
    breaks = re.sub(r'(?i)<(?:br|/p|/li|/h\d|/div|/ul|/ol|/tr)\b[^>]*>', '\n', html.unescape(raw))
    return tidy(html.unescape(re.sub('<[^>]*>', ' ', breaks)))

cap = 12000

interval = timedelta(hours=1)
tables = dict(jobs='openings', excluded='openings_excluded', sources='openings_sources')


def load():
    """The feed the last scan left, from one moment."""
    with db.reading():
        return dict(dict(checked=None), **db.document('feed', {}), **{field: db.rows(table, 'ORDER BY _order') for field, table in tables.items()})


def save(feed):
    """Replaces the feed in one transaction, writing only the rows that changed. Of two postings with one id the first stays."""
    with db.transaction() as connection:
        before = load()
        for field, table in tables.items():
            key, rows = 'id' if field == 'jobs' else '_order', {}
            stored = {row.get(key, order): (order, row) for order, row in enumerate(before[field])}
            for order, row in enumerate(feed.get(field, [])):
                rows.setdefault(row.get(key, order), (order, row))
            for name, (order, row) in rows.items():
                if stored.pop(name, None) != (order, row):
                    db.put(table, row, _order=order)
            connection.executemany(f'DELETE FROM {table} WHERE {key} = ?', [(name,) for name in stored])
        db.put_document('feed', {field: value for field, value in feed.items() if field not in tables})


def start_scheduler(callback):
    def schedule():
        checked = None
        due = datetime.now(timezone.utc)
        while True:
            latest = db.document('feed', {}).get('checked')
            if latest != checked:
                checked = latest
                due = datetime.fromisoformat(checked) + interval
                print('[schedule] next check', due.isoformat())
            remaining = (due - datetime.now(timezone.utc)).total_seconds()
            if remaining <= 0:
                print('[schedule]', 'started' if callback() else 'scan already running')
                sleep(30)
            else:
                sleep(min(remaining, 60))

    Thread(target=schedule, daemon=True, name='employer-refresh').start()


def trimmed(body):
    start = re.search(r'\b(?:about the role|in this role|the opportunity|about the team|what you.ll do|your responsibilities)\b', body, re.I)
    text = body[start.end():].strip(' :.·\n') if start and start.start() < 1800 else body
    # a short sentence lead-in ("Acme is an") goes with the boilerplate; a longer run of text before it stays
    text = re.split(r'(?:(?:^|(?<=[.\n:]))[^.\n:]{0,150})?\b(?:equal (?:employment )?opportunity employer|benefits and perks|privacy notice for applicants)\b', text, maxsplit=1, flags=re.I)[0].strip() or body
    return text[:cap].strip(), len(text) > cap


def description(body):
    return trimmed(body)[0]


def posting(platform, row, company):
    if platform == 'SmartRecruiters':
        place = row['location']
        location = place['fullLocation'] + (' (Remote)' if place.get('remote') else '')
        sections = (row.get('jobAd') or {}).get('sections') or {}
        body = '\n'.join(lines(sections[name]['text']) for name in ('jobDescription', 'qualifications', 'additionalInformation')
                         if (sections.get(name) or {}).get('text'))
        return (row['name'], location, row.get('postingUrl') or f"https://jobs.smartrecruiters.com/{row['company']['identifier']}/{row['id']}",
                body, company, row.get('releasedDate'), None, '')
    if platform == 'Workable':
        location = ' · '.join(dict.fromkeys(', '.join(filter(None, [place.get('city'), place.get('region'), place.get('country')]))
                                            for place in row.get('locations') or [] if not place.get('hidden')))
        if row.get('telecommuting') and not re.search('remote', location, re.I):
            location = f'{location} (Remote)' if location else 'Remote'
        return row['title'], location, row['url'], lines(row.get('description') or ''), company, row.get('published_on'), None, ''
    if platform == 'Greenhouse':
        return (row['title'], row['location']['name'], row['absolute_url'], lines(row.get('content') or ''),
                company, row.get('first_published'), row.get('updated_at'), '')
    if platform == 'Ashby':
        location = ' · '.join(dict.fromkeys(filter(None, [row.get('location'), *(
            item.get('location') for item in row.get('secondaryLocations') or []
        )])))
        if row.get('isRemote'):
            country = ((row.get('address') or {}).get('postalAddress') or {}).get('addressCountry')
            if country and not re.search(r'\b'+re.escape(country)+r'\b', location, re.I):
                location = f'{location} ({country})' if location else country
            if not re.search(r'remote', location, re.I):
                location = f'{location} (Remote)' if location else 'Remote'
        pay = (row.get('compensation') or {}).get('scrapeableCompensationSalarySummary')
        return (row['title'], location, row['jobUrl'], tidy(row.get('descriptionPlain') or ''),
                company, row.get('publishedAt'), None, pay)
    categories = row.get('categories') or {}
    location = ' · '.join(categories.get('allLocations') or [categories.get('location') or ''])
    country = row.get('country')
    if row.get('workplaceType') == 'remote':
        if country and not re.search(r'\b'+re.escape(country)+r'\b', location, re.I):
            location = f'{location} ({country})' if location else country
        if location.strip().lower() != 'remote' and not re.search(r'remote', location, re.I):
            location = f'{location} (Remote)' if location else 'Remote'
    parts = [row.get('descriptionPlain'), *(text for part in row.get('lists') or []
                                            for text in (part.get('text'), lines(part.get('content') or ''))),
             row.get('additionalPlain')]
    posted = datetime.fromtimestamp(row['createdAt']/1000, timezone.utc).date().isoformat() if row.get('createdAt') else None
    salary = row.get('salaryRange') or {}
    pay = ''
    if salary.get('currency') == 'USD' and salary.get('interval') == 'per-year' and salary.get('min') and salary.get('max'):
        pay = f"${salary['min']:,.0f} – ${salary['max']:,.0f}"
    return row['text'], location, row['hostedUrl'], tidy('\n'.join(filter(None, parts))), company, posted, None, pay


def tagged(title, source):
    """The kinds of work a title names. Early in a career most titles name none ("Software Engineer, New Grad"), so there the
    title's role family counts, unless it names a level out of reach."""
    tags = [k for k,v in user.current()['roles']['tags'].items() if re.search(v,title,re.I)]
    if not tags and user.band() and not re.search(user.current()['level']['above'], title) and score.wanted(title):
        tags = score.family(title)[:1]
    return tags + [tag for tag in source.get('tags', []) if tag not in tags]


def get(url):
    with urlopen(Request(url, headers={'User-Agent':'JobDiscovery/1.0', 'Accept':'application/json'}), timeout=16) as response:
        return json.load(response)


def role(title):
    return re.search(user.current()['roles']['titles'], title, re.I)


def wanted(title, location, source):
    return (any(re.search(v, location, re.I) for v in user.markets().values()) and tagged(title, source)
            and (leadership.search(title) or role(title)))


def smartrecruiters(source, url):
    # the listing has no descriptions, so only postings the scan would keep are read in full
    rows = []
    while True:
        page = get(f'{url}?country=us&limit=100&offset={len(rows)}')
        rows += page['content']
        if not page['content'] or len(rows) >= page['totalFound']:
            break
    keep = [row for row in rows if wanted(row['name'], posting('SmartRecruiters', row, '')[1], source)]
    with ThreadPoolExecutor(4) as pool:
        details = dict(zip((row['id'] for row in keep), pool.map(lambda row: get(f"{url}/{row['id']}"), keep)))
    return [details.get(row['id'], row) for row in rows]


def fetch(source, url):
    platform, company = source['platform'], source['name']
    if platform == 'SmartRecruiters':
        rows = smartrecruiters(source, url)
    else:
        payload = get(url)
        rows = payload if platform == 'Lever' else payload['jobs']
    return [(str(row['shortcode'] if platform == 'Workable' else row['id']), *posting(platform, row, company)) for row in rows
            if not (platform == 'Ashby' and row.get('isListed') is False)]


def scan(source, cache=None, stored=()):
    platform, board, company = source['platform'], source['slug'], source['name']
    prefix, endpoint = platforms[platform]
    key, url = (f'{prefix}-{board}-', endpoint.format(board)) if endpoint else careers.site(source)
    status = dict(name=platform+' · '+company, key=key, url=url, checked=datetime.now(timezone.utc).isoformat())
    print('[scan] checking', status['name'])
    try:
        if endpoint:
            rows = fetch(source, url)
        else:
            found = careers.read(
                source, status, places='|'.join(user.markets().values()), details=careers.Store() if cache is None else cache, stored=stored,
                wanted=lambda title: tagged(title, source) and (leadership.search(title) or role(title))
                and not eligibility.off_family_title(title) and not eligibility.management_title(title))
            rows = [(id, title, location, link, lines(body), company, posted, None, pay) for id, title, location, link, body, posted, pay in found]
        ids = [row[0] for row in rows]
        jobs, markets = [], user.markets()
        for id, title, location, url, text, company, posted, updated, pay in rows:
            body = ' '.join(text.split())
            title = plain(title)
            cities = [k for k,v in markets.items() if re.search(v,location,re.I)]
            tags = tagged(title, source)
            leader = leadership.search(title)
            if not cities or not tags or not (leader or role(title)):
                continue
            if leader:
                tags.append('Leadership')
                if re.search(r'\bfounding\b',title,re.I) or re.search(r'\b(?:we are|we.re) (?:an? )?(?:early.stage |venture.backed |series [abc] )?startup\b',body,re.I):
                    tags.append('Startup leadership')
            if re.search(r'staff|principal',title,re.I):
                tags.append('Staff-level roles')
            salary = re.search(r'\$[1-9]\d{2}(?:,\d{3}|[kK])\s*(?:USD)?\s*[-–—]\s*\$[1-9]\d{2}(?:,\d{3}|[kK])',body)
            details, cut = trimmed(text)
            jobs.append(dict(id=key+id, postingId=id, company=company, title=title,
                url=url, location=location, cities=cities, tags=tags, source=status['name'],
                pay=pay or (salary.group() if salary else 'See posting'),
                visa='Conditional' if re.search('we (?:do )?sponsor visas',body,re.I) else 'Unknown',
                visaText=sponsors.visa_text(body),
                posted=(posted or '')[:10], updated=(updated or '')[:10], description=details, descriptionCut=cut,
                notes=' '.join(details[:390].split())+('…' if len(details)>390 else ''), stage='Saved',
                next=immigration.next_step(), body=body))
        status.update(total=status.get('total', len(ids)), result=f'{len(jobs)} potential matches', ok=True, ids=ids)
        print('[scan] checked', status['name'], status['total'], 'postings', len(jobs), 'matches')
        return status, jobs
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('[scan] failed', status['name'], str(exc))
        return dict(status, result=str(exc), ok=False), []


def canonical(url):
    parts = urlsplit(url.strip())
    query = urlencode(sorted(pair for pair in parse_qsl(parts.query) if not pair[0].startswith('utm_')))
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip('/'), query, ''))


def on_board(job):
    return job.get('source', '').partition(' · ')[0] in platforms


def same_role(a, b):
    """By words: by letters, two long texts take a second to compare."""
    return SequenceMatcher(None, (a.get('description') or '').split(), (b.get('description') or '').split(), autojunk=False).ratio() >= .8


def dedupe(jobs):
    """One record per URL and per role. Postings are one role when company and title match and the descriptions
    are near-identical, so same-title openings on different teams stay apart. Live wins over stale, an employer
    board over an aggregator, then the earliest seen."""
    kept, urls, roles = [], {}, {}
    for job in sorted(jobs, key=lambda job: (bool(job.get('stale')), not on_board(job), job.get('firstSeen') or '', job['id'])):
        url, company = canonical(job['url']), sponsors.normalize(job['company'])
        peers = roles.setdefault((company, re.sub(r'[^a-z0-9]+', ' ', job['title'].lower()).strip()), []) if company else []
        first = urls.get(url) or next((peer for peer in peers if same_role(peer, job)), None)
        if first is None:
            first = job
            job.update(locations=[place for place in job['location'].split(' · ') if place], alternates=[])
            kept.append(job)
            peers.append(job)
        elif not job.get('stale'):
            if on_board(job) or not on_board(first):
                first['locations'] += [place for place in job['location'].split(' · ') if place and place not in first['locations']]
                first['location'] = ' · '.join(first['locations'])
                first['cities'] = [city for city in user.markets() if city in first['cities'] + job['cities']]
            if url != canonical(first['url']):
                first['alternates'].append(dict(id=job['id'], url=job['url'], location=job['location']))
        urls.setdefault(url, first)
    return kept


reading = dict(total=0, done=[])


def progress():
    """How far the running or latest scan is through the job boards."""
    return dict(total=reading['total'], done=len(reading['done']), matches=sum(reading['done']))


def refresh():
    import cascade
    from community_boards import sources

    print('[refresh] checking boards', len(boards))
    previous = load()
    seen = {item['id']:row.get('firstSeen', previous['checked']) for row in previous['jobs']
            for item in [row, *row.get('alternates', [])]}
    report = {'sources':[], 'jobs':[]}
    details = careers.Store(kept=True)
    reading.update(total=len(boards), done=[])

    def read(source):
        found = scan(source, details, seen)
        reading['done'].append(len(found[1]))
        return found

    with ThreadPoolExecutor(10) as pool:
        community = pool.submit(sources)
        results = list(pool.map(read, boards)) + community.result()
    for status, rows in results:
        report['sources'].append(status)
        current = {row['id'] for row in rows}
        inventory = set(status.get('ids', []))
        for row in rows:
            row['firstSeen'] = seen.get(row['id'], status['checked'])
            row['lastSeen'] = status['checked']
            report['jobs'].append(row)
        # board rows are matched on the id prefix: display names in sources.json can change
        board = 'key' in status
        renamed = dict(source=status['name'], company=status['name'].partition(' · ')[2]) if board else {}
        for row in previous['jobs']:
            owned = row['id'].startswith(status['key']) if board else row['source'] == status['name']
            if not owned or row['id'] in current:
                continue
            posting_id = row.get('postingId') or row['id'].rsplit('-', 1)[-1]
            if not status['ok']:
                report['jobs'].append(dict(row, **renamed, stale=True, archiveReason=row.get('archiveReason', 'Source unavailable')))
            elif board and posting_id not in inventory:
                # a listing cut short by a cap says nothing about the postings it did not reach
                aged = row.get('posted') and row['posted'] < status.get('since', '')
                report['jobs'].append(dict(row, **renamed) if status.get('partial') else dict(
                    row, **renamed, stale=True, archiveReason='Older than the search window' if aged else 'No longer listed'))
    cascade.review([job for job in report['jobs'] if not job.get('stale')])
    eligible, report['excluded'] = eligibility.screen(report['jobs'])
    report['jobs'] = dedupe(eligible)
    sponsors.attach(report['jobs'])
    checked = datetime.now(timezone.utc)
    report['checked'] = checked.isoformat()
    # when the first scan ended: only a role first seen after it is new. One that found nothing does not count
    report['first'] = (previous.get('first') or min(filter(None, (row.get('firstSeen') for row in previous['jobs'])), default=report['checked'])
                       ) if previous['jobs'] else report['checked']
    report['nextScan'] = (checked+interval).isoformat()
    save(report)
    print('[refresh] complete', len(report['jobs']), 'jobs', len(eligible)-len(report['jobs']), 'duplicates merged',
          len(report['excluded']), 'excluded', sum(s['ok'] for s in report['sources']), 'reachable sources',
          sum(not s['ok'] for s in report['sources']), 'failed boards')

if __name__=='__main__':
    refresh()
