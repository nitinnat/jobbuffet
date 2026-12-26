import base64
import re
from hashlib import sha256
from urllib.parse import unquote, urlsplit

import answers
import demo
import immigration
import importer
import kit
import pipeline
import resume
import script
import user

limit = 500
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
snapshot = ('company', 'title', 'location', 'pay', 'url', 'posted', 'description')


def clean(answers):
    if not isinstance(answers, dict) or not set(answers) <= {key for key, _ in questions}:
        raise ValueError('answers must be keyed by question')
    if not all(isinstance(text, str) and len(text) <= limit for text in answers.values()):
        raise ValueError(f'each answer is text of at most {limit} characters')
    return {key: text.strip() for key, text in answers.items() if text.strip()}


def form():
    stored = importer.document('preferences', {})
    status = immigration.resolve(stored)
    return [dict(key=key, label=label, suggested=(hint := status[suggestions[key]] if key in suggestions else ''),
                 text=stored.get('answers', {}).get(key) or hint) for key, label in questions]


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


def facts(job):
    """What the desktop app may fill in, by name: the résumé's name and contact line, the answers saved in Settings and this
    role's own. `check` marks what the user should look at: a model's draft, or a name split in two by guesswork. An answer
    suggested from the immigration status was never saved, so it is not here."""
    saved = importer.document('preferences', {}).get('answers', {})
    document = resume.read(resume.latest())['document'] if resume.versions() else dict(name='', contact=[])
    name = (user.current()['name'] or document['name']).split()
    found = dict(name=' '.join(name), first=name[0], last=' '.join(name[1:])) if name else {}
    for label, url in document['contact']:
        site = (urlsplit(url).hostname or '').removeprefix('www.')
        kind = ('email' if '@' in label else 'phone' if url.startswith('tel:') or re.fullmatch(r'\+?[\d ().-]{7,}', label) else
                'linkedin' if site == 'linkedin.com' else 'github' if site == 'github.com' else 'website' if site else
                'location' if re.fullmatch(r'[^\d@|]+, [^\d@|]+', label) else None)
        if kind:
            found.setdefault(kind, url if site else label)
    if github := user.current()['links']['github']:
        found.setdefault('github', f'https://github.com/{github}')
    filled = {key: dict(text=text, check=key in ('first', 'last') and (len(name) != 2 or script.eastern_name(found['name']))) for key, text in {**found, **saved}.items() if text}
    return filled | {kind: dict(text=text, check=not edited) for kind, (text, edited) in answers.written(job).items()}


def attachment(job):
    """The résumé tailored for the role, or the master when that can't be built."""
    for kind in ('tailored', 'master'):
        try:
            content, name, _ = built(job, dict(kind=kind))
        except (LookupError, ValueError, resume.Missing) as error:
            print('[application.attachment]', job['id'], 'no', kind, 'résumé:', type(error).__name__, error)
        else:
            return dict(kind=kind, name=name, content=base64.b64encode(content).decode())


def get(url, stored):
    if url == '/form-answers':
        return form(), 200
    if not (found := re.fullmatch(r'/application-form/([^/]+)(/resume)?', url)):
        return None
    try:
        job = stored(unquote(found[1]))
    except KeyError:
        return dict(error='not_found'), 404
    # the demo's employers are invented, so their addresses lead nowhere or to someone else
    if demo.active() or not (page := address(job)):
        return dict(error='no_form'), 404
    return (attachment(job) if found[2] else dict(url=page, company=job['company'], title=job['title'], facts=facts(job))), 200


def built(lead, choice):
    """The PDF chosen, its file name and what the record says about it: the résumé tailored for the role as the panel shows
    it, from a pinned master version when one is given; a target's own résumé; or the master as it was published."""
    kind, target, length, version = choice.get('kind', 'tailored'), choice.get('target'), choice.get('length', 'short'), choice.get('version')
    if version is None:
        version = resume.latest()
    if kind not in ('tailored', 'target', 'master') or length not in ('short', 'long') or type(version) is not int:
        raise ValueError('resume needs a kind, a length and a master version')
    if version not in resume.versions():
        raise ValueError('unknown master version')
    if kind == 'master':
        return resume.pdf(version), resume.master_pdf().name, dict(version=version, target='master', targetName='Master résumé')
    if not kit.profiles or target not in kit.profiles and (target is not None or kind == 'target'):
        raise ValueError('unknown résumé target')
    pdf, info = kit.tailor(dict(lead, target=target, length=length) if kind == 'tailored' else
                           dict(title=kit.profiles[target]['name'], target=target, length=length), version)
    if not info['gate']['passed']:
        raise ValueError('this résumé fails the checks')
    return (pdf, info['fileName'] if kind == 'tailored' else user.file_stem(target, 'one-page' if length == 'short' else 'with-projects') + '.pdf',
            {key: info[key] for key in ('version', 'target', 'targetName', 'length')} | (
                dict(pages=count) if length == 'short' and (count := kit.pages(pdf)) > 1 else {}))


def keep(lead, choice, request):
    """The record of the résumé sent and its bytes, under a name only this application has, so the drawer can hand back
    exactly what was sent. `auto` is an application recorded without looking at a résumé: the tailored one is kept when it
    can be built, and None is returned when it cannot."""
    if choice != 'auto' and not isinstance(choice, dict):
        raise ValueError('resume must be auto or an object')
    try:
        content, name, made = built(lead, {} if choice == 'auto' else choice)
    except (LookupError, ValueError, resume.Missing) as error:
        if choice != 'auto':
            raise
        print('[application.keep]', lead['id'], 'no résumé kept:', type(error).__name__, error)
        return None
    print('[application.keep]', lead['id'], 'v', made['version'], made['target'], len(content), 'bytes')
    return dict(file=sha256(f'{lead["id"]}\n{request}'.encode()).hexdigest()[:24], fileName=name, **made, request=request,
                posting={key: lead[key] for key in snapshot if lead.get(key)}), content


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
