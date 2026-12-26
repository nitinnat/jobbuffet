import json
import re
from datetime import datetime, timezone
from hashlib import sha1
from urllib.parse import unquote
from uuid import uuid4

import companies
import db
import drafts
import immigration
import kit
import paths
import pipeline
import quality
import resume
import score
import scored
import sponsors
import store

bank = json.loads(paths.config('prep-prompts.json').read_text())
themes = {theme['key']: theme for theme in bank['themes']}
fields = ('situation', 'task', 'action', 'result', 'numbers', 'followUps')
limit = 4000
order = ('Interview', 'Recruiter', 'Offer', 'Applied', 'Saved')
ratings = ('confident', 'work')
route = re.compile(r'/prep/(stories|roles|practice|drafts|likely)/([^/?]+)')
# a callable(story, notes) that returns suggested STAR fields; tests swap it
drafter = drafts.outline
tables = dict(stories='prep_stories', companies='prep_companies', practice='prep_practice')


def hits(text):
    """How many of each theme's keywords a text names."""
    low = text.lower()
    found = {key: sum(bool(re.search(r'(?<![a-z])' + re.escape(word), low)) for word in theme['keywords']) for key, theme in themes.items()}
    return {key: count for key, count in found.items() if count}


def bullets(doc):
    """The master résumé's experience bullets, each with the employer and role it sits under."""
    employer, where, rows = '', '', []
    for block in next((s['blocks'] for s in doc['sections'] if s['title'] == 'EXPERIENCE'), []):
        text = quality.plain(block['text'])
        if block.get('bullet'):
            rows.append(dict(id=sha1(text.encode()).hexdigest()[:10], bullet=text, where=where, source='resume'))
        elif block['kind'] == 'line':
            employer = text
        elif block['kind'] == 'role':
            where = ' · '.join(filter(None, [text.replace('  /  ', ', ') if '/' in text or not employer else f'{employer}, {text}', block.get('date')]))
    return rows


def stories(saved, doc):
    """A card per master bullet, then the owner's own stories and any whose bullet has left the master. Only themes
    the owner chose are tags; themes guessed from the wording are suggestions until accepted or dismissed. An unwritten
    card names the retired story its bullet was reworded from, when one shares most of its words."""
    rows = bullets(doc)
    known = {row['id'] for row in rows}
    rows += [dict(id=key, bullet=story.get('bullet', ''), where='', source='own' if key.startswith('own-') else 'retired')
             for key, story in saved.items() if key not in known]
    for row in rows:
        story = saved.get(row['id'], {})
        tags = story.get('tags', [])
        row.update({field: story.get(field, '') for field in fields}, tags=tags, dismissed=story.get('dismissed', []),
                   suggestions=[key for key in hits(row['bullet']) if key not in tags + story.get('dismissed', [])],
                   version=story.get('version', 0), updated=story.get('updated'),
                   figures=sorted(set(re.findall(r'(?<![A-Za-z\d])(?:\d[\d,.]*\d|\d)[KMB%x]?', row['bullet'])), key=row['bullet'].index))
        row['ready'] = all(row[field].strip() for field in ('situation', 'action', 'result'))
    retired = [row for row in rows if row['source'] == 'retired']
    for row in rows:
        words = kit.terms(row['bullet'])
        row['reworded'] = next((old['id'] for old in retired if row['source'] == 'resume' and not row['version']
                                and 2 * len(words & kit.terms(old['bullet'])) > len(words | kit.terms(old['bullet']))), None)
    return rows


def prompts(rows, practice):
    """The question bank with the stories that answer each prompt. A prompt with no tags needs no story. A story
    counts only through themes the owner chose; one that matches by a guessed theme makes the prompt `suggested`."""
    found, sponsored = [], immigration.current()['sponsored']
    for prompt in bank['prompts']:
        if prompt['id'] == 'q-sponsorship' and not sponsored:
            continue
        linked = [row for row in rows if set(row['tags']) & set(prompt['tags'])]
        guessed = [row['id'] for row in rows if row not in linked and set(row['suggestions']) & set(prompt['tags'])]
        status = (None if not prompt['tags'] else 'ready' if any(row['ready'] for row in linked)
                  else 'linked' if linked else 'suggested' if guessed else 'uncovered')
        found.append(prompt | dict(stories=[row['id'] for row in linked], suggested=guessed, status=status,
                                   practice=practice.get(prompt['id'])))
    return found


def jobs():
    return scored.openings()['jobs']


