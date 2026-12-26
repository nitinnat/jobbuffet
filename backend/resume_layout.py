"""The lines of a PDF, Word (.docx) or pasted résumé, in reading order, with the layout that tells what each one is."""
import ctypes
import math
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from statistics import median
from xml.etree import ElementTree

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

import bidi

limits = dict(text=30_000, pages=12, chars=40_000, objects=20_000, part=10_000_000, links=200)
word = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
relations = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
package = '{http://schemas.openxmlformats.org/package/2006/relationships}'
fallback = '{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback'
glyphs = '•●○◦▪▫■□‣⁃∙·⋅⋄◊♦▹►▸▶▷➢➤➔→❖◆◇✓✔★☆✦'
typed = '-–—*o§+'
unspaced = re.compile('[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u2e80-\ua4cf\uf900-\ufaff\uff01-\uff9f]')
private = re.compile('[\ue000-\uf8ff\ufffd]')
marks = {'´': '\u0301', '`': '\u0300', 'ˋ': '\u0300', 'ˊ': '\u0301', '¨': '\u0308', 'ˆ': '\u0302', '˜': '\u0303', 'ˇ': '\u030c', '¸': '\u0327', '˚': '\u030a',
         '˙': '\u0307', '˘': '\u0306', '¯': '\u0304', '˝': '\u030b', '˛': '\u0328'}
bolder = re.compile(r'bold|black|heavy|semibold|demi|cmbx|sfbx|lmromanbx|\bbx', re.I)
number = re.compile(r'(?:page\s*)?\d+(?:\s*(?:of|/|\|)\s*\d+)?', re.I)

# a section heading is made only of these words, at least one of them naming the kind of section; the weak kinds are also
# ordinary labels, so they count only in the style of the résumé's other headings
kinds = dict(
    contact='contact details links connect', certifications='certifications? certificates? licenses? licensure credentials?',
    projects='projects? portfolio', education='education educational studies academics? academic schooling degrees? qualifications?',
    summary='summary profile objective about bio biography introduction overview statement',
    experience='experience experiences employment career work jobs? roles? positions? internships?',
    skills='skills? competenc(?:y|ies) technologies expertise proficienc(?:y|ies) skillset toolkit toolbox strengths',
    awards='awards? honou?rs achievements accomplishments recognition scholarships? distinctions', publications='publications? papers research patents?',
    volunteer='volunteer volunteering community service leadership activities extracurriculars? involvement affiliations memberships',
    speaking='speaking talks presentations conferences', courses='coursework courses training',
    languages='languages?', interests='interests hobbies', tools='tools software frameworks', references='references')
weak = {'languages', 'interests', 'tools', 'courses', 'references', 'contact'}
filler = '''and the of my me i in to for professional personal relevant related selected additional other key core technical computing computer main
notable recent areas history background highlights executive qualifications info information links development programming open source
side teaching industry military methods academic training continuing statement objective summary programs tools software frameworks languages
interests leadership activities research professionnelle? us training courses? where have ive worked what know do'''
# these alone are weak too
alone = set('work career job jobs role roles position positions community service details degree degrees paper research activities conferences'.split())
vocabulary = {kind: re.compile(f'(?:{"|".join(words.split())})') for kind, words in kinds.items()}
other = re.compile('|'.join(filler.split()))


def heading(text):
    """The kind of section a line names and whether the name alone is enough, or None."""
    words = re.sub(r"[^\w\s]", '', text.lower().replace('&', ' ').replace('/', ' ')).split()
    text = text.strip(' ~*=_-–—|:•')
    if not 0 < len(words) <= 6 or not text[:1].isalnum() or text[-1] in '.,;':
        return None
    found = [kind for kind, pattern in vocabulary.items() if any(pattern.fullmatch(w) for w in words)]
    if not found and 'worked' in words:
        found = ['experience']
    if not found and {'professional', 'employment', 'work'} & set(words) and {'background', 'history'} & set(words):
        found = ['experience']
    if not found or not all(other.fullmatch(w) or any(pattern.fullmatch(w) for pattern in vocabulary.values()) for w in words):
        return None
    # a career summary is a summary; an employment summary and a skills summary are not
    if 'summary' in found and not {'experience', 'employment'} & set(words) and 'skills' not in found:
        return 'summary', True
    kind = next((k for k in ('education', 'experience', 'skills') if k in found), found[0])
    if 'volunteer' in found or 'projects' in found or 'publications' in found and kind == 'experience':
        kind = next(k for k in ('volunteer', 'projects', 'publications') if k in found)
    return kind, kind not in weak and (len(words) > 1 or words[0] not in alone)


