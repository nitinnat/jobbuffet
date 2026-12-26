"""A résumé's skills rows: which label each skill stands under, and an order of the skills that never changes it."""
import re
from dataclasses import dataclass

import quality

token = re.compile(r'(?P<tag></?[bi]>)|(?P<open>[(\[{（【])|(?P<close>[)\]}）】])|(?P<colon>(?<!:)[:：](?![:/\d])(?:</[bi]>|\s)*)'
                   r'|(?P<comma>, )|(?P<wall>\s*[;；|•●▪■\n]\s*|\s+[·∙]\s+)')
bold = re.compile(r'<b>[^<,]*</b>\s+(?![\d(\[{&+]|(?:and|or|expert|advanced|intermediate|basic|beginner|proficient|fluent)\b)', re.I)
dash = re.compile(r'([^()\[\]]{1,60}?)(?:\s+[-–—]\s+|—|\t|\s{2,})(?=\S)')
prose = re.compile(r'\b(?:proficien|experien|familiar|skilled|knowledge|expert|fluen|working|comfortable|strong|conocimiento|dominio|maîtris|connaissance|'
                   r'kenntniss|erfahr)\w*(?: \w+)? (?:in|with|of|en|con|de|avec|mit|em|com)\b', re.I)
last = re.compile(r'(?:and|or|as well as|plus|y|e|et|ou|und|oder|sowie|и|&)\s', re.I)
stop = re.compile(r'(?<=\w\w)\.$')


@dataclass
class Cell:
    lead: str  # the label, which stays where it is
    text: str
    after: str
    group: int
    fixed: bool = False


def cells(text, known):
    """The skills of a row in the order written, each with the group it belongs to. A label, a semicolon or a bar starts a
    group; a comma inside brackets or bold text separates nothing."""
    found, start, body, group, deep, tags = [], 0, 0, 0, 0, 0

    def cut(end, after):
        nonlocal start, body
        found.append(Cell(text[start:body], text[body:end], after, group))
        start = body = end + len(after)

    for m in token.finditer(text):
        kind = m.lastgroup
        if kind == 'tag':
            tags += -1 if m[0][1] == '/' else 1
        elif kind in ('open', 'close'):
            deep = max(0, deep + (1 if kind == 'open' else -1))
        elif deep:
            continue
        elif kind == 'colon':
            tags -= m[0].count('</')
            if body == start:
                body, group = m.end(), group + 1
        elif not tags:
            cut(m.start(), m[0])
            group += kind == 'wall'
    cut(len(text), '')
    first = found[0]
    if not first.lead and not (named := bold.match(first.text)):
        dashed = [m for cell in found if (m := dash.match(cell.text))]
        named = dashed[0] if len(dashed) == 1 and dashed[0].string == first.text and not known(dashed[0][1]) else None
    if not first.lead and named:
        first.lead, first.text = first.text[:named.end()], first.text[named.end():]
    if not re.search(r'\betc\.$', text) and (end := stop.search(found[-1].text)):
        found[-1].text, found[-1].after = found[-1].text[:end.start()], '.'
    for number in {cell.group for cell in found}:
        row = [cell for cell in found if cell.group == number]
        row[0].fixed = bool(prose.search(row[0].text))
        row[-1].fixed |= len(row) > 1 and bool(last.match(row[-1].text))
        if any(not cell.text or cell.text.count('<') != 2 * cell.text.count('</') for cell in row):
            for cell in row:
                cell.fixed = True
    return found


def shelved(text, known):
    """What each label of a row holds, whatever the order."""
    groups = {}
    for cell in cells(text, known):
        groups.setdefault(cell.group, []).append(cell)
    return [([(n, cell.lead, cell.text if cell.fixed else '') for n, cell in enumerate(row) if cell.lead or cell.fixed],
             sorted(cell.text for cell in row if not cell.fixed)) for row in groups.values()]


def ordered(text, first, known):
    """The row with the skills `first` picks at the front of their own group."""
    label, separator, skills = text.rpartition('</b> ')
    simple = label + separator + ', '.join(sorted(skills.split(', '), key=lambda value: not first(value)))
    # a row this keeps whole is left as it always was, so the copies already sent come out the same
    if shelved(simple, known) == shelved(text, known):
        return simple
    found = cells(text, known)
    for number in {cell.group for cell in found}:
        free = [cell for cell in found if cell.group == number and not cell.fixed]
        for cell, value in zip(free, sorted((cell.text for cell in free), key=lambda value: not first(quality.plain(value)))):
            cell.text = value
    return ''.join(cell.lead + cell.text + cell.after for cell in found)


def units(blocks, known):
    """The rows of a section, each heading together with the rows under it, which must stay there."""
    rows = [cells(block['text'], known) for block in blocks]
    alone = [len(row) == 1 and not row[0].lead and block['kind'] == 'paragraph' for row, block in zip(rows, blocks)]
    # headings that nothing marks: every other row is a single word or two, each above a list
    paired = (len(rows) > 3 and len(rows) % 2 == 0 and all(alone[::2]) and not any(alone[1::2]) and not any(row[0].lead for row in rows[1::2])
              and not any(known(quality.plain(block['text'])) for block in blocks[::2]))
    found, held = [], None
    for n, (block, row) in enumerate(zip(blocks, rows)):
        text = quality.plain(block['text']).strip()
        entry = block['kind'] != 'paragraph'
        heading = (entry or row[0].lead and len(row) == 1 and not row[0].text or paired and n % 2 == 0
                   or alone[n] and re.fullmatch(r'<b>[^<]+</b>', block['text'].strip()) and not known(text))
        if held == 'entry' and not entry or held == 'heading' and not heading and not row[0].lead or held == 'comma' and not entry:
            found[-1].append(block)
            held = held if held != 'comma' or text.endswith(',') else None
        else:
            found.append([block])
            held = 'entry' if entry else 'heading' if heading else 'comma' if text.endswith(',') else None
    return found


def places(blocks, known):
    """Where each row stands, by its key: the row its unit starts with, and what its labels hold."""
    return {block['key']: (unit[0]['key'], shelved(block['text'], known)) for unit in units(blocks, known) for block in unit}
