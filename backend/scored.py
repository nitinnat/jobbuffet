from datetime import datetime, timezone
from hashlib import sha256
from threading import Lock
from time import monotonic

import db
import discover
import dol
import immigration
import importer
import judge
import llm
import people
import pipeline
import research
import score
import sponsors
import store


# rule scores read the postings, the research files, the sponsor records, the profile, the immigration status and the day.
# Only a rebuild writes the sponsor files, so their stamps are enough
def rules():
    return stamp(), discover.unsettled(), research.stamp(), store.stamp(sponsors.output(), dol.output()), importer.stamp('profile')


def stamp():
    return importer.stamp('openings'), db.document('feed'), discover.off()


building = Lock()
cache = {}
parsed = {}
merged = {}


def claims():
    """What the rest of a score and the queue read: decisions, leads, the AI read's stored reads, settings and profile, and the
    LinkedIn network."""
    settings = llm.settings_path.is_file() and sha256(llm.settings_path.read_bytes()).digest()
    return dict(settings=settings, **{name: importer.stamp(name) for name in ('decisions', 'leads', 'judgments', 'screens', 'preferences',
                                                                           'network', 'resumes')})


def openings():
    """The feed, read once per write, with the research jobs merged in: it is megabytes, and saving a lead or opening
    Pipeline only looks rows up. Callers must not change what it returns."""
    importer.refresh()
    return latest()


def latest():
    with db.reading():
        found = stamp()
        if parsed.get('stamp') != found:
            feed = discover.shown(discover.load())
            parsed.update(stamp=found, excluded=feed.pop('excluded'), feed=feed)
        # another thread may store the next scan from here on
        scan, researched, profile = parsed.copy(), research.stamp(), importer.stamp('profile')
    if not researched:
        return scan['feed']
    status = immigration.current()
    key = scan['stamp'], researched, profile, status
    if merged.get('key') != key:
        merged.update(key=key, feed=research.merge(scan['feed'], scan['excluded'], status))
    return merged['feed']


def current(now=None):
    """Every endpoint's scored view of the feed from one snapshot: the feed with sponsor records, the live postings with
    their scores, and the open roles ranked, all empty while the feed is unsettled. Callers must not change what it returns."""
    now = now or datetime.now(timezone.utc)
    importer.refresh()
    with db.reading():
        day, first, second = now.date(), (rules(), immigration.current()), claims()
    with building:
        reason = None
        if cache.get('rules') != (day, first):
            reason = 'start' if not cache else 'new day' if cache['rules'][1] == first else 'openings, research, sponsors or immigration status changed'
            started = monotonic()
            found = latest()
            if first[0][1]:
                found = dict(found, jobs=[], leftOut=[], checked=None)
            feed = dict(found, jobs=[dict(job) for job in found['jobs']])
            sponsors.attach(feed['jobs'])
            rated = score.rate([job for job in feed['jobs'] if not job.get('stale')], day)
            print(f'[cache] rule scores for {len(rated)} postings in {monotonic() - started:.2f} s ({reason})')
            cache.update(rules=(day, first), feed=feed, rated=rated)
        if reason or cache['claims'] != second:
            reason = reason or ', '.join(name for name in second if second[name] != cache['claims'][name])
            started = monotonic()
            decisions, leads = db.keyed('decisions'), pipeline.load()
            kept = research.kept(leads, cache['rated'])
            rated = cache['rated'] + (score.rate(sponsors.attach(kept), day) if kept else [])
            live = score.boost(judge.apply([dict(job) for job in rated]), people.colleagues(people.network()))
            queue = score.ranked([dict(job) for job in score.unclaimed(live, decisions, leads, now)])
            print(f'[cache] queue of {len(queue)} in {monotonic() - started:.2f} s ({reason})')
            cache.update(claims=second, snapshot=dict(feed=cache['feed'], live=live, queue=queue, decisions=decisions, leads=leads))
        return cache['snapshot']
