"""Changes to a résumé that a person accepts one by one, and what the document becomes with them. A change names lines by
their address in the document it was proposed for; web/src/editor/changes.js makes the same changes in the browser, and
tests/fakes/changes.json holds both to the same results."""
import copy

import quality
import resume

placing = ('move', 'add')


def tagged(doc):
    """A copy whose blocks each carry the address they had."""
    doc = copy.deepcopy(doc)
    for s, section in enumerate(doc['sections']):
        for b, block in enumerate(section['blocks']):
            block['at'] = f'{s}.{b}'
    return doc


def find(doc, at):
    return next(((section, b) for section in doc['sections'] for b, block in enumerate(section['blocks']) if block['at'] == at), (None, None))


def group(blocks, b):
    """The end of what a block heads: a role runs to the next role or employer line, an employer line to the next one."""
    stops = dict(paragraph=(), role=('line', 'role'), line=('line',))[blocks[b]['kind']]
    end = b + 1
    while stops and end < len(blocks) and blocks[end]['kind'] not in stops:
        end += 1
    return end


def owner(blocks, b):
    """The address of the role a paragraph is under or of the employer line a role is under, or None."""
    heads = dict(paragraph=('line', 'role'), role=('line',), line=())[blocks[b]['kind']]
    return next((block['at'] for block in reversed(blocks[:b]) if block['kind'] in heads), None)


def put(blocks, moving, to):
    """Puts blocks after the first of these addresses that is here, or on top when `to` allows it. A role goes after the
    whole role it follows. False when there is no place for them."""
    for anchor in to['after']:
        if (i := next((i for i, block in enumerate(blocks) if block['at'] == anchor), None)) is None:
            continue
        i += 1
        stops = dict(paragraph=(), role=('line', 'role'), line=('line',))[moving[0]['kind']]
        while stops and i < len(blocks) and blocks[i]['kind'] not in stops:
            i += 1
        blocks[i:i] = moving
        return True
    if to['top']:
        blocks[0:0] = moving
    return to['top']


def place(doc, change):
    """Carries out a move or an addition on a tagged document."""
    target = next((section for section in doc['sections'] if section['title'] == change['to']['section']), None)
    if change['op'] == 'move':
        section, b = find(doc, change['line'])
        if not section or not target:
            return
        end = group(section['blocks'], b)
        moving, left = section['blocks'][b:end], section['blocks'][:b] + section['blocks'][end:]
        rest = left if section is target else target['blocks']
        if put(rest, moving, change['to']):
            section['blocks'] = left
            target['blocks'] = rest
            if section is not target and 'bullet' in change:
                moving[0]['bullet'] = change['bullet']
    elif target:
        put(target['blocks'], copy.deepcopy(change['blocks']), change['to'])


def write(doc, at, text):
    if at.startswith('contact.'):
        doc['contact'][int(at.split('.')[1])][0] = text
    elif '.' not in at:
        doc[at] = text
    else:
        section, b = find(doc, at.removesuffix('.date'))
        section['blocks'][b]['date' if at.endswith('.date') else 'text'] = text


def accept(doc, changes):
    """The document with the changes that pass made: texts first, then the moves and additions from the top down, each after the
    line that precedes it in the result. A section left without lines goes."""
    doc = tagged(doc)
    changes = [change for change in changes if not change['issues']]
    held = {section['title'] for section in doc['sections'] if section['blocks']}
    contacts = []
    for change in changes:
        if change['op'] == 'layout':
            doc = resume.laid(doc, **change['after'])
        elif change['op'] in ('rewrite', 'merge'):
            write(doc, change['line'], change['after'])
        if change['op'] == 'remove' and change['line'].startswith('contact.'):
            contacts.append(int(change['line'].split('.')[1]))
        elif change['op'] in ('remove', 'merge'):
            gone = set(change['lines']) - ({change['line']} if change['op'] == 'merge' else set())
            for section in doc['sections']:
                section['blocks'] = [block for block in section['blocks'] if block['at'] not in gone]
    for change in changes:
        if change['op'] in placing:
            place(doc, change)
    doc['contact'] = [item for i, item in enumerate(doc['contact']) if i not in contacts]
    doc['sections'] = [section for section in doc['sections'] if section['blocks'] or section['title'] not in held]
    for section in doc['sections']:
        for block in section['blocks']:
            del block['at']
    return doc


def where(doc, s, b):
    blocks = doc['sections'][s]['blocks']
    if blocks[b]['kind'] == 'paragraph':
        return quality.place(doc, f'{s}.{b}')
    count = sum(block['kind'] == blocks[b]['kind'] for block in blocks[:b + 1])
    return f'{doc["sections"][s]["title"].capitalize()}, {dict(role="role", line="employer")[blocks[b]["kind"]]} {count}'


def settled(doc, raw, changes):
    """The moves and additions of `raw`, the tagged document they were all tried on, as changes that hold on their own: in
    the order of the result, each with every line it can follow, the nearest first, so one still finds its place when
    another is refused."""
    gone = {at for change in changes if change['op'] in ('remove', 'merge') for at in change['lines'] if at != change['line'] or change['op'] == 'remove'}
    final = dict(raw, sections=[dict(section, blocks=[block for block in section['blocks'] if block['at'] not in gone]) for section in raw['sections']])
    order = {block['at']: n for n, block in enumerate(block for section in final['sections'] for block in section['blocks'])}
    found = []
    for change in changes:
        first = change['blocks'][0]['at'] if change['op'] == 'add' else change['line']
        if change['op'] not in placing or change['issues'] or first not in order:
            continue
        section, b = find(final, first)
        blocks, kind = section['blocks'], section['blocks'][b]['kind']
        head = owner(blocks, b)
        after = [block['at'] for i, block in reversed(list(enumerate(blocks[:b]))) if block['kind'] == kind and owner(blocks, i) == head]
        s = next(s for s, other in enumerate(final['sections']) if other is section)
        now = where(final, s, b)
        found.append(dict(change, to=dict(section=section['title'], after=after + [head] * bool(head), top=not head),
                          **(dict(before=where(doc, *map(int, first.split('.'))), after=now) if change['op'] == 'move' else dict(where=now))))
    found.sort(key=lambda change: order[change['blocks'][0]['at'] if change['op'] == 'add' else change['line']])
    rest = [change for change in changes if change['op'] not in placing or change['issues']]
    # a move that other changes already bring about says nothing
    for change in [change for change in found if change['op'] == 'move']:
        others = [other for other in found if other is not change]
        if 'bullet' not in change and accept(doc, rest + others) == accept(doc, rest + found):
            found = others
    return rest + found
