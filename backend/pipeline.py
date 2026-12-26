import re
from collections import Counter
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote
from uuid import uuid4
from zoneinfo import ZoneInfo

import db
import importer
import resume
import store
import user

config = dict(intervals=(7, 14), snooze_days=3, max_snooze_days=30, weeks=8, note_limit=8000,
              planned_snooze_days=3, interview_days=5)
stages = ('Saved', 'Applied', 'Recruiter', 'Interview', 'Offer', 'Closed')
stage_of = dict(saved='Saved', applied='Applied', recruiter_reply='Recruiter', interview='Interview',
                offer='Offer', rejected='Closed', closed='Closed', ghosted='Closed', inbound='Recruiter')
event_of = dict(Saved='saved', Applied='applied', Recruiter='recruiter_reply', Interview='interview',
                Offer='offer', Closed='closed')
types = (*stage_of, 'follow_up_sent', 'note')
clearing = ('recruiter_reply', 'interview', 'offer', 'rejected', 'closed', 'ghosted')
owned = ('events', 'appliedAt', 'followUp', 'link', 'unlinked', 'edits', 'sent', 'interviews', 'uploaded', 'last', 'offer')
timestamp = re.compile(r'\d{4}-\d\d-\d\d(T\d\d:\d\d(:\d\d(\.\d{1,6})?)?(Z|[+-]\d\d:\d\d)?)?')
clock = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d')
# the next step a role is saved with (immigration.next_step), which an offer or a closed role has no use for
starter = re.compile(r'Confirm location(?: and|,) salary band')
route = re.compile(r'/leads/(.+)/(events|event|followup|apply|undo|interview|form|withdraw)')
actions = {None: ('snooze', 'dismiss'), 'planned': ('snooze', 'done')}
scalar = (str, int, float, bool, type(None))
text = ('company', 'title', 'location', 'pay', 'visa', 'url', 'next', 'notes', 'source', 'draft', 'description',
        'caution', 'visaText', 'posted', 'postingId', 'firstSeen', 'lastSeen', 'updated', 'archiveReason')
round_kinds = ('recruiter_screen', 'technical', 'system_design', 'behavioral', 'onsite', 'hiring_manager')
outcomes = ('pending', 'passed', 'rejected', 'cancelled')
after_interview = 'Follow up on the interview'


def moment(value):
    try:
        return isinstance(value, str) and bool(clock.fullmatch(value)) and datetime.fromisoformat(value).year >= 2000
    except ValueError:
        return False


round_fields = dict(
    at=moment,
    kind=lambda value: value in round_kinds,
    interviewers=lambda value: isinstance(value, list) and len(value) <= 20 and all(
        isinstance(name, str) and 0 < len(name) <= 120 for name in value),
    notes=lambda value: isinstance(value, str) and len(value) <= config['note_limit'],
    outcome=lambda value: value in outcomes)


def is_round(value):
    return (isinstance(value, dict) and isinstance(value.get('id'), str) and set(value) == {'id', *round_fields}
            and all(check(value[name]) for name, check in round_fields.items()))


def is_event(event):
    return (isinstance(event, dict) and event.get('type') in types and isinstance(event.get('note', ''), str)
            and (event.get('at') is None or isinstance(event['at'], str) and bool(timestamp.fullmatch(event['at'])))
            and event.get('stage', 'Saved') in stages and isinstance(event.get('request', ''), str))


schema = dict(
    id=lambda value: isinstance(value, str) and 0 < len(value) <= 2048,
    version=lambda value: type(value) is int and value >= 0,
    stage=lambda value: value in stages,
    deleted=lambda value: type(value) is bool,
    events=lambda value: isinstance(value, list) and all(map(is_event, value)),
    appliedAt=lambda value: value is None or isinstance(value, str),
    followUp=lambda value: isinstance(value, dict),
    link=lambda value: isinstance(value, dict) and isinstance(value.get('id'), str),
    sent=lambda value: isinstance(value, list) and all(isinstance(record, dict) for record in value),
    interviews=lambda value: isinstance(value, list) and all(map(is_round, value)),
    uploaded=lambda value: isinstance(value, dict) and isinstance(value.get('file'), str),
    last=lambda value: isinstance(value, dict) and isinstance(value.get('was'), dict),
    offer=lambda value: isinstance(value, dict) and all(isinstance(part, scalar) for part in value.values()),
    **dict.fromkeys(text, lambda value: isinstance(value, str)),
    due=lambda value: value == '' or bool(plan_day(value)),
    alternates=lambda value: isinstance(value, list) and all(
        isinstance(item, dict) and all(isinstance(part, scalar) for part in item.values()) for item in value),
    **dict.fromkeys(('cities', 'locations', 'tags'),
                    lambda value: isinstance(value, list) and all(isinstance(part, scalar) for part in value)))


