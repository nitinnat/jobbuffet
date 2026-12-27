import base64
import json
import re
from hashlib import sha256
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import answers
import db
import demo
import immigration
import importer
import kit
import pipeline
import resume
import script
import store
import user

limit = 500
route = re.compile(r'/application-form/([^/]+)/resume')
# key and label; only the visa answers have a suggestion, from the immigration status
questions = (
    ('authorization', 'Work authorization'),
    ('sponsorship', 'Will you now or in the future require sponsorship?'),
    ('start', 'Earliest start date'),
    ('notice', 'Notice period'),
    ('location', 'Current location'),
    ('relocation', 'Willing to relocate'),
    ('salary', 'Salary expectation'),
)
suggestions = dict(authorization='authorization', sponsorship='answer')
labels = dict(name='Full name', email='Email', phone='Phone', linkedin='LinkedIn', github='GitHub', website='Website')
snapshot = ('company', 'title', 'location', 'pay', 'url', 'posted', 'description')


def clean(answers):
    if not isinstance(answers, dict) or not set(answers) <= {key for key, _ in questions}:
        raise ValueError('answers must be keyed by question')
    if not all(isinstance(text, str) and len(text) <= limit for text in answers.values()):
        raise ValueError(f'each answer is text of at most {limit} characters')
    return {key: text.strip() for key, text in answers.items() if text.strip()}


def form():
    stored = importer.document('preferences', {})
    status, saved = immigration.resolve(stored), stored.get('answers', {})
    return [dict(key=key, label=label, suggested=(hint := status[suggestions[key]] if key in suggestions else ''),
                 text=saved.get(key) or hint, saved=key in saved) for key, label in questions]


def address(job):
    """The page that holds the application form, for the systems the desktop app can fill. A Greenhouse board shown on the
    employer's own site has the same form at Greenhouse's address for embedding it."""
    parts = urlsplit(job.get('url') or '')
    path = '/'.join(parts.path.strip('/').split('/')[:2])
    if parts.hostname in ('jobs.lever.co', 'jobs.eu.lever.co'):
        return f'https://{parts.hostname}/{path}/apply'
    if parts.hostname == 'jobs.ashbyhq.com':
        return f'https://{parts.hostname}/{path}/application'
    if parts.hostname in ('boards.greenhouse.io', 'job-boards.greenhouse.io', 'job-boards.eu.greenhouse.io'):
        return job['url'].replace('http://', 'https://', 1)
    if found := re.fullmatch(r'gh-([\w-]+)-(\d+)', job['id']):
        return f'https://job-boards.greenhouse.io/embed/job_app?for={found[1]}&token={found[2]}'


def person():
    """The name and the résumé's contact line, as (what it is, its text)."""
    document = resume.read(resume.latest())['document'] if resume.versions() else dict(name='', contact=[])
    found = [('name', ' '.join((user.current()['name'] or document['name']).split()))]
    for label, url in document['contact']:
        site = (urlsplit(url).hostname or '').removeprefix('www.')
        kind = ('email' if '@' in label else 'phone' if url.startswith('tel:') or re.fullmatch(r'\+?[\d ().-]{7,}', label) else
                'linkedin' if site == 'linkedin.com' else 'github' if site == 'github.com' else 'website' if site else
                'location' if re.fullmatch(r'[^\d@|]+, [^\d@|]+', label) else None)
        if kind:
            found.append((kind, url if site else label))
    if (github := user.current()['links']['github']) and 'github' not in dict(found):
        found.append(('github', f'https://github.com/{github}'))
    return [(kind, text) for kind, text in found if text]


def facts(job):
    """What the desktop app may fill in, by name: the résumé's name and contact line, the answers saved in Settings and this
    role's own. `check` marks what the user should look at: a model's draft, or a name split in two by guesswork. An answer
    suggested from the immigration status was never saved, so it is not here."""
    saved = importer.document('preferences', {}).get('answers', {})
    found = dict(reversed(person()))  # the first of each kind
    if name := found.get('name', '').split():
        found |= dict(first=name[0], last=' '.join(name[1:]))
    filled = {key: dict(text=text, check=key in ('first', 'last') and (len(name) != 2 or script.eastern_name(found['name']))) for key, text in {**found, **saved}.items() if text}
    return filled | {kind: dict(text=text, check=not edited) for kind, (text, edited) in answers.written(job).items()}


