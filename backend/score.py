import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit

import eligibility
import immigration
import judge
import sponsors
import user

config = dict(
    role=dict(max=30, core=24, adjacent=16, ml=10, general=5, far=0, evidence=(2, 4, 6, 8, 16, 32), corroboration=3,
              strong_corroboration=8, cap=60),  # cap: the most a role whose work does not fit can total
    seniority=dict(max=20, full=20, unlevelled=16, stretch=12, mid=10, far_stretch=6, junior=4, distinguished=5, management=0,
                   senior_years=5, stretch_years=10),
    # the same for a profile at entry or mid level. Level weighs more there, and one out of reach loses points: nothing else in a
    # posting makes up for it. near, room and reach are the most years a posting with no level in its title may ask for
    bands=dict(
        entry=dict(max=40, full=40, near_points=18, unlevelled=12, stretch=9, far_stretch=6, junior=10, above=-15, near=1, room=2, reach=4,
                   next='Mid', below='Internship, not a full-time job'),
        mid=dict(max=40, full=40, near_points=40, unlevelled=36, stretch=14, far_stretch=6, junior=12, above=-15, near=4, room=5, reach=7,
                 next='Senior', below='Entry level, below yours')),
    sponsor=dict(max=20, strong=20, some=14, thin=9, unknown=6, none=0, transfer=5, offered=3, conditional=0, doubt=-5, denied=-5,
                 caution=-3, cap_exempt=5, lca=dict(history=10, points=3, none=-2)),
    location=dict(max=user.most),
    freshness=dict(max=15, full_days=30, zero_days=90, point_days=10, unknown=4, stale_days=120, stale=-15, campus=8, campus_days=365),
    pay=dict(max=5, unknown=3, ratio=0.6),  # ratio: floor to target, when the profile gives only one of them
    connections=dict(boost=3),
    today=dict(size=10, per_company=2),
    collapse=dict(similarity=0.9, shingle=3),
)

# the user's role families (profile.json roles.families) each earn a tier; the first match sets it. 'far' families earn
# nothing and only steer résumé tailoring (the families each target in resume-targets.json lists)
tiers = ['far', 'general', 'ml', 'adjacent', 'core']
office = (r'hybrid (?:work model|role|in-person|schedule|position)|days? (?:a|per|each) week (?:in|from) (?:the|our|an?)'
          r'|days (?:in|from) (?:the|our) office|(?:role|position) is based in|in-person role')

management = eligibility.management.pattern + r'|\bleader\b'
stances = dict(transfer='posting supports H-1B transfers', offered='posting says it sponsors visas',
               conditional='posting says sponsorship is conditional', doubt='posting says sponsorship may be unavailable',
               denied='posting says it does not sponsor visas')
recruiter = {'Recruiter says yes': 'transfer', 'Recruiter says no': 'denied'}
# Jev's reading of a posting the rules found silent on sponsorship, as a stance for the status: never a hard rule-out
read_stances = dict(offers='offered', transfer='transfer', none='denied', citizenship='denied')
read_notes = dict(offers='offers sponsorship', transfer='takes H-1B transfers but files no new sponsorship',
                  none='does not sponsor visas', citizenship='requires citizenship or a clearance')
derived = ('score', 'factors', 'sponsor', 'dol', 'similar', 'similarTo', 'referral', 'ruleScore', 'judge', 'screen', 'rank', 'requisition',
           'connections', 'boost', 'posting', 'payTop')
levels = (r'(?i:senior staff|sr\.? staff|principal|distinguished|fellow|staff|senior|sr|lead|founding|junior|associate)'
          r'|\b(?:I{1,3}|IV|V|L?[1-9])\b')
# under $100,000 an amount needs its dollar sign, and under $40,000 it is a bonus or an hourly wage
salary = re.compile(r'(?:\$\s*)?([1-9]\d{2}|(?<=\$)[4-9]\d)(?:,(\d{3})|(\.\d+)?\s*[kK]\b|(?=\s*[–—-]\s*\$?\d{3}(?:\.\d+)?[kK]))')