def validate(lead):
    """Raises ValueError unless the lead can be stored: known fields by type, anything else a value or a list of values."""
    if not isinstance(lead, dict) or 'id' not in lead:
        raise ValueError('a lead is an object with an id')
    for name, value in lead.items():
        if not schema.get(name, lambda value: isinstance(value, scalar) or schema['tags'](value))(value):
            raise ValueError(f'{name} has the wrong type')
    return lead


def zone():
    return ZoneInfo(user.current()['timezone'])


def local(now):
    return now.astimezone(zone()).date()


def week(day):
    return day - timedelta(days=day.weekday())


def day(at):
    parsed = datetime.fromisoformat(at)
    return parsed.date() if len(at) == 10 else local(parsed if parsed.tzinfo else parsed.replace(tzinfo=zone()))


def stamp(at, now):
    if at is None:
        return now.isoformat()
    if not isinstance(at, str) or not timestamp.fullmatch(at) or not 2000 <= int(at[:4]) <= now.year + 1:
        raise ValueError('at must be YYYY-MM-DD or an ISO timestamp, from 2000 on')
    parsed = datetime.fromisoformat(at)
    at = at if len(at) == 10 else (parsed if parsed.tzinfo else parsed.replace(tzinfo=zone())).isoformat()
    if day(at) > local(now):
        raise ValueError('at must not be in the future')
    return at


# the lists of a lead kept in their own tables; an empty or malformed one stays with the lead
children = dict(events='lead_events', interviews='lead_interviews', sent='lead_resumes')


def load():
    """Every lead, newest first."""
    with db.reading():
        leads = db.rows('leads', 'ORDER BY _order DESC')
        found = {name: db.lists(table, '_lead') for name, table in children.items()}
    return [lead | {name: rows[lead['id']] for name, rows in found.items() if lead['id'] in rows} for lead in leads]


def save(leads):
    """Makes the table hold exactly these leads, writing only the ones that changed."""
    with db.transaction() as connection:
        stored = {lead['id']: (order, lead) for order, lead in enumerate(reversed(load()))}
        for order, lead in enumerate(reversed(leads)):
            if stored.pop(lead['id'], None) == (order, lead):
                continue
            lists = {name: lead[name] for name in children if isinstance(lead.get(name), list) and lead[name]
                     and all(isinstance(row, dict) for row in lead[name])}
            db.put('leads', {name: value for name, value in lead.items() if name not in lists}, _order=order)
            for name, table in children.items():
                db.fill(table, lists.get(name, []), _lead=lead['id'])
        for gone in stored:
            connection.execute('DELETE FROM leads WHERE id = ?', (gone,))


def seed(lead):
    stage = lead.get('stage')
    return dict(at=None, type='saved', note='Saved before event history existed',
                **(dict(stage=stage) if stage and stage != 'Saved' else {}))


def migrated(lead):
    item = dict(lead, **({'version': int(lead['version'])} if isinstance(lead.get('version'), str) else {}))
    item.setdefault('events', [seed(lead)])
    item.setdefault('interviews', [])
    if spent(item):
        item['next'] = ''
    return validate(item)


@store.locked
def migrate():
    """Adds event history, an empty interview log and numeric versions to leads without them, and clears a spent next step. A lead that fails validation
    is left exactly as it is."""
    try:
        leads = load()
    except ValueError as error:
        print('[pipeline.migrate] skipped:', error)
        return 0
    moved = 0
    for index, lead in enumerate(leads):
        if 'events' in lead and 'interviews' in lead and not isinstance(lead.get('version'), str) and not spent(lead):
            continue
        try:
            leads[index] = migrated(lead)
            moved += 1
        except ValueError as error:
            print('[pipeline.migrate] left untouched', repr(lead.get('id')), error)
    if moved:
        save(leads)
    print('[pipeline.migrate]', moved, 'of', len(leads), 'leads migrated')
    return moved


