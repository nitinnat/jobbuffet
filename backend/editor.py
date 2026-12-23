import json
import re
from urllib.parse import parse_qs, urlsplit

import claims
import kit
import layers
import llm
import paths
import quality
import resume
import store

route = re.compile(r'/document/(draft|edit|copy|copy/draft)')
instruction_limit = 500
shapes = {'draft': dict(document=dict), 'edit': dict(document=dict, instruction=str), 'copy/draft': dict(document=dict)}
saves = (('base', 'restore'), ('base', 'reset'), ('base', 'label', 'document'))
fields = dict(base=int, restore=int, reset=bool, label=str, document=dict, requestId=(str, type(None)))
pair = re.compile(r'<([bi])>[^<>]*</\1>')
tag = re.compile(r'</?[bi]>')
word = re.compile(r"[A-Za-z][A-Za-z0-9+#.&']*[A-Za-z0-9+#]|[A-Za-z]")
verb = re.compile(r'[A-Z][a-z]+ed')
glue = {'and', 'or', 'of', 'the', 'a', 'an', 'in', 'for', 'at', 'to', 'on', 'with'}
# lines whose facts are their own: a title, a date or an employer can only be reworded from what that line already says
own = {'role', 'date', 'employer', 'headline', 'contact'}
employers = [name for row in json.loads(paths.config('sponsors.json').read_text()) for name in (row['name'], *row['aliases'])]
employers += [source['name'] for source in json.loads(paths.config('sources.json').read_text()) if source.get('name')]
schema = dict(
    type='object',
    properties=dict(
        changes=dict(type='array', items=dict(
            type='object', properties=dict(line=dict(type='string'), text=dict(type='string')),
            required=['line', 'text'], additionalProperties=False)),
        note=dict(type='string'),
    ),
    required=['changes', 'note'],
    additionalProperties=False,
)
system = """You edit one person's résumé at their request. You receive the résumé as numbered lines (id, kind, text) and \
the owner's instruction. Return only the lines the instruction asks you to change, each with its id and its full new \
text, and a one-sentence note on what you changed.

Rules:
- Change only what the instruction asks for. Leave every other line out of your answer.
- Never add a number, employer, job title, date, school, degree or technology that is not already in the résumé or the \
instruction. Rewording is allowed; new facts are not. If the instruction needs a fact you do not have, change nothing \
and say so in the note.
- Keep the <b>...</b> bold markup where it marks the same claim. Use no other markup.
- Bullets start with a past-tense verb, state what was built or changed and the result, and stay under 240 characters.
- No filler: no "seamless", "leverage", "utilize", "robust", "cutting-edge", "passionate", "spearheaded", "responsible \
for", "worked on", "helped", "various", "etc." and no team sizes.
- Keep one line per id. Do not merge, split, add or delete lines."""


def lines(doc):
    yield 'headline', 'headline', doc['headline']
    for i, (label, _) in enumerate(doc['contact']):
        yield f'contact.{i}', 'contact', label
    yield 'summary', 'summary', doc['summary']
    for s, section in enumerate(doc['sections']):
        for b, block in enumerate(section['blocks']):
            kind = 'bullet' if block['bullet'] else {'role': 'role', 'line': 'employer'}.get(block['kind'], 'line')
            yield f'{s}.{b}', f'{section["title"].lower()} {kind}', block['text']
            if block['kind'] == 'role':
                yield f'{s}.{b}.date', 'date', block['date']


def markup(text):
    while pair.search(text):
        text = pair.sub('', text)
    return ['A bold tag is not closed'] if tag.search(text) else []


