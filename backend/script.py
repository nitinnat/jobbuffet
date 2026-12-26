"""Text that Helvetica cannot print, in any script: which font draws each letter, the shapes the letters take together, where
a row may break, the order of right-to-left text, and the font each PDF carries with only the shapes it uses."""
import re
from collections import namedtuple
from functools import cache, cached_property, lru_cache
from itertools import groupby
from struct import pack
from unicodedata import category, combining, east_asian_width, name as named, normalize

import uharfbuzz as harfbuzz
from reportlab.pdfbase import pdfdoc
from reportlab.pdfbase.pdfmetrics import getFont, stringWidth, unicode2T1

import bidi
import paths

folder = paths.backend / 'fonts'
# the first of these with a letter draws it; one without a bold of its own is thickened
own = ('NotoSansHebrew', 'LiberationSans', *(f'NotoSans{name}' for name in (
    'Arabic', 'Devanagari', 'Bengali', 'Gurmukhi', 'Gujarati', 'Oriya', 'Tamil', 'Telugu', 'Kannada', 'Malayalam', 'Sinhala', 'Thai', 'Lao',
    'Myanmar', 'Khmer', 'Ethiopic', 'Georgian', 'Armenian')))
symbols = ('NotoSansSymbols2', 'NotoSansSymbols')
# one character has a Chinese, a Japanese and a Korean shape, so the language of the résumé picks the font
eastern = dict(zh=('DroidSansFallbackFull', 'MPLUS1p', 'NanumGothic'), ja=('MPLUS1p', 'DroidSansFallbackFull', 'NanumGothic'),
               ko=('NanumGothic', 'MPLUS1p', 'DroidSansFallbackFull'))
emoji = 'NotoEmoji'

kana = re.compile('[\u3041-\u30ff\uff66-\uff9d]')
hangul = re.compile('[\u1100-\u11ff\u3131-\u318e\uac00-\ud7a3]')
wide = re.compile('[\u2e80-\u312f\u3190-\ua4cf\uf900-\ufaff\ufe30-\ufe4f\uff01-\uff9f\U00020000-\U0003ffff]')
# written without spaces between words
unspaced = dict(Thai=re.compile('[\u0e00-\u0e7f]'), Lao=re.compile('[\u0e80-\u0eff]'), Burmese=re.compile('[\u1000-\u109f]'), Khmer=re.compile('[\u1780-\u17ff]'))
closing = set('、。，．：；！？）］｝」』】〉》〕〗〙〛’”…‥・ー々ゝゞヽヾぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ％℃,.:;!?)]}%»›·｡｣､･～~')
opening = set('（［｛「『【〈《〔〖〘〚‘“([{«‹$¥￥＄#＃｢')
joiners = '\u200c\u200d'
hidden = re.compile('[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff\U000e0000-\U000e01ef]')
direct = re.compile('[\u061c\u202a-\u202e\u2060-\u206f\ufeff\u180e]')
spaces = re.compile(r'[ \t\n\r\f\v\u2028\u2029]+')
plain = {chr(code) for code in range(32, 256) if not 127 <= code < 160} | set('ŒœŠšŸŽžƒˆ˜–—‘’‚“”„†‡•…‰‹›€™')


@cache
def printed(char):
    """Whether the PDF fonts every reader has, Helvetica, Symbol and Zapf Dingbats, draw a character."""
    font = getFont('Helvetica')
    return all(found is not font._notdefFont or text != font._notdefChar for found, text in unicode2T1(char, [font, *font.substitutionFonts]))


def simple(text):
    """Whether a text prints without any of the fonts here."""
    return all(map(printed, spaces.sub(' ', text)))


