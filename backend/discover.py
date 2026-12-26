import html
import json
import re
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from hashlib import sha256
from threading import Thread
from time import monotonic, sleep
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
import careers
import db
import eligibility
import immigration
import paths
import score
import sponsors
import store
import user

platforms = {
    'Greenhouse': ('gh', 'https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true'),
    'Ashby': ('ashby', 'https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true'),
    'Lever': ('lever', 'https://api.lever.co/v0/postings/{}?mode=json'),
    'SmartRecruiters': ('sr', 'https://api.smartrecruiters.com/v1/companies/{}/postings'),
    'Workable': ('wk', 'https://apply.workable.com/api/v1/widget/accounts/{}?details=true'),
    'Workday': ('wd', None),
    'Amazon': ('amzn', None),
}
# read with searches narrowed to the profile
narrowed = ('SmartRecruiters', 'Workday')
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
# the first scan shows what it has after `soon` seconds, then every `step`
soon, step = 5, 10
tables = dict(jobs='openings', excluded='openings_excluded', sources='openings_sources')
# the most one answer of a board may take
most = dict(bytes=64 << 20, seconds=90)
file = {}
# boards just looked up (sources.find), by id prefix, with what they answered, so adding one does not ask it again
offers, offered = {}, 600


def base():
    """The shipped list, or the data folder's own sources.json in its place, read again when the file changes. One
    that is broken or half-written changes nothing until it is whole."""
    path = paths.config('sources.json').absolute()
    if file.get('stamp') != (stamp := (path, store.stamp(path))):
        try:
            file.update(boards=json.loads(path.read_text()), stamp=stamp)
        except ValueError as error:
            if file.get('stamp', [None])[0] != path:
                raise
            print('[sources] kept the list as it was:', path.name, error)
            file['stamp'] = stamp
    return file['boards']


def listed():
    """Every board on the list: the base and what the person added over it (document `sources`)."""
    known = {site(source)[0].casefold() for source in base()}
    return base() + [dict(source, added=True) for source in db.document('sources', {}).get('added', [])
                     if site(source)[0].casefold() not in known]


def off():
    """The id prefixes of the boards turned off or removed. The feed keeps their postings, unseen (`shown`), so that one turned
    on again is as it was; a removed board's go with the next scan."""
    return db.document('sources', {}).get('off', [])


def boards():
    """The boards a scan asks."""
    without = off()
    return [source for source in listed() if site(source)[0] not in without]


def named(source):
    return source['platform'], source['slug']


def shown(feed):
    keys = off()
    return dict(feed, jobs=[row for row in feed['jobs'] if not any(of(row, key) for key in keys)],
                sources=[status for status in feed['sources'] if status.get('key') not in keys]) if keys else feed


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
        while True:
            feed = db.document('feed', {})
            latest = feed.get('checked')
            due = datetime.fromisoformat(latest) + interval if latest and not outdated(feed) else datetime.now(timezone.utc)
            if latest != checked:
                checked = latest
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
        body, deadline = bytearray(), monotonic() + most['seconds']
        while chunk := response.read1(1 << 16):
            body += chunk
            if len(body) > most['bytes'] or monotonic() > deadline:
                raise ValueError('The answer is too large or too slow')
    return json.loads(body)


def role(title):
    return re.search(user.current()['roles']['titles'], title, re.I)


def wanted(title, location, source):
    return (any(re.search(v, location, re.I) for v in user.markets().values()) and tagged(title, source)
            and (leadership.search(title) or role(title)))


def labels(title, location, body, source):
    """The markets and tags of a posting the profile keeps, or None."""
    if not wanted(title, location, source):
        return None
    cities, tags = [k for k,v in user.markets().items() if re.search(v,location,re.I)], tagged(title, source)
    if leadership.search(title):
        tags.append('Leadership')
        if re.search(r'\bfounding\b',title,re.I) or re.search(r'\b(?:we are|we.re) (?:an? )?(?:early.stage |venture.backed |series [abc] )?startup\b',body,re.I):
            tags.append('Startup leadership')
    if re.search(r'staff|principal',title,re.I):
        tags.append('Staff-level roles')
    return dict(cities=cities, tags=tags)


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


def site(source):
    prefix, endpoint = platforms[source['platform']]
    return (f"{prefix}-{source['slug']}-", endpoint.format(source['slug'])) if endpoint else careers.site(source)


def asked(source):
    """Names a board's answer in `raw`: Amazon is asked other searches early in a career."""
    return site(source)[0], user.band() if source['platform'] == 'Amazon' else None