def last(posting_id):
    """The résumé last picked or shown for a role: its target (None is the suggested one, also in place of a target that is
    gone), its length and what it held."""
    found = importer.document('resume-choices', {}).get(posting_id, {})
    return found if found.get('target') in (None, 'master', *kit.profiles) else dict(found, target=None)


@store.locked
def choose(posting_id, target, length):
    found = importer.document('resume-choices', {})
    if (found.get(posting_id, {}).get('target'), found.get(posting_id, {}).get('length')) != (target, length):
        db.put_document('resume-choices', {**found, posting_id: dict(target=target, length=length, held=None)})


@store.locked
def showed(posting_id, target, length, held):
    """Notes what the résumé shown held, unless another was picked while it was drawn."""
    found = importer.document('resume-choices', {})
    now, entry = last(posting_id), dict(target=target, length=length, held=held)
    if now != entry and (now.get('target'), now.get('length', 'short')) == (target, length):
        db.put_document('resume-choices', {**found, posting_id: entry})


def held(document):
    return sha256(json.dumps(document, sort_keys=True).encode()).hexdigest()


def panel(item):
    """What the tailoring panel asked to see, as the choice for the role; without a target or a length, the last one."""
    if 'target' in item or 'length' in item:
        choose(item['id'], item.get('target'), item.get('length') or 'short')
        return item
    found = last(item['id'])
    return dict(item, target=found.get('target') if found.get('target') in kit.profiles else None, length=found.get('length', 'short'))


def offer(job, seen=False):
    """The résumé to send with a role: the last one picked or shown for it, else the suggested one. `changed` when it no longer
    holds what was shown then, and `problem` when it can't be built. `seen` is asked for by whoever shows it."""
    if not resume.versions():
        return None
    found = last(job['id'])
    try:
        content, name, made, holds = built(job, {} if kit.profiles else dict(kind='master'))
    except (LookupError, ValueError) as error:
        print('[application.offer]', job['id'], found, type(error).__name__, error)
        target = found.get('target') or kit.target_for(job['title'].lower())[0]
        return dict(target=target, targetName=kit.profiles.get(target, {}).get('name', ''), length=found.get('length', 'short'), problem=str(error))
    if seen:
        showed(job['id'], found.get('target'), found.get('length', 'short'), holds)
        return dict(made, held=holds, pages=resume.page_images(content))
    return dict(made, name=name, held=holds, changed=found.get('held', holds) != holds, content=base64.b64encode(content).decode())


def get(url, stored):
    if url == '/form-answers':
        return form(), 200
    if url == '/form-answers/person':
        return [dict(label=labels[kind], text=text) for kind, text in person() if kind in labels], 200
    if not (found := re.fullmatch(r'/application-form/([^/]+)(/resume)?', url)):
        return None
    try:
        job = stored(unquote(found[1]))
    except KeyError:
        return dict(error='not_found'), 404
    # the demo's employers are invented, so their addresses lead nowhere or to someone else
    if demo.active() or not (page := address(job)):
        return dict(error='no_form'), 404
    return (offer(job) if found[2] else dict(url=page, company=job['company'], title=job['title'], facts=facts(job))), 200


def post(url, item, stored):
    """Shows the résumé to send, after picking another target or length when the request names one."""
    if not (isinstance(item.get('target'), (str, type(None))) and item.get('length', 'short') in ('short', 'long')):
        raise ValueError('a résumé needs a target and a length')
    try:
        job = stored(unquote(route.fullmatch(url)[1]))
    except KeyError:
        return dict(error='not_found'), 404
    if 'target' in item or 'length' in item:
        choose(job['id'], item.get('target'), item.get('length', 'short'))
    return offer(job, seen=True), 200


