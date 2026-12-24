"""The companies whose job boards are read. The person's changes, document `sources`, lie over the base list (discover.base):
`added` holds boards, `off` the id prefixes of the ones turned off or removed. Nothing here writes the feed."""
import html
import re
from collections import Counter
from http.client import HTTPException
from threading import Lock
from time import monotonic
from urllib.parse import quote, unquote, urlsplit

import careers
import companies
import db
import discover
import eligibility
import outbound
import store
import user

route = re.compile(r'/sources/(find|add|set|remove)')
limits = dict(added=100, url=2000, name=80, tried=3)
closed = {
    'LinkedIn': r'linkedin\.com|lnkd\.in', 'Indeed': r'indeed\.(?:com|[a-z.]{2,6})', 'Glassdoor': r'glassdoor\.(?:com|[a-z.]{2,6})',
    'ZipRecruiter': r'ziprecruiter\.com', 'Wellfound': r'wellfound\.com', 'Handshake': r'joinhandshake\.com'}
language = r'(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?'
# what each system's addresses look like after the scheme, with the board's name in the groups
addresses = [(platform, re.compile(pattern)) for platform, pattern in (
    ('Greenhouse', r'(?:job-)?boards\.greenhouse\.io/embed/[^?]*\?(?:.*&)?for=([^&]+)'),
    ('Greenhouse', r'(?:job-)?boards\.greenhouse\.io/(?!embed\b)([^/?]+)'),
    ('Greenhouse', r'(?:boards-)?api\.greenhouse\.io/v1/boards/([^/?]+)'),
    ('Ashby', r'jobs\.ashbyhq\.com/([^/?]+)'),
    ('Ashby', r'api\.ashbyhq\.com/posting-api/job-board/([^/?]+)'),
    ('Lever', r'jobs\.lever\.co/([^/?]+)'),
    ('Lever', r'api\.lever\.co/v0/postings/([^/?]+)'),
    ('SmartRecruiters', r'(?:jobs|careers)\.smartrecruiters\.com/(?:oneclick-ui/company/)?(?!oneclick-ui)([^/?]+)'),
    ('SmartRecruiters', r'api\.smartrecruiters\.com/v1/companies/([^/?]+)'),
    ('Workable', r'apply\.workable\.com/(?!api/|j/)([^/?]+)'),
    ('Workable', r'apply\.workable\.com/api/v\d/(?:widget/)?accounts/([^/?]+)'),
    ('Workable', r'(?!www\.|apply\.|jobs\.|help\.|careers\.|resources\.)([\w-]+)\.workable\.com/'),
    ('Workday', r'([\w-]+\.wd\d+)\.myworkdayjobs\.com/' + language + r'(?!wday/)([^/?]+)'),
    ('Workday', r'([\w-]+\.wd\d+)\.myworkdayjobs\.com/wday/cxs/[^/]+/([^/?]+)'))]
hosted = re.compile(r'(?:https?:)?//(?:[\w-]+\.){1,4}(?:greenhouse\.io|ashbyhq\.com|lever\.co|smartrecruiters\.com|workable\.com|myworkdayjobs\.com)'
                    r'''(?:/[^\s"'<>\\)]*)?''', re.I)
board_name = re.compile(r"\w[\w .&'+-]*", re.A)
heading = re.compile(r'<title[^>]*>([^<]{1,200})</title>', re.I)
suffix = re.compile(r'\W*\b(?:(?:open |current )?(?:jobs?|careers?|openings|positions)(?: (?:board|page|site))?)\W*$', re.I)
finding = Lock()


class Refused(ValueError):
    pass


def locate(url):
    """The system and board a link names, or None."""
    try:
        parts = urlsplit(url)
        address = f'{parts.hostname}{parts.path or "/"}' + (f'?{parts.query}' if parts.query else '')
    except ValueError:
        return None
    for platform, pattern in addresses:
        if found := pattern.match(address):
            names = [unquote(name) for name in found.groups()]
            if all(len(name) <= 100 and board_name.fullmatch(name) for name in names):
                return platform, '/'.join(map(quote, names))
    return None