def replay(lead):
    """State from the history in day order (undated first, ties in recorded order), so back-dated events land where
    they belong. A `saved` withdraws only what was recorded before it: backfilling an application older than the day
    the lead was saved must not be undone by that first `saved`."""
    def blank(recorded):
        return dict(stage='Saved', applications=[], open=False, sent=[], answered=False, replied=False, recorded=recorded)
    state = blank(-1)
    events = list(enumerate(lead.get('events') or [seed(lead)]))
    for recorded, event in sorted(events, key=lambda item: day(item[1]['at']) if item[1]['at'] else date.min):
        kind, when = event['type'], event['at'] and day(event['at'])
        if kind in stage_of and kind != 'saved':
            state['recorded'] = max(state['recorded'], recorded)
        if kind == 'saved':
            if recorded > state['recorded']:
                state = blank(recorded)
        elif kind == 'applied':
            if not state['open'] or state['stage'] == 'Closed':
                # an application recorded after an interview or offer opens it without moving the lead back
                state.update(open=True, sent=[], **(dict(stage='Applied', answered=False, replied=False)
                                                    if state['stage'] in ('Saved', 'Recruiter', 'Closed') else {}))
                state['applications'].append(when)
            elif state['applications'][-1] is None:
                state['applications'][-1] = when
        elif kind == 'follow_up_sent':
            if state['open'] and when:
                state['sent'].append(when)
        elif kind in ('recruiter_reply', 'inbound'):
            state.update(answered=True, replied=state['open'] and kind == 'recruiter_reply', stage='Recruiter' if state['stage'] == 'Saved' else state['stage'])
        elif kind in clearing and not (kind == 'interview' and state['stage'] == 'Offer'):
            state.update(answered=True, stage=stage_of[kind])
        state['stage'] = event.get('stage') or state['stage']
    return state


def spent(lead):
    return lead.get('stage') in ('Offer', 'Closed') and bool(starter.match(lead.get('next') or ''))


def derive(lead):
    state = replay(lead)
    lead['stage'] = state['stage']
    if spent(lead):
        lead['next'] = ''
    lead.pop('appliedAt', None)
    if dated := [applied for applied in state['applications'] if applied]:
        lead['appliedAt'] = dated[0].isoformat()
    return lead


def record(lead, kind, now, at=None, note='', stage=None, request=None, done=None):
    applications = replay(lead)['applications']
    lead.setdefault('events', [seed(lead)]).append(
        dict(at=stamp(at, now), type=kind, note=note, **(dict(stage=stage) if stage else {}),
             **(dict(request=request) if request else {}), **(dict(done=done) if done else {})))
    # snoozes and dismissals belong to one application, so only an event that starts or withdraws one clears them
    if replay(lead)['applications'] != applications:
        lead.pop('followUp', None)
    return derive(lead)


def edited(existing, item, now):
    """Field edits from POST /leads: history is server-owned and a stage change becomes an event. The fields the owner
    changes are kept in `edits`, so a linked posting never fills them again."""
    unplan(existing, item)
    if existing:
        changed = {name for name, value in item.items() if name not in (*owned, 'id', 'version', 'stage') and value != existing.get(name)}
        if changed:
            existing['edits'] = sorted({*existing.get('edits', []), *changed})
        if existing.get('link'):
            existing['link']['filled'] = [name for name in existing['link'].get('filled', []) if name not in changed]
    stage = item.get('stage')
    item = {key: value for key, value in item.items() if key not in (*owned, 'stage')}
    lead = item if existing is None else existing
    if existing is None:
        item['events'] = []
        record(item, 'saved', now)
    if stage in stages and stage != replay(lead)['stage']:
        record(lead, event_of[stage], now, stage=stage)
    return item


def spacing():
    days = importer.document('preferences', {}).get('followUpDays')
    return (days, 2 * days) if days else config['intervals']


