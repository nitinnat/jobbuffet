import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

import discover
import people
import pipeline
import score
import scored as feeds
import sponsors
import store
import user

route = re.compile(r'/leads/(.+)/(unlink|link)')
# what a linked lead takes from its posting when the owner left the field empty; it keeps them if the posting closes
fields = ('description', 'descriptionCut', 'posted', 'cities', 'pay', 'location', 'visaText', 'caution', 'postingId')
empty = (None, '', [])


def addresses(job):
    """The posting's URLs, canonical, with Greenhouse's two board hosts read as one."""
    urls = [job.get('url'), *(item.get('url') for item in job.get('alternates') or [])]
    return {re.sub(r'^(?:job-)?boards\.(?=greenhouse\.io)', '', score.canonical(url)) for url in urls} - {''}


def host(url):
    return re.sub(r'^(?:www\.|(?:job-)?boards\.(?=greenhouse\.io))', '', urlsplit(url or '').hostname or '')


def title(job):
    return sponsors.normalize(job.get('company') or ''), ' '.join((job.get('title') or '').lower().split())


def cities(job):
    return set(job.get('cities') or [name for name, pattern in user.markets().items() if re.search(pattern, job.get('location') or '', re.I)])


def match(lead, jobs):
    """The live posting a lead names, by URL first, and why. Company and title stand in only for a lead whose URL is on
    a site the scanner does not read for that company, and never across markets. Several postings link only when they
    are one requisition."""
    live = [job for job in jobs if not job.get('stale')]
    mine = addresses(lead)
    found, by = [job for job in live if mine & addresses(job)], 'url'
    if not found:
        company = title(lead)[0]
        if host(lead.get('url')) in {host(job.get('url')) for job in jobs if title(job)[0] == company}:
            return None, 'its posting is not live on a board the scanner reads'
        places = cities(lead)
        found, by = [job for job in live if title(job) == title(lead)
                     and not (places and job.get('location') and not places & cities(job))], 'title'
    if lead.get('postingId'):
        found = [job for job in found if job.get('postingId') == lead['postingId']] or found
    if not found:
        return None, 'no live posting with this URL or title'
    if len({score.requisition(job) for job in found}) > 1:
        return None, f'{len(found)} live postings share this {by}'
    return found[0], by


def fill(lead, job):
    """Copies the posting's fields the owner left empty and never edited, and refreshes the ones copied before; returns
    what changed."""
    copied = lead['link'].setdefault('filled', [])
    changed = []
    for name in fields:
        if (job.get(name) in empty or lead.get(name) == job[name] or name in lead.get('edits', [])
                or lead.get(name) not in empty and name not in copied):
            continue
        lead[name] = job[name]
        copied += [name] * (name not in copied)
        changed.append(name)
    return changed


def attach(lead, job, by, now):
    lead['link'] = dict(id=job['id'], by=by, url=job['url'], at=now.isoformat())
    lead['version'] = lead.get('version', 0) + 1
    return fill(lead, job)


def taken(leads):
    return {lead.get('id') for lead in leads} | {(lead.get('link') or {}).get('id') for lead in leads}


def link(leads, jobs, now=None):
    """Links each lead to its live posting and fills it in. A lead the owner unlinked is left for the owner to link
    again. Returns one line per lead saying what happened and why."""
    now = now or datetime.now(timezone.utc)
    live = {job['id']: job for job in jobs if not job.get('stale')}
    ids = taken(leads)
    report = []
    for lead in leads:
        if lead.get('id') in live:
            report.append((lead, 'is the posting', []))
        elif lead.get('link'):
            job = live.get(lead['link']['id'])
            changed = job and fill(lead, job)
            if changed:
                lead['version'] = lead.get('version', 0) + 1
            report.append((lead, 'linked, posting live' if job else 'linked, posting closed', changed))
        elif lead.get('unlinked'):
            report.append((lead, 'unlinked by the owner', []))
        else:
            job, why = match(lead, jobs)
            if job and job['id'] in ids:
                job, why = None, f'posting {job["id"]} is already saved'
            if job:
                ids.add(job['id'])
            report.append((lead, 'linked by ' + why, attach(lead, job, why, now) or ['link']) if job else (lead, why, []))
    return [dict(id=lead['id'], company=lead.get('company'), title=lead.get('title'), result=why, filled=changed or [])
            for lead, why, changed in report]


@store.locked
def run(jobs):
    try:
        leads = pipeline.load()
    except (ValueError, FileNotFoundError) as error:
        print('[links] skipped:', error)
        return []
    report = link(leads, jobs)
    if any(row['filled'] for row in report):
        pipeline.save(leads)
    print('[links]', sum(bool(lead.get('link')) for lead in leads), 'of', len(leads), 'leads linked,',
          sum(bool(row['filled']) for row in report), 'changed')
    return report


def scored(leads, jobs, today=None):
    """Scores each lead; one whose posting is live, linked or saved from it, takes the posting's score, so Pipeline and All roles agree.
    `posting` says whether its posting is live, closed, or on a site the scan does not read (unchecked)."""
    live, known = {job['id']: job for job in jobs if not job.get('stale')}, {job['id'] for job in jobs}
    off = tuple(discover.off())
    source = lambda lead: (lead.get('link') or lead)['id']
    postings = [dict(live[name]) for name in {source(lead) for lead in leads} & set(live)]
    by_id = {job['id']: job for job in score.attach(sponsors.attach(postings), today)}
    rest = score.attach([lead for lead in leads if source(lead) not in by_id], today)
    score.boost([*by_id.values(), *rest], people.colleagues(people.network()))
    for lead in leads:
        name = source(lead)
        job = by_id.get(name)
        closed = name in known or lead.get('link') and not name.startswith(off)
        lead['posting'] = 'live' if name in live else 'closed' if closed else 'unchecked' if lead.get('url') else None
        if lead.get('link'):
            lead['link'] = dict(lead['link'], live=bool(job))
        lead.update({name: job[name] for name in (*score.derived, 'sponsor') if job and name in job})
    return leads


@store.locked
def post(url, item, now=None):
    """Unlink drops the link and what it copied, and stops automatic linking for the lead; link looks for its posting
    again at the owner's request."""
    now = now or datetime.now(timezone.utc)
    leads = pipeline.load()
    lead_id, action = route.fullmatch(url).groups()
    lead = pipeline.find(leads, lead_id)
    if not lead:
        return dict(error='unknown lead'), 404
    if item.get('version', lead.get('version', 0)) != lead.get('version', 0):
        return dict(error='changed elsewhere'), 409
    if bool(lead.get('link')) == (action == 'link'):
        return dict(error='already ' + action + 'ed'), 409
    if action == 'unlink':
        gone = lead.pop('link')
        for name in gone.get('filled', []):
            lead.pop(name, None)
        lead['unlinked'] = [*lead.get('unlinked', []), gone['id']]
        lead['version'] = lead.get('version', 0) + 1
    else:
        job, why = match(lead, feeds.openings()['jobs'])
        if job and job['id'] in taken(leads):
            job, why = None, f'posting {job["id"]} is already saved'
        if not job:
            return dict(error=why), 404
        lead.pop('unlinked', None)
        attach(lead, job, why, now)
    pipeline.save(leads)
    print('[links]', action, lead['id'], (lead.get('link') or {}).get('id') or lead['unlinked'][-1])
    return lead, 200