def permitted(url):
    """Refuses the sites that need an account or forbid automated reading."""
    host = urlsplit(url).hostname or ''
    for name, pattern in closed.items():
        if re.search(rf'(?:^|\.)(?:{pattern})$', host):
            raise Refused(f'{name} doesn’t let apps read it. Paste the company’s own careers page.')


def linked(url):
    """The boards an employer's own page links to or embeds, the most often named first."""
    host = urlsplit(url).hostname
    try:
        page = outbound.get(url)
    except outbound.Blocked:
        raise Refused('That link doesn’t lead to a public website.') from None
    except (outbound.TooLarge, OSError, HTTPException, ValueError) as error:
        print('[sources] could not open', host, type(error).__name__)
        raise Refused(f'{host} couldn’t be read. Paste a link to one of its postings.') from None
    permitted(page.url)
    if found := locate(page.url):
        return [found]
    if page.status >= 400:
        raise Refused(f'{host} couldn’t be read (error {page.status}). Paste a link to one of its postings.')
    text = html.unescape(page.text()).replace('\\/', '/').replace('\\u002F', '/')
    named = Counter(filter(None, (locate(re.sub('^//', 'https://', link)) for link in hosted.findall(text))))
    if not named:
        raise Refused('No job board this app can read is on that page. Paste a link to one of its postings.')
    return [board for board, _ in named.most_common(limits['tried'])]


def called(platform, slug):
    """The company's name as its board gives it."""
    _, url = discover.site(dict(platform=platform, slug=slug))
    try:
        if platform == 'Greenhouse':
            name = discover.get(url.partition('/jobs')[0])['name']
        elif platform == 'SmartRecruiters':
            name = discover.get(url + '?limit=1')['content'][0]['company']['name']
        elif platform == 'Workable':
            name = discover.get(url.partition('?')[0])['name']
        elif platform == 'Workday':
            name = ''
        else:
            title = heading.search(outbound.get(companies.boards[platform].format(slug)).text())
            name = suffix.sub('', html.unescape(title[1])) if title else ''
    except (outbound.Blocked, outbound.TooLarge, OSError, HTTPException, ValueError, LookupError, TypeError):
        name = ''
    name = ' '.join(str(name or '').split())[:limits['name']]
    plain = unquote(slug).partition('.wd')[0]
    return name or (plain.replace('-', ' ').title() if plain.islower() else plain)


def look(platform, slug):
    """Asks a board and keeps its answer as an offer, for `add`."""
    source = dict(platform=platform, slug=slug, name=called(platform, slug))
    key, _ = discover.site(source)
    offer = dict(source=source, keeps=discover.keeps(), at=monotonic())
    found = dict(key=key, name=source['name'], platform=platform, url=address(source))
    if platform == 'Workday':
        status = dict(name=f'{platform} · {source["name"]}')
        try:
            narrowed = careers.read(source, status, careers.Store(kept=True), reader=careers.count, places='|'.join(user.markets().values()))
        except (OSError, ValueError, LookupError, TypeError) as error:
            print('[sources] Workday refused', error)
            raise Refused('That Workday site doesn’t allow automated reading.' if 'robots.txt' in str(error)
                          else 'That Workday site refused to answer. Try again tomorrow.' if isinstance(error, careers.Blocked)
                          else 'No Workday job site answered there.') from None
        if not any('location' in name.lower() for name in narrowed):
            raise Refused('That Workday site can’t be searched by your places.')
        found['total'] = status['total']
    else:
        status, rows = offer['answer'] = discover.scan(source)
        if not status['ok']:
            raise Refused(f'There is no {platform} board at that link.' if '404' in status['result'] else f'{platform} didn’t answer. Try again later.')
        if platform == 'SmartRecruiters' and not status['ids']:  # it answers the same for a company it doesn't know
            raise Refused('SmartRecruiters lists no US postings at that link.')
        found.update(total=len(status['ids']), matches=len(discover.dedupe(eligibility.screen([dict(row) for row in rows])[0])))
    for name in [name for name, old in list(discover.offers.items()) if monotonic() - old['at'] > discover.offered]:
        discover.offers.pop(name, None)
    discover.offers[key] = offer
    print('[sources] found', platform, slug, found['total'], 'postings', found.get('matches'), 'matches')
    return found