class Face:
    def __init__(self, name, bold):
        heavy = folder / f'{name}-Bold.ttf'
        self.name = f'{name}-{"Bold" if bold else "Regular"}'
        self.face = harfbuzz.Face(harfbuzz.Blob.from_file_path(str(heavy if bold and heavy.exists() else folder / f'{name}-Regular.ttf')))
        self.font = harfbuzz.Font(self.face)
        if bold and self.face.axis_infos:
            self.font.set_variations(dict(wght=700))
        elif bold and not heavy.exists():
            self.font.synthetic_bold = .045, .045, True
        # Helvetica is set without kerning or ligatures, and this font stands in for it inside a word
        self.features = dict(kern=False, liga=False) if name == 'LiberationSans' else {}

    @cached_property
    def held(self):
        return set(self.face.unicodes)

    def has(self, text):
        return all(ord(char) in self.held or hidden.match(char) for char in text)

    @lru_cache(4096)
    def shaped(self, text, right=False):
        """The shapes of a word from left to right. Letters that take one shape together, with their marks, are one."""
        buffer = harfbuzz.Buffer()
        if right:
            # programs that read a PDF turn a right-to-left word round one code at a time, so a mark keeps its own
            buffer.cluster_level = harfbuzz.BufferClusterLevel.MONOTONE_CHARACTERS
        buffer.add_str(text)
        buffer.guess_segment_properties()
        buffer.direction = 'rtl' if right else 'ltr'
        harfbuzz.shape(self.font, buffer, self.features)
        starts = sorted({info.cluster for info in buffer.glyph_infos})
        ends = dict(zip(starts, [*starts[1:], len(text)]))
        found = []
        for start, group in groupby(zip(buffer.glyph_infos, buffer.glyph_positions), key=lambda pair: pair[0].cluster):
            x, parts = 0, []
            for info, position in group:
                parts.append((info.codepoint, x + position.x_offset, position.y_offset))
                x += position.x_advance
            found.append(Shape(text[start:ends[start]], tuple(parts), x))
        return found

    def width(self, text, right=False):
        return sum(shape.advance for shape in self.shaped(text, right)) / self.face.upem

    def reach(self, text, right=False):
        """How far a word goes above and below the baseline, in ems."""
        inks = [(self.font.get_glyph_extents(glyph), y) for shape in self.shaped(text, right) for glyph, _, y in shape.parts]
        return (max((ink.y_bearing + y for ink, y in inks), default=0) / self.face.upem,
                -min((ink.y_bearing + ink.height + y for ink, y in inks), default=0) / self.face.upem)

    def outline(self, shape):
        pen = Pen()
        for glyph, pen.x, pen.y in shape.parts:
            self.font.draw_glyph_with_pen(glyph, pen)
        return pen.contours


# the letters it stands for, the font's glyphs with their places, and the width, in the font's units
Shape = namedtuple('Shape', 'text parts advance')


@cache
def face(name, bold):
    return Face(name, bold)


class Pen:
    """Collects the outline of a glyph as TrueType contours: (x, y, on the curve). HarfBuzz asks for a cubic curve too, which
    no TrueType font has."""
    curveTo = None

    def __init__(self):
        self.contours, self.x, self.y = [], 0, 0

    def add(self, point, on=1):
        self.contours[-1].append((round(point[0] + self.x), round(point[1] + self.y), on))

    def moveTo(self, point):
        self.contours.append([])
        self.add(point)

    def lineTo(self, point):
        self.add(point)

    def qCurveTo(self, control, point):
        self.add(control, 0)
        self.add(point)

    def closePath(self):
        if len(self.contours[-1]) > 1 and self.contours[-1][0] == self.contours[-1][-1]:
            self.contours[-1].pop()


def drawn(contours):
    """A glyph of a TrueType font."""
    if not contours:
        return b''
    points = [point for contour in contours for point in contour]
    xs, ys = [x for x, _, _ in points], [y for _, y, _ in points]
    ends, last = [], -1
    for contour in contours:
        ends.append(last := last + len(contour))
    steps = lambda values: [b - a for a, b in zip([0, *values], values)]
    data = pack(f'>5h{len(ends)}HH', len(contours), min(xs), min(ys), max(xs), max(ys), *ends, 0)
    data += bytes(on for _, _, on in points) + pack(f'>{2 * len(points)}h', *steps(xs), *steps(ys))
    return data + bytes(-len(data) % 4)