def hint(text):
    """The kind of section a line in the style of a heading is about."""
    words = re.findall(r'\w+', text.lower())
    return next((kind for kind, pattern in vocabulary.items() if kind not in weak and any(w not in alone and pattern.fullmatch(w) for w in words)), 'other')


@dataclass
class Cell:
    text: str
    x0: float = 0
    x1: float = 0
    bold: bool = False
    y: float = 0
    # where the text starts after a drawn bullet
    after: float = 0
    size: float = 0


@dataclass
class Line:
    cells: list
    size: float = 10
    y: float = 0
    page: int = 0
    bullet: bool = False
    # where the bullet itself starts; the cells start after it
    edge: float = 0
    links: list = field(default_factory=list)
    style: str = ''
    # the space above in line heights, the right margin of the column, and whether the file breaks lines itself
    gap: float = 1
    right: float = 0
    wraps: bool = False
    # the first line of a column beside the main one
    side: bool = False

    @property
    def text(self):
        return '  '.join(cell.text for cell in self.cells)

    @property
    def x0(self):
        return self.cells[0].x0

    @property
    def x1(self):
        return self.cells[-1].x1

    @property
    def bold(self):
        return self.cells[0].bold


def tidy(text):
    text = ''.join(unicodedata.normalize('NFKC', c) if '\ufb00' <= c <= '\ufb06' else c for c in text)
    return unicodedata.normalize('NFC', re.sub('[\u2010\u2011\x02\ufffe]', '-', text).replace('\u00a0', ' ').replace('\u00ad', '').replace('\u200b', ''))


def bulleted(line):
    """Takes the bullet off the front of a line."""
    text = line.cells[0].text
    first, rest = text[:1], text[1:]
    apart = rest[:1] == ' ' or not rest and len(line.cells) > 1
    if not first or not (first in glyphs or private.match(first) or apart and (first in typed or unicodedata.category(first) == 'So')):
        return line
    line.edge, line.bullet = line.cells[0].x0, True
    if rest.strip():
        # the text starts after the bullet and its space; the exact place is known only from a cell of its own
        line.cells[0].text = rest.strip()
        line.cells[0].x0 += line.size * 0.8
    elif len(line.cells) > 1:
        line.cells.pop(0)
    else:
        line.cells[0].text = ''
    return line


# PDF