pay_range = re.compile(r'\$(?:[1-9]\d{2}|[4-9]\d)(?:,\d{3}|[kK])\s*(?:USD)?\s*[-–—]\s*\$(?:[1-9]\d{2}|[4-9]\d)(?:,\d{3}|[kK])')
abroad = re.compile(r'[£€₹]|\b(?:CAD|AUD|NZD|SGD|HKD|GBP|EUR|INR|MXN|BRL)\b|\b(?:CA|C|AU|A|NZ|S|HK)\$')
# a range is another country's when only such places are named between it and the range before it
country = re.compile(r'\b(?:(?P<us>US|U\.S\.|USA|United States|American?)|Canad(?:a|ian)|Toronto|Vancouver|Montreal|Ontario|British Columbia|UK|'
                     r'United Kingdom|London|Ireland|Dublin|Australian?|Sydney|New Zealand|Singapore|India|Mexico|Brazil|Germany|Berlin)(?!\w)')

years_stated = re.compile(r'\b(\d{1,2})\)?\s*(\+|(?:or|and) more|(?:-|–|—|to)\s*\d{1,2}\s*\+?)?\s*(?:years?|yrs?)\b(?!\s*(?:old|of age))', re.I)


def found(pattern, text):
    return re.search(pattern, text, re.I)


def families():
    return {item['name']: (item['tier'], item['pattern']) for item in user.current()['roles']['families']}


def family(title, named=None):
    return [label for label, (_, pattern) in (named or families()).items() if found(pattern, title)]


def wanted(title, named=None):
    """Whether a title is in the user's role families: a catch-all 'general' family counts unless a 'far' family names it too."""
    named = named or families()
    matched = {named[label][0] for label in family(title, named)}
    return bool(matched - {'general', 'far'}) or matched == {'general'}


def role(job):
    return judged(job)[:2]


def judged(job):
    """The points for a role's work, why, and whether the work is a poor fit: another function or domain, or a title that many
    fields share, such as analyst, over a posting that barely mentions the work. A title that names the field or an engineer
    says what the work is."""
    points, roles, named = config['role'], user.current()['roles'], families()
    said = roles['reasons']
    title = job.get('title') or ''
    text = job.get('description') or job.get('notes') or ''
    labels = family(title)
    tier = named[labels[0]][0] if labels else 'far'
    reason = ' and '.join([label for label in labels if named[label][0] == 'core'][:2]) + ' role' if tier == 'core' else said[tier]
    hits = {name: len(re.findall(pattern, text, re.I)) for name, pattern in roles['topics'].items()}
    mentions = sum(hits.values())
    backed = tier == 'core' and mentions >= points['strong_corroboration']
    other_function = found(roles['function'], title) or found(roles['functionText'], text)
    poor = tier == 'far'
    if other_function or found(roles['domain'], title) and not backed:
        poor = True
        tier = 'general' if tier == 'core' else 'far'
        reason = said['function'] if other_function else said['far']
    elif found(roles['research'], title):
        tier = tiers[max(tiers.index(tier) - (1 if backed else 2), 0)]
        reason = 'Research role, a step away from your engineering work'
    elif tier == 'core' and len(text) >= 1000 and mentions < points['corroboration']:
        tier = 'adjacent'
        reason += said['thin']
        field = rf"\b{re.escape(user.current()['persona']['field'])}\b"
        poor = not (eligibility.engineer.search(title) or found('tech lead', title) or found(field, title))
    score = points[tier]
    if tier in ('core', 'adjacent', 'ml') and mentions >= points['evidence'][0]:
        # one point at each count: the last two are far apart, so strong postings still differ
        score += sum(mentions >= least for least in points['evidence'])
        reason += '; posting covers ' + ', '.join(sorted(filter(hits.get, hits), key=hits.get, reverse=True)[:3])
    avoided = found(roles['avoidTitle'], title) or len(re.findall(roles['avoidText'], text, re.I)) > 1 and found(roles['avoidText'], text)
    if avoided:
        score //= 2
        reason += f'; {avoided.group().lower()} work, which you avoid'
    return score, reason, poor


