"""A target's or a posting copy's own edits, stored as a layer over the document it is generated from.

A layer records, for each line the owner touched, the generated text it was edited from (`was`) and the owner's text
(`now`). Applied to a newer generation, a line whose generated text is still `was` takes the owner's text, an untouched
line takes the new generated text, and a line both changed is a conflict that keeps the owner's text until they choose.
A section whose lines were reordered, added or removed keeps its whole sequence; lines the master adds later are placed
after the line that precedes them in the generation."""
import copy
import secrets
from datetime import datetime, timezone
from hashlib import sha256

import db
import resume
import store

fields = ('headline', 'summary')


def folder(target=None, posting=None):
    """The name a target's or a posting copy's versions are kept under."""
    return 'postings/' + sha256(posting.encode()).hexdigest()[:16] if posting else f'targets/{target}'


def history(copy):
    """Every version of one copy, newest first."""
    return db.rows('resume_layers', 'WHERE _copy = ? ORDER BY number DESC', copy)


def versions(copy):
    return [entry['number'] for entry in history(copy)]


def read(copy, number):
    if not (found := db.rows('resume_layers', 'WHERE _copy = ? AND number = ?', copy, number)):
        raise FileNotFoundError(f'no version {number} of {copy}')
    return found[0]


def latest(copy):
    return next(iter(history(copy)), None)


def postings():
    """The latest version of each posting's own copy."""
    return db.rows('resume_layers', '''AS own WHERE _copy LIKE 'postings/%'
        AND number = (SELECT max(number) FROM resume_layers WHERE _copy = own._copy)''')


@store.locked
def record(copy, **entry):
    entry = dict(number=max(versions(copy), default=0) + 1, created=datetime.now(timezone.utc).isoformat(), **entry)
    with db.transaction():
        db.put('resume_layers', entry, _copy=copy)
    return entry


def pair(block):
    return [block['text'], block['date']]


def fresh():
    return 'add.' + secrets.token_hex(4)


def merge(key, current, was, now, conflicts):
    if now == was:
        return current
    if current != was:
        conflicts.append(dict(key=key, mine=now, master=current))
    return now


def resolve(refs, blocks):
    """The generated line each stored one refers to: the same text first, so a line the master added above does not
    move it, then the same place, which is a line the master reworded."""
    free, found = list(blocks), {}
    for test in (lambda ref, block: pair(block) == ref['was'], lambda ref, block: block['key'] == ref['key']):
        for ref in refs:
            if id(ref) in found:
                continue
            block = next((b for b in free if b['key'] == ref['key'] and test(ref, b)), None) or next((b for b in free if test(ref, b)), None)
            if block:
                free.remove(block)
                found[id(ref)] = block
    return found


def rebuild(blocks, stored, conflicts):
    found = resolve([entry for entry in stored['blocks'] if entry['was']] + stored['removed'], blocks)
    claimed = {id(block) for block in found.values()}
    result, placed = [], {}
    for entry in stored['blocks']:
        block = found.get(id(entry))
        key = block['key'] if block else entry['key'] if not entry['was'] else fresh()
        text = merge(key, block and pair(block), entry['was'], entry['now'], conflicts) if entry['was'] else entry['now']
        if text:
            source = block or entry
            result.append(dict(key=key, kind=source['kind'], bullet=source['bullet'], text=text[0], date=text[1],
                               **{name: source[name] for name in ('core',) if name in source}))
            if block:
                placed[id(block)] = result[-1]
    anchor = None
    for block in blocks:
        if id(block) in placed:
            anchor = placed[id(block)]
        elif id(block) not in claimed:
            added = dict(block)
            result.insert(result.index(anchor) + 1 if anchor else 0, added)
            anchor = added
    return result


def apply(base, layer):
    doc, conflicts = copy.deepcopy(base), []
    for name, field in layer.get('fields', {}).items():
        doc[name] = merge(name, base[name], field['was'], field['now'], conflicts)
    for section in doc['sections']:
        if stored := layer.get('sections', {}).get(section['title']):
            section['blocks'] = rebuild(section['blocks'], stored, conflicts)
    if 'layout' in layer:
        doc = resume.laid(doc, **layer['layout'])
    doc['sections'] = [section for section in doc['sections'] if section['blocks']]
    return doc, conflicts


def shape(blocks):
    return [(block.get('key'), block['kind'], block['bullet'], block['text'], block['date']) for block in blocks]


def diff(base, edited):
    """The layer that turns base into edited. Name and contact always come from the master, and so does the layout until the
    copy has its own."""
    layer = dict(fields={name: dict(was=base[name], now=edited[name]) for name in fields if edited[name] != base[name]}, sections={})
    if resume.layout(edited) != resume.layout(base):
        layer['layout'] = resume.layout(edited)
    for section in edited['sections']:
        old = next((s['blocks'] for s in base['sections'] if s['title'] == section['title']), None)
        if old is None or shape(old) == shape(section['blocks']):
            continue
        known, seen, blocks = {block['key']: block for block in old}, set(), []
        for block in section['blocks']:
            key = block.get('key') if block.get('key') and block.get('key') not in seen else fresh()
            seen.add(key)
            blocks.append(dict(key=key, kind=block['kind'], bullet=block['bullet'], now=pair(block),
                               was=pair(known[key]) if key in known else None))
        layer['sections'][section['title']] = dict(
            blocks=blocks, removed=[dict(key=key, was=pair(block)) for key, block in known.items() if key not in seen])
    return layer


def over(doc, target, posting=None, edited=None, layer=None):
    """The document with the target's edits and then the posting copy's, made for this target. The top layer is the
    posting copy's when there is a posting, else the target's; `edited` or `layer` stand in for its stored one."""
    entries = [latest(folder(target=target))]
    if posting:
        own = latest(folder(posting=posting))
        entries.append(own if own and own['target'] == target else None)
    for entry in entries[:-1]:
        doc = apply(doc, entry['layer'] if entry else {})[0]
    top = entries[-1]
    layer = diff(doc, edited) if edited is not None else layer if layer is not None else top['layer'] if top else {}
    merged, conflicts = apply(doc, layer)
    return merged, dict(base=doc, conflicts=conflicts, entry=top, layer=layer)