def characters(page, room):
    """Each visible character with its box from the top of the page, its size and whether it is bold, and how many
    the page has."""
    text_page = page.get_textpage()
    text, height = text_page.raw, page.get_height()
    box, x, y, name = pdfium_c.FS_RECTF(), ctypes.c_double(), ctypes.c_double(), ctypes.create_string_buffer(128)
    matrix = pdfium_c.FS_MATRIX()
    found, spaces, likely, fonts, half = [], 0, False, {}, 0
    count = pdfium_c.FPDFText_CountChars(text)
    for i in range(min(count, room)):
        if pdfium_c.FPDFText_IsGenerated(text, i):
            likely = True
            continue
        code = pdfium_c.FPDFText_GetUnicode(text, i)
        if 0xd800 <= half < 0xdc00 <= code < 0xe000:
            # the second half of a character past U+FFFF, such as a rare Chinese one
            found[-1]['char'], half = chr(0x10000 + (half - 0xd800 << 10) + code - 0xdc00), 0
            continue
        half = code
        char = chr(code) if 0 < code < 0x110000 and not 0xd800 <= code < 0xe000 else '\ufffd'
        if char.isspace():
            spaces += 1
            continue
        if char in '\u200b\u00ad' or (char < ' ' and char != '\x02'):
            continue
        pdfium_c.FPDFText_GetLooseCharBox(text, i, box)
        pdfium_c.FPDFText_GetCharOrigin(text, i, x, y)
        pdfium_c.FPDFText_GetFontInfo(text, i, name, len(name), None)
        if name.value not in fonts:
            fonts[name.value] = bool(bolder.search(name.value.decode('utf-8', 'replace').split('+')[-1]))
        item, size = pdfium_c.FPDFText_GetTextObject(text, i), 0
        if item and pdfium_c.FPDFPageObj_GetMatrix(item, matrix):
            size = pdfium_c.FPDFText_GetFontSize(text, i) * math.hypot(matrix.b, matrix.d)
        char = dict(char=char, x0=box.left, x1=box.right, y=height - y.value, size=size or max((box.top - box.bottom) / 1.17, 1), bold=fonts[name.value],
                    font=name.value, spaces=spaces, likely=likely, top=height - box.top, bottom=height - box.bottom)
        spaces, likely = 0, False
        if found and combine(found[-1], char):
            continue
        found.append(char)
    # over a capital the accent has a line of its own
    for mark in [char for char in found if char['char'] in marks][:300]:
        near = next((c for c in found if 0 <= c['y'] - mark['y'] < 0.8 * c['size'] and combine(dict(mark), c)), None)
        if near:
            combine(joined := dict(mark), near)
            near['char'] = joined['char']
            found.remove(mark)
    return found, count


def combine(last, char):
    """Old TeX fonts draw an accent and its letter as two characters in one place: the accent first, a cedilla last."""
    mark, letter = (last, char) if last['char'] in marks and last['char'] not in '¸˛' else (char, last)
    apart = abs((mark['x0'] + mark['x1']) - (letter['x0'] + letter['x1'])) / 2
    if mark['char'] not in marks or mark is char and mark['char'] not in '¸˛' or not letter['char'].isalpha() or apart > 0.3 * letter['size']:
        return False
    joined = unicodedata.normalize('NFC', {'ı': 'i', 'ȷ': 'j'}.get(letter['char'], letter['char']) + marks[mark['char']])
    last.update(letter, char=joined, spaces=last['spaces'])
    return True


def rows(chars):
    """Characters grouped by baseline; a raised or tiny character next to a line joins it."""
    found, base = [], None
    for char in sorted(chars, key=lambda c: c['y']):
        if base and char['y'] - base[-1]['y'] < 0.3:
            base.append(char)
        else:
            base = [char]
            found.append(base)
    lines, found = found, []
    for line in lines:
        size = max(c['size'] for c in line)
        if found and line[0]['y'] - found[-1]['y'] <= 0.35 * min(found[-1]['size'], size):
            found[-1]['chars'] += line
        else:
            found.append(dict(y=line[0]['y'], size=size, chars=line))
    for row in found:
        row['size'] = max(c['size'] for c in row['chars'])
        row['x0'], row['x1'] = min(c['x0'] for c in row['chars']), max(c['x1'] for c in row['chars'])
    kept = []
    for n, row in enumerate(found):
        if len(row['chars']) <= 3:
            def fits(other):
                small = row['size'] < 0.85 * other['size'] or row['chars'][0]['char'] in glyphs
                return (other is not row and len(other['chars']) > len(row['chars']) and small and abs(other['y'] - row['y']) < 0.7 * other['size']
                        and other['x0'] - 3 * other['size'] <= row['x0'] and row['x1'] <= other['x1'] + other['size'])
            if near := next(filter(fits, found[max(n - 3, 0):n + 4]), None):
                near['chars'] += row['chars']
                continue
        kept.append(row)
    return kept