def asked_years(job):
    return max(map(int, re.findall(r'\b(\d{1,2})\+ years', job.get('description') or '', re.I)), default=0)


def stated_years(job):
    """The most years of experience a posting asks for, in any wording, or None when it states none."""
    found = [int(match[1]) for match in years_stated.finditer(job.get('description') or '')
             if match[2] or re.search('experience', match.string[match.end():match.end() + 80], re.I)]
    return max((years for years in found if years <= 20), default=None)


def scale():
    return config['bands'].get(user.band()) or config['seniority']


def banded(job):
    """How a posting's level suits a profile at entry or mid level: by its title, then by the years it asks for."""
    points, target, title = scale(), user.current()['level'], job.get('title') or ''
    named = {name: re.search(target[name], title) for name in ('senior', 'stretch', 'junior', 'above')}
    years, level = stated_years(job), target['label'].capitalize()
    asks = f"asks for {years}+ year{'s' * (years != 1)}" if years else 'open to no experience'
    if named['above'] and not eligibility.graduate.search(title):
        return points['above'], f"Above {target['label']} level"
    if named['junior']:
        return points['junior'], points['below']
    if named['senior']:
        if years is not None and years > points['reach']:
            return points['stretch'], f'{level} level, but {asks}'
        return points['full'], f'{level} level'
    if years is not None and years > points['reach']:
        return points['above'], f"No level in the title, but {asks}"
    if named['stretch']:
        return points['stretch'], f"{points['next']} level, a stretch"
    if (job.get('jev') or {}).get('senior'):
        return points['full'], f"No level in the title; Jev reads it as {target['label']} level ({job['jev']['level']:.0%})"
    if years is None:
        return points['unlevelled'], 'No level in the title'
    if years <= points['near']:
        return points['near_points'], f'No level in the title; {asks}'
    if years <= points['room']:
        return points['unlevelled'], f'No level in the title; {asks}'
    return points['far_stretch'], f'No level in the title, but {asks}'


def seniority(job):
    points, target = scale(), user.current()['level']
    senior, stretch = target['senior'], target['stretch']
    title = job.get('title') or ''
    read = job.get('jev') or {}
    if read.get('rescue'):
        return points['full'], f"Rescued by Jev: its title was excluded, but it reads as an IC engineering role at {target['label']} level ({read['level']:.0%})"
    if found(management, title):
        return points['above' if user.band() else 'management'], 'People-management title'
    if user.band():
        return banded(job)
    if found(r'distinguished|\bfellow\b', title):
        return points['distinguished'], f"Distinguished level, well above {target['label']}"
    years = asked_years(job)
    asks = f'asks for {years}+ years'
    plain = re.sub(stretch, ' ', title, flags=re.I).replace('.', '')
    if found(senior, plain):
        level = next(name for name, pattern in [('Founding', 'founding'), ('Member of Technical Staff', 'technical staff'),
                                                ('Staff', 'staff'), ('Lead', 'lead'), ('Senior', '')]
                     if found(pattern, plain))
        if level == 'Lead' and not eligibility.engineer.search(title) and not found('tech lead', title):
            return points['mid'], 'Lead of a non-engineering function'
        if years >= points['stretch_years']:
            return points['stretch'], f'{level} IC level, but {asks}'
        return points['full'], level + ' IC level'
    if match := found(stretch, title):
        above = 'Member of Technical Staff' if found('technical staff', match[0]) else match[0].capitalize()
        if years >= points['stretch_years']:
            return points['far_stretch'], f'{above} level and {asks}, out of reach for now'
        return points['stretch'], f'{above} level, a stretch'
    if re.search(target['junior'], title):
        return points['junior'], 'Junior level'
    if re.search(r'\bII\b|\b2\b', title):
        return points['mid'], 'Mid level'
    if read.get('senior'):
        return points['full'], f"No level in the title; Jev reads it as a {target['label']} IC role ({read['level']:.0%})"
    if years >= points['stretch_years']:
        return points['stretch'], f'No level in the title, but {asks}'
    if years >= points['senior_years']:
        return points['full'], f'No level in the title; {asks}, senior scope'
    return points['unlevelled'], f"No level in the title, open to {target['label']} engineers"