class Subset:
    """The font a PDF carries for one face: a glyph for each shape used, numbered from 1, and the letters it stands for, so
    the text reads back as it was written."""
    _dynamicFont = 1

    def __init__(self, face, document):
        self.face, self.shapes = face, {}
        self.name = f'F{len(document.fontMapping) + 1}'
        document.fontMapping[face.name] = '/' + self.name
        document.delayedFonts.append(self)

    def codes(self, shapes):
        return ''.join(f'{self.shapes.setdefault(shape, len(self.shapes) + 1):04X}' for shape in shapes)

    def file(self):
        outlines = [[], *map(self.face.outline, self.shapes)]
        advances = [self.face.face.upem, *(shape.advance for shape in self.shapes)]
        glyphs = list(map(drawn, outlines))
        places = [0]
        for glyph in glyphs:
            places.append(places[-1] + len(glyph))
        points = [[point for contour in outline for point in contour] for outline in outlines]
        lefts = [min((x for x, _, _ in some), default=0) for some in points]
        every = [point for some in points for point in some] or [(0, 0, 1)]
        box = min(x for x, _, _ in every), min(y for _, y, _ in every), max(x for x, _, _ in every), max(y for _, y, _ in every)
        extents = self.face.font.get_font_extents('ltr')
        count = len(glyphs)
        tables = {
            'glyf': b''.join(glyphs),
            'head': pack('>4I2H2q4h2H3h', 0x10000, 0x10000, 0, 0x5f0f3cf5, 3, self.face.face.upem, 0, 0, *box, 0, 6, 2, 1, 0),
            'hhea': pack('>I3hH11hH', 0x10000, extents.ascender, extents.descender, 0, max(advances), min(lefts), 0, box[2], 1, *[0] * 7, count),
            'hmtx': b''.join(pack('>Hh', advance, left) for advance, left in zip(advances, lefts)),
            'loca': pack(f'>{len(places)}I', *places),
            'maxp': pack('>I14H', 0x10000, count, max(map(len, points)), max(map(len, outlines)), 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0)}
        power = 1 << len(tables).bit_length() - 1
        header = pack('>I4H', 0x10000, len(tables), 16 * power, power.bit_length() - 1, 16 * (len(tables) - power))
        at, body = len(header) + 16 * len(tables), b''
        for tag, data in tables.items():
            padded = data + bytes(-len(data) % 4)
            header += tag.encode() + pack('>3I', checksum(padded), at + len(body), len(data))
            body += padded
        whole = bytearray(header + body)
        start = at + len(tables['glyf'])
        whole[start + 8:start + 12] = pack('>I', 0xb1b0afba - checksum(whole) & 0xffffffff)
        return bytes(whole), box, extents

    def addObjects(self, document):
        content, box, extents = self.file()
        scale = lambda value: round(1000 * value / self.face.face.upem, 3)
        base = f'{"".join(chr(65 + int(digit)) for digit in f"{len(document.fontMapping):06}")}+{self.face.name}'
        file = pdfdoc.PDFStream(content=content, filters=[pdfdoc.PDFZCompress])
        file.dictionary['Length1'] = len(content)
        names = pdfdoc.PDFStream(content=self.letters(), filters=[pdfdoc.PDFZCompress])
        descriptor = pdfdoc.PDFDictionary(dict(
            Type='/FontDescriptor', FontName='/' + base, Flags=4, FontBBox=pdfdoc.PDFArray([scale(value) for value in box]), ItalicAngle=0,
            Ascent=scale(extents.ascender), Descent=scale(extents.descender), CapHeight=700, StemV=160 if 'Bold' in base else 80,
            FontFile2=document.Reference(file, f'file:{self.name}')))
        descendant = pdfdoc.PDFDictionary(dict(
            Type='/Font', Subtype='/CIDFontType2', BaseFont='/' + base, CIDToGIDMap='/Identity', DW=1000,
            CIDSystemInfo=pdfdoc.PDFDictionary(dict(Registry=pdfdoc.PDFString('Adobe'), Ordering=pdfdoc.PDFString('Identity'), Supplement=0)),
            FontDescriptor=document.Reference(descriptor, f'descriptor:{self.name}'),
            W=pdfdoc.PDFArray([1, pdfdoc.PDFArray([scale(shape.advance) for shape in self.shapes])])))
        font = pdfdoc.PDFDictionary(dict(
            Type='/Font', Subtype='/Type0', Name='/' + self.name, BaseFont='/' + base, Encoding='/Identity-H',
            DescendantFonts=pdfdoc.PDFArray([document.Reference(descendant, f'descendant:{self.name}')]),
            ToUnicode=document.Reference(names, f'letters:{self.name}')))
        document.Reference(font, self.name)
        document.idToObject['BasicFonts'].dict[self.name] = font

    def letters(self):
        """The ToUnicode map."""
        rows = [f'<{code:04X}> <{shape.text.encode("utf-16-be").hex().upper()}>' for shape, code in self.shapes.items()]
        blocks = [rows[i:i + 100] for i in range(0, len(rows), 100)]
        return '\n'.join([
            '/CIDInit /ProcSet findresource begin', '12 dict begin', 'begincmap', '/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def',
            '/CMapName /Adobe-Identity-UCS def', '/CMapType 2 def', '1 begincodespacerange', '<0000> <FFFF>', 'endcodespacerange',
            *(line for block in blocks for line in (f'{len(block)} beginbfchar', *block, 'endbfchar')),
            'endcmap', 'CMapName currentdict /CMap defineresource pop', 'end', 'end'])