def scan(source, cache=None, stored=(), raw=None, halt=lambda: False):
    """A board's status and the postings the profile keeps. `raw` holds what boards answered, to sift again under another
    profile; the platforms in `narrowed` are asked only for what the profile keeps, so they are read again instead."""
    platform, company = source['platform'], source['name']
    key, url = site(source)
    status = dict(name=platform+' · '+company, key=key, url=url, checked=datetime.now(timezone.utc).isoformat())
    name = asked(source)
    held = raw and raw.get(name)
    if not held:
        print('[scan] checking', status['name'])
    try:
        if held:
            status, rows = dict(held[0]), held[1]
        elif platforms[platform][1]:
            rows = fetch(source, url)
        else:
            found = careers.read(
                source, status, places='|'.join(user.markets().values()), details=careers.Store() if cache is None else cache, stored=stored, halt=halt,
                wanted=lambda title: tagged(title, source) and (leadership.search(title) or role(title))
                and not eligibility.off_family_title(title) and not eligibility.management_title(title))
            rows = [(id, title, location, link, lines(body), company, posted, None, pay) for id, title, location, link, body, posted, pay in found]
        if raw is not None and platform not in narrowed:
            raw[name] = dict(status), rows
        ids = [row[0] for row in rows]
        jobs = []
        for id, title, location, url, text, company, posted, updated, pay in rows:
            title = plain(title)
            if not wanted(title, location, source):
                continue
            body = ' '.join(text.split())
            details, cut = trimmed(text)
            jobs.append(dict(id=key+id, postingId=id, company=company, title=title,
                url=url, location=location, **labels(title, location, body, source), source=status['name'],
                pay=pay or score.listed_pay(body) or 'See posting',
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
    board over an aggregator, then the earliest seen. The record keeps the day any of them was first seen."""
    kept, urls, roles = [], {}, {}
    for job in sorted(jobs, key=lambda job: (bool(job.get('stale')), not on_board(job), job.get('firstSeen') or '', job['id'])):
        url, company = canonical(job['url']), sponsors.normalize(job['company'])
        peers = roles.setdefault((company, ' '.join(re.findall(r'[^\W_]+', job['title'].lower()))), []) if company else []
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
        if job.get('firstSeen') and first.get('firstSeen'):
            first['firstSeen'] = min(first['firstSeen'], job['firstSeen'])
        urls.setdefault(url, first)
    return kept


reading = dict(total=0, done=[])


def progress():
    """How far the running or latest scan is through the job boards."""
    return dict(total=reading['total'], done=len(reading['done']), matches=sum(reading['done']))


def keeps():
    """What decides which postings a scan keeps."""
    found = user.current()
    early = [found['level'], found['roles']] if user.band() else None
    return sha256(json.dumps([user.markets(), found['roles']['titles'], found['roles']['tags'], found['blockedCompanies'],
                              immigration.current(), early]).encode()).hexdigest()[:16]


def outdated(feed):
    """Whether setup changed what a scan keeps since this feed was read. `draft` is on a feed read before setup was finished."""
    return 'draft' in feed and feed['draft'] != keeps()


def unsettled():
    """Whether the feed has nothing to show yet: until the first setup is finished, and then until a scan has sifted it by the
    profile that was saved."""
    import setup
    return setup.needed() or outdated(db.document('feed', {}))


def compiled(previous, seen, results, final=True, waiting=()):
    """The feed these sources make. `waiting` are the rows of `previous` that none of them speaks for (`unanswered`)."""
    import cascade

    report = {'sources':[], 'jobs':[]}
    for status, rows in results:
        report['sources'].append(status)
        current = {row['id'] for row in rows}
        inventory = set(status.get('ids', []))
        for row in rows:
            report['jobs'].append(dict(row, firstSeen=seen.get(row['id'], status['checked']), lastSeen=status['checked']))
        # board rows are matched on the id prefix: display names in sources.json can change
        board = 'key' in status
        renamed = dict(source=status['name'], company=status['name'].partition(' · ')[2]) if board else {}
        for row in previous['jobs']:
            if not owned(row, status) or row['id'] in current:
                continue
            posting_id = row.get('postingId') or row['id'].rsplit('-', 1)[-1]
            if not status['ok']:
                report['jobs'].append(dict(row, **renamed, stale=True, archiveReason=row.get('archiveReason', 'Source unavailable')))
            elif board and posting_id not in inventory:
                # a listing cut short by a cap says nothing about the postings it did not reach
                aged = row.get('posted') and row['posted'] < status.get('since', '')
                report['jobs'].append(dict(row, **renamed) if status.get('partial') else dict(
                    row, **renamed, stale=True, archiveReason='Older than the search window' if aged else 'No longer listed'))
    if final:
        cascade.review([job for job in report['jobs'] if not job.get('stale')])
    eligible, report['excluded'] = eligibility.screen(report['jobs'])
    report['jobs'] = [*dedupe(eligible), *waiting]
    sponsors.attach(report['jobs'])
    now = datetime.now(timezone.utc)
    report.update(checked=now.isoformat() if final else None, first=now.isoformat(), nextScan=(now+interval).isoformat())
    print('[refresh]', 'complete' if final else 'so far', len(report['jobs']), 'jobs', len(eligible)+len(waiting)-len(report['jobs']), 'duplicates merged',
          len(report['excluded']), 'excluded', sum(s['ok'] for s in report['sources']), 'reachable sources',
          sum(not s['ok'] for s in report['sources']), 'failed boards')
    return report


def of(row, key):
    """Whether a posting is of the board with this id prefix. One board's prefix can start another's (acme, acme-labs)."""
    return row['id'] == key + row['postingId'] if row.get('postingId') else row['id'].startswith(key)


def owned(row, status):
    return of(row, status['key']) if 'key' in status else row['source'] == status['name']


def unanswered(previous, results, final):
    """The rows of `previous` that no source in `results` speaks for. A final feed keeps those of boards on the list: one turned
    off, or turned on too late for this scan."""
    statuses, keys = [status for status, _ in results], [site(source)[0] for source in listed()]
    return [row for row in previous['jobs'] if not any(owned(row, status) for status in statuses)
            and (any(of(row, key) for key in keys) if on_board(row) else not final)]


def refitted(rows, sources):
    """Postings sifted again by the profile as it is now, from what the feed holds of them."""
    from community_boards import tags_for

    fit, markets = [], user.markets()
    for row in rows:
        source = next((source for key, source in sources.items() if of(row, key)), None)
        if not source:
            cities = [city for city in row.get('cities') or [] if city in markets]
            if cities and (tags := tags_for(row['title'], row.get('description') or '', use_body=True)):
                fit.append(dict(row, cities=cities, tags=tags))
        elif found := labels(row['title'], row['location'], row.get('description') or '', source):
            fit.append(dict(row, **found))
    return fit


def first_seen(feed):
    return {item['id']: row.get('firstSeen', feed['checked']) for row in feed['jobs'] for item in [row, *row.get('alternates', [])]}


def refresh():
    import setup
    from community_boards import sources

    previous = load()
    seen, details = first_seen(previous), careers.Store(kept=True)
    if not (previous['checked'] and previous['jobs']) or outdated(previous):
        return first_scan(previous, seen, details)
    kept = keeps()
    draft = dict(draft=keeps()) if setup.needed() else {}
    begun, work, found = {}, {}, {}
    reading.update(total=0, done=[])
    with ThreadPoolExecutor(10) as pool:
        community = pool.submit(sources)
        while (joining := [source for source in boards() if named(source) not in begun]) or work:
            # a board added or turned on while the scan runs joins it, and its roles do not wait for the end
            late = bool(begun)
            if joining:
                print('[refresh] checking boards', len(joining))
                details.catch_up()
            for source in joining:
                begun[named(source)] = source
                work[pool.submit(ask, source, details, seen)] = named(source), late
            reading['total'] = len(begun)
            for future in wait(work, timeout=1, return_when=FIRST_COMPLETED)[0]:
                name, late = work.pop(future)
                used, found[name] = future.result()
                reading['done'].append(len(found[name][1]))
                if late:
                    join(used, *found[name], seen)
        results = [found[name] for name in begun] + community.result()
    report = compiled(previous, seen, results, waiting=unanswered(previous, results, True))
    # when the first scan ended, or the first one under other targets: only a role first seen after it is new
    if previous.get('kept', kept) == kept == keeps():
        report['first'] = previous.get('first') or min(filter(None, (row.get('firstSeen') for row in previous['jobs'])), default=report['checked'])
    save(report | draft | dict(kept=kept))


def ask(source, details, seen):
    """The profile a board is read under and its answer: the one it gave when it was looked up a moment ago, or a new one."""
    used, offer = keeps(), offers.pop(site(source)[0], {})
    if 'answer' in offer and offer['keeps'] == used and monotonic() - offer['at'] < offered:
        return used, offer['answer']
    return used, scan(source, details, seen)


def unread():
    """The boards the finished feed has no answer from: added or turned on since its scan."""
    feed = db.document('feed', {})
    if not feed.get('checked') or outdated(feed):
        return []
    answered = {status.get('key') for status in db.rows('openings_sources')}
    return [source for source in boards() if site(source)[0] not in answered]


def catch_up():
    """Reads the `unread` boards on their own, adding each to the feed as it answers. Returns how many."""
    joining = unread()
    if joining:
        seen, details = first_seen(load()), careers.Store(kept=True)
        reading.update(total=len(joining), done=[])
        with ThreadPoolExecutor(10) as pool:
            for future in as_completed([pool.submit(ask, source, details, seen) for source in joining]):
                used, answer = future.result()
                reading['done'].append(len(answer[1]))
                join(used, *answer, seen)
    return len(joining)


def join(used, status, rows, seen):
    """Puts the answer of a board just added or turned on, read under the profile `used`, into the feed. None of its roles is
    new; only what later scans add to them is. Only the running scan writes the feed."""
    feed = load()
    for row in rows:
        seen.setdefault(row['id'], feed.get('first') or feed['checked'])
    if feed.get('draft', used) != used:
        return
    report, others = compiled(feed, seen, [(status, rows)]), {}
    for field in tables:
        others[field] = [row for row in feed[field] if (row.get('key') != status['key'] if field == 'sources' else not of(row, status['key']))]
    save(dict(feed, **{field: others[field] + report[field] for field in tables}))


def first_scan(previous, seen, details):
    """The scan of a feed that is empty, was left unfinished or was read before setup changed the profile. It saves what it has
    so far while it runs, reads the slow career sites last, and sifts again when the profile changes under it. Until it ends the
    feed has no `checked`, so an app closed halfway starts it again. A role it finds is never new."""
    import setup
    from community_boards import sources

    order = [None, *sorted(boards(), key=lambda source: source['platform'] in careers.readers)]
    reading.update(total=len(order) - 1, done=[])
    print('[refresh] first scan of boards', reading['total'])
    raw, found = {}, {}

    def read(n):
        used = keeps()
        if order[n] is None:
            return used, sources(raw)
        stopped = []

        def halt():
            if order[n]['platform'] in narrowed and keeps() != used:
                stopped.append(True)
            return bool(stopped)

        result = [scan(order[n], details, seen, raw, halt)]
        return None if stopped else used, result

    def answered(result):
        return all(status['ok'] for status, _ in result)

    with ThreadPoolExecutor(10) as pool:
        work = {pool.submit(read, n): n for n in range(len(order))}
        latest, due, unsaved = previous.get('draft', keeps()), monotonic() + soon, False
        while True:
            begun = {named(source) for source in order[1:]}
            for source in [source for source in boards() if named(source) not in begun]:
                details.catch_up()
                order.append(source)
                reading['total'] += 1
                work[pool.submit(read, len(order) - 1)] = len(order) - 1
            keyed = {site(source)[0]: source for source in listed()}
            done, _ = wait(work, timeout=1, return_when=FIRST_COMPLETED)
            unsaved = unsaved or bool(done)
            for future in done:
                n, (used, result) = work.pop(future), future.result()
                if used is None:  # stopped halfway, which says nothing about the board
                    work[pool.submit(read, n)] = n
                    continue
                # a source that answered once and now refuses keeps its first answer
                if n in found and answered(found[n][1]) and not answered(result):
                    result = [(status, refitted(rows, keyed)) for status, rows in found[n][1]]
                found[n] = used, result
            key, until, sifted, behind = keeps(), monotonic() + soon, False, False
            for n in [n for n, (used, _) in found.items() if used != key and n not in work.values()]:
                if not order[n] or asked(order[n]) not in raw:
                    work[pool.submit(read, n)] = n
                elif sifted and monotonic() >= until:  # sifting every board again takes long, so what there is shows in between
                    behind = True
                else:
                    found[n] = read(n)
                    sifted = unsaved = True
            final = not (work or behind)
            reading['done'] = [len(result[0][1]) for n, (used, result) in found.items() if order[n] and used == key]
            if not final and key == latest and not (unsaved and monotonic() >= due):
                continue
            results = [(status, rows if used == key else refitted(rows, keyed)) for n, (used, result) in sorted(found.items()) for status, rows in result]
            waiting = unanswered(previous, results, final)
            if key != previous.get('draft'):
                waiting = eligibility.screen(refitted(waiting, keyed))[0]
            report = compiled(previous, seen, results, final, waiting)
            with store.lock:
                if keeps() != key:
                    continue
                save(report | dict(kept=key) | (dict(draft=key) if not final or setup.needed() else {}))
            if final:
                return
            latest, due, unsaved = key, monotonic() + step, False


if __name__=='__main__':
    refresh()