def sponsor(job, status=None):
    status = status or immigration.current()
    points = config['sponsor']
    if status['sponsorship'] == 'ignore':
        return points['max'], f"No sponsorship needed: {status['label']}"
    record = job.get('sponsor') or {}
    tier = record.get('tier') or 'unknown'
    score = points[tier]
    if tier == 'none':
        return score, record.get('note') or 'Does not sponsor H-1B transfers'
    filed = job.get('dol') if status['h1b'] else None
    if record.get('filings'):
        start, _, end = record['period'].removeprefix('CY').partition('-')
        reason = f"{record['filings']:,} H-1B filings in {start}-{end[2:]}, {record['aiFilings']:,} for AI or ML roles"
    elif record.get('approvals'):
        reason = f"{record['approvals']['total']:,} approved H-1B petitions in {record['approvals']['period']}, LCA filings missing from the data"
    else:
        reason = (None if filed else f"{job['dol']['h1b']:,} H-1B LCAs in DOL {job['dol']['year']}" if record and job.get('dol')
                  else 'No H-1B filings on record' if record else 'Not in the H-1B filing data, sponsorship unknown')
    if filed:
        extra, note = disclosed(filed)
        score += extra
        reason = '; '.join(filter(None, [reason, note]))
    text = ' '.join([job.get('description') or job.get('notes') or '', job.get('visaText') or ''])
    stance = eligibility.stance(text, status, recruiter.get(job.get('visa')))
    if stance == 'denied' and status['sponsorship'] == 'block':
        return 0, reason + '; sponsorship is ruled out'
    if status['cap'] and eligibility.exempt(job.get('company') or '', text):
        score += points['cap_exempt']
        reason += '; cap-exempt employer, no lottery'
    for note in (job.get('caution') or '').split(' · '):
        if note and note not in eligibility.cautions.values():
            score += points['caution']
            reason += '; ' + note[0].lower() + note[1:]
    if stance:
        score += points[stance]
        reason += '; ' + stances[stance]
    elif read := (job.get('jev') or {}).get('stance'):
        said = 'none' if read['label'] == 'transfer' and not status['transfer'] else read['label']
        score += points[read_stances[said]]
        reason += f"; Jev reads the posting as one that {read_notes[read['label']]} ({read['sure']:.0%}), unconfirmed by the rules"
    return max(0, min(points['max'], score)), reason


def disclosed(filed):
    """The employer's own H-1B LCAs in the DOL disclosures; PERM counts are shown, not scored."""
    points = config['sponsor']['lca']
    counts = f"{filed['h1b']:,} H-1B LCAs in DOL {filed['year']}"
    if filed['h1b'] >= points['history']:
        return points['points'], counts
    return (0, counts) if filed['h1b'] else (points['none'], f"No H-1B LCAs in DOL {filed['year']}")


def places(job):
    """The user's markets a posting is in, and whether its remote listing asks for days in an office. The cities a scan
    stored come from the profile of that day, so the location is read again against today's markets."""
    markets = user.markets()
    listed = [name for name, pattern in markets.items() if found(pattern, job.get('location') or '')]
    cities = [*(job.get('cities') or []), *(name for name in listed if name not in (job.get('cities') or []))]
    in_office = 'Remote' in cities and found(office, job.get('description') or '')
    return [city for city in cities if city in markets and not (in_office and city == 'Remote')], in_office