def checksum(data):
    return sum(int.from_bytes(data[i:i + 4]) for i in range(0, len(data), 4)) & 0xffffffff


def latin(text):
    """Whether Helvetica alone draws a text."""
    return plain.issuperset(text)


class Speech:
    """What the whole of a résumé says about each of its lines: whether it reads from the right, and whose shapes its
    Chinese characters take."""
    def __init__(self, texts):
        text = ''.join(texts)
        count = lambda pattern: len(pattern.findall(text))
        every, kinds = count(wide), [bidi.kind(char) for char in text]
        self.east = 'ja' if every and 8 * count(kana) >= every else 'ko' if count(hangul) > every else 'zh'
        self.right = kinds.count('R') + kinds.count('AL') > kinds.count('L')


# a letter with its marks; the font that draws it, None for Helvetica; how it is set; and whether a row may start with it
Letter = namedtuple('Letter', 'text face bold italic starts')


def split(text):
    """The letters of a text, each with its marks and joiners."""
    found = []
    for char in text:
        before = found[-1] if found else ''
        last = before[-1:]
        if before and not before.isspace() and (
                category(char)[0] == 'M' or hidden.match(char) or char in '\u0e33\u0eb3' or '\U0001f3fb' <= char <= '\U0001f3ff'
                or last == '\u200d' and category(char) in ('So', 'Sm') or combining(last or ' ') == 9 and category(char) == 'Lo'
                or last in joiners and combining(before[-2:-1] or ' ') == 9
                or '\U0001f1e6' <= char <= '\U0001f1ff' and len(before) == 1 and '\U0001f1e6' <= before <= '\U0001f1ff'
                or '\u1160' <= char <= '\u11ff' and '\u1100' <= last <= '\u11ff'):
            found[-1] += char
        else:
            found.append(char)
    return found


def names(east):
    return *own, *symbols, *eastern[east], emoji


