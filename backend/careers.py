"""Search-style career sites (Workday tenants, amazon.jobs). Every request goes through Client, which enforces the
politeness rules: one request at a time per host, `gap` seconds apart, `cap` requests per source per scan,
robots.txt checked first (the verdict is kept for a day), and the source left alone for `backoff` seconds (or a
longer Retry-After) after a 403, 429 or 503."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

import db
import user

agent = 'JobDiscovery/1.0'
backoff, day = 6*3600, 86400
# Workday tenants sit behind a firewall that challenges a client after a handful of requests (some after 5 requests
# 10 seconds apart), so the default is a few narrow searches (terms are ANDed) and a trickle of details per scan.
# A source that tolerates more overrides any of these with its own `limits` in sources.json.
limits = {
    'Workday': dict(gap=10, cap=8, size=20, pages=2, queries=['LLM agent', 'machine learning']),
    'Amazon': dict(gap=2, cap=60, size=100, pages=9, days=90,
                   queries=['AI agent', 'agentic', 'LLM', 'applied AI', 'machine learning platform', 'evals']),
}
# asked first for a profile at entry or mid level, whose titles the searches above rarely return
early = dict(entry='early career software development engineer', mid='software development engineer II')
# US postings end the preferred qualifications with one line per location: "USA, WA, Seattle - 143,700.00 - 194,400.00 USD annually"
pay_line = re.compile(r'[A-Z]{2,3}, .+ - ([\d,]+)(?:\.\d+)? - ([\d,]+)(?:\.\d+)? USD annually')
clock, sleep = time.monotonic, time.sleep
hosts = {}


class Store(dict):
    """The cache of search-style sources, one entry per source key. Each source saves its own entry when it finishes,
    so a restart mid-scan keeps the back-off times and details already fetched."""
    def __init__(self, kept=False):
        super().__init__(db.keyed('posting_details') if kept else {})
        self.kept = kept

    def catch_up(self):
        """Takes in the sources another read has saved since, such as the lookup of one being added."""
        if self.kept:
            for key, entry in db.keyed('posting_details').items():
                self.setdefault(key, entry)

    def save(self, key):
        if self.kept:
            with db.transaction():
                db.put('posting_details', self[key], _id=key)


class Blocked(OSError):
    pass


class Refused(Blocked):
    def __init__(self, code, pause):
        super().__init__(f'HTTP {code}, stopped for this scan')
        self.pause = pause


def retry_after(headers):
    value = headers.get('Retry-After') or ''
    if value.isdigit():
        return int(value)
    try:
        return (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
    except (TypeError, ValueError):
        return 0


class Client:
    def __init__(self, url, gap, cap, halt=lambda: False):
        self.halt = halt
        self.origin, self.gap, self.cap, self.requests = '{0.scheme}://{0.netloc}'.format(urlsplit(url)), gap, cap, 0
        self.host = hosts.setdefault(self.origin, dict(lock=Lock(), ready=0))

    @property
    def spent(self):
        return self.requests >= self.cap

    def send(self, path, body=None, accept='application/json'):
        with self.host['lock']:
            if self.spent:
                raise Blocked('request budget spent')
            sleep(max(0, self.host['ready'] - clock()))
            if self.halt():
                raise Blocked('stopped, the profile changed')
            self.requests += 1
            headers = {'User-Agent': agent, 'Accept': accept}
            if body is not None:
                headers['Content-Type'] = 'application/json'
            try:
                with urlopen(Request(self.origin+path, body and json.dumps(body).encode(), headers), timeout=20) as response:
                    return response.read()
            except HTTPError as exc:
                if exc.code in (403, 429, 503):
                    raise Refused(exc.code, max(retry_after(exc.headers), backoff))
                raise
            finally:
                self.host['ready'] = clock() + self.gap

    def check(self, path):
        try:
            rules = self.send('/robots.txt', accept='text/plain, */*').decode('utf-8', 'replace')
        except HTTPError as exc:
            if exc.code >= 500:
                raise
            return
        parser = RobotFileParser()
        parser.parse(rules.splitlines())
        if not parser.can_fetch(agent, self.origin+path):
            raise Blocked('robots.txt disallows '+path)


def limits_for(source):
    found = {**limits[source['platform']], **source.get('limits', {})}
    if source['platform'] == 'Amazon' and user.band():
        found['queries'] = [early[user.band()], *found['queries']]
    if source.get('added') and source['platform'] == 'Workday':
        found['queries'] = [family['name'] for family in user.current()['roles']['families'] if family['tier'] == 'core'][:2] or found['queries']
    return found


def site(source):
    if source['platform'] == 'Amazon':
        return 'amzn-', 'https://www.amazon.jobs/en/search.json'
    host, name = source['slug'].split('/')
    tenant = host.split('.')[0]
    return f'wd-{tenant}-', f'https://{host}.myworkdayjobs.com/wday/cxs/{tenant}/{name}/jobs'


def listing(source, client, total, fetch, aged=lambda payload: False):
    """Rows of every query, paged until the query is exhausted or reaches postings that are too old, the page cap or
    the request budget; also whether a cap cut anything short."""
    limit = limits_for(source)
    size, rows, partial = limit['size'], [], False
    for text in limit['queries']:
        for page in range(limit['pages']):
            if client.spent:
                return rows, True
            payload = fetch(text, page*size)
            # Workday reports the total on the first page only
            count = payload[total] if not page else count
            rows += payload['jobs' if total == 'hits' else 'jobPostings']
            if (page+1)*size >= count or aged(payload):
                break
        else:
            partial = True
    return rows, partial


def facet_values(facets):
    for facet in facets:
        values = facet.get('values') or []
        if values and 'facetParameter' in values[0]:
            yield from facet_values(values)
        else:
            yield from ((facet.get('facetParameter') or '', value) for value in values)


def facets_of(source, payload, places):
    """The tenant's own facet ids that narrow a search to the places wanted, from an unfiltered request's answer."""
    facets, narrow = {}, source.get('facets', {})
    for parameter, value in facet_values(payload.get('facets') or []):
        pattern = narrow.get(parameter) or 'location' in parameter.lower() and places
        if pattern and re.search(pattern, value['descriptor'], re.I):
            facets.setdefault(parameter, []).append(value['id'])
    return facets


def count(source, client, status, key, path, places, store):
    """How many postings a Workday site lists, in the one request whose facets its reader uses next."""
    payload = json.loads(client.send(path, dict(appliedFacets={}, limit=20, offset=0, searchText='')))
    store.update(facets=facets_of(source, payload, places), places=places)
    status['total'] = payload['total']
    return store['facets']


def workday(source, client, status, key, path, wanted, places, store, stored):
    base = path.removesuffix('/jobs')

    def jobs(text, offset=0, applied=None):
        return json.loads(client.send(path, dict(appliedFacets=applied or {}, limit=20, offset=offset, searchText=text)))

    def detail(route):
        info = json.loads(client.send(base+route))['jobPostingInfo']
        location = ' · '.join(dict.fromkeys(filter(None, [info.get('location'), *(info.get('additionalLocations') or [])])))
        if re.match('remote', info.get('remoteType') or '', re.I) and not re.search('remote', location, re.I):
            location += f" (Remote, {(info.get('country') or {}).get('descriptor', '')})"
        return dict(route=route, title=info['title'], location=location, url=info['externalUrl'],
                    body=info.get('jobDescription') or '', posted=info.get('startDate'))

    # a search is narrowed with the tenant's own facet ids, read from one unfiltered request
    details = store.setdefault('postings', {})
    if 'facets' not in store or store.get('places') != places:
        store.update(facets=facets_of(source, jobs(''), places), places=places)
    facets = store['facets']
    rows, partial = [], False
    if any('location' in parameter.lower() for parameter in facets):
        rows, partial = listing(source, client, 'total', lambda text, offset: jobs(text, offset, facets))
    rows = {row['externalPath'].rsplit('_', 1)[-1]: row for row in rows if row.get('externalPath')}
    listed = {id: row['externalPath'] for id, row in rows.items() if wanted(row.get('title') or '')}
    for id, route in listed.items():
        if id not in details and not client.spent:
            details[id] = detail(route)
    # a cut-short listing cannot show that a posting closed, so the ones in the feed are asked for directly
    for id in set(details) - set(listed):
        current = partial and key+id in stored
        if current and not client.spent:
            try:
                details[id] = detail(details[id]['route'])
            except HTTPError as exc:
                if exc.code not in (404, 410):
                    raise
                current = False
        if not current:
            del details[id]
    status['total'] = len(rows)
    return [(id, row['title'], row['location'], row['url'], row['body'], row['posted'], '') for id, row in details.items()]


def amazon(source, client, status, key, path, **_):
    def place(raw):
        spot = json.loads(raw)
        return f"Remote ({spot.get('countryIso2a')})" if spot.get('type') == 'VIRTUAL' else spot.get('normalizedLocation')

    def posted(row):
        return datetime.strptime(' '.join(row['posted_date'].split()), '%B %d, %Y').date().isoformat()

    def pay(row):
        lines = [line.strip() for line in re.split(r'<br\s*/?>', row.get('preferred_qualifications') or '') if pay_line.fullmatch(line.strip())]
        amounts = [int(amount.replace(',', '')) for line in lines for amount in pay_line.fullmatch(line).groups()]
        return lines, f'${min(amounts):,} – ${max(amounts):,}' if amounts else ''

    # newest first but not strictly by posting date, so a query stops at the first page with nothing newer than `days`
    since = (datetime.now(timezone.utc).date() - timedelta(limits_for(source)['days'])).isoformat()
    rows, partial = listing(
        source, client, 'hits',
        lambda text, offset: json.loads(client.send(path+'?'+urlencode({
            'base_query': text, 'country': source['slug'], 'category[]': 'software-development', 'is_manager[]': 0,
            'result_limit': 100, 'offset': offset, 'sort': 'recent'}))),
        lambda payload: all(posted(row) < since for row in payload['jobs']))
    jobs = {row['id_icims']: row for row in rows}
    status.update(total=len(jobs), partial=partial, since=since)
    found = []
    for id, row in jobs.items():
        if posted(row) >= since:
            lines, summary = pay(row)
            # the pay lines go ahead of the qualifications: the shared trim cuts at the equal-opportunity statement they follow
            found.append((
                id, row['title'], ' · '.join(dict.fromkeys(filter(None, map(place, row.get('locations') or [])))) or row['location'],
                'https://www.amazon.jobs'+row['job_path'],
                '<br>'.join(filter(None, [row.get('description'), *(['Pay', *lines] if lines else []), 'Basic qualifications',
                                          row.get('basic_qualifications'), 'Preferred qualifications', row.get('preferred_qualifications')])),
                posted(row), summary))
    return found


readers = {'Workday': workday, 'Amazon': amazon}


def read(source, status, details, halt=lambda: False, reader=None, **context):
    key, url = site(source)
    client = Client(url, limits_for(source)['gap'], limits_for(source)['cap'], halt)
    path, store = urlsplit(url).path, details.setdefault(key, {})
    started = time.monotonic()
    try:
        if time.time() < store.get('retry', 0):
            raise Blocked('refused earlier, next try '+datetime.fromtimestamp(store['retry'], timezone.utc).isoformat(timespec='minutes'))
        if time.time() - store.get('checked', 0) > day:
            client.check(path)
            store.pop('facets', None)
            store['checked'] = time.time()
        return (reader or readers[source['platform']])(source, client, status, key, path, store=store, **context)
    except Refused as exc:
        store['retry'] = time.time() + exc.pause
        raise
    finally:
        details.save(key)
        status.update(requests=client.requests, seconds=round(time.monotonic()-started))
        print('[careers]', status['name'], 'requests', client.requests, 'seconds', status['seconds'])
