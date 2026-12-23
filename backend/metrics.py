import csv
import io
from datetime import timedelta
from statistics import median

import pipeline

replied = ('recruiter_reply', 'interview')
ghost_after = 21
recent_days = 30
follow_up_quiet = 7


def timeline(lead):
    return sorted((pipeline.day(event['at']), event['type']) for event in lead.get('events') or [] if event['at'])


def facts(lead, today):
    state = pipeline.replay(lead)
    applied = next((day for day in reversed(state['applications']) if day), None)
    reply = applied and next((day for day, kind in timeline(lead) if kind in replied and day >= applied), None)
    kinds = {event['type'] for event in lead.get('events') or []}
    interviewed = state['stage'] in ('Interview', 'Offer') or 'interview' in kinds or bool(lead.get('interviews'))
    reached = {event.get('stage') or pipeline.stage_of.get(event['type']) for event in lead.get('events') or []} | {state['stage']}
    reached |= {'Applied'} if any(state['applications']) else set()
    reached |= {'Interview'} if interviewed else set()
    return dict(lead=lead, state=state, applied=applied, reply=reply, interviewed=interviewed, reached=reached,
                marked=state['stage'] == 'Closed' and 'ghosted' in kinds)


def ghosted(row, today):
    state = row['state']
    return (row['applied'] is not None and state['open'] and state['stage'] == 'Applied' and not state['answered']
            and (today - row['applied']).days > ghost_after
            and not any(day >= today - timedelta(days=follow_up_quiet) for day in state['sent']))


def ratio(part, whole):
    return round(part / whole, 3) if whole else None


def tally(rows):
    applied = [row for row in rows if row['applied']]
    answered = [row for row in applied if row['reply']]
    return dict(applied=len(applied), responses=len(answered), rate=ratio(len(answered), len(applied)))


def recent(rows, today):
    since = today - timedelta(days=recent_days)
    added = [row for row in rows if (events := timeline(row['lead'])) and events[0][0] >= since]
    applied = [row for row in added if 'Applied' in row['reached']]
    interviewed = sum('Interview' in row['reached'] for row in applied)
    replied = sum(bool(row['reply'] or 'Recruiter' in row['reached']) and 'Interview' not in row['reached'] for row in applied)
    return dict(days=recent_days, added=len(added), applied=len(applied), interview=interviewed, replied=replied,
                silent=len(applied) - interviewed - replied)


def summary(leads, now):
    today = pipeline.local(now)
    rows = [facts(lead, today) for lead in leads]
    gaps = [(row['reply'] - row['applied']).days for row in rows if row['reply']]
    groups = {}
    for row in rows:
        groups.setdefault(row['lead'].get('source') or 'Unknown', []).append(row)
    base = pipeline.summary(leads, now)
    applied = [row for row in rows if row['applied']]
    return dict(
        stages=base['stages'],
        reached={stage: sum(stage in row['reached'] for row in rows) for stage in pipeline.stages},
        weekly=base['weekly'],
        **tally(rows),
        medianDaysToReply=median(gaps) if gaps else None,
        interviews=dict(reached=sum(row['interviewed'] for row in rows), rounds=sum(len(lead.get('interviews', [])) for lead in leads),
                        rate=ratio(sum(row['interviewed'] for row in applied), len(applied))),
        markedGhosted=sum(row['marked'] for row in rows),
        sources=[dict(source=source, **tally(group)) for source, group in sorted(groups.items(), key=lambda item: -len(item[1]))],
        recent=recent(rows, today),
        ghosted=[dict(id=row['lead']['id'], company=row['lead']['company'], title=row['lead']['title'],
                      applied=row['applied'].isoformat(), days=(today - row['applied']).days)
                 for row in rows if ghosted(row, today)],
    )


def write(header, rows):
    out = io.StringIO()
    csv.writer(out).writerows([header, *rows])
    return out.getvalue()


def iso(day):
    return day.isoformat() if day else ''


def applications_csv(leads, now):
    today = pipeline.local(now)
    rows = []
    for row in (facts(lead, today) for lead in leads):
        lead, events = row['lead'], timeline(row['lead'])
        saved = next((day for day, kind in events if kind == 'saved'), None)
        last_day, last_kind = events[-1] if events else (None, '')
        rows.append([lead['company'], lead['title'], lead.get('url', ''), row['state']['stage'], lead.get('source', ''), iso(saved),
                     iso(row['applied']), last_kind, iso(last_day), (today - row['applied']).days if row['applied'] else ''])
    return write(['company', 'title', 'url', 'stage', 'source', 'saved', 'applied', 'last event', 'last event date',
                  'days since applied'], rows)


def contacts_csv(companies):
    rows = [[company['name'], contact['name'], contact['relationship'], contact['status'], contact['contactedOn']]
            for company in companies for contact in company['contacts']]
    return write(['company', 'name', 'relationship', 'status', 'last contacted'], rows)