def chosen(letter, east, before=None):
    """The font for a letter, the one before it if that has it; False when none does."""
    if any(category(char) in ('Co', 'Cn', 'Cs', 'Cc') for char in letter):
        return False
    order = names(east)
    if '\ufe0f' in letter or east_asian_width(letter[0]) == 'W' and category(letter[0]) == 'So':
        order = emoji, *order
    elif before and face(before, False).has(letter):
        return before
    return next((name for name in order if face(name, False).has(letter)), False)


def eastern_name(text):
    """Whether a name is written in Chinese, Japanese or Korean, which put the family name first."""
    return bool(wide.search(text) or hangul.search(text))


@cache
def lacks(char, east='zh'):
    return not (char in plain or char.isspace() or hidden.match(char) or chosen(char, east))


def lacking(char):
    """Whether no font here has a character, nor the letters it is a variant of."""
    return lacks(char) and not lettered(char)


@cache
def lettered(char):
    other = normalize('NFKC', char)
    return other if other != char and all(part in plain or chosen(part, 'zh') for part in other) else ''


def refused(text):
    """Names the characters of a text that cannot be printed, or nothing."""
    found = list(dict.fromkeys(char for char in text if not printed(char) and lacking(char)))
    return found and 'Can’t be printed: ' + ', '.join(f'{char} (U+{ord(char):04X})' for char in found[:8]) + ' …' * (len(found) > 8)


def letters(text, bold, east, marked):
    """The letters of a line, whose markup is <b> and <i>."""
    found, depth, before, may = [], dict(b=0, i=0), None, False
    for part in re.split('(</?[bi]>)', normalize('NFC', direct.sub('', spaces.sub(' ', text.strip())))):
        if marked and re.fullmatch('</?[bi]>', part):
            depth[part[-2]] += -1 if part[1] == '/' else 1
            continue
        look = dict(bold=bold or depth['b'] > 0, italic=depth['i'] > 0)
        # a ligature of Latin letters, or a variant no font has, is set as its plain letters
        part = ''.join(lettered(char) if '\ufb00' <= char <= '\ufb06' or lacks(char, east) and lettered(char) else char for char in part)
        for word in re.findall(' |[^ ]+', part):
            # an accented letter Helvetica lacks takes the rest of its word along
            latin = any(char not in plain and 'LATIN' in named(char, '') for char in word)
            for letter in split(word):
                may |= '\u200b' in letter
                bare = hidden.sub('', letter)
                if not bare:
                    continue
                if all(char in plain for char in bare):
                    letter, name = bare, 'LiberationSans' if latin else None
                else:
                    letter = letter.replace('\u200b', '')
                    name = before = chosen(letter, east, before) or 'LiberationSans'
                last = found[-1].text if found else ''
                starts = letter != ' ' and (last == ' ' or may or last == '\u1361' or last != '' and bool(wide.match(letter) or wide.match(last))
                                            and letter[0] not in closing and last[0] not in opening)
                may = '\u200b' in letter
                found.append(Letter(letter, name and face(name, look['bold']), **look, starts=starts))
    # a space is set in the font of the word after it: alone, or at the end of a word, some programs that read a PDF miss it
    for i, (letter, after) in enumerate(zip(found, found[1:])):
        if letter.text == ' ' and after.face and not after.face.name.startswith(emoji):
            found[i] = letter._replace(face=after.face)
    return found


def helvetica(bold, italic):
    return 'Helvetica' + ('-' if bold or italic else '') + 'Bold' * bold + 'Oblique' * italic