def address(source):
    return companies.boards[source['platform']].format(*source['slug'].split('/'))


def find(item):
    url = item.get('url')
    url = url.strip() if isinstance(url, str) else ''
    if not url or len(url) > limits['url']:
        raise Refused('Paste a link to a careers page or a posting.')
    url = url if re.match(r'[a-z][a-z0-9+.-]*://', url, re.I) else 'https://' + url
    try:
        named = '.' in (urlsplit(url).hostname or '')
    except ValueError:
        named = False
    if not named:
        raise Refused('Paste a link to a careers page or a posting.')
    permitted(url)
    with finding:
        found = [board] if (board := locate(url)) else linked(url)
        for n, (platform, slug) in enumerate(found, 1):
            key = discover.site(dict(platform=platform, slug=slug))[0].casefold()
            if known := next((row for row in listing() if row['key'].casefold() == key), None):
                return dict(listed=known)
            try:
                return dict(found=look(platform, slug))
            except Refused:
                if n == len(found):
                    raise


def listing():
    """Every board on the list by name, with what the last scan got from it."""
    answers = {status.get('key'): status for status in db.rows('openings_sources')}
    off, rows = discover.off(), []
    for source in discover.listed():
        key = discover.site(source)[0]
        row = dict(key=key, name=source['name'], platform=source['platform'], url=address(source), on=key not in off, added=bool(source.get('added')))
        if row['on'] and key in answers:
            row.update({name: answers[key].get(name) for name in ('ok', 'result', 'total')})
        rows.append(row)
    return sorted(rows, key=lambda row: row['name'].casefold())


def saved(added=None, off=None):
    found = db.document('sources', {})
    db.put_document('sources', dict(added=found.get('added', []) if added is None else added, off=found.get('off', []) if off is None else off))


def add(item):
    key, name = item.get('key'), item.get('name')
    offer, added = discover.offers.get(key) if isinstance(key, str) else None, db.document('sources', {}).get('added', [])
    if not offer or monotonic() - offer['at'] > discover.offered:
        raise Refused('Look the link up again.')
    if len(added) >= limits['added']:
        raise Refused(f'You have added {limits["added"]} companies, which is the most. Remove one first.')
    if not isinstance(name, str) or not 0 < len(name := ' '.join(name.split())) <= limits['name']:
        raise Refused(f'Give the company a name of at most {limits["name"]} characters.')
    if any(discover.site(source)[0].casefold() == key.casefold() for source in discover.listed()):
        raise Refused('That company is already on the list.')
    source = offer['source'] = dict(offer['source'], name=name)
    if 'answer' in offer:
        status, rows = offer['answer']
        shown = f'{source["platform"]} · {name}'
        offer['answer'] = dict(status, name=shown), [dict(row, company=name, source=shown) for row in rows]
    saved(added=[*added, source], off=[other for other in discover.off() if other != key])
    print('[sources] added', key)


def turn(item):
    key, on = item.get('key'), item.get('on')
    if not isinstance(on, bool) or key not in {discover.site(source)[0] for source in discover.listed()}:
        raise Refused('That company is not on the list.')
    saved(off=[other for other in discover.off() if other != key] + [key] * (not on))
    print('[sources] turned', 'on' if on else 'off', key)


def remove(item):
    added, key = db.document('sources', {}).get('added', []), item.get('key')
    left = [source for source in added if discover.site(source)[0] != key]
    if len(left) == len(added):
        raise Refused('Only a company you added can be removed.')
    saved(added=left, off=[other for other in discover.off() if other != key] + [key])
    print('[sources] removed', key)


def get(url):
    return (dict(boards=listing()), 200) if url == '/sources' else None


def post(url, item):
    action = route.fullmatch(url)[1]
    try:
        if action == 'find':
            return find(item), 200
        with store.lock:
            dict(add=add, set=turn, remove=remove)[action](item)
    except Refused as error:
        return dict(error=str(error)), 422
    return get('/sources')
