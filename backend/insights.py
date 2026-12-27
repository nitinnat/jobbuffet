import json
import re
from collections import Counter
from functools import lru_cache
from statistics import median, quantiles

import db
import immigration
import importer
import kit
import paths
import resume
import score
import scored
import sponsors
import store
import user

reference = json.loads(paths.config('insights-reference.json').read_text())
route = re.compile(r'/insights/calculate')
bands = [(85, '85+'), (70, '70-84'), (50, '50-69'), (0, 'Under 50')]
levels = [('Principal', r'principal|senior staff|sr\.? staff|distinguished'), ('Staff', r'\bstaff\b'),
          ('Senior', r'\bsenior\b|\bsr\b|\blead\b|founding|technical staff'),
          ('Mid', r'\bII\b|\bmid-?level\b'), ('Entry', r'new[- ]?grad|early[- ]career|entry[- ]level|\bjunior\b|\bassociate\b|\bintern(?:ship)?\b|\bI\b')]
config = dict(strong=70, family=16, top=40, learn=8, employers=6, companies=10)
move_fields = ('current', 'offered', 'spending', 'cost')
most = 100_000_000


def roles(now=None):
    """The roles Find lists as open, with their scores. Each count groups the similar ones among the roles it is about, as Find
    does (web/src/search.js), so a number and the list it opens agree."""
    found = scored.current(now)
    return found['feed']['checked'], score.listed(score.ordered(found['queue'], found['live']), found['decisions'], found['leads'])


def places(name):
    """The reference places of one of the user's markets. Remote work without any is counted from the baseline."""
    return user.places()[name] or ([user.current()['baseline']] if name == 'Remote' else [])


def base(job, city=None):
    """The posted annual base range in USD for one market (or the job's best market), else None."""
    return posted(job.get('description'), job.get('pay'), (city,) if city else tuple(job.get('cities') or ()))


@lru_cache(4096)
def posted(description, pay, cities):
    text = score.market_pay(dict(description=description, pay=pay, cities=list(cities)))[0]
    listed = score.amounts(text)
    if not listed or re.search(r'[£€]|CAD|CA\$|/\s*h|hour', text) or min(listed) < 40_000:
        return None
    return min(listed), max(listed)


def spread(ranges):
    if not ranges:
        return None
    mids = sorted((low + high) / 2 for low, high in ranges)
    quarter, _, three = quantiles(mids, n=4, method='inclusive') if len(mids) > 1 else (mids[0],) * 3
    return dict(n=len(ranges), low=round(median(low for low, _ in ranges)), high=round(median(high for _, high in ranges)),
                mid=round(median(mids)), p25=round(quarter), p75=round(three))


def bracket(amount, table):
    rows = table + [[float('inf'), 0]]
    return sum(rate * (min(amount, rows[i + 1][0]) - start) for i, (start, rate) in enumerate(table) if amount > start)


def taxes(gross, place):
    """Estimated annual taxes on wages for a single filer living in one reference place."""
    federal, payroll = reference['federal'], reference['payroll']
    found = reference['places'][place]
    state = reference['states'][found['state']]
    parts = dict(
        federal=bracket(max(0, gross - federal['deduction']), federal['brackets']),
        payroll=payroll['socialSecurity'] * min(gross, payroll['wageBase']) + payroll['medicare'] * gross
        + payroll['additionalMedicare'] * max(0, gross - payroll['additionalOver']),
        state=max(0, bracket(max(0, gross - state.get('deduction', 0)), state['brackets']) - state.get('credit', 0))
        + state.get('payroll', 0) * gross,
        city=bracket(max(0, gross - state.get('deduction', 0)), reference['cities'][found['city']]['brackets']) if found.get('city') else 0,
    )
    return {key: round(value) for key, value in parts.items()}


def net(gross, place):
    return gross - sum(taxes(gross, place).values())


def in_baseline(amount, place):
    """An amount spent in a place, restated at the baseline's prices."""
    places = reference['places']
    return round(amount * places[user.current()['baseline']]['rpp'] / places[place]['rpp'])


def sponsored(job):
    return (job.get('sponsor') or {}).get('tier') in ('strong', 'some')


def histogram(jobs):
    counts = Counter(next(label for least, label in bands if job['score'] >= least) for job in jobs)
    return [dict(label=label, count=counts[label]) for _, label in reversed(bands)]


