import json
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Lock
from time import monotonic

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

feed_path = Path('openings.json')


# rule scores read the postings, the research files, the sponsor records, the profile, the immigration status and the day.
# Only a scan, the daily research, a rebuild or a profile save writes the files, so their stamps are enough; the small files
# below change within milliseconds of each other and are compared by content
def rules():
    return store.stamp(feed_path, sponsors.output(), dol.output(), *research.job_files), importer.stamp('profile')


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


def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def openings():
    """openings.json, parsed once per write, with the research jobs merged in: it is megabytes, and saving a lead or opening
    Pipeline only looks rows up. Callers must not change what it returns."""
    stamp = store.stamp(feed_path)
    if parsed.get('stamp') != stamp:
        found = read(feed_path, dict(checked=None, jobs=[], sources=[]))
        parsed.update(stamp=stamp, excluded=found.pop('excluded', []), feed=found)
    researched = store.stamp(*research.job_files)
    if not any(researched):
        return parsed['feed']
    status = immigration.current()
    key = stamp, researched, importer.stamp('profile'), status
    if merged.get('key') != key:
        merged.update(key=key, feed=research.merge(parsed['feed'], parsed['excluded'], status))
    return merged['feed']


def current(now=None):
    """Every endpoint's scored view of the feed from one snapshot: the feed with sponsor records, the live postings with
    their scores, and the open roles ranked. Callers must not change what it returns."""
    now = now or datetime.now(timezone.utc)
    day, first, second = now.date(), (rules(), immigration.current()), claims()
    with building:
        reason = None
        if cache.get('rules') != (day, first):
            reason = 'start' if not cache else 'new day' if cache['rules'][1] == first else 'openings, research, sponsors or immigration status changed'
            started = monotonic()
            found = openings()
            feed = dict(found, jobs=[dict(job) for job in found['jobs']])
            sponsors.attach(feed['jobs'])
            rated = score.rate([job for job in feed['jobs'] if not job.get('stale')], day)
            print(f'[cache] rule scores for {len(rated)} postings in {monotonic() - started:.2f} s ({reason})')
            cache.update(rules=(day, first), feed=feed, rated=rated)
        if reason or cache['claims'] != second:
            reason = reason or ', '.join(name for name in second if second[name] != cache['claims'][name])
            started = monotonic()
            decisions, leads = read(Path('opportunity-decisions.json'), {}), pipeline.load()
            kept = research.kept(leads, cache['rated'])
            rated = cache['rated'] + (score.rate(sponsors.attach(kept), day) if kept else [])
            live = score.boost(judge.apply([dict(job) for job in rated]), people.colleagues(people.network()))
            queue = score.ranked([dict(job) for job in score.unclaimed(live, decisions, leads, now)])
            print(f'[cache] queue of {len(queue)} in {monotonic() - started:.2f} s ({reason})')
            cache.update(claims=second, snapshot=dict(feed=cache['feed'], live=live, queue=queue, decisions=decisions, leads=leads))
        return cache['snapshot']