def reminder(lead):
    state = replay(lead)
    applied = state['open'] and state['applications'][-1]
    if not applied or state['answered']:
        return None
    kept = lead.get('followUp', {})
    if kept.get('applied') != applied.isoformat():
        kept = {}
    intervals, sent = spacing(), state['sent']
    handled = len(sent) + len(kept.get('dismissed', []))
    if handled >= len(intervals):
        return None
    due = applied + timedelta(days=intervals[handled])
    if sent:
        due = max(due, sent[-1] + timedelta(days=intervals[handled] - intervals[handled - 1]))
    return dict(reminder=handled + 1, due=due, applied=applied.isoformat(),
                snoozedUntil=kept.get('snoozedUntil') if kept.get('reminder') == handled + 1 else None)


def followups(leads, now):
    today = local(now)
    result = dict(today=today.isoformat(), intervals=spacing(), due=[], upcoming=[])
    for lead in leads:
        item = reminder(lead)
        if not item:
            continue
        shown = max(item['due'], date.fromisoformat(item['snoozedUntil'] or '0001-01-01'))
        result['due' if shown <= today else 'upcoming'].append(
            dict(item, lead=lead, due=item['due'].isoformat(), daysOverdue=max(0, (today - item['due']).days)))
    for lead in leads:
        if row := planned(lead, today):
            result['due' if row['due'] <= today.isoformat() else 'upcoming'].append(row)
    for rows in (result['due'], result['upcoming']):
        rows.sort(key=lambda row: row['due'])
    return result


def defer(lead, action, now, days=None):
    item = reminder(lead)
    if not item:
        raise LookupError('no pending reminder')
    days = config['snooze_days'] if days is None else days
    if action not in ('snooze', 'dismiss') or type(days) is not int or not 1 <= days <= config['max_snooze_days']:
        raise ValueError('action must be snooze or dismiss; days 1 to %d' % config['max_snooze_days'])
    kept = lead.get('followUp', {})
    dismissed = kept.get('dismissed', []) if kept.get('applied') == item['applied'] else []
    lead['followUp'] = dict(applied=item['applied'], dismissed=dismissed + [item['reminder']]) if action == 'dismiss' else dict(
        applied=item['applied'], dismissed=dismissed, reminder=item['reminder'],
        snoozedUntil=(local(now) + timedelta(days=days)).isoformat())


def plan_day(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) and len(value) == 10 else None
    except ValueError:
        return None


def unplan(existing, item):
    """An empty or invalid `due` from POST /leads clears the follow-up date."""
    if 'due' in item and not plan_day(item['due']):
        del item['due']
        if existing:
            existing.pop('due', None)


def awaiting(lead, today):
    """The day a recruiter conversation started that still waits on the owner's reply, or None."""
    if replay(lead)['stage'] != 'Recruiter':
        return None
    since = None
    for event in sorted(lead.get('events') or [seed(lead)], key=lambda event: day(event['at']) if event['at'] else date.min):
        if event['type'] in ('recruiter_reply', 'inbound') or event.get('stage') == 'Recruiter':
            since = day(event['at']) if event['at'] else today
        elif event['type'] == 'follow_up_sent' or event.get('done'):
            since = None
    return since


def quiet(lead, today):
    """The last round held at the Interview stage while no other is scheduled, unless its follow-up is done."""
    if replay(lead)['stage'] != 'Interview':
        return None
    rounds = [row for row in lead.get('interviews') or [] if row['outcome'] != 'cancelled']
    if not rounds or any(row['at'][:10] >= today.isoformat() for row in rounds):
        return None
    last = max(rounds, key=lambda row: row['at'])
    return None if any(event.get('done') == last['id'] for event in lead.get('events') or []) else last


def planned(lead, today):
    if replay(lead)['stage'] == 'Closed':
        return None
    due, held = plan_day(lead.get('due')), None
    when = due or awaiting(lead, today)
    if not when and (held := quiet(lead, today)):
        when = date.fromisoformat(held['at'][:10]) + timedelta(days=config['interview_days'])
    if when:
        return dict(kind='planned', lead=lead, due=when.isoformat(), daysOverdue=max(0, (today - when).days), reply=not due and not held,
                    **(dict(held=held['at'][:10]) if held else {}))


