import json
from hashlib import sha256
from pathlib import Path

import immigration
import kit
import pipeline
import resume

folder = Path('applications')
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


def keep(lead, choice, request):
    """Builds the résumé the panel showed, from the same posting, target, length and master version, and stores the
    bytes under a name only this application has, so the drawer can hand back exactly what was sent."""
    if not (isinstance(choice, dict) and type(choice.get('version')) is int and choice.get('target') in kit.profiles
            and choice.get('length') in ('short', 'long')):
        raise ValueError('resume needs a master version, a target and a length')
    if choice['version'] not in resume.versions():
        raise ValueError('unknown master version')
    pdf, info = kit.tailor({**lead, 'target': choice['target'], 'length': choice['length']}, choice['version'])
    if not info['gate']['passed']:
        raise ValueError('this résumé fails the wording gate')
    name = sha256(f'{lead["id"]}\n{request}'.encode()).hexdigest()[:24]
    folder.mkdir(exist_ok=True)
    resume.save_file(folder / f'{name}.pdf', pdf)
    print('[application.keep]', lead['id'], 'v', info['version'], info['target'], info['length'], len(pdf), 'bytes')
    return dict(file=name, fileName=info['fileName'], version=info['version'], target=info['target'],
                targetName=info['targetName'], length=info['length'], request=request,
                posting={key: lead[key] for key in snapshot if lead.get(key)})


def note(record):
    return f'Résumé: {record["targetName"]}, {"one page" if record["length"] == "short" else "with projects"}, master v{record["version"]}'


def drop(record):
    (folder / f'{record["file"]}.pdf').unlink(missing_ok=True)


def pdf(url):
    """The stored copy for /applications/<file>.pdf, with the name it was downloaded under."""
    if not (url.startswith('/applications/') and url.endswith('.pdf')):
        return None
    name = url.removeprefix('/applications/').removesuffix('.pdf')
    record = next((record for lead in pipeline.load() for record in lead.get('sent', []) if record['file'] == name), None)
    if not record or not (folder / f'{name}.pdf').exists():
        return None
    return (folder / f'{name}.pdf').read_bytes(), record['fileName']