def load():
    with db.reading():
        return {name: db.keyed(table) for name, table in tables.items()}


def master():
    """The latest résumé version and its document; a clean clone has neither yet."""
    numbers = resume.versions()
    return (numbers[0], resume.read(numbers[0])['document']) if numbers else (None, dict(headline='', summary='', sections=[]))


def roles(now=None):
    now = now or datetime.now(timezone.utc)
    found = scored.current(now)
    queue = score.pick(found['queue'], found['feed']['jobs'], now)['jobs']
    active = sorted((lead for lead in found['leads'] if lead.get('stage') in order), key=lambda lead: order.index(lead['stage']))
    return [dict(id=row['id'], company=row['company'], title=row['title'], stage=stage or row['stage'])
            for rows, stage in ((active, None), (queue, 'Today')) for row in rows]


def overview(now=None):
    saved = load()
    latest, doc = master()
    rows = stories(saved.get('stories', {}), doc)
    return dict(master=latest, llm=drafts.ready(), themes=bank['themes'], checklist=bank['checklist'], visa=immigration.current()['point'],
                stories=rows, prompts=prompts(rows, saved.get('practice', {})), roles=roles(now))


def posting(job_id):
    leads = pipeline.load()
    rows = [row for row in jobs() + leads if row['id'] == job_id]
    if not rows:
        return None
    return sponsors.attach([{key: value for row in rows for key, value in row.items()}
                            | dict(stage=rows[-1]['stage'] if rows[-1] in leads else 'Today')])[0]


def role(job):
    """What the app knows about one posting: requirement coverage against the master, the stories behind the
    evidence, the sponsor record and the level, with the owner's notes and checklist for that company."""
    doc = master()[1]
    text = job.get('description') or ''
    coverage = kit.coverage(text, doc, job.get('descriptionCut', 5990 <= len(text) <= 6000))
    by_bullet = {row['bullet']: row['id'] for row in bullets(doc)}
    for item in coverage['items']:
        item['story'] = by_bullet.get(item['evidence'])
    # before setup there are no résumé targets
    target = kit.profiles.get(kit.target_for(job['title'])[0], dict(name=None, question=None))
    # the bank prompts whose themes the posting's own wording names most
    named = hits(job['title'] + ' ' + (' '.join(item['text'] for item in coverage['items']) or text))
    expect = sorted((prompt for prompt in bank['prompts'] if any(tag in named for tag in prompt['tags'])),
                    key=lambda prompt: -sum(named.get(tag, 0) for tag in prompt['tags']) / len(prompt['tags']))[:3]
    saved = load().get('companies', {}).get(companies.keys()(job['company']), {})
    return dict({key: job.get(key) for key in ('id', 'company', 'title', 'location', 'pay', 'url', 'stage', 'sponsor', 'visaText', 'visa')},
                level=score.seniority(job)[1], coverage=coverage, target=target['name'], opener=target['question'],
                expect=[prompt['id'] for prompt in expect],
                notes=saved.get('notes', ''), checklist=saved.get('checklist', {}), version=saved.get('version', 0),
                text=bool(job.get('description')), likely=drafts.ready() and job.get('description') and drafts.cached(job, bank['themes']) or None)


def get(url):
    if url == '/prep':
        return overview(), 200
    match = route.fullmatch(url)
    if match and match[1] in ('drafts', 'likely'):
        return drafts.work.get((match[1], unquote(match[2])), dict(state='idle')), 200
    if not match or match[1] != 'roles':
        return None
    job = posting(unquote(match[2]))
    return (role(job), 200) if job else (dict(error='unknown role'), 404)


def text(item, field, most=limit):
    value = item.get(field)
    if not isinstance(value, str) or len(value) > most:
        raise ValueError(f'{field} must be text of at most {most} characters')
    return value.strip()