def cells(row, right=False):
    """A row's words, split into cells where the gap is too wide for a space. Spacing between letters is measured, so a
    letter-spaced heading still reads as words."""
    found, group = [], []
    if right or any(bidi.kind(char['char'][0]) in ('R', 'AL') for char in row['chars']):
        # a mark or a joiner takes no room between two letters, and PDFium's spaces are out of order
        slight = lambda char: char['x1'] - char['x0'] < .05 or unicodedata.combining(char['char'])
        chars = [char | dict(spaces=0, likely=False) for char in sorted(row['chars'], key=lambda c: c['x0'] - .3 * bool(slight(c)))]
        for before, char in zip(chars, chars[1:]):
            if slight(char):
                char['x0'] = char['x1'] = max(before['x1'], char['x0'])
    else:
        chars = sorted(row['chars'], key=lambda c: c['x0'])
    for char in chars:
        gap = (char['x0'] - group[-1]['x1']) / char['size'] if group else 0
        if group and (gap > 1.2 or gap > 0.1 and len(group) == 1 and group[0]['char'] in glyphs):
            found.append(group)
            group = []
        group.append(char)
    return [Cell(written(group, right), group[0]['x0'], group[-1]['x1'], sum(c['bold'] for c in group) > len(group) / 2, median(c['y'] for c in group), size=max(c['size'] for c in group))
            for group in [*found, group]]


def turned(text, right):
    """A row's text in the order it is read, given its characters from the left of the page, or from its right on a page that
    reads from there."""
    text = text[::-1] if right else text
    if not any(bidi.kind(char) in ('R', 'AL') for char in text):
        return text
    levels = bidi.levels(text, int(right))
    text = [bidi.mirrored.get(text[place], text[place]) if levels[place] % 2 else text[place] for place in bidi.order(levels)]
    # PDFium has turned some brackets round already, so of two the first one opens
    for a, b in bidi.brackets.items():
        places = [place for place, char in enumerate(text) if char in (a, b)]
        for n, place in enumerate(places if len(places) % 2 == 0 else ()):
            text[place] = (a, b)[n % 2]
    return ''.join(text)


def written(chars, right=False):
    gaps = [(b['x0'] - a['x1']) / b['size'] for a, b in zip(chars, chars[1:])]
    # letters set apart, by spacing or by typed spaces, make the median gap wide
    tracking = max(median(gaps), 0) if gaps else 0
    typed_apart = sum(c['spaces'] > 0 for c in chars[1:]) > 0.7 * len(gaps) and len(gaps) > 3
    spaced = any(c['spaces'] for c in chars) and not typed_apart
    foreign = lambda char: unicodedata.category(char[0])[0] in 'LM' and char > '\u02ff'
    text = chars[0]['char']
    for before, char, gap in zip(chars, chars[1:], gaps):
        # PDFium misses a space where the font changes for a word in another script
        edge = (foreign(before['char']) or foreign(char['char'])) and before.get('font') != char.get('font')
        # a slanted letter leans into the space after it, where only PDFium's own guess of a space is left
        if gap > tracking + 0.65:
            text += '  '
        elif spaced and char['spaces'] or gap > tracking + (0 if char['likely'] and tracking < 0.08 else 0.5 if spaced and not edge else 0.16):
            text += ' '
        text += char['char']
    return tidy(turned(text, right))


def dots(page):
    """Bullets drawn as small shapes instead of characters."""
    height, found = page.get_height(), []
    for n, item in enumerate(page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_PATH, pdfium_c.FPDF_PAGEOBJ_IMAGE], max_depth=3)):
        if n > limits['objects']:
            break
        left, bottom, right, top = item.get_bounds()
        if 1.2 < right - left < 8 and 0.6 < (right - left) / max(top - bottom, 0.1) < 1.7:
            found.append((left, right, height - (top + bottom) / 2))
    return found


def anchors(document, page):
    """The web links of a page with the area each covers."""
    height, found = page.get_height(), []
    start, link, rect = ctypes.c_int(0), pdfium_c.FPDF_LINK(), pdfium_c.FS_RECTF()
    while len(found) < limits['links'] and pdfium_c.FPDFLink_Enumerate(page.raw, start, link):
        action = pdfium_c.FPDFLink_GetAction(link)
        if not action or not pdfium_c.FPDFLink_GetAnnotRect(link, rect):
            continue
        size = pdfium_c.FPDFAction_GetURIPath(document.raw, action, None, 0)
        if 1 < size < 2000:
            value = ctypes.create_string_buffer(size)
            pdfium_c.FPDFAction_GetURIPath(document.raw, action, value, size)
            found.append((rect.left, height - rect.top, rect.right, height - rect.bottom, value.value.decode('utf-8', 'replace')))
    return found