def replan(lead, action, now, days=None, request=None):
    today = local(now)
    days = config['planned_snooze_days'] if days is None else days
    if action not in actions['planned'] or type(days) is not int or not 1 <= days <= config['max_snooze_days']:
        raise ValueError('action must be snooze or done; days 1 to %d' % config['max_snooze_days'])
    if not planned(lead, today):
        raise LookupError('no planned follow-up')
    dated = plan_day(lead.get('due'))
    held = quiet(lead, today) if not dated or lead.get('next') == after_interview else None
    if action == 'snooze':
        lead['due'] = (today + timedelta(days=days)).isoformat()
        if held:
            lead['next'] = after_interview
        return
    lead.pop('due', None)
    task = '' if starter.match(lead.get('next') or '') else lead.get('next')
    if task and (dated or held or awaiting(lead, today)):
        lead['next'] = ''
    if held:
        record(lead, 'follow_up_sent', now, note='Followed up on the interview', request=request, done=held['id'])
    elif awaiting(lead, today):
        if task and not re.match(r'(?:reply|respond|answer|write back)\b', task, re.I):
            record(lead, 'note', now, note='Done: ' + task, request=request, done=True)
        else:
            record(lead, 'follow_up_sent', now, note='Replied to the recruiter', request=request)


def summary(leads, now):
    monday = week(local(now))
    states = [replay(lead) for lead in leads]
    weeks = Counter()
    for lead, state in zip(leads, states):
        weeks.update({(event['type'], week(day(event['at']))) for event in lead.get('events', [])
                      if event['at'] and event['type'] in ('saved', 'interview')})
        weeks.update(('applied', week(applied)) for applied in state['applications'] if applied)
    counts = Counter(state['stage'] for state in states)
    return dict(
        total=len(leads), applied=sum(state['open'] for state in states),
        replied=sum(state['replied'] and state['stage'] == 'Applied' for state in states),
        stages={stage: counts[stage] for stage in stages},
        week=dict(start=monday.isoformat(), **{kind: weeks[kind, monday] for kind in ('saved', 'applied', 'interview')}),
        weekly=[dict(week=start.isoformat(), applied=weeks['applied', start])
                for start in (monday - timedelta(weeks=n) for n in reversed(range(config['weeks'])))],
        followUpsDue=len({row['lead']['id'] for row in followups(leads, now)['due']}))


def interview(lead, item, now):
    """Adds, edits or deletes one interview round. A round added before the lead reached Interview records an
    `interview` event tagged with the round, so the funnel counts it, and deleting the round withdraws that event."""
    rounds = lead.setdefault('interviews', [])
    action = item.get('action')
    if action not in ('add', 'edit', 'delete'):
        raise ValueError('action must be add, edit or delete')
    found = dict(id=uuid4().hex[:10]) if action == 'add' else next((row for row in rounds if row['id'] == item.get('id')), None)
    if not found:
        raise LookupError('unknown round')
    tag = 'round-' + found['id']
    if action == 'delete':
        rounds.remove(found)
        lead['events'] = [event for event in lead.get('events', []) if event.get('request') != tag]
        return derive(lead)
    defaults = dict(interviewers=[], notes='', outcome='pending')
    fields = {name: item.get(name, defaults.get(name)) for name in round_fields}
    for name, check in round_fields.items():
        if not check(fields[name]):
            raise ValueError(f'{name} is not valid')
    found.update(fields)
    rounds[:] = sorted([*rounds, found] if action == 'add' else rounds, key=lambda row: row['at'])
    if action == 'add' and replay(lead)['stage'] in ('Saved', 'Recruiter', 'Applied'):
        held = day(found['at']) <= local(now)
        record(lead, 'interview', now, found['at'][:10] if held else None,
               found['kind'].replace('_', ' ').capitalize() + (' round' if held else ' round scheduled'), request=tag)
    return lead


def find(leads, lead_id):
    return next((lead for lead in leads if lead.get('id') == unquote(lead_id)), None)


def history(lead):
    state = derive(dict(lead))
    return dict(id=lead['id'], stage=state['stage'], appliedAt=state.get('appliedAt'), events=lead.get('events') or [seed(lead)],
                reminder=(item := reminder(lead)) and dict(item, due=item['due'].isoformat()))