class Text:
    """A line of the résumé broken into rows of a width, or one row when no width is given."""
    def __init__(self, text, size, speech, bold=False, width=None, marked=True):
        self.size, self.right = size, speech.right
        found = letters(text, bold, speech.east, marked)
        text = ''.join(letter.text for letter in found)
        # in a résumé that reads from the right, a line that starts with a Latin word does too
        levels = bidi.levels(text, int(bidi.right_to_left(text) or speech.right and any(bidi.kind(char) in ('R', 'AL') for char in text)))
        at, self.letters = 0, []
        for letter in found:
            self.letters.append((letter, levels[at]))
            at += len(letter.text)
        # the script without spaces that a row had to be cut in, maybe inside a word
        self.loose = ''
        self.rows = [self.parts(row) for row in self.broken(width)] if width else [self.parts(self.letters)]
        self.widths = [sum(self.width(part) for part in row) for row in self.rows]
        reaches = [part[0][0].reach(part[1], part[0][3] % 2 == 1) for row in self.rows for part in row if part[0][0]]
        self.above, self.below = (size * max(ends) for ends in zip(*reaches, (.73, .21)))

    def parts(self, row):
        """The parts of a row that are shaped as one: letters of one font, style and level, and each space."""
        while row and row[-1][0].text == ' ':
            row = row[:-1]
        found = []
        for letter, level in row:
            key = letter.face, letter.bold, letter.italic, level
            if found and found[-1][0] == key and ' ' not in (letter.text, found[-1][1]) and not letter.starts:
                found[-1][1] += letter.text
            else:
                found.append([key, letter.text])
        return found

    def width(self, part):
        (face, bold, italic, level), text = part
        return self.size * (face.width(text, level % 2 == 1) if face else stringWidth(text, helvetica(bold, italic), 1))

    def broken(self, width):
        measure = lambda row: sum(map(self.width, self.parts(row)))
        words = []
        for letter in self.letters:
            if letter[0].starts or not words:
                words.append([])
            words[-1].append(letter)
        rows, row = [], []
        for word in words:
            if row and measure(row + word) > width:
                rows.append(row)
                row = []
            while len(word) > 1 and measure(word) > width:
                fits = next((n for n in range(len(word), 1, -1) if measure(word[:n]) <= width), 1)
                if name := next((name for name, letters in unspaced.items() if letters.match(word[fits][0].text)), ''):
                    self.loose = name
                    # at least between syllables: these vowels always start one
                    fits = next((n for n in range(fits, fits // 2, -1) if word[n][0].text[0] in '\u0e40\u0e41\u0e42\u0e43\u0e44\u0ec0\u0ec1\u0ec2\u0ec3\u0ec4'), fits)
                rows.append(word[:fits])
                word = word[fits:]
            row += word
        return [*rows, row]

    def draw(self, canvas, x, y, room, leading=0):
        """Draws the rows down from the baseline y, in the room that starts at x: from its left, or from its right in a résumé
        that reads from there."""
        for row, width in zip(self.rows, self.widths):
            at = x + room - width if self.right else x
            placed = [row[place] for place in bidi.order([part[0][3] for part in row])]
            for (face, bold, italic), group in groupby(placed, key=lambda part: part[0][:3]):
                group = list(group)
                # Hebrew and Arabic have no slanted form
                slant = .2 if italic and face and group[0][0][3] % 2 == 0 else 0
                if face:
                    font = subset(canvas, face)
                    shapes = [shape for (_, _, _, level), text in group for shape in face.shaped(text, level % 2 == 1)]
                    name, shown = '/' + font.name, f'<{font.codes(shapes)}>'
                else:
                    name = canvas._doc.getInternalFontName(helvetica(bold, italic))
                    text = ''.join(''.join(bidi.mirrored.get(char, char) for char in reversed(text)) if level % 2 and not text.isalnum() else text
                                   for (_, _, _, level), text in group)
                    shown = f'({canvas._escape(text.encode("cp1252"))})'
                canvas._code.append(f'BT {name} {self.size:.4g} Tf 1 0 {slant:g} 1 {at:.2f} {y:.2f} Tm {shown} Tj ET')
                at += sum(map(self.width, group))
            y -= leading


def subset(canvas, face):
    held = vars(canvas._doc).setdefault('subsets', {})
    if face.name not in held:
        held[face.name] = Subset(face, canvas._doc)
    return held[face.name]