def label(chars, area, right=False):
    inside = sorted((c for c in chars if area[0] - 1 <= (c['x0'] + c['x1']) / 2 <= area[2] + 1 and area[1] - 1 <= (c['top'] + c['bottom']) / 2 <= area[3] + 1),
                    key=lambda c: c['x0'])
    return tidy(turned(''.join((' ' if n and c['spaces'] else '') + c['char'] for n, c in enumerate(inside)), right))


def pdf(content):
    """Lines by column, whether anything was left unread, and whether the file's own hyphens mark broken words."""
    main, sides, room, pages = [], [], limits['chars'], []
    with pdfium.PdfDocument(content) as document:
        made = ' '.join(document.get_metadata_dict().values())
        cut = len(document) > limits['pages']
        for n in range(min(len(document), limits['pages'])):
            if room <= 0:
                cut = True
                break
            page = document[n]
            chars, count = characters(page, room)
            room -= count
            areas, marks_found = anchors(document, page) if chars else [], dots(page) if chars else []
            kinds = [bidi.kind(char['char'][0]) for char in chars]
            if right := kinds.count('R') + kinds.count('AL') > kinds.count('L'):
                # read as in a mirror, the page runs from the left like any other
                width = page.get_width()
                for char in chars:
                    char['x0'], char['x1'] = width - char['x1'], width - char['x0']
                areas = [(width - area[2], area[1], width - area[0], *area[3:]) for area in areas]
                marks_found = [(width - end, width - start, y) for start, end, y in marks_found]
            lines = []
            for row in rows(chars):
                line = Line(cells(row, right), row['size'], row['y'], n, wraps=True)
                line.links = [(label(row['chars'], area, right), area[4]) for area in areas if area[1] - 2 <= row['y'] - row['size'] * 0.3 <= area[3] + 2]
                line.links = [link for link in line.links if link[0]]
                lines.append(line)
            pages.append(split_at(sorted(lines, key=lambda line: (line.y, line.x0)), marks_found))
    for lines in furniture(pages):
        flow, beside = columns(lines)
        main += measure(flow)
        for column in beside:
            column = measure(column)
            column[0].side = True
            sides += column
    return main + sides, cut or room < 0, not re.search(r'Skia|Chrom|Word|LibreOffice|Google|Docs', made)


def split_at(lines, marks_found):
    """The lines with drawn bullets typed in. A line where a bullet starts past the first cell, beside a date or another
    bullet, is cut there."""
    found = []
    for line in lines:
        for left, right, y in marks_found:
            cell = next((c for c in line.cells if 0 <= c.x0 - right < 2.5 * line.size), None)
            if cell and 0 < cell.y - y < 0.8 * line.size:
                cell.text, cell.x0, cell.after = '•' + cell.text, left, cell.x0
        start, drawn = 0, [cell.after > 0 for cell in line.cells]
        for n, cell in enumerate(line.cells[1:], 1):
            if drawn[n] or cell.text[0] in glyphs and line.cells[0].text[0] in glyphs:
                found.append(part(line, line.cells[start:n]))
                start = n
        found.append(part(line, line.cells[start:]) if start else line)
    return found


def furniture(pages):
    """The pages without page numbers and without a header or footer that only repeats what page one says."""
    if not pages:
        return pages
    said = {w for line in pages[0][2:-1] + pages[0][:1] for w in re.findall(r'\w+', line.text.lower())}
    bare = lambda line: re.sub(r'\W+', ' ', re.sub(r'\d+', '', line.text.lower())).strip()
    edges = [{bare(line) for line in lines[:2] + lines[-2:]} for lines in pages]
    kept = []
    for n, lines in enumerate(pages):
        ends = [id(line) for line in lines[:2] + lines[-2:]]
        def extra(line):
            if id(line) not in ends:
                return False
            if number.fullmatch(line.text.strip()) and (len(pages) > 1 or 'age' in line.text):
                return True
            repeats = any(bare(line) in other for m, other in enumerate(edges) if m != n)
            words = set(re.findall(r'[^\W\d]+', line.text.lower())) - {'page', 'of'}
            return repeats and words <= said and (n > 0 or id(line) in ends[-2:] and len(lines) > 4)
        kept.append([line for line in lines if not extra(line)])
    return kept