def get(url, now=None):
    now = now or datetime.now(timezone.utc)
    match = route.fullmatch(url)
    if url not in ('/followups', '/pipeline/summary') and not (match and match[2] == 'events'):
        return None
    try:
        leads = load()
    except ValueError as error:
        return dict(error=str(error)), 500
    if not match:
        return (followups if url == '/followups' else summary)(leads, now), 200
    lead = find(leads, match[1])
    return (history(lead), 200) if lead else (dict(error='unknown lead'), 404)


def create(leads, lead_id, item, now, posting):
    job = item.get('job', {})
    if not isinstance(job, dict):
        raise ValueError('job must be an object')
    lead = validate({key: value for key, value in {**posting(lead_id, job), 'id': lead_id}.items()
                     if key not in (*owned, 'stage', 'version', 'deleted')})
    lead['events'] = []
    record(lead, 'saved', now, request=item.get('requestId'))
    leads.insert(0, lead)
    return lead


def form(leads, lead, lead_id, item, now, posting, sent):
    """The role's application form was filled in or given a résumé: the role is saved if it wasn't, and the file is kept until the
    application is recorded with it. Returns the lead, the file to store and the one it replaces."""
    lead = lead or create(leads, lead_id, item, now, posting)
    if 'resume' not in item:
        return lead, None, []
    kept, content = sent.uploaded(item['resume'])
    dropped = [lead['uploaded']] if 'uploaded' in lead else []
    lead['uploaded'] = kept
    return lead, (f'{kept["file"]}.pdf', content), dropped


def apply(leads, lead, lead_id, item, now, posting, sent):
    """Creates the lead if needed and records the application in one write. A retry with the same requestId changes
    nothing, so an interrupted request can be resent. With `resume`, the résumé sent is kept with the lead: its PDF is
    returned as a name and content, for the caller to store in the same transaction."""
    stamp(item.get('at'), now)
    lead = lead or create(leads, lead_id, item, now, posting)
    kept, content = item.get('resume') and sent.keep(lead, item['resume'], item['requestId']) or (None, None)
    if kept:
        lead.setdefault('sent', []).append(kept)
    record(lead, 'applied', now, item.get('at'), sent.note(kept) if kept else '', request=item['requestId'])
    if not kept:
        return lead, None
    pdf = f'{kept["file"]}.pdf'
    lead['events'][-1]['resumePdf'] = pdf
    return lead, (pdf, content)


def restore(lead, event):
    """Puts back what an event from a message changed beside the history: fields, and the round it added or moved."""
    for name, value in event.get('before', {}).items():
        if value is None:
            lead.pop(name, None)
        else:
            lead[name] = value
    if row := event.get('round'):
        lead['interviews'] = sorted([*(found for found in lead.get('interviews', []) if found['id'] != row['id']), *([row['was']] if row['was'] else [])],
                                    key=lambda found: found['at'])
        if not row['was']:
            lead['events'] = [found for found in lead['events'] if found.get('request') != 'round-' + row['id']]


def undo(leads, lead, item):
    """Withdraws exactly what one apply request recorded, and deletes the lead when that request created it. The
    stored résumés it returns are deleted by the caller once the change is saved."""
    events = [event for event in lead.get('events', []) if event.get('request') == item['requestId']]
    last = lead.pop('last', {})
    if last.get('request') == item['requestId']:
        for name, value in last['was'].items():
            lead.pop(name, None) if value is None else lead.update({name: value})
    elif not events:
        raise LookupError('nothing to undo')
    dropped = [kept for kept in lead.get('sent', []) if kept['request'] == item['requestId']]
    for kept in dropped:
        lead['sent'].remove(kept)
    if events and events[0]['type'] == 'saved' and events[0] is lead['events'][0]:
        leads.remove(lead)
        return dict(id=lead['id'], deleted=True), dropped + ([lead['uploaded']] if 'uploaded' in lead else [])
    lead['events'] = [event for event in lead['events'] if event not in events]
    for event in events:
        restore(lead, event)
    return derive(lead), dropped