def location(job):
    points, place = user.weights(), job.get('location') or ''
    named, in_office = places(job)
    if not named:
        return user.current()['elsewhere'], (place or 'Location not listed') + ', outside your markets'
    best = max(points[city] for city in named)
    top = ['Remote US' if city == 'Remote' else city for city in named if points[city] == best]
    reason = ' or '.join(filter(None, [', '.join(top[:-1]), top[-1]]))
    return best, reason + ', hybrid or in-office per the posting' if in_office else reason


def age(job, today):
    try:
        return (today - date.fromisoformat((job.get('posted') or '')[:10])).days
    except ValueError:
        return None


def campus(job, today):
    """A graduate posting, for someone at entry level: employers open these months ahead and keep them open until they are filled."""
    days = age(job, today)
    return user.band() == 'entry' and days is not None and days <= config['freshness']['campus_days'] and bool(eligibility.graduate.search(job['title']))


def freshness(job, today):
    points = config['freshness']
    days = age(job, today)
    if days is not None and days > points['full_days'] and campus(job, today):
        return points['campus'], f'Posted {days} days ago; graduate roles stay open for months'
    if days is None:
        return points['unknown'], 'Posting date not listed'
    if days > points['stale_days']:
        return points['stale'], f'Posted {days} days ago: likely evergreen or filled'
    span = points['zero_days'] - points['full_days']
    # even a recent posting loses a point every few days, so the top of the list is not one long tie
    score = min(points['max'] - max(0, days) // points['point_days'], round(points['max'] * max(0, (points['zero_days'] - days) / span)))
    return score, 'Posted today' if days <= 0 else f"Posted {days} day{'s' * (days > 1)} ago"


def amounts(text):
    return [int(whole) * 1000 + int(rest or 0) + round(float(part or 0) * 1000) for whole, rest, part in salary.findall(text)][:2]


def listed_pay(text):
    """The first yearly range in US dollars a posting's text gives, passing over the ranges it gives for other countries."""
    end = 0
    for found in pay_range.finditer(text):
        before = text[max(end, found.start() - 160):found.start()]
        named = [match['us'] for match in country.finditer(before)]
        if not abroad.search(before[-2:] + found[0] + text[found.end():found.end() + 6]) and (not named or any(named)):
            return found[0]
        end = found.end()


def market_pay(job):
    """The range the posting lists for the best of the job's markets when it lists one per location, else the stored pay."""
    ranks, markets = user.weights(), user.markets()
    lines = [line for line in (job.get('description') or '').splitlines() if len(line) < 200 and len(amounts(line)) == 2 and not abroad.search(line)]
    for city in sorted(job.get('cities') or [], key=lambda city: -ranks.get(city, 0)):
        listed = [line for line in lines if found(r'\bremote\b' if city == 'Remote' else markets.get(city, '$^'), line)]
        if listed:
            return max(listed, key=lambda line: sum(amounts(line))), city
    return job.get('pay') or '', None


def posted_pay(job):
    """The yearly dollars the posting gives, and the market they are for when it lists several."""
    text, city = market_pay(job)
    return [] if abroad.search(text) or re.search(r'/\s*h|hour', text) else amounts(text), city


def pay(job):
    points, wanted = config['pay'], user.current()['pay']
    if not (wanted['target'] or wanted['floor']):
        return None
    target = wanted['target'] or wanted['floor'] / points['ratio']
    floor = points['ratio'] * target if wanted['floor'] is None else wanted['floor']
    listed, city = posted_pay(job)
    if not listed:
        return points['unknown'], 'Base pay not posted'
    low, high = min(listed), max(listed)
    share = ((low + high) / 2 - floor) / (target - floor)
    label = f'${low / 1000:g}K' if low == high else f'${low / 1000:g}K-${high / 1000:g}K'
    return round(points['max'] * min(1, max(0, share))), f'Base {label}' + (f', {city} range' if city else '')


def score(job, today=None, status=None):
    """Without a sponsorship need there is no sponsor factor, and without a pay target or floor no pay factor: the points of
    the rest scale to 100. A role whose work is a poor fit stays under a cap, however well its level, place and date suit."""
    today = today or datetime.now(timezone.utc).date()
    status = status or immigration.current()
    *work, poor = judged(job)
    results = dict(role=work, seniority=seniority(job), sponsor=sponsor(job, status) if status['sponsored'] else None,
                   location=location(job), freshness=freshness(job, today), pay=pay(job))
    names = dict(role='Role family', seniority='Seniority fit', sponsor='Sponsor evidence', location='Location',
                 freshness='Freshness', pay='Pay')
    factors = [dict(name=names[key], points=result[0], max=(scale() if key == 'seniority' else config[key])['max'], reason=result[1])
               for key, result in results.items() if result]
    if poor:
        factors[0]['cap'] = config['role']['cap']
    total = round(100 * sum(factor['points'] for factor in factors) / sum(factor['max'] for factor in factors))
    return max(0, min(total, factors[0].get('cap', 100))), factors


def rate(jobs, today=None):
    status = immigration.current()
    for job in jobs:
        job['score'], job['factors'] = score(job, today, status)
        job['payTop'] = max(posted_pay(job)[0], default=None)
    return jobs


def attach(jobs, today=None):
    return judge.apply(rate(jobs, today))


def boost(jobs, colleagues):
    """A few points for a role at a company where the owner has 1st-degree connections. It lands after the AI read's tier
    is set, so it reorders roles within a tier and never lifts one past a stronger read or across the cut-off."""
    key, found = colleagues
    points = config['connections']['boost']
    for job in jobs:
        people = found and found.get(key(job.get('company') or ''))
        if people:
            messaged = sum(bool(person['messaged']) for person in people)
            job['connections'] = len(people)
            job['boost'] = dict(name='Connections', points=points, max=points,
                                reason=f"{len(people)} {'connection' if len(people) == 1 else 'connections'} at {job['company']}"
                                       + (f', {messaged} messaged before' if messaged else ''))
            # an AI read has judged the work itself, and may go over the rules' cap
            caps = [] if 'judge' in job or 'screen' in job else [factor['cap'] for factor in job.get('factors', []) if 'cap' in factor]
            job['score'] = min([100, job['score'] + points, *caps])
            if 'rank' in job:
                job['rank'] += points
    return jobs


def canonical(url):
    if not re.match(r'https?://', url or '', re.I):
        return ''
    address = urlsplit(url)
    query = parse_qsl(address.query)
    numbered = re.search(r'/(\d{5,})/?$', address.path)
    job_id = dict(query).get('gh_jid') or numbered and numbered.group(1)
    if job_id:
        return f'{address.hostname}:{job_id}'
    kept = urlencode([(key, value) for key, value in query if not re.match(r'utm_|gh_src$', key)])
    return address.hostname + address.path.rstrip('/') + ('?' + kept if kept else '')


def key(job):
    return canonical(job.get('url')) or job['id']


def copies(job):
    return {canonical(item['url']) for item in job.get('alternates') or []} - {''}


def listing(job):
    return sponsors.normalize(job.get('company') or '') + '|' + (job.get('title') or '').lower()


def group(job):
    """Requisitions an employer opens side by side: the same company, title families, job function and level. A bracketed
    team name is left out unless the rest of the title names no specific family ("Member of Technical Staff (Agent Engine)").
    A title that names no family, or only the catch-all AI one, is a group of its own."""
    title = job.get('title') or ''
    plain = re.sub(r'\([^)]*\)', ' ', title)
    labels = family(plain)
    if not labels or families()[labels[0]][0] in ('general', 'far'):
        labels = family(title)
    if not labels or labels[0] == 'AI':
        return job.get('id') or title
    level = sorted({word.lower().rstrip('.').replace('sr', 'senior') for word in re.findall(levels, plain)})
    other = found(user.current()['roles']['function'], title)
    return '|'.join([sponsors.normalize(job.get('company') or ''), '+'.join(labels), re.sub(r'\W', '', other.group().lower()) if other else '',
                     ' '.join(level)])


def best(job):
    return job.get('rank', job['score']), job.get('posted') or ''


def requisition(job):
    """Workday numbers each location of one requisition with a suffix: R1006134-1, R1006134-2. Other ids stand as they are."""
    workday = re.fullmatch(r'([A-Z]*R\d+)-\d+', str(job.get('postingId') or ''))
    return sponsors.normalize(job.get('company') or '') + '|' + (workday.group(1) if workday else str(job.get('id')))


@lru_cache(maxsize=4096)
def shingles(text):
    words = re.findall(r'\w+', text.lower())
    size = config['collapse']['shingle']
    return frozenset(tuple(words[index:index + size]) for index in range(len(words) - size + 1))


def ranked(jobs):
    """Best first with one representative per group; the rest of each group follow, pointing at their representative.
    Within a group a posting joins a representative only when it is the same requisition or its description is nearly
    the same text, so same-title openings with different work stay apart."""
    groups = {}
    ordered = sorted(jobs, key=best, reverse=True)

    def same(job, leader):
        first, second = (shingles(item.get('description') or '') for item in (job, leader))
        return requisition(job) == requisition(leader) or bool(first and second) and (
            len(first & second) / len(first | second) >= config['collapse']['similarity'])

    for job in ordered:
        leaders = groups.setdefault(group(job), [])
        leader = next((leader for leader in leaders if same(job, leader)), job)
        if leader is job:
            leaders.append(job)
        job.update(similar=0, similarTo=None if leader is job else leader['id'])
        leader['similar'] += leader is not job
    return sorted(ordered, key=lambda job: job['similarTo'] is not None)


def weak(job):
    return [factor for factor in job['factors'] if factor['name'] in ('Seniority fit', 'Sponsor evidence')
            and factor['points'] <= 0.6 * factor['max']]


def caveat(job):
    if job.get('caution'):
        return job['caution'].split(' · ')[0]
    return judge.caveat(job) or next((factor['reason'] for factor in weak(job)), None)


def reasons(job):
    order = ['Role family', 'Sponsor evidence', 'Freshness', 'Location', 'Pay', 'Seniority fit']
    role, *rest = sorted(job['factors'], key=lambda factor: order.index(factor['name']))
    strong = [factor for factor in rest if factor['points'] >= 0.8 * factor['max']][:2]
    warning = [reason for reason in [caveat(job)] if reason]
    filler = [factor for factor in rest if factor not in strong + weak(job)][:max(0, 1 - len(strong) - len(warning))]
    return [factor['reason'] for factor in [role] * ('judge' not in job) + strong + filler] + warning


def open_roles(jobs, decisions, leads, now):
    return unclaimed(attach([job for job in jobs if not job.get('stale')], now.date()), decisions, leads, now)


def unclaimed(live, decisions, leads, now):
    """Scored live postings, best first, that no decision or lead has claimed and that are still worth showing."""
    taken = set(decisions) | {copy for decision in decisions.values() for copy in decision.get('keys') or []}
    for lead in leads:
        taken |= {canonical(lead.get('url')), *copies(lead)}
        if lead.get('stage') != 'Closed':
            taken.add(listing(lead))
    taken.discard('')
    saved = {name for lead in leads for name in (lead.get('id'), (lead.get('link') or {}).get('id'))}
    # a profile that gives Elsewhere no weight wants roles in its own markets only
    anywhere, named = user.current()['elsewhere'] > 0, families()
    for job in sorted(live, key=best, reverse=True):
        known = {key(job), *copies(job)}
        days = age(job, now.date())
        if (known & taken or listing(job) in taken or job['id'] in saved
                or not job.get('rescued') and (found(management, job['title']) or eligibility.non_engineering_lead(job['title']))
                or days is not None and days > config['freshness']['zero_days'] and not campus(job, now.date())
                or (job.get('sponsor') or {}).get('tier') == 'none'
                or not wanted(job['title'], named) or not anywhere and not places(job)[0]):
            continue
        taken |= known
        yield job


def feed(jobs, decisions, leads, now=None):
    """Every posting with its score: open roles in ranked order, then the passed, saved and stale ones."""
    now = now or datetime.now(timezone.utc)
    first = ranked(list(open_roles(jobs, decisions, leads, now)))
    attach([job for job in jobs if job.get('stale')], now.date())
    return ordered(first, jobs)


def ordered(first, jobs):
    shown = {job['id'] for job in first}
    return first + sorted([job for job in jobs if job['id'] not in shown], key=best, reverse=True)


def rows(jobs, decisions, leads):
    """The All roles list: what a row shows, plus the role's lead stage, or Passed with the reason given."""
    passed = {name: decision.get('reason') or None for decision_key, decision in decisions.items()
              for name in (decision_key, *(decision.get('keys') or []))}
    stages = {name: lead.get('stage') for lead in leads
              for name in (lead.get('id'), (lead.get('link') or {}).get('id'), canonical(lead.get('url'))) if name}
    named = families()
    for job in jobs:
        known = [job['id'], key(job), *copies(job)]
        decided = next((name for name in known if name in passed), None)
        yield dict({name: job.get(name) for name in ('id', 'company', 'title', 'location', 'cities', 'url', 'posted', 'firstSeen',
                                                     'score', 'similar', 'similarTo', 'payTop')},
                   key=key(job), connections=job.get('connections', 0), families=family(job.get('title') or '', named),
                   sponsor=job.get('sponsor') and {name: job['sponsor'][name] for name in ('name', 'tier', 'filings', 'aiFilings', 'period', 'approvals')},
                   dol=job.get('dol') and {name: job['dol'][name] for name in ('year', 'h1b', 'perm', 'entities')},
                   judge=job.get('judge') and dict({name: job['judge'][name] for name in ('fit', 'model', 'score', 'reason', 'disagrees', 'stale')},
                                                   gaps=job['judge']['gaps'][:2]),
                   screen=job.get('screen') and {name: job['screen'][name] for name in ('fit', 'confidence', 'family', 'seniority', 'skip', 'stale')},
                   status=next((stages[name] for name in known if name in stages), decided and 'Passed'),
                   reason=decided and passed[decided],
                   **(dict(research=True) if job.get('researchId') else {}), **(dict(closed=True) if job.get('researchClosed') else {}))


def today(jobs, decisions, leads, now=None):
    now = now or datetime.now(timezone.utc)
    return pick(ranked(list(open_roles(jobs, decisions, leads, now))), jobs, now)


def pick(queue, jobs, now, first=None):
    """Today's roles from the ranked open roles: representatives only, a few per company. Roles the `first` scan found are not new."""
    limits = config['today']
    picked, companies = [], {}
    for job in queue:
        company = sponsors.normalize(job['company'])
        if job['similarTo'] or companies.get(company, 0) >= limits['per_company']:
            continue
        companies[company] = companies.get(company, 0) + 1
        picked.append(dict(job, reasons=reasons(job), caveat=caveat(job), key=key(job)))
        if len(picked) == limits['size']:
            break
    titles = [listing(job) for job in picked]
    for job in picked:
        if titles.count(listing(job)) > 1:
            job['requisition'] = job.get('postingId') or job['id']
    live = [job for job in jobs if not job.get('stale')]
    since = max(now - timedelta(days=1), datetime.fromisoformat(first) if first else datetime.min.replace(tzinfo=timezone.utc))
    fresh = sum(datetime.fromisoformat(job['firstSeen']) > since for job in live if job.get('firstSeen'))
    return dict(generated=now.isoformat(), scanned=len(live), fresh=fresh, jobs=picked)