def built(lead, choice):
    """The PDF chosen, its file name, what the record says about it and what it holds: the file uploaded to the role's form;
    the résumé tailored for the role as the panel shows it, from a pinned master version when one is given, and the last one
    picked for the role when no target is; a target's own résumé; or the master as it was published."""
    if choice.get('kind') == 'uploaded':
        if not (sent := lead.get('uploaded')):
            raise ValueError('no résumé was uploaded')
        return resume.stored(f'{sent["file"]}.pdf'), sent['fileName'], {key: value for key, value in sent.items() if key not in ('file', 'fileName')}, None
    if choice.get('kind', 'tailored') == 'tailored' and not choice.get('target') and (found := last(lead['id'])):
        choice = dict(choice, length=choice.get('length', found['length']), **dict(kind='master') if found['target'] == 'master' else dict(target=found['target']))
    kind, target, length, version = choice.get('kind', 'tailored'), choice.get('target'), choice.get('length', 'short'), choice.get('version')
    if version is None:
        version = resume.latest()
    if kind not in ('tailored', 'target', 'master') or length not in ('short', 'long') or type(version) is not int:
        raise ValueError('resume needs a kind, a length and a master version')
    if version not in resume.versions():
        raise ValueError('unknown master version')
    if kind == 'master':
        return resume.pdf(version), resume.master_pdf().name, dict(version=version, target='master', targetName='Master résumé'), held(resume.read(version)['document'])
    if not kit.profiles or not kit.usable(target, lead.get('id') if kind == 'tailored' else None) and (target is not None or kind == 'target'):
        raise ValueError('unknown résumé target')
    pdf, info = kit.tailor(dict(lead, target=target, length=length) if kind == 'tailored' else
                           dict(title=kit.profiles[target]['name'], target=target, length=length), version)
    if not info['gate']['passed']:
        raise ValueError('this résumé fails the checks')
    return (pdf, info['fileName'] if kind == 'tailored' else user.file_stem(target, 'one-page' if length == 'short' else 'with-projects') + '.pdf',
            {key: info[key] for key in ('version', 'target', 'targetName', 'length')} | (
                dict(pages=count) if length == 'short' and (count := kit.pages(pdf)) > 1 else {}), held(info['document']))


def keep(lead, choice, request):
    """The record of the résumé sent and its bytes, under a name only this application has, so the drawer can hand back
    exactly what was sent. `auto` is an application recorded without choosing a résumé: the one uploaded to its form is kept,
    else the tailored one when it can be built, and None is returned when it cannot."""
    if choice != 'auto' and not isinstance(choice, dict):
        raise ValueError('resume must be auto or an object')
    try:
        content, name, made, _ = built(lead, (dict(kind='uploaded') if lead.get('uploaded') else {}) if choice == 'auto' else choice)
    except (LookupError, ValueError, resume.Missing) as error:
        if choice != 'auto':
            raise
        print('[application.keep]', lead['id'], 'no résumé kept:', type(error).__name__, error)
        return None
    print('[application.keep]', lead['id'], 'v', made['version'], made['target'], len(content), 'bytes')
    return dict(file=sha256(f'{lead["id"]}\n{request}'.encode()).hexdigest()[:24], fileName=name, **made, request=request,
                posting={key: lead[key] for key in snapshot if lead.get(key)}), content


def uploaded(item):
    """The record of a résumé just uploaded to the role's form, and the file itself."""
    fields = dict(fileName=str, version=int, target=str, targetName=str, content=str)
    if not isinstance(item, dict) or not all(type(item.get(name)) is kind for name, kind in fields.items()):
        raise ValueError('resume must name the file and hold it')
    content = base64.b64decode(item['content'], validate=True)
    if not content.startswith(b'%PDF'):
        raise ValueError('resume must be a PDF')
    kept = {name: item[name] for name in ('fileName', 'version', 'target', 'targetName', 'length', 'pages') if name in item}
    return dict(kept, file=uuid4().hex[:24]), content


def note(record):
    parts = [record['targetName'], dict(short=resume.counts[record.get('pages', 1)], long='with projects').get(record.get('length')), f'master v{record["version"]}']
    return 'Résumé: ' + ', '.join(filter(None, parts))


def drop(record):
    resume.discard(f'{record["file"]}.pdf')


def pdf(url):
    """The stored copy for /applications/<file>.pdf, with the name it was downloaded under."""
    if not (url.startswith('/applications/') and url.endswith('.pdf')):
        return None
    name = url.removeprefix('/applications/').removesuffix('.pdf')
    record = next((record for lead in pipeline.load() for record in lead.get('sent', []) if record['file'] == name), None)
    return record and (resume.stored(f'{name}.pdf'), record['fileName'])