def columns(lines, depth=0):
    """The main column's lines, then each column beside it. A gutter counts only where both sides have a section of
    their own, so dates on the right margin or a table of skills stay with their rows."""
    if len(lines) < 6 or depth > 2:
        return lines, []
    left, right = min(line.x0 for line in lines), max(line.x1 for line in lines)
    starts = sorted(cell.x0 for line in lines for cell in line.cells if cell.x0 > left + 0.12 * (right - left))
    best = None
    for at in sorted({round(x) for x in starts if sum(abs(x - other) < 2 for other in starts) > 2})[:60]:
        gutter, run = at - 2, []
        for line in [*lines, None]:
            if line and not any(cell.x0 < gutter and cell.x1 > gutter for cell in line.cells):
                run.append(line)
                continue
            if len(run) > (len(best[1]) if best else 5):
                halves = [[(heading(cell.text), cell) for row in run for cell in row.cells if (cell.x0 >= gutter) == beside] for beside in (False, True)]
                named = [[kind for kind, _ in half if kind] for half in halves]
                room = gutter - max((cell.x1 for _, cell in halves[0]), default=gutter)
                if all(named) and any(strong for half in named for _, strong in half) and room > 4:
                    best = gutter, run
            run = []
    if not best:
        return lines, []
    gutter, run = best
    first, last = lines.index(run[0]), lines.index(run[-1])
    # a name and contact row above the first heading is read as part of the header, not of a column
    halves = [[part(line, [c for c in line.cells if (c.x0 >= gutter) == beside]) for line in run if any((c.x0 >= gutter) == beside for c in line.cells)]
              for beside in (False, True)]
    halves.sort(key=lambda half: -sum(len(line.text) for line in half))
    flow, more = columns(halves[0], depth + 1)
    return lines[:first] + flow + lines[last + 1:], more + [halves[1]]


def part(line, chosen):
    words = ' '.join(cell.text for cell in chosen)
    return Line(chosen, max(cell.size for cell in chosen), chosen[0].y, line.page, links=[link for link in line.links if link[0] in words or words in link[0]], wraps=line.wraps)


def measure(lines):
    """The bullet, the space above and the right margin of each line of one column."""
    if not lines:
        return lines
    right = max(line.x1 for line in lines)
    heights = [b.y - a.y for a, b in zip(lines, lines[1:]) if 0 < b.y - a.y < 3 * b.size]
    leading = min(median(heights), 1.6 * median(line.size for line in lines)) if heights else 12
    above = None
    for line in lines:
        line.gap = (line.y - above.y) / leading if above and above.page == line.page else 2
        above, line.right, line.edge = line, right, line.x0
        bulleted(line)
        if line.cells[0].after:
            line.cells[0].x0 = line.cells[0].after
    return lines


# Word

class Plain(ElementTree.TreeBuilder):
    """Refuses a document type, and with it every entity it could define."""
    def doctype(self, *_):
        raise ValueError('doctype')


def parsed(archive, name):
    if archive.getinfo(name).file_size > limits['part']:
        raise ValueError(name)
    return ElementTree.fromstring(archive.read(name), ElementTree.XMLParser(target=Plain()))


def attribute(node, path, default=None):
    found = node.find(path) if node is not None else None
    return default if found is None else found.get(word + 'val', 'true')


def on(value):
    return value not in (None, '0', 'false', 'none')