def market(name, jobs, filings):
    here = score.folded([job for job in jobs if name in (job.get('cities') or [])])
    pay = spread([found for job in here if (found := base(job, name))])
    employers = Counter(job['company'] for job in here)
    region = user.regions().get(name)
    top = []
    for company, count in employers.most_common(config['employers']):
        job = next(job for job in here if job['company'] == company)
        record = filings.get(sponsors.employer(job))
        top.append(dict(name=company, roles=count, tier=(job.get('sponsor') or record or {}).get('tier'),
                        filings=((record or {}).get('regions') or {}).get(region) if region else None))
    seen = {sponsors.employer(job) for job in here}
    homes = [dict(place=place, label=reference['places'][place]['label'], rpp=reference['places'][place]['rpp'],
                   net=pay and round(net(pay['mid'], place)), adjusted=pay and in_baseline(net(pay['mid'], place), place))
              for place in places(name)]
    return dict(name=name, roles=len(here), strong=sum(job['score'] >= config['strong'] for job in here),
                strongSponsored=sum(job['score'] >= config['strong'] and sponsored(job) for job in here),
                sponsoredShare=round(100 * sum(map(sponsored, here)) / len(here)) if here else None,
                employers=len(employers), top=top, scores=histogram(here), pay=pay, places=homes,
                regionFilings=sum((((filings.get(key) or {}).get('regions') or {}).get(region) or 0) for key in seen) if region else None)


def recommend(markets, sponsored=True):
    ranked = [m for m in markets if m['roles']]
    if not ranked:
        return None
    measure = 'strongSponsored' if sponsored else 'strong'
    depth = max(ranked, key=lambda m: (m[measure], m['strong']))
    paid = max((m for m in ranked if m['pay'] and m['places']), key=lambda m: max(place['adjusted'] for place in m['places']), default=None)
    return dict(depth=dict(name=depth['name'], count=depth[measure]),
                pay=paid and dict(name=paid['name'], amount=max(place['adjusted'] for place in paid['places'])))


def level(title):
    return next((name for name, pattern in levels if re.search(pattern, title, re.I)), 'No level')


def factor(job, name):
    return next(item['points'] for item in job['factors'] if item['name'] == name)


def pay_view(jobs, line):
    family = [(job, found) for job in jobs if factor(job, 'Role family') >= config['family'] and (found := base(job))]

    def row(label, ranges):
        if line is None:
            return dict(label=label, **spread(ranges))
        return dict(label=label, **spread(ranges), below=sum(high < line for _, high in ranges),
                    straddle=sum(low < line <= high for low, high in ranges), above=sum(low >= line for low, _ in ranges))

    by_level = [row(name, ranges) for name, _ in [*levels, ('No level', '')]
                if (ranges := [found for job, found in family if level(job['title']) == name])]
    companies = Counter(job['company'] for job, _ in family)
    by_company = [row(name, [found for job, found in family if job['company'] == name])
                  for name, _ in companies.most_common(config['companies'])]
    return dict(roles=len(family), levels=by_level, companies=by_company,
                all=row('All', [found for _, found in family]) if family else None)


def families(jobs):
    groups, named = {}, score.families()
    for job in jobs:
        for label in score.family(job.get('title') or '', named) or ['Other']:
            groups.setdefault(label, []).append(job)
    groups = {name: score.folded(items) for name, items in groups.items()}
    rows = [dict(name=name, roles=len(items), strong=sum(job['score'] >= config['strong'] for job in items),
                 score=round(median(job['score'] for job in items)), sponsoredShare=round(100 * sum(map(sponsored, items)) / len(items)),
                 pay=spread([found for job in items if (found := base(job))]))
            for name, items in groups.items()]
    return sorted(rows, key=lambda row: (-row['strong'], -row['roles']))


def master():
    numbers = resume.versions()
    return resume.read(numbers[0])['document'] if numbers else None


surveyed = {}


def skills(jobs):
    """Catalogued skills and concepts named in the requirement lines of the top-scored postings, with how often the
    master résumé leaves each one uncovered (kit.coverage). With no master, the catalog's own split stands in. The
    coverage pass takes seconds, so the answer is kept until the top postings or the master change."""
    top = sorted(jobs, key=lambda job: job['score'], reverse=True)[:config['top']]
    doc = master()
    key = (json.dumps(doc), tuple((job['company'], job.get('description')) for job in top))
    if key not in surveyed:
        surveyed.clear()
        surveyed[key] = survey(top, doc)
    return surveyed[key]