def withdraw(lead, item):
    """Deletes one wrong entry of the history, which everything else is derived from: with it goes the round it scheduled,
    what a message filled in with it if that still stands, and the résumé it holds, which `resume` must name as known."""
    events, at = lead.get('events', []), item.get('entry')
    if type(at) is not int or not 0 <= at < len(events) or events[at]['type'] != item.get('type'):
        raise LookupError('unknown entry')
    event = events[at]
    if len(events) == 1 or not at and event['type'] == 'saved':
        raise ValueError('the first entry stays: remove the role instead')
    request = event.get('request') or ''
    dropped = [kept for kept in lead.get('sent', []) if event['type'] == 'applied' and kept['request'] == request]
    if dropped and item.get('resume') is not True:
        raise ValueError('this entry holds the résumé you sent')
    del events[at]
    for kept in dropped:
        lead['sent'].remove(kept)
    if event['type'] == 'interview' and request.startswith('round-'):
        lead['interviews'] = [row for row in lead.get('interviews', []) if 'round-' + row['id'] != request]
    if 'after' in event and all(lead.get(name) == value for name, value in event['after'].items()):
        restore(lead, dict(before=event['before']))
    return derive(lead), dropped


@store.locked
def post(url, item, now=None, posting=lambda lead_id, job: job, sent=None):
    now = now or datetime.now(timezone.utc)
    match = route.fullmatch(url)
    try:
        leads = load()
    except ValueError as error:
        return dict(error=str(error)), 500
    lead = find(leads, match[1])
    if not lead and match[2] not in ('apply', 'form'):
        return dict(error='unknown lead'), 404
    dropped, pdf = [], None
    try:
        if not isinstance(item, dict):
            raise ValueError('body must be an object')
        if (match[2] in ('apply', 'undo') or 'requestId' in item) and not (isinstance(item.get('requestId'), str) and 0 < len(item['requestId']) <= 100):
            raise ValueError('requestId must be text')
        request = item.get('requestId')
        if match[2] != 'undo' and lead and request and request in (lead.get('last', {}).get('request'), *(event.get('request') for event in lead.get('events', []))):
            return lead, 200
        if match[2] == 'form' and lead and 'resume' not in item:
            return lead, 200
        if match[2] == 'undo' and type(item.get('version')) is not int:
            raise ValueError('version is required')
        if match[2] == 'followup' and item.get('action') not in actions.get(item.get('kind'), ()):
            raise ValueError('action must be one of ' + ', '.join(actions.get(item.get('kind'), actions[None])))
        if lead and item.get('version', lead.get('version', 0)) != lead.get('version', 0):
            raise LookupError('changed elsewhere')
        if match[2] != 'undo' and lead:
            lead.pop('last', None)
            if request and match[2] in ('event', 'followup'):
                lead['last'] = dict(request=request, was={name: lead.get(name) for name in ('due', 'next', 'followUp')})
        if match[2] == 'apply':
            lead, pdf = apply(leads, lead, unquote(match[1]), item, now, posting, sent)
        elif match[2] == 'form':
            lead, pdf, dropped = form(leads, lead, unquote(match[1]), item, now, posting, sent)
        elif match[2] == 'undo':
            lead, dropped = undo(leads, lead, item)
        elif match[2] == 'withdraw':
            lead, dropped = withdraw(lead, item)
        elif match[2] == 'interview':
            interview(lead, item, now)
        elif match[2] == 'followup':
            if item.get('kind') == 'planned':
                replan(lead, item.get('action'), now, item.get('days'), request)
            else:
                defer(lead, item.get('action'), now, item.get('days'))
        else:
            kind, note = item.get('type'), item.get('note', '')
            if kind not in types:
                raise ValueError('type must be one of ' + ', '.join(types))
            if not isinstance(note, str) or len(note) > config['note_limit']:
                raise ValueError('note must be text of at most %d characters' % config['note_limit'])
            record(lead, kind, now, item.get('at'), note.strip(), request=request)
    except LookupError as error:
        return dict(error=str(error)), 409
    except ValueError as error:
        return dict(error=str(error)), 422
    if not lead.get('deleted'):
        lead['version'] = lead.get('version', 0) + 1
    with resume.keeping(*pdf) if pdf else nullcontext():
        save(leads)
    for kept in dropped:
        sent.drop(kept)
    print('[pipeline.post]', match[2], lead['id'], item.get('type') or item.get('action'), 'stage', lead.get('stage'))
    return lead, 200


def posts(url):
    return bool((match := route.fullmatch(url)) and match[2] != 'events')