class Word:
    def __init__(self, archive):
        self.archive, self.names, self.room = archive, set(archive.namelist()), limits['text']
        self.styles, self.lists, self.cut = {}, {}, False
        if 'word/styles.xml' in self.names:
            for style in parsed(archive, 'word/styles.xml').iter(word + 'style'):
                self.styles[style.get(word + 'styleId')] = dict(
                    name=attribute(style, word + 'name', ''), above=attribute(style, word + 'basedOn'), bold=attribute(style, f'{word}rPr/{word}b'),
                    size=attribute(style, f'{word}rPr/{word}sz'), list=attribute(style, f'{word}pPr/{word}numPr/{word}numId'),
                    default=style.get(word + 'default') == '1' and style.get(word + 'type') == 'paragraph')
        if 'word/numbering.xml' in self.names:
            root = parsed(archive, 'word/numbering.xml')
            kinds = {n.get(word + 'abstractNumId'): attribute(n, f'{word}lvl/{word}numFmt') for n in root.iter(word + 'abstractNum')}
            self.lists = {n.get(word + 'numId'): kinds.get(attribute(n, word + 'abstractNumId')) for n in root.iter(word + 'num')}

    def style(self, key, name):
        for _ in range(12):
            style = self.styles.get(key)
            if not style:
                return None
            if style[name] is not None:
                return style[name]
            key = style['above']

    def read(self, name):
        root = parsed(self.archive, name)
        rels = name.replace('word/', 'word/_rels/') + '.rels'
        self.targets = {r.get('Id'): r.get('Target') for r in parsed(self.archive, rels).iter(package + 'Relationship')} if rels in self.names else {}
        body = root.find(word + 'body')
        return self.block(root if body is None else body)

    def block(self, node, depth=0):
        found = []
        for child in node:
            if self.room <= 0:
                self.cut = True
                break
            if child.tag == word + 'p':
                found += self.paragraph(child)
            elif child.tag == word + 'tbl' and depth < 6:
                for row in child.findall(word + 'tr'):
                    found += self.row([self.block(cell, depth + 1) for cell in row.findall(word + 'tc')])
            elif child.tag != fallback and depth < 40 and child.tag not in (word + 'del', word + 'moveFrom', word + 'tblPr', word + 'sectPr'):
                found += self.block(child, depth + 1)
        return found

    def row(self, parts):
        """A table row reads across when its cells are short, such as a title and its dates; a page laid out as a table
        reads one column at a time."""
        parts = [part for part in parts if part]
        if len(parts) < 2 or sum(len(part) > 3 for part in parts) > 1:
            parts.sort(key=lambda part: -sum(len(line.text) for line in part))
            for part in parts[1:]:
                part[0].side = True
            return sum(parts, [])
        found = []
        for n in range(max(map(len, parts))):
            across = [part[n] for part in parts if n < len(part)]
            across[0].cells = [cell for line in across for cell in line.cells]
            across[0].links = [link for line in across for link in line.links]
            found.append(across[0])
        return found

    def paragraph(self, node):
        """A paragraph's lines, split at its line breaks, and the paragraphs of any text box in it."""
        properties = node.find(word + 'pPr')
        key = attribute(properties, word + 'pStyle') or next((k for k, style in self.styles.items() if style['default']), None)
        name = self.style(key, 'name') or ''
        numbered = attribute(properties, f'{word}numPr/{word}numId') or self.style(key, 'list')
        bullet = bool(numbered and numbered != '0' and self.lists.get(numbered, 'bullet') != 'none') or bool(re.match('List (Bullet|Number)', name, re.I))
        lines, boxes = [[[]]], []
        links, sizes, field_link = [], [], None

        def run(item, url):
            nonlocal field_link
            look = item.find(word + 'rPr')
            own = attribute(look, word + 'rStyle')
            bold = attribute(look, word + 'b') or (own and self.style(own, 'bold')) or self.style(key, 'bold')
            size = attribute(look, word + 'sz') or self.style(key, 'size')
            for child in item.iter():
                if child.tag == word + 't' and child.text:
                    lines[-1][-1].append((child.text, on(bold)))
                    sizes.extend([int(size) / 2 if (size or '').isdigit() else 0] * min(len(child.text), 200))
                    if url or field_link:
                        links.append((child.text, url or field_link))
                elif child.tag == word + 'noBreakHyphen':
                    lines[-1][-1].append(('-', on(bold)))
                elif child.tag == word + 'tab':
                    lines[-1].append([])
                elif child.tag in (word + 'br', word + 'cr'):
                    lines.append([[]])
                elif child.tag == word + 'instrText' and (found := re.search(r'HYPERLINK\s+"([^"]+)"', child.text or '')):
                    field_link = found[1]
                elif child.tag == word + 'fldChar' and child.get(word + 'fldCharType') == 'end':
                    field_link = None

        def walk(parent, url, depth=0):
            for child in parent:
                if child.tag == word + 'r':
                    if any(True for _ in child.iter(word + 'txbxContent')):
                        boxes.extend(self.boxes(child))
                    else:
                        run(child, url)
                elif child.tag not in (word + 'pPr', word + 'del', word + 'moveFrom', fallback) and depth < 40:
                    walk(child, self.targets.get(child.get(relations + 'id'), url) if child.tag == word + 'hyperlink' else url, depth + 1)
        walk(node, None)

        size = max(sizes, default=0) or float(self.style(key, 'size') or 0) / 2
        found = []
        for n, line in enumerate(lines):
            made = [Cell(tidy(''.join(text for text, _ in cell)).strip(), n, n, sum(len(t) for t, bold in cell if bold) > sum(len(t) for t, _ in cell) / 2)
                    for n, cell in enumerate(line)]
            made = [cell for cell in made if cell.text]
            if not made:
                self.blank = True
                continue
            for cell in made:
                self.cut |= len(cell.text) > self.room
                cell.text = cell.text[:max(self.room, 1)]
                self.room -= len(cell.text)
            found.append(Line(made, size or 11, bullet=bullet and not n, style=name if name.lower() != 'normal' else '', links=merged(links),
                              gap=2 if self.blank else 1))
            self.blank = False
            if not bullet:
                bulleted(found[-1])
        return found + boxes

    blank = True

    def boxes(self, node):
        """The paragraphs of a text box, once: Word stores a second copy for older programs."""
        found, waiting = [], [node]
        while waiting:
            item = waiting.pop()
            if item.tag == word + 'txbxContent':
                found = self.block(item, 5) + found
            elif item.tag != fallback:
                waiting += list(item)
        return found


