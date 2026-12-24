import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import urlopen
import eligibility
import immigration

import sponsors
import user

hn_name = 'Hacker News · Who Is Hiring'
hn_api = 'https://hn.algolia.com/api/v1'
hn_search = hn_api + '/search_by_date?tags=story,author_whoishiring&hitsPerPage=12'
hn_item = 'https://news.ycombinator.com/item?id='
jobicy_name = 'Jobicy'
jobicy_api = 'https://jobicy.com/api/jobs'
failures = OSError, ValueError, IndexError, KeyError, TypeError
jobicy_cache = None
jobicy_retry = datetime.min.replace(tzinfo=timezone.utc)
technical = re.compile(r'\b(?:engineer(?:ing)?|scientist|developer|technical staff|cto)\b', re.I)
us_remote = re.compile(r'\b(?:u\.?s\.?a?\.?|united states|north america|worldwide|anywhere|global)\b', re.I)
remote = re.compile(r'\bremote\b', re.I)


def read_json(url):
    with urlopen(url, timeout=16) as response:
        return json.load(response)


def tags_for(title, body, *, use_body=False):
    from discover import leadership

    if eligibility.off_family_title(title) or not (technical.search(title) or leadership.search(title)):
        return []
    skills = user.current()['roles']['tags']
    tags = [label for label, pattern in skills.items() if re.search(pattern, title, re.I)]
    if not tags and re.search(r'\b(?:artificial intelligence|large language models?)\b', title, re.I):
        tags.append('AI products')
    if not tags and use_body:
        tags = [label for label in ('AI products', 'ML research', 'AI infrastructure', 'Agent evaluation')
                if label in skills and re.search(skills[label], body[:1000], re.I)]
    if not tags:
        return []
    if leadership.search(title):
        tags.append('Leadership')
        if re.search(r'\bfounding\b', title, re.I):
            tags.append('Startup leadership')
    if re.search(r'\b(?:staff|principal)\b', title, re.I):
        tags.append('Staff-level roles')
    return tags


def make_job(source, id, company, title, location, cities, tags, url, body, posted, pay=''):
    from discover import description

    text = description(body)
    salary = re.search(r'\$[1-9]\d{2}(?:,\d{3}|[kK])\s*(?:USD)?\s*[-–—]\s*\$[1-9]\d{2}(?:,\d{3}|[kK])', body)
    return dict(id=id, company=company, title=title, url=url, location=location, cities=cities, tags=tags,
                source=source, pay=pay or (salary.group() if salary else 'See posting'),
                visa='Conditional' if re.search(r'we (?:do )?sponsor visas', body, re.I) else 'Unknown',
                visaText=sponsors.visa_text(body),
                posted=posted[:10], updated='', description=text, notes=text[:390] + ('…' if len(text) > 390 else ''),
                stage='Saved', next=immigration.next_step(), body=body)


def hn_rows(status):
    hits = read_json(hn_search)['hits']
    thread = next((hit for hit in hits if hit['title'].lower().startswith('ask hn: who is hiring?')), None)
    if thread is None:
        raise ValueError('No monthly Who Is Hiring thread found')
    status['url'] = hn_item + thread['objectID']
    return read_json(hn_api + '/items/' + thread['objectID'])['children']


def hn_jobs(rows, status):
    from discover import plain

    jobs, markets = [], user.markets()
    for row in rows:
        raw = row.get('text') or ''
        header = plain(re.split(r'<(?:p|br)\b[^>]*>|\n', raw, maxsplit=1, flags=re.I)[0])
        parts = [part.strip() for part in header.split('|') if part.strip()]
        if len(parts) < 2:
            continue
        company, *fields = parts
        location = ' | '.join(part for part in fields if remote.search(part) or any(
            re.search(pattern, part, re.I) for name, pattern in markets.items() if name != 'Remote'))
        cities = [name for name, pattern in markets.items() if name != 'Remote' and re.search(pattern, location, re.I)]
        if remote.search(location) and (us_remote.search(header) or any(part.lower() == 'remote' for part in fields)):
            cities.append('Remote')
        if not cities:
            continue
        body = plain(raw)
        roles = [(part, tags_for(part, body)) for part in fields]
        match = next(((part, tags) for part, tags in roles if tags), None)
        if match is None:
            roles = [(part, tags_for(part, body, use_body=True)) for part in fields]
            match = next(((part, tags) for part, tags in roles if tags), None)
        if match:
            title, tags = match
            jobs.append(make_job(hn_name, f"hn-{row['id']}", company, title, location, cities, tags,
                                 f"{hn_item}{row['id']}", body, row['created_at']))
    return jobs


def jobicy_rows(status):
    """The listing, asked for again after three hours; a failure is kept as long."""
    global jobicy_cache, jobicy_retry

    now = datetime.now(timezone.utc)
    if jobicy_cache is None or now >= jobicy_retry:
        jobicy_retry = now + timedelta(hours=3)
        try:
            jobicy_cache = status['checked'], jobicy_listing()
        except failures as exc:
            jobicy_cache = status['checked'], exc
    status['checked'], rows = jobicy_cache
    if isinstance(rows, Exception):
        raise rows
    return rows


def jobicy_listing():
    params = dict(count=100, geo='usa', industry='engineering,data-science')
    rows = {}
    while True:
        page = read_json(jobicy_api + '?' + urlencode(params))
        rows.update((row['id'], row) for row in page['jobs'])
        if not page.get('nextCursor'):
            break
        params['cursor'] = page['nextCursor']
    return list(rows.values())


def jobicy_jobs(rows, status):
    from discover import plain

    jobs = []
    for row in rows:
        if (row.get('expiryDate') or '9999') < status['checked'][:10]:
            continue
        title = plain(row['jobTitle'])
        body = plain(row['jobDescription'])
        tags = tags_for(title, body)
        if tags:
            jobs.append(make_job(jobicy_name, f"jobicy-{row['id']}", plain(row['companyName']), title,
                                 'Remote · ' + row['jobGeo'], ['Remote'], tags, row['url'], body, row['pubDate']))
    return jobs


def scan(name, url, load, sift, raw):
    status = dict(name=name, url=url, checked=datetime.now(timezone.utc).isoformat())
    print('[community_scan] checking', name)
    try:
        if name in raw:
            status, rows = dict(raw[name][0]), raw[name][1]
        else:
            rows = load(status)
            raw[name] = dict(status), rows
        jobs = sift(rows, status)
        status.update(total=len(rows), result=f'{len(jobs)} potential matches', ok=True,
                      ids=[str(row['id']) for row in rows])
    except failures as exc:
        status.update(result=str(exc), ok=False)
        jobs = []
    print('[community_scan]', name, status.get('total'), status['result'])
    return status, jobs


def sources(raw=None):
    """Both boards' statuses and jobs. `raw` keeps what they answered, to sift again under another profile."""
    raw = {} if raw is None else raw
    with ThreadPoolExecutor(2) as pool:
        hn = pool.submit(scan, hn_name, 'https://news.ycombinator.com/submitted?id=whoishiring', hn_rows, hn_jobs, raw)
        jobicy = pool.submit(scan, jobicy_name, 'https://jobicy.com/jobs', jobicy_rows, jobicy_jobs, raw)
        return [hn.result(), jobicy.result()]
