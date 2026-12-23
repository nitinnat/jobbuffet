import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import monotonic

import dol
import immigration
import judge
import llm
import paths
import people
import resume
import score
import sponsors
import store

feed_path = Path('openings.json')


# rule scores read the postings, the sponsor records, the profile, the immigration status and the day. Only a scan, a rebuild
# or a profile save writes the files, so their stamps are enough; the small files below change within milliseconds of each
# other and are compared by content
def rules():
    return feed_path, sponsors.output(), dol.output(), paths.config('profile.json')


building = Lock()
cache = {}
parsed = {}


def claims():
    """What the rest of a score and the queue read: decisions, leads, the AI read's stored reads, settings and profile, and the
    LinkedIn network."""
    numbers = resume.versions()
    return (Path('opportunity-decisions.json'), Path('leads.json'), judge.path, judge.screens_path, llm.settings_path, judge.preferences, people.network_path,
            resume.folder / f'{numbers[0]}.json' if numbers else None)


def digest(path):
    return path and path.is_file() and sha256(path.read_bytes()).digest()


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def openings():
    """openings.json, parsed once per write: it is megabytes, and saving a lead or opening Pipeline only looks rows up.
    Callers must not change what it returns."""
    stamp = store.stamp(feed_path)
    if parsed.get('stamp') != stamp:
        found = read(feed_path, dict(checked=None, jobs=[], sources=[]))
        found.pop('excluded', None)
        parsed.update(stamp=stamp, feed=found)
    return parsed['feed']


def current(now=None):
    """Every endpoint's scored view of the feed from one snapshot: the feed with sponsor records, the live postings with
    their scores, and the open roles ranked. Callers must not change what it returns."""
    now = now or datetime.now(timezone.utc)
    paths = claims()
    day, first, second = now.date(), (store.stamp(*rules()), immigration.current()), tuple(map(digest, paths))
    with building:
        reason = None
        if cache.get('rules') != (day, first):
            reason = 'start' if not cache else 'new day' if cache['rules'][1] == first else 'openings, sponsors or immigration status changed'
            started = monotonic()
            found = openings()
            feed = dict(found, jobs=[dict(job) for job in found['jobs']])
            sponsors.attach(feed['jobs'])
            rated = score.rate([job for job in feed['jobs'] if not job.get('stale')], day)
            print(f'[cache] rule scores for {len(rated)} postings in {monotonic() - started:.2f} s ({reason})')
            cache.update(rules=(day, first), feed=feed, rated=rated)
        if reason or cache['claims'] != second:
            reason = reason or ', '.join(path.name for path, old, new in zip(paths, cache['claims'], second) if path and old != new)
            started = monotonic()
            decisions, leads = read(paths[0], {}), read(paths[1], [])
            live = score.boost(judge.apply([dict(job) for job in cache['rated']]), people.colleagues(people.network()))
            queue = score.ranked([dict(job) for job in score.unclaimed(live, decisions, leads, now)])
            print(f'[cache] queue of {len(queue)} in {monotonic() - started:.2f} s ({reason})')
            cache.update(claims=second, snapshot=dict(feed=cache['feed'], live=live, queue=queue, decisions=decisions, leads=leads))
        return cache['snapshot']
