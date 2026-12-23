import json
from hashlib import sha256
from pathlib import Path

import immigration
import kit
import pipeline
import resume
import user

preferences = Path('preferences.json')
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
    stored = json.loads(preferences.read_text()) if preferences.exists() else {}
    status = immigration.resolve(stored)
    return [dict(key=key, label=label, suggested=(hint := status[suggestions[key]] if key in suggestions else ''),
                 text=stored.get('answers', {}).get(key) or hint) for key, label in questions]


def get(url):
    return (form(), 200) if url == '/form-answers' else None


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
        raise ValueError('this résumé fails the wording gate')
    return (pdf, info['fileName'] if kind == 'tailored' else user.file_stem(target, 'one-page' if length == 'short' else 'with-projects') + '.pdf',
            {key: info[key] for key in ('version', 'target', 'targetName', 'length')})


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
    parts = [record['targetName'], dict(short='one page', long='with projects').get(record.get('length')), f'master v{record["version"]}']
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