def edit_story(saved, key, item, doc):
    rows = saved.setdefault('stories', {})
    master = {row['id']: row['bullet'] for row in bullets(doc)}
    if key == 'new':
        key, item = f'own-{uuid4().hex[:10]}', item | dict(bullet=text(item, 'bullet', 400))
        if not item['bullet']:
            raise ValueError('a story of your own needs a title')
    elif key not in master and key not in rows:
        raise KeyError(key)
    current = rows.get(key, {})
    if item.get('version', 0) != current.get('version', 0):
        raise LookupError('changed elsewhere')
    if item.get('deleted'):
        if key in master:
            raise ValueError('a story from the master résumé cannot be removed')
        del rows[key]
        return key, None
    if 'moveFrom' in item:
        if not isinstance(item['moveFrom'], str) or item['moveFrom'] not in rows or item['moveFrom'] in master or item['moveFrom'].startswith('own-') or current:
            raise ValueError('an outline moves from a retired story to an unwritten one')
        current = {field: value for field, value in rows.pop(item['moveFrom']).items() if field not in ('bullet', 'version')}
    changes = {field: text(item, field) for field in fields if field in item}
    for field in ('tags', 'dismissed'):
        if field in item:
            if not isinstance(item[field], list) or not all(isinstance(tag, str) and tag in themes for tag in item[field]):
                raise ValueError(field + ' must be theme keys')
            changes[field] = list(dict.fromkeys(item[field]))
    # the bullet is kept with the story so the outline survives a master that rewords or drops it
    rows[key] = current | changes | dict(bullet=master.get(key) or current.get('bullet') or item['bullet'],
                                         version=current.get('version', 0) + 1)
    return key, rows[key]


def edit_company(saved, key, item):
    job = posting(key)
    if not job:
        raise KeyError(key)
    rows = saved.setdefault('companies', {})
    company = companies.keys()(job['company'])
    current = rows.get(company, {})
    if item.get('version', 0) != current.get('version', 0):
        raise LookupError('changed elsewhere')
    changes = dict(notes=text(item, 'notes', 2 * limit)) if 'notes' in item else {}
    if 'checklist' in item:
        done = item['checklist']
        if not isinstance(done, dict) or not set(done) <= {row['key'] for row in bank['checklist']} or not all(isinstance(v, bool) for v in done.values()):
            raise ValueError('checklist must map its keys to true or false')
        changes['checklist'] = current.get('checklist', {}) | done
    rows[company] = current | changes | dict(version=current.get('version', 0) + 1)
    return company, rows[company]


def rate(saved, key, item):
    if key not in {prompt['id'] for prompt in bank['prompts']}:
        raise KeyError(key)
    if item.get('rating') not in ratings:
        raise ValueError('rating must be one of ' + ', '.join(ratings))
    rows = saved.setdefault('practice', {})
    rows[key] = dict(rating=item['rating'], count=rows.get(key, {}).get('count', 0) + 1)
    return key, rows[key]


def draft(kind, key):
    """Starts a model call in the background; the client polls GET on the same path. Only the story's résumé line and
    the owner's saved notes, or the stored posting, go to the provider."""
    if not drafts.ready():
        return dict(error='AI drafts are off. Turn them on in Settings.'), 503
    if kind == 'likely':
        job = posting(key)
        if not job:
            return dict(error='unknown role'), 404
        if not job.get('description'):
            return dict(error='no posting text is saved for this role'), 422
        return drafts.start((kind, key), lambda: drafts.likely(job, bank['themes'])), 202
    story = next((row for row in stories(load().get('stories', {}), master()[1]) if row['id'] == key), None)
    if not story:
        return dict(error='unknown story'), 404
    notes = {field: story[field] for field in fields if story[field].strip()}
    return drafts.start((kind, key), lambda: drafter(story, notes)), 202


@store.locked
def post(url, item, now=None):
    now = now or datetime.now(timezone.utc)
    kind, key = route.fullmatch(url).groups()
    key = unquote(key)
    if kind in ('drafts', 'likely'):
        return draft(kind, key)
    saved = load()
    before = {name: dict(rows) for name, rows in saved.items()}
    try:
        if not isinstance(item, dict):
            raise ValueError('body must be an object')
        if kind == 'stories':
            key, value = edit_story(saved, key, item, master()[1])
        else:
            key, value = edit_company(saved, key, item) if kind == 'roles' else rate(saved, key, item)
    except KeyError:
        return dict(error='unknown ' + dict(stories='story', roles='role', practice='prompt')[kind]), 404
    except LookupError as error:
        return dict(error=str(error)), 409
    except ValueError as error:
        return dict(error=str(error)), 422
    if value:
        value['updated'] = now.isoformat()
    with db.transaction() as connection:
        for name, table in tables.items():
            for gone in before[name].keys() - saved[name].keys():
                connection.execute(f'DELETE FROM {table} WHERE _id = ?', (gone,))
            for row_key, row in saved[name].items():
                if before[name].get(row_key) != row:
                    db.put(table, row, _id=row_key)
    print('[prep.post]', kind, key, 'version', (value or {}).get('version'), 'deleted' if value is None else '')
    return dict(value or {}, id=key), 200