def links(doc):
    """A contact label whose address or number no longer matches its mailto: or tel: link."""
    for i, (label, url) in enumerate(doc['contact']):
        email = re.search(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', label)
        digits, dialled = re.sub(r'\D', '', label), re.sub(r'\D', '', url)
        if (url.startswith('mailto:') and email and email.group(0).lower() != url[7:].split('?')[0].lower()
                or url.startswith('tel:') and len(digits) >= 7 and not (digits.endswith(dialled) or dialled.endswith(digits))):
            yield dict(at=f'contact.{i}.url', text='The link still points to the old value. Edit the link too.')


def draft(item):
    doc = resume.clean(item.get('document'))
    broken = [dict(at=at, text=problem) for at, _, text in [('name', 'name', doc['name']), *lines(doc)] for problem in markup(text)]
    problems = resume.problems(doc)
    result = dict(latest=max(resume.versions(), default=None), image=None, room=None, problem=None,
                  violations=quality.located(doc) + problems + broken + list(links(doc)))
    if broken or any(problem['at'].endswith('.url') for problem in problems):
        return result
    try:
        content, room = resume.draw(doc)
    except ValueError as error:
        return dict(result, problem=str(error))
    return dict(result, image=resume.page_images(content)[0], room=round(room))


def invented(text, kind, before, resume_text, instruction):
    """What a proposed line states that the résumé and the instruction do not. A title, date, employer, headline or contact
    line may only reuse its own words; a bullet, the summary or a skills row keeps its own numbers and may only name what
    the résumé or the instruction names, through the shared claims gate. A bullet may open with an -ed verb it did not
    use before, and catalogued employers count in any case."""
    plain, before = quality.plain(text), quality.plain(before)
    if kind.split()[-1] in own:
        mine = {term.lower() for term in word.findall(f'{before} {instruction}')} | set(claims.figure.findall(f'{before} {instruction}'))
        line = [term for term in [*word.findall(plain), *claims.figure.findall(plain)] if term.lower() not in mine | glue]
    else:
        quantity = lambda found: claims.figure.fullmatch(found) or claims.spelled.fullmatch(found)
        stated = set(quality.number.findall(f'{before} {instruction}'))
        line = [found for found in quality.number.findall(plain) if found not in stated]
        line += [found for found in claims.unsupported(plain, [before, instruction]) if quantity(found)]
    openers = {sentence.split()[0] for sentence in re.split(r'(?<=[.!?;:])\s+', plain) if sentence.split()}
    sources = f'{quality.plain(resume_text)}\n{instruction}'
    named = [found for found in claims.unsupported(plain, [sources]) if not claims.figure.fullmatch(found)
             and not claims.spelled.fullmatch(found) and not (found in openers and verb.fullmatch(found))]
    named += [name for name in employers if kit.says(name, plain.lower()) and not kit.says(name, sources.lower())]
    return ([f'Adds "{term}", which is not in this line or your instruction' for term in dict.fromkeys(line)]
            + [f'Adds "{term}", which is not in the résumé or your instruction'
               for term in dict.fromkeys(named) if term.lower() not in {t.lower() for t in line}])


def review(doc, changes, instruction):
    current = {at: (kind, text) for at, kind, text in lines(doc)}
    resume_text = '\n'.join(text for _, text in current.values())
    reviewed = {}
    for change in changes:
        at, after = change['line'], ' '.join(change['text'].split())
        if at not in current or after == current[at][1]:
            continue
        kind, before = current[at]
        bullet = kind.endswith('bullet')
        issues = invented(after, kind, before, resume_text, instruction) + quality.wording(after, bullet) + markup(after)
        if not after:
            issues.append('Empties the line')
        if len(after) > resume.limits['date' if kind == 'date' else 'text']:
            issues.append('Too long for this line')
        reviewed[at] = dict(line=at, kind=kind, before=before, after=after, issues=issues)
    return list(reviewed.values())


def edit(item):
    doc = resume.clean(item.get('document'))
    instruction = item.get('instruction')
    if not isinstance(instruction, str) or not 0 < len(instruction.strip()) <= instruction_limit:
        raise ValueError('instruction')
    listing = '\n'.join(f'{at}\t{kind}\t{text}' for at, kind, text in lines(doc))
    target = item.get('lines')
    scope = f'\n\nChange only these lines: {", ".join(target)}' if target else ''
    user = f'Résumé lines:\n{listing}{scope}\n\nInstruction:\n{instruction.strip()}'
    try:
        found = llm.ask(system, user, schema, 'resume-edit')
    except llm.Unavailable as error:
        refused = bool(error.failures) and all(reason == llm.not_allowed for _, reason in error.failures)
        return dict(reason=str(error), allowed=not refused), 503
    except llm.Rejected as error:
        return dict(reason=f'The provider answered but the reply could not be used ({error}).'), 502
    changes = [change for change in review(doc, found['data']['changes'], instruction) if not target or change['line'] in target]
    print('[editor] edit', len(instruction), 'chars', len(found['data']['changes']), 'proposed', len(changes), 'changed',
          sum(1 for change in changes if change['issues']), 'withheld', found['provider'])
    return dict(changes=changes, note=found['data']['note'], model=found['model']), 200


def copy(target, posting, stored):
    """The job a target or a posting copy is generated for, and where its edits are kept. A posting copy is made for one
    target."""
    if target not in kit.profiles or not isinstance(posting, (str, type(None))):
        raise ValueError('copy')
    try:
        job = stored(posting) if posting else dict(title=kit.profiles[target]['name'])
    except KeyError:
        raise ValueError('posting') from None
    return dict(job, target=target), layers.folder(target, posting)


def page(doc):
    content, room = resume.draw(doc)
    return resume.page_images(content)[0], round(room)


def copies(stored):
    """The latest version of each posting's own copy, newest first, with the role it was made for."""
    found = []
    for path in (resume.folder / 'postings').glob('*'):
        if entry := layers.latest(path):
            try:
                job = stored(entry['posting'])
            except KeyError:
                job = {}
            found.append(dict(posting=entry['posting'], target=entry['target'], number=entry['number'], label=entry['label'],
                              created=entry['created'], company=job.get('company'), title=job.get('title')))
    return sorted(found, key=lambda entry: entry['created'], reverse=True)


@store.locked
def align(target):
    """A new version of a target's edits that puts the master's own wording back into each line citing what the master
    does not say: the master's headline or summary, the generated text of a line the target reworded, and no line the
    target added. None when nothing cites anything new, or the result would still fail or overflow the page."""
    job, folder = copy(target, None, None)
    doc, made = kit.compose(job)
    found = quality.facts(doc, made['sources'])
    if not found:
        return None
    master = resume.read(made['info']['version'])['document']
    generated = {block['key']: block for section in made['edits']['base']['sections'] for block in section['blocks']}
    dropped = set()
    for at in {fact['at'] for fact in found}:
        if '.' not in at:
            doc[at] = master[at]
            continue
        s, b = map(int, at.split('.')[:2])
        block = doc['sections'][s]['blocks'][b]
        if was := generated.get(block['key']):
            block.update(text=was['text'], date=was['date'])
        else:
            dropped.add(id(block))
    for section in doc['sections']:
        section['blocks'] = [block for block in section['blocks'] if id(block) not in dropped]
    layer = kit.compose(job, edited=resume.clean(doc))[1]['edits']['layer']
    doc, made = kit.compose(job, layer=layer)
    if quality.check(doc, made['sources']) or page(doc)[1] < 0:
        return None
    entry = layers.record(folder, layer=layer, label=f'Matched master v{made["info"]["version"]}', master=made['info']['version'],
                          target=target, posting=None, requestId=None)
    print('[editor] aligned', target, 'v', entry['number'], len(found), 'lines')
    return entry


def get(path, stored):
    url = urlsplit(path)
    if url.path == '/document/copies':
        return copies(stored), 200
    if url.path == '/document/impact':
        try:
            version = int(parse_qs(url.query)['version'][0])
            return kit.impact(version), 200
        except (KeyError, ValueError, FileNotFoundError):
            return dict(reason='No such version.'), 404
    if url.path != '/document/copy':
        return None
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    try:
        job, folder = copy(query.get('target'), query.get('posting'), stored)
        number = int(query.get('version', 0))
        doc, made = kit.compose(job, layer=layers.read(folder, number)['layer'] if number else None)
    except (ValueError, FileNotFoundError):
        return dict(reason='No such résumé or version.'), 404
    entry = made['edits']['entry']
    history = [{key: value for key, value in layers.read(folder, n).items() if key != 'layer'} for n in layers.versions(folder)]
    found = dict(name=made['info']['targetName'], target=job['target'], number=entry['number'] if entry else 0,
                 master=made['info']['version'], document=doc, generated=made['edits']['base'],
                 conflicts=made['edits']['conflicts'], history=history)
    return (dict(found, image=page(doc)[0]) if number else found), 200


@store.locked
def save(item, stored):
    """A new version of a target's or a posting copy's edits: the owner's document as a layer over what it is generated
    from, a restored layer or none (reset). Edits pass the same gate and one-page check as a tailored résumé."""
    job, folder = copy(item.pop('target', None), item.pop('posting', None), stored)
    if (set(item) - {'requestId'} not in map(set, saves)
            or not all(isinstance(item[key], fields[key]) and (type(item[key]) is bool) == (fields[key] is bool) for key in item)):
        raise ValueError('copy body')
    numbers = layers.versions(folder)
    if item.get('requestId'):
        for entry in (layers.read(folder, n) for n in numbers):
            if entry.get('requestId') == item['requestId']:
                return entry, 200
    if item['base'] != (numbers[0] if numbers else 0):
        return dict(reason='A newer version was saved. Reload it.'), 409
    if 'restore' in item and item['restore'] not in numbers:
        raise ValueError('restore')
    if 'restore' in item:
        layer, label = layers.read(folder, item['restore'])['layer'], f'Restored version {item["restore"]}'
    elif 'reset' in item:
        layer, label = {}, 'Reset to generated'
    else:
        label = item['label'].strip()[:80]
        if not label:
            raise ValueError('label')
        layer = kit.compose(job, edited=resume.clean(item['document']))[1]['edits']['layer']
        doc, made = kit.compose(job, layer=layer)
        violations = [problem['text'] for problem in resume.problems(doc)] + quality.check(doc, made['sources'])
        if not violations and page(doc)[1] < 0:
            violations.append('Content exceeds one page. Shorten the edit and retry.')
        if violations:
            return dict(violations=violations), 422
    entry = layers.record(folder, layer=layer, label=label, master=resume.latest(), target=job['target'],
                          posting=job.get('id'), requestId=item.get('requestId'))
    print('[editor] saved', job['target'], 'posting' if job.get('id') else 'target', 'v', entry['number'], label)
    return entry, 200


def post(url, item, stored=None):
    kind = route.fullmatch(url).group(1)
    if kind == 'copy':
        return save(item, stored)
    if kind == 'copy/draft':
        job, folder = copy(item.pop('target', None), item.pop('posting', None), stored)
    shape = shapes[kind]
    if set(item) != set(shape) or not all(isinstance(item[key], kinds) for key, kinds in shape.items()):
        raise ValueError(f'{kind} body')
    if kind == 'copy/draft':
        doc, found = resume.clean(item['document']), draft(item)
        sources = kit.compose(job)[1]['sources']
        return dict(found, latest=max(layers.versions(folder), default=0), violations=found['violations'] + quality.facts(doc, sources)), 200
    return (draft(item), 200) if kind == 'draft' else edit(item)