def merged(links):
    found = []
    for text, url in links:
        if found and found[-1][1] == url:
            found[-1] = found[-1][0] + text, url
        else:
            found.append((text, url))
    return found


def docx(content):
    with zipfile.ZipFile(BytesIO(content)) as archive:
        document = Word(archive)
        body = document.read('word/document.xml')
        top = [line for name in sorted(document.names) if re.fullmatch(r'word/header\d*\.xml', name) for line in document.read(name)]
        end = [line for name in sorted(document.names) if re.fullmatch(r'word/footer\d*\.xml', name) for line in document.read(name)]
    said = {line.text.lower() for line in body}
    fresh = []
    for line in top + end:
        if line.text.lower() not in said and not re.fullmatch(r'(?:page|of|[\d\W])*', line.text.lower()):
            said.add(line.text.lower())
            line.side = True
            fresh.append(line)
    heads = [line for line in fresh if any(line is other for other in top)]
    return heads + body + [line for line in fresh if not any(line is other for other in heads)], document.cut


def pasted(text):
    """Lines of plain text, measured in characters."""
    found, gap = [], 1
    for row in text[:limits['text']].replace('\r\n', '\n').expandtabs(8).split('\n') if '\t' not in text else text[:limits['text']].replace('\r\n', '\n').split('\n'):
        if not row.strip():
            gap += 1
            continue
        start, made = len(row) - len(row.lstrip()), []
        for piece in re.finditer(r'\S+(?: \S+)*', row.replace('\t', '    ')):
            made.append(Cell(tidy(piece[0]), piece.start(), piece.end()))
        line = Line(made, 1, gap=gap, wraps=True)
        line.edge = start
        found.append(bulleted(line))
        gap = 1
    right = max((line.x1 for line in found), default=0)
    for line in found:
        line.right = right
    return found, len(text) > limits['text']