def survey(top, doc):
    asked, missing, examples = Counter(), Counter(), {}
    for job in top:
        text = job.get('description') or ''
        named = set()
        for line, _ in kit.requirements(text)[0]:
            terms, ideas = kit.asked(line)
            named |= {*terms, *(idea['name'] for idea in ideas)}
        for name in named:
            asked[name] += 1
            examples.setdefault(name, []).append(job['company'])
        if doc:
            missing.update({name for item in kit.coverage(text, doc)['items'] for name in item['missing'] if name in named})
    background = {value for pair in kit.groups.values() for value in pair[0]}
    rows = [dict(name=name, postings=count, gap=missing[name] if doc else None,
                 covered=not missing[name] if doc else (name in background if name in kit.vocabulary else None),
                 companies=list(dict.fromkeys(examples[name]))[:3])
            for name, count in asked.most_common(24)]
    learn = sorted((row for row in rows if (row['gap'] if doc else row['covered'] is False)),
                   key=lambda row: -(row['gap'] or row['postings']))[:config['learn']]
    return dict(postings=len(top), source='resume' if doc else 'catalog', rows=rows, learn=learn)


def overview(now=None):
    checked, listed = roles(now)
    jobs = score.folded(listed)
    filings = sponsors.index()
    markets = [market(name, listed, filings) for name in user.markets()]
    line, names = user.current()['pay']['floor'], set(user.markets())
    return dict(checked=checked, roles=len(jobs), scanned=len(scored.current(now)['live']), strong=config['strong'], markets=markets,
                multiMarket=sum(len(names & set(job.get('cities') or ())) > 1 for job in jobs),
                recommendation=recommend(markets, immigration.current()['sponsored']),
                pay=dict(pay_view(jobs, line), floor=line), families=families(listed), skills=skills(jobs),
                reference=dict(reference, baseline=user.current()['baseline'], markets={name: places(name) for name in user.markets()}, homes=homes()), inputs=dict(move=load()['move']), results=calculate(load()['move']))


def load():
    return importer.document('insights-inputs', dict(offers=[], move={}))


def amount(value):
    if value in (None, ''):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= most:
        raise ValueError('amounts are numbers from 0 to 100,000,000')
    return value


def place(value):
    if value not in reference['places']:
        raise ValueError('place must be a reference place')
    return value


def homes():
    """The calculators' default places: the baseline, and the first place in the user's markets that is neither it nor remote."""
    found = user.current()
    remote = found['remote']['places'] if found['remote'] else []
    return found['baseline'], next((place for market in found['markets'] for place in market['places']
                                    if place != found['baseline'] and place not in remote), found['baseline'])


def clean(item):
    move = item.get('move', {})
    if not isinstance(move, dict):
        raise ValueError('move is an object')
    home, away = homes()
    return dict({key: amount(move.get(key)) for key in move_fields},
                **{key: place(move.get(key, default)) for key, default in (('from', home), ('to', away))})


def offer(row):
    """A year of an offer: what is None counts as nothing, and without a reference place there is no tax estimate."""
    recurring = (row['base'] or 0) + (row['bonus'] or 0) + (row['equity'] / row['years'] if row['equity'] else 0)
    first = recurring + (row['signOn'] or 0)
    if not row['place']:
        return dict(recurring=round(recurring), first=round(first))
    tax = taxes(recurring, row['place'])
    after = recurring - sum(tax.values())
    return dict(recurring=round(recurring), first=round(first), taxes=tax, net=round(after), adjusted=in_baseline(after, row['place']))


def relocation(move):
    if not (move.get('current') and move.get('offered')):
        return None
    places = reference['places']
    change = net(move['offered'], move['to']) - net(move['current'], move['from'])
    prices = 12 * (move.get('spending') or 0) * (places[move['to']]['rpp'] / places[move['from']]['rpp'] - 1)
    yearly = change - prices
    cost = move.get('cost') or 0
    return dict(netChange=round(change), prices=round(prices), yearly=round(yearly), fiveYear=round(5 * yearly - cost),
                months=round(12 * cost / yearly, 1) if yearly > 0 and cost else 0 if yearly > 0 else None)


def calculate(move):
    return dict(move=relocation(move))


def get(url):
    return (overview(), 200) if url == '/insights' else None


@store.locked
def post(url, item):
    move = clean(item)
    db.put_document('insights-inputs', load() | dict(move=move))
    print('[insights.post]', 'move' if move['current'] else '')
    return dict(inputs=dict(move=move), results=calculate(move)), 200

