"""Reads a résumé file with rules, no AI, into the document the editor takes: name, headline, contact, summary and sections of
role and paragraph blocks. It copies the file's words. What it cannot place stays as a paragraph where it was found, and
every field it is unsure of is listed for the person to check.

Files are untrusted, so the app runs this module as a process of its own, with a time and memory limit."""
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median_low

import resume_layout as layout

limits = dict(seconds=20, memory=1_500_000_000, contact=8, sections=12, blocks=80, field=4900, line=300)

month = r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|' \
        r'spring|summer|fall|autumn|winter)\.?'
year = r'(?:(?:19|20)\d{2}|[\'’]\d{2})'
point = rf'(?:{month}(?:\s+\d{{1,2}},)?,?\s*{year}|\d{{1,2}}\s*[/.]\s*(?:19|20)?\d{{2}}|(?:19|20)\d{{2}}[-/.]\d{{1,2}}(?!\d)|{year}|{month}(?=\s*[-–—]\s*{month}))'
now = r'(?:present|current|now|today|ongoing|date|till date)'
lead = r'(?:(?:expected|anticipated|graduating|graduated|graduation|completed|since|class of|exp\.)[:,]?\s+)?'
dates = re.compile(rf'(?<![\w/$.-]){lead}{point}(?:\s*(?:-|–|—|−|‒|to|through|until|\x02)\s*(?:{now}|{lead}{point}))?(?:\s*\((?:expected|anticipated)\))?(?![\w%/])', re.I)
half = re.compile(rf'{point}\s*(?:[-–—]|to|through|until)', re.I)
rest = re.compile(rf'(?:{now}|{point})', re.I)

titles = re.compile(r'''\b(?:engineer|developer|programmer|architect|analyst|scientist|manager|lead|leader|director|designer|consultant|intern|specialist|
coordinator|assistant|associate|administrator|admin|officer|president|vp|svp|evp|head|founder|cofounder|cto|ceo|cfo|coo|cio|researcher|fellow|technician|
technologist|representative|teacher|tutor|instructor|lecturer|professor|nurse|accountant|auditor|advisor|adviser|strategist|producer|editor|writer|author|
recruiter|supervisor|clerk|cashier|server|barista|captain|chair|treasurer|secretary|member|volunteer|mentor|organizer|trainee|apprentice|contractor|freelancer|
owner|partner|principal|operator|agent|planner|buyer|statistician|economist|actuary|quant|trader|sre|swe|sde|tpm|tester|expert|evangelist|advocate|
illustrator|animator|photographer|librarian|counselor|therapist|physician|pharmacist|attorney|paralegal|chef|driver|mechanic|electrician|machinist|scholar|
postdoc|staff|graduate|co-op|marketer|copywriter|controller|bookkeeper|executive|salesperson|ambassador|resident|sergeant|lieutenant|corporal|webmaster)s?\b'''.replace('\n', ''), re.I)
degrees = re.compile(r'''(?<!\w)(?:bachelor(?:['’]?s)?|master(?:['’]?s)?|doctor(?:ate)?|associate(?:['’]?s)?|diploma|certificate|certification|minor|major|degree|ged|licen[cs]e|
licenciatura|b\.?\s?s\.?c?|b\.?\s?a|b\.?\s?eng|b\.?\s?tech|b\.?\s?f\.?a|b\.?\s?b\.?a|m\.?\s?s\.?c?|m\.?\s?a|m\.?\s?eng|m\.?\s?tech|m\.?\s?f\.?a|m\.?\s?b\.?a|m\.?\s?p\.?h|
m\.?\s?phil|ph\.?\s?d|a\.?\s?a\.?s?|a\.?\s?s|j\.?\s?d|m\.?\s?d|ll\.?\s?[bm]|bootcamp|nanodegree|high school diploma)\.?(?!\w)'''.replace('\n', ''), re.I)
schools = re.compile(r'universi\w*|\bcollege|\binstitut\w*|\bschool\b|academy|polytechnic|école|escuela|hochschule|\buniv\b', re.I)
companies = re.compile(r'''\b(?:inc|llc|ltd|corp|corporation|co|company|gmbh|plc|llp|group|labs?|laborator(?:y|ies)|systems|technologies|solutions|partners|holdings|bank|
universit\w*|college|institute|hospital|clinics?|school|academy|agency|foundation|association|department|ministry|studios?|media|networks?|consulting|insurance|
capital|ventures|robotics|software|services|industries|museum|authority|center|centre|society|council|associates)\b'''.replace('\n', ''), re.I)
suffix = re.compile(r'(?:inc|llc|ltd|corp|co|gmbh|plc|llp|pllc|s\.a|jr|sr|ph\.?d|m\.?d|mba|pe|cpa)\.?', re.I)
states = 'AL|AK|AZ|AR|CA|CO|CT|DE|DC|D\\.C\\.|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|PR|RI|SC|SD|TN|TX|' \
         'UT|VT|VA|WA|WV|WI|WY|AB|BC|MB|NB|NL|NS|ON|PE|QC|SK'
regions = '''alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|
maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|
oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming|ontario|quebec|
british columbia|alberta|usa|u\\.s\\.a?\\.?|united states|us|uk|united kingdom|england|scotland|wales|ireland|canada|mexico|brazil|argentina|chile|colombia|peru|france|germany|
spain|portugal|italy|netherlands|belgium|switzerland|austria|poland|czech republic|czechia|hungary|romania|bulgaria|greece|turkey|ukraine|russia|sweden|norway|denmark|
finland|iceland|estonia|latvia|lithuania|israel|egypt|nigeria|ghana|kenya|ethiopia|south africa|morocco|tunisia|uae|united arab emirates|saudi arabia|qatar|jordan|
lebanon|pakistan|india|bangladesh|sri lanka|nepal|china|hong kong|taiwan|japan|korea|south korea|singapore|malaysia|indonesia|thailand|vietnam|philippines|australia|
new zealand'''.replace('\n', '')
city = r"[A-ZÀ-ÞŁŚŻ][\w.'’-]*(?: (?:[A-ZÀ-ÞŁŚŻ][\w.'’-]*|de|del|la|of|do|da|am|an der|upon))*"
remote = r'(?:(?:fully )?remote|hybrid|on-?site)'
zipped = r'(?:\s+\d{5}(?:-\d{4})?)?'
place = re.compile(rf'(?:{city}, ?(?:{states}|(?i:{regions})){zipped}(?:, ?(?i:{regions}))?|(?:Greater )?{city} (?:Bay )?Area|(?i:{remote})(?: ?[-–(,/] ?[\w ,.]+\)?)?)(?: ?[(/-] ?(?i:{remote})\)?)?')
tail = re.compile(rf'(?:^|[,(]\s*|\s)(?P<place>{place.pattern})\)?$')

email = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
site = re.compile(r'(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:/[^\s|•,;]*)?', re.I)
phone = re.compile(r'(?<![\w/])\+?\(?\d[\d ().\-–]{7,}\d(?:\s*(?:x|ext\.?)\s*\d+)?(?!\w)')
naming = re.compile(r'^\W*(?:e-?mail|phone|mobile|cell|tel|telephone|address|location|website|web|portfolio|linked ?in|git ?hub|p|m|e|t|c|a|l|w)\s*(?::|$)\s*', re.I)
divider = re.compile(r'\s+\*\s+|\s*[|•·●⋄◇◆∣▪■⬥\ue000-\uf8ff\ufffd]\s*|\s{2,}|\s+[/–—-]\s+')
breaks = re.compile(r'\s*[|•·●∣▪]\s*|\s{2,}|\s+[–—-]+\s+|\s*—\s*|\s+@\s+|\s+at\s+(?=[A-ZÀ-Þ0-9])|\s+/\s+')
note = re.compile(r'^(?:technolog\w+|tech(?:nical)? stack|tech|tools?(?: used)?|stack|environment|skills|key skills|gpa|cgpa|honou?rs|awards?|thesis|dissertation|advisor|'
                  r'(?:relevant |related |selected )?course ?work|courses|activities|focus|concentration|dean|(?:summa|magna|cum)\b|links?|github|website|demo)\b[^:]{0,24}(?::|\blaude\b|list\b|\d)|^minor(?:ed)? in\b|^\d\.\d+ gpa', re.I)
# the second half of a compound such as "end-to-end" or "hand-rolled", whose hyphen stays when a line breaks there
compound = set('''based driven facing level time end up off on in out by to of side wide free ready scale source house term quality party learn aware specific oriented first
only tested owned rolled sized service value right left stage day week month year hour minute person user page line down over through read write site sensitive friendly
native like less grade class speed cost risk effort performance availability latency throughput language platform functional'''.split())
starts = set('''non self cross multi real high low long short front back full half open co pre post re anti semi well end on off e by in single two three four five six seven
eight nine ten first second third large small near data event test user customer client server state best all ex sub inter micro machine deep hands go'''.split())


@dataclass
class Item:
    """One bullet or one line of the file, whole again where the file wrapped it."""
    cells: list
    bullet: bool
    bold: bool
    gap: float
    look: tuple = ()
    edge: float = 0
    unsure: bool = False

    @property
    def text(self):
        return squeeze((' ' if self.bullet else ', ').join(self.cells))


@dataclass
class Section:
    title: str
    kind: str
    lines: list


def squeeze(text):
    return re.sub(r'\s+', ' ', text).strip()


class Reader:
    def __init__(self, lines, broken=True):
        self.lines, self.broken = [line for line in lines if not re.fullmatch(r'page \d+(?: of \d+)?', line.text.strip(), re.I)], broken
        lines = self.lines
        self.words = {w for line in lines for w in re.findall(r'[\w-]+', line.text.lower())}
        # whether wrapped lines of a bullet start under its text or under the bullet
        self.hangs = not any(a.bullet and not b.bullet and b.wraps and a.page == b.page and b.x0 < a.edge + 0.5 * b.size and b.text[0].islower()
                             for a, b in zip(lines, lines[1:]))
        self.typed = bool(lines) and lines[0].size == 1
        self.body = median_low([line.size for line in lines for _ in line.text])

    # sections

    def look(self, line):
        letters = re.sub(r'[\W\d_]', '', line.cells[0].text)
        return round(line.size * 2) / 2, line.cells[0].bold, letters.isupper(), line.style

    def split(self):
        """The lines above the first heading, then each section."""
        self.whole_headings()
        plain = len({self.look(line)[:2] + self.look(line)[3:] for line in self.lines}) == 1
        named = {id(line): layout.heading(line.cells[0].text) for line in self.lines if not line.bullet}
        def stands(line):
            size, bold, capitals, style = self.look(line)
            return plain or bold or capitals or size > self.body + 0.4 or re.match('heading|title', style, re.I) or line.gap > 1.25
        sure = [line for line in self.lines if (found := named.get(id(line))) and found[1] and len(line.cells) == 1 and stands(line)]
        margin = [line for line in self.lines if (found := named.get(id(line))) and found[1] and len(line.cells) > 1 and stands(line)
                  and layout.heading(line.text) is None and line.cells[1].x0 - line.cells[0].x1 > line.size]
        # a plain name such as "Education" is enough where no styled heading says it
        said = {named[id(line)][0] for line in sure + margin}
        sure += [line for line in self.lines if (found := named.get(id(line))) and found[0] in ('experience', 'education', 'skills', 'summary', 'projects')
                 and len(line.cells) == 1 and found[0] not in said and len(line.text.split()) <= 3]
        looks = [self.look(line) for line in sure or margin]
        common = {look for look in looks if looks.count(look) >= max(1, max(map(looks.count, looks)) / 2)}
        known = {id(line) for line in sure}
        labels = {id(line) for line in margin} if len(margin) > len(sure) else set()
        first = next((n for n, line in enumerate(self.lines) if id(line) in known | labels), len(self.lines))
        # above the first known heading, only what bullets or dates follow
        led = {id(line) for n, line in enumerate(self.lines) if n > first or any(later.bullet or self.ranged(later.text) for later in self.lines[n + 1:n + 4])}
        same = [line for line in self.lines if id(line) in led and id(line) not in known and not line.bullet and self.look(line) in common]
        fresh = [line for line in same if len(line.cells) == 1 and len(line.text) < 45 and not dates.search(line.text) and line.text[-1:] not in '.,;:']
        # a style the headings share with company names or titles says nothing
        order = {id(line): n for n, line in enumerate(self.lines)}
        after = [line for line in fresh if order[id(line)] and id(self.lines[order[id(line)] - 1]) in known | {id(other) for other in fresh}]
        if plain or len(fresh) > max(8, len(known) + 1) or len(after) > 1 or any(dates.search(line.text) for line in same):
            fresh = [line for line in fresh if named.get(id(line))]
        known |= {id(line) for line in fresh}
        labels |= {id(line) for line in same if labels and named.get(id(line)) and len(line.cells) > 1}
        taken = {named[key][0] for key in known if named.get(key)}

        top, sections = [], []
        current = None
        for n, line in enumerate(self.lines):
            if line.side:
                current = None
            text = line.cells[0].text
            after = self.lines[n + 1] if n + 1 < len(self.lines) else None
            run_in = re.match(r'([^:]{4,30}):\s+(.+)', line.text) if not line.bullet and line.cells[0].bold or plain else None
            kind = layout.heading(run_in[1]) if run_in else None
            if id(line) in known and (named.get(id(line)) or (not current or current.lines) and after and not after.side):
                current = Section(self.bared(text), (named.get(id(line)) or (layout.hint(text),))[0], [])
                sections.append(current)
            elif id(line) in labels:
                current = Section(self.bared(text), named[id(line)][0], [])
                sections.append(current)
                line.cells.pop(0)
                current.lines.append(line)
            elif kind and kind[1] and kind[0] not in taken and (not current or current.kind != 'skills') and kind[0] in ('skills', 'education', 'certifications', 'summary'):
                current = Section(run_in[1], kind[0], [])
                sections.append(current)
                line.cells = [layout.Cell(run_in[2], line.x0, line.x1)]
                current.lines.append(line)
            else:
                (current.lines if current else top).append(line)
        return top, sections

    def whole_headings(self):
        """Joins a heading that wraps in a narrow column, beside other text or not."""
        for a, b in zip(self.lines, self.lines[1:]):
            first, second = a.cells[0], b.cells[0]
            if a.bullet or b.bullet or (len(a.cells) > 1) != (len(b.cells) > 1) or abs(first.x0 - second.x0) > 1 or self.look(a) != self.look(b) or a.page != b.page or not b.wraps:
                continue
            alone, both = layout.heading(first.text), layout.heading(f'{first.text} {second.text}')
            if both and both[1] and not (alone and alone[1]) and len(a.cells) < 3 and (first.bold or first.text.isupper()):
                first.text += ' ' + second.text
                b.cells.pop(0)
        self.lines = [line for line in self.lines if line.cells]

    def bared(self, text):
        return re.sub(r'^[\W_]+|[^\w)]+$', '', text)

    def ranged(self, text):
        return any(re.search(rf'(?:-|–|—|−|‒|\bto|\bthrough|\buntil)\s*(?:{now}|{lead}{point})$', m[0], re.I) for m in dates.finditer(text))

    def unnamed(self, lines):
        """Splits lines where roles start with no heading to say so."""
        at = next((n for n, line in enumerate(lines) if self.ranged(line.text) or line.bullet and n > 1 and len(line.text.split()) > 4
                   and not any(pattern.search(line.text) for pattern in (email, phone))), len(lines))
        # the title and company may be above the dates
        for _ in range(2):
            above = lines[at - 1] if 1 < at < len(lines) else None
            if above and len(above.text.split()) < 8 and above.text[-1] != '.' and not email.search(above.text) and not phone.search(above.text) and above.size < self.body * 1.35:
                at -= 1
        return lines[:at], lines[at:]

    # wrapped lines

    def join(self, before, after):
        """Two parts of a wrapped line, and whether it is a guess that a hyphen at the break only marked it."""
        found = re.search(r'([\w-]*[^\W\d_]+)-$', before)
        ahead = re.match(r'[^\W\d_]+', after)
        if not found:
            # scripts written without spaces break a line anywhere
            return before + ('' if layout.unspaced.match(before[-1:]) and (layout.unspaced.match(after) or before[-1] in '、。，．：；！？）」』】》') else ' ') + after, False
        kept = before + after
        left, right = found[1].split('-')[-1], ahead[0] if ahead else ''
        if not right or not right[0].islower() or not self.broken or left != found[1]:
            return kept, False
        joined = before[:-1] + after
        if (left + right).lower() in self.words:
            return joined, False
        if f'{left}-{right}'.lower() in self.words or len(right) < 3 or right in compound or left.lower() in starts:
            return kept, False
        return joined, True

    def items(self, lines):
        found, last, waiting = [], None, None
        for line in lines:
            if not line.cells or not line.text.strip():
                waiting = line
                continue
            if waiting:
                line.bullet, waiting = line.bullet or waiting.bullet, None
            if last and self.continues(found[-1], last, line):
                item = found[-1]
                text, guess = self.join(item.cells[-1], line.cells[0].text)
                item.cells = [*item.cells[:-1], text, *(cell.text for cell in line.cells[1:])]
                item.unsure |= guess
            elif last and not line.bullet and half.fullmatch(last.cells[0].text) and rest.fullmatch(line.cells[0].text):
                # dates that wrap in a narrow column of their own
                found[-1].cells[0] += ' ' + line.cells.pop(0).text
                if not line.cells:
                    continue
                found.append(self.item(line))
            else:
                found.append(self.item(line))
            last = line
        return found

    def item(self, line):
        return Item([cell.text for cell in line.cells], line.bullet, line.bold, line.gap, self.look(line), line.edge)

    def continues(self, item, last, line):
        if line.bullet or not line.wraps or line.side or line.gap > 1.7 and line.page == last.page:
            return False
        text, start = last.text, line.cells[0].text
        room = last.right - last.x1
        width = (line.cells[0].x1 - line.cells[0].x0) / max(len(start), 1)
        full = room < (len(start.split()[0]) + 1) * width + 1
        if item.bullet:
            if len(line.cells) > 1 and dates.search(line.cells[-1].text) or line.bold and not last.bold:
                return False
            hangs = line.x0 > item.edge + 0.5 * line.size
            if self.typed and not hangs:
                return text[-1:] not in '.!?:' and (start[:1].islower() or full and not dates.search(line.text))
            return hangs or full and not self.hangs and line.x0 >= last.edge - 0.3 * line.size and not dates.fullmatch(start)
        if len(last.cells) > 1 or len(line.cells) > 1 or not full or abs(line.x0 - last.x0) > 0.5 * line.size or line.bold != last.bold or abs(line.size - last.size) > 0.6:
            return False
        if text[-1:] in '-,–—&(' or start[:1].islower() or half.search(text[-14:]) and rest.match(start):
            return True
        return len(text.split()) >= 3 and (len(text) >= 40 and not dates.search(text[-24:]) or text[-1:] not in '.!?' and not dates.search(start) and len(text) < 40 and last.right - last.x0 < 220)

    # the parts of a role

    def parts(self, item, school=False):
        """The dates of a line and its other parts, each a place, a title or something else such as a company."""
        found, spans = [], []
        # nothing this long names a role, and the patterns are slow on it
        for text in item.cells if len(item.text) <= limits['line'] else []:
            matches = [m for m in dates.finditer(text) if self.dated(text, m)]
            for m in reversed(matches):
                spans.insert(0, squeeze(m[0]))
                text = text[:m.start()] + '  ' + text[m.end():]
            for piece in breaks.split(re.sub(r'\(\s*\)|\[\s*\]', '  ', text)):
                piece = squeeze(piece).strip(' ,;:|–—').strip()
                piece = piece[1:-1].strip() if piece[:1] == '(' and piece[-1:] == ')' and ')' not in piece[:-1] else piece
                if re.search(r'\w', piece):
                    found += self.placed(piece, school)
        return spans, found

    def dated(self, text, m):
        """Whether a date stands apart from the words around it, unlike "since 2019" in a sentence."""
        before, after = text[:m.start()].rstrip(), text[m.end():].strip()
        return bool(self.ranged(m[0]) or not before or not re.search(r'\w', after) or before[-1] in '|,(•·–—' or text[:m.start()][-2:].isspace())

    def placed(self, text, school):
        if place.fullmatch(text):
            return [('place', text)]
        found = tail.search(text)
        if found and found.start() and (text[found.start()] in ',(' or not re.search(rf'\b{city}$', text[:found.start()].rstrip())):
            before = text[:found.start()].strip(' ,(-–')
            return [*(self.named(before, school) if before else []), ('place', found['place'])]
        return self.named(text, school)

    def named(self, text, school):
        """A part as a title or a company. "Company, Title" is cut in two; "Title, Company" is already in order."""
        title, group = (degrees, schools) if school else (titles, companies)
        pieces = []
        for piece in re.split(r',\s+', text):
            if pieces and (suffix.fullmatch(piece) or not piece):
                pieces[-1][1] += ', ' + piece
            else:
                hit = bool(title.search(piece))
                if hit and (org := [m.start() for m in group.finditer(piece)]):
                    # "Software Engineer II" is a title and "Engineering Associates Inc" is not: the later word decides
                    hit = max(m.start() for m in title.finditer(piece)) > org[-1] or bool(re.search(rf'(?:{title.pattern}) (?:of|for) ', piece, re.I))
                pieces.append([hit, piece])
        if not any(hit for hit, _ in pieces):
            return [('name', text)]
        first = next(n for n, (hit, _) in enumerate(pieces) if hit)
        after = [piece for _, piece in pieces[first:]]
        cut = next((n for n, piece in enumerate(after) if n and group.search(piece) and not title.search(piece)), None)
        found = [('name', ', '.join(piece for _, piece in pieces[:first]))] if first else []
        found.append(('title', ', '.join(after[:cut])))
        return found + ([('name', ', '.join(after[cut:]))] if cut else [])

    # sections as blocks

    def roles(self, items, school=False):
        """Blocks for a section of dated entries. The lines above an entry's bullets name it, in any order and across up to
        three lines or so; a company line above several titles belongs to each of them."""
        entries, entry, owner = [], None, None
        def fresh():
            entry = dict(title=[], name=[], place=[], dates=[], order=[], body=[], unsure=False, apart=None, lines=0)
            entries.append(entry)
            return entry
        for n, item in enumerate(items):
            spans, parts = ([], []) if item.bullet else self.parts(item, school)
            words = len(item.text.split())
            sentence = not spans and (words > 16 or item.text[-1:] == '.' and not suffix.fullmatch(item.text.split()[-1])
                                      and (words > 5 or words > 2 and 'title' not in {k for k, _ in parts}))
            if item.bullet or not (spans or parts) or note.match(item.text) and entry or sentence:
                entry = entry or fresh()
                entry['body'].append(item)
                continue
            has = {kind for kind, _ in parts} | ({'dates'} if spans else set())
            if entry and not self.belongs(entry, has, item, items[n + 1:n + 3], school, spans):
                entry = None
            if not entry:
                entry = fresh()
            if entry['body'] and entry['lines']:
                entry['body'].append(item)
                continue
            entry['lines'] += 1
            entry['look'] = entry.get('look', item.look)
            if has <= {'name', 'place', 'dates'} and 'name' in has and not entry['title']:
                entry['apart'] = True
            entry['dates'] += spans
            entry['unsure'] |= not school and 'title' in has and len(entry['title']) > 0 and not entry['name']
            for kind, text in parts:
                entry[kind].append(text)
                entry['order'].append(kind)
        self.settle(entries, school)
        blocks = []
        for entry in entries:
            if not entry['lines']:
                blocks += [self.line(item, school) for item in entry['body']]
                continue
            if entry['title'] and entry['name'] and entry['apart']:
                owner = entry
            elif entry['name']:
                owner = None
            name, where = entry['name'], entry['place']
            if entry['title'] and not name and entry['order'][0] == 'place':
                # "Contoso, Texas" on a line of its own reads like a city
                name, where = where[:1], where[1:]
                entry['unsure'] = True
            if not name and len(entry['title']) == 1 and owner and not school:
                name, where = owner['name'], where or owner['place']
            text = ', '.join(entry['title'] + name + where)
            spans = entry['dates']
            head = dict(kind='role', text=text, date=spans[-1] if spans else '', bullet=False)
            wrong = [part for part, bad in (('text', entry['unsure'] or not (entry['title'] and (name or ', ' in entry['title'][0]))), ('date', not spans)) if bad]
            blocks.append((head, wrong))
            # the dates of a whole company above those of one role at it
            blocks += [(dict(kind='paragraph', text=span, date='', bullet=False), ['text']) for span in spans[:-1]]
            blocks += [self.line(item, school) for item in entry['body']]
        return blocks

    def within(self, inner, outer):
        years = [[int(y) if y.isdigit() else 9999 for y in re.findall(rf'(?:19|20)\d\d|{now}', span, re.I)] for span in (inner, outer)]
        return all(years) and years[1][0] <= years[0][0] and years[0][-1] <= years[1][-1]

    def belongs(self, entry, has, item, ahead, school, spans):
        """Whether a line goes on naming the entry above it."""
        if not entry['lines']:
            return False
        if entry['body']:
            # a line after the bullets starts the next entry, unless nothing about it looks like one
            return not ('dates' in has or 'title' in has or item.look == entry['look'] or any(not a.bullet and dates.search(a.text) for a in ahead[:1])
                        or ahead and ahead[0].bullet)
        full = entry['title'] and entry['dates'] and (entry['name'] or 'name' not in has or 'title' in has)
        if full and ('title' in has or 'dates' in has):
            return False
        if entry['title'] and entry['dates'] and entry['name'] and 'name' in has:
            return False
        if 'title' in has and entry['title'] and (entry['name'] or school) and 'dates' in has:
            return False
        if 'dates' in has and entry['dates'] and (entry['title'] or 'title' not in has or not self.within(spans[-1], entry['dates'][0])):
            return False
        if entry['title'] and entry['name'] and has <= {'name', 'place'} and 'name' in has and ahead and not ahead[0].bullet \
                and 'title' in {kind for kind, _ in self.parts(ahead[0], school)[1]}:
            return False
        return True

    def settle(self, entries, school):
        """Entries whose title no word list knows follow the order, title or company first, of the résumé's other entries."""
        sure = [entry['order'].index('title') < entry['order'].index('name') for entry in entries if entry['title'] and entry['name']]
        first = sum(sure) * 2 >= len(sure) if sure else school is False
        for entry in entries:
            if entry['title'] or not entry['name']:
                continue
            names = entry['name']
            if len(names) == 1 and ', ' in names[0]:
                names = names[0].split(', ', 1)
            if len(names) > 1:
                entry['title'] = [names.pop(0 if first else 1)]
                entry['name'] = names
                entry['apart'] = False
            entry['unsure'] = True

    def line(self, item, short=False):
        text = item.text
        return dict(kind='paragraph', text=text, date='', bullet=item.bullet and not (short and len(text.split()) < 8)), ['text'] if item.unsure else []

    def projects(self, items):
        """A project's name line stays as written, apart from its dates."""
        blocks = []
        for n, item in enumerate(items):
            after = items[n + 1] if n + 1 < len(items) else None
            words = len(item.text.split())
            spans = [m for text in item.cells for m in dates.finditer(text) if self.dated(text, m)]
            named = not item.bullet and not note.match(item.text) and (spans or item.bold or after and after.bullet or item.gap > 1.3) and (words < 16 or spans) \
                and not (item.text[-1:] == '.' and words > 5)
            if not named:
                blocks.append(self.line(item))
                continue
            span = squeeze(spans[-1][0]) if spans else ''
            texts = [re.sub(r'\(\s*\)', '', text.replace(spans[-1][0], '') if spans else text).strip(' |,–—•·') for text in item.cells]
            text = ', '.join(squeeze(text) for text in texts if re.search(r'\w', text))
            if text:
                blocks.append((dict(kind='role', text=text, date=span, bullet=False), []))
            elif blocks and blocks[-1][0]['kind'] == 'role' and not blocks[-1][0]['date']:
                blocks[-1][0]['date'] = span
            else:
                blocks.append(self.line(item))
        return blocks

    def skills(self, items):
        """A line per group of skills. Single skills on lines or in cells of their own are put on one line with commas."""
        rows, label = [], None
        for n, item in enumerate(items):
            cells = [squeeze(cell).strip() for cell in item.cells]
            text = item.text
            alone = len(cells) == 1 and not re.search(r'[,;•|]|:.', text) and len(text.split()) <= 4 and text[-1:] != '.'
            if len(cells) > 1 and all(len(cell.split()) <= 4 and ',' not in cell for cell in cells) and not cells[0].endswith(':'):
                alone, text = True, ', '.join(cells)
            elif len(cells) > 1:
                text = cells[0].rstrip(':') + ': ' + ', '.join(cells[1:])
            # a line above bullets names them, also in text that shows no bold
            above = text.endswith(':') or item.bold and not all(other.bold for other in items) or any(after.bullet for after in items[n + 1:n + 2])
            if alone and above and not item.bullet:
                label = [text.rstrip(': '), 'label']
                rows.append(label)
            elif label and not re.match(r'[^,]{2,40}:', text):
                label[0] += (': ' if label[1] == 'label' else ', ') + text
                label[1] = 'open'
            elif alone and rows and rows[-1][1] == 'list':
                rows[-1][0] += ', ' + text
            else:
                label = None
                rows.append([text, 'list' if alone else 'line'])
        return [(dict(kind='paragraph', text=text, date='', bullet=False), []) for text, _ in rows]

    # the top of the page

    def contact(self, lines, found, header=False):
        """Takes contact details out of lines and gives back what is not one."""
        kept, previous = [], None
        for line in lines:
            if previous and len(line.cells) == 1 and re.fullmatch(r'[\w/-]+', line.text) and re.search(rf'(?:{site.pattern})[-/_]$|{site.pattern}(?<=[-/_])$', previous.text, re.I) \
                    and not (line.links and previous.links):
                previous.cells[-1].text += line.text
                continue
            if previous and line.links and previous.links and line.links[0][1] == previous.links[-1][1] and not line.side:
                # one address over two lines
                url, start = line.links[0][1], line.links.pop(0)[0]
                previous.links[-1] = previous.links[-1][0] + start, url
                previous.cells[-1].text += line.cells[0].text[:len(start)]
                line.cells[0].text = line.cells[0].text[len(start):].strip()
                if not line.text.strip():
                    continue
            previous = line
            kept.append(line)
        left = []
        for line in kept:
            if len(line.text) > limits['line']:
                left.append((line, [squeeze(line.text)]))
                continue
            pieces = [piece for cell in line.cells for piece in divider.split(cell.text) if re.search(r'\w', piece or '')]
            reached = any(email.search(p) or phone.search(p) or self.link(p, line.links) for p in pieces)
            others, split = [], False
            for piece in pieces:
                rest_of = piece
                linked = self.link(piece, line.links)
                matches = [m for pattern in (email, site, phone) for m in pattern.finditer(piece)]
                spans = []
                for m in matches:
                    if any(m.start() < end and start < m.end() for start, end in spans) or m.re is site and not self.link(m[0], line.links) and not self.web(m[0]):
                        continue
                    spans.append(m.span())
                if not spans and linked:
                    found.append([squeeze(naming.sub('', piece) or piece), self.safe(linked)])
                    continue
                for start, end in sorted(spans):
                    value = piece[start:end].strip()
                    url = self.link(value, line.links)
                    if email.fullmatch(value):
                        url = f'mailto:{value}'
                    elif phone.fullmatch(value):
                        url = 'tel:' + ('+' if '+' in value else '') + re.sub(r'\D', '', re.split(r'(?i)x|ext', value)[0])
                    found.append([squeeze(value), self.safe(url or value)])
                for start, end in sorted(spans, reverse=True):
                    rest_of = rest_of[:start] + '  ' + rest_of[end:]
                if not spans and header and (found_at := tail.search(piece)) and found_at.start() and piece[found_at.start()] == ',':
                    found.append([found_at['place'], ''])
                    rest_of, split = piece[:found_at.start()], True
                for text in re.split(r'\s{2,}', rest_of):
                    text = naming.sub('', text) if spans else text
                    text = squeeze(re.sub(r'^\W*(?:address|location)\s*:\s*', '', text, flags=re.I)).strip(' ,;|–—')
                    if not re.search(r'\w', text):
                        continue
                    if place.fullmatch(text) or re.match(r'\d+ \w+.*\b(?:st|street|ave|avenue|rd|road|blvd|dr|drive|ln|lane|way|apt)\b', text, re.I):
                        found.append([text, ''])
                    elif reached and len(text.split()) <= 5 and not titles.search(text) and line.size < self.body * 1.35:
                        found.append([text, ''])
                    else:
                        others.append(text)
            if others:
                # nothing on the line was a contact detail, so it stays whole
                left.append((line, [squeeze(line.text)] if len(others) == len(pieces) and not split else others))
        return left

    def web(self, text):
        return text.lower().startswith(('http', 'www.')) or '/' in text or bool(re.search(r'\.(?:com|org|net|io|dev|me|ai|app|co|edu|gov|tech|design|page|info|us|uk|ca|de|fr)$', text, re.I))

    def link(self, text, links):
        text = text.strip().lower()
        return next((url for said, url in links if said.strip() and (said.strip().lower() in text or text in said.lower())), None)

    @staticmethod
    def safe(url):
        url = re.sub(r'^http://', 'https://', url.strip(), flags=re.I)
        if re.match(r'(?:https://|mailto:|tel:)', url, re.I):
            return url
        return '' if re.match(r'[a-z][a-z0-9+.-]*:', url, re.I) else 'https://' + url

    def header(self, lines, doc, check):
        """The name, headline, contact row and summary above the first heading."""
        lines = [line for line in lines if not re.fullmatch(r'(?:résumé|resume|curriculum vitae|cv)', line.text.strip(), re.I)]
        said = lambda cell: re.sub(r'\s*\((?:he|she|they)/[^)]*\)', '', cell.text)
        able = [(line, cell) for line in lines for cell in line.cells if not re.search(r'[@\d:/|]', said(cell)) and len(cell.text) < 80 and 1 <= len(cell.text.split()) <= 6
                and re.search(r'\w\w', cell.text) and not place.fullmatch(cell.text.strip())]
        styled = next(((line, cell) for line, cell in able if line.style.lower() == 'title'), None)
        most = max((line.size for line, _ in able), default=0)
        line, cell = styled or next(((line, cell) for line, cell in able if line.size > most - 0.6), (None, None))
        if cell:
            doc['name'] = squeeze(said(cell))
            pronouns = re.search(r'\(((?:he|she|they)/[^)]*)\)', cell.text)
            line.cells.remove(cell)
            at = lines.index(line)
            follow = lines[at + 1] if at + 1 < len(lines) else None
            if follow and not line.cells and abs(follow.size - line.size) < 0.6 and most > self.body * 1.4 and len(doc['name'].split()) < 3 and len(follow.text.split()) < 3:
                doc['name'] += ' ' + squeeze(follow.text)
                lines.remove(follow)
            if not styled and not (len(doc['name'].split()) > 1 and (line.size > self.body + 1 or at == 0)):
                check.append('name')
        else:
            check.append('name')
        left = self.contact([line for line in lines if line.cells], doc['contact'], True)
        if cell and pronouns:
            doc['contact'].append([pronouns[1], ''])
        prose = []
        for line, texts in left:
            for text in texts:
                if text.lower() == doc['name'].lower():
                    continue
                if not doc['headline'] and not prose and len(text) <= 120 and not (text[-1:] == '.' and len(text.split()) > 6):
                    doc['headline'] = text
                    self.after = line
                elif doc['headline'] and not prose and len(texts) > 1 and self.after is line:
                    doc['headline'] += ' | ' + text
                else:
                    prose.append((line, text))
        text = ''
        for line, more in prose:
            text = self.join(text, more)[0] if text else more
        doc['summary'] = text

    # everything

    def document(self):
        doc, check = dict(name='', headline='', contact=[], summary='', sections=[]), []
        top, sections = self.split()
        top, rest_of = self.unnamed(top)
        if rest_of:
            sections.insert(0, Section('Experience', 'experience', rest_of))
        for n, section in enumerate(sections):
            if section.kind == 'contact':
                section.lines, rest_of = self.unnamed(section.lines)
                if rest_of and n and not sections[n - 1].lines:
                    sections[n - 1].lines = rest_of
                elif rest_of:
                    sections.insert(n + 1, Section('Experience', 'experience', rest_of))
        whole = [re.sub(naming.pattern.replace('^\\W*', r'\b'), ' ', line.text, flags=re.I) for line in top]
        self.header(top, doc, check)
        header = lambda: self.bare(' '.join([doc['name'], doc['headline'], doc['summary'], *(text for item in doc['contact'] for text in item)]))
        for text in self.missing(whole, header()):
            doc['summary'] += (' ' if doc['summary'] else '') + text
            check.append('summary')
        used = set()
        for section in sections:
            section.lines = [line for line in section.lines if line.text.lower() != doc['name'].lower()]
            whole = [line.text for line in section.lines]
            kind, items = section.kind, None
            if kind == 'contact':
                left = self.contact(section.lines, doc['contact'])
                blocks = [(dict(kind='paragraph', text=text, date='', bullet=False), ['text']) for _, texts in left for text in texts]
            else:
                items = self.items(section.lines)
                if kind == 'summary' and not any(item.bullet for item in items):
                    doc['summary'] = ' '.join(filter(None, [doc['summary'], *(item.text for item in items)]))
                    check += ['summary'] * any(item.unsure for item in items)
                    continue
                entries = sum(not item.bullet and bool(dates.search(item.text)) for item in items) and any(item.bullet for item in items)
                if kind in ('experience', 'education') or kind in ('volunteer', 'other') and entries:
                    blocks = self.roles(items, kind == 'education')
                elif kind == 'projects':
                    blocks = self.projects(items)
                elif kind in ('skills', 'tools'):
                    blocks = self.skills(items)
                else:
                    blocks = [self.line(item, True) for item in items]
            kept = self.bare(' '.join(block['text'] + ' ' + block['date'] for block, _ in blocks)) + header()
            blocks += [(dict(kind='paragraph', text=text, date='', bullet=False), ['text']) for text in self.missing(whole, kept)]
            if kind in ('skills', 'tools'):
                import resume_json  # it reads this module
                for block, _ in blocks:
                    block['text'] = resume_json.skill(block['text'])
            title = section.title.upper()
            standard = dict(experience='EXPERIENCE', skills='TECHNICAL SKILLS', education='EDUCATION').get(kind)
            if standard and standard not in used and self.plainly(section.title, kind):
                title = standard
            if not blocks:
                if not layout.heading(section.title) and doc['sections']:
                    doc['sections'][-1]['blocks'].append((dict(kind='paragraph', text=section.title, date='', bullet=False), ['text']))
                continue
            same = next((other for other in doc['sections'] if other['title'] == title), None)
            if same:
                same['blocks'] += blocks
            else:
                doc['sections'].append(dict(title=title, blocks=blocks))
            used.add(title)
        return self.fit(doc, check)

    def bare(self, text):
        return re.sub(r'[\W_]+', '', text.lower())

    def missing(self, lines, kept):
        """The text of the lines that did not reach the document, so none is lost."""
        return [squeeze(text) for text in lines if any(piece.lower() != 'at' and self.bare(piece) not in kept for piece in re.split(r'[\s-]+', text))]

    @staticmethod
    def plainly(title, kind):
        """Whether a heading only names the usual section, so the usual name says as much."""
        found = {k for k, pattern in layout.vocabulary.items() if any(pattern.fullmatch(w) for w in re.findall(r'\w+', title.lower()))}
        return found <= {kind, 'courses', 'tools', 'summary'} | ({'education'} if kind == 'experience' else set())

    @staticmethod
    def fit(doc, check):
        """The document within the editor's limits, and the addresses of the fields to check."""
        for extra in doc['contact'][limits['contact']:]:
            doc['summary'] += (' ' if doc['summary'] else '') + ' '.join(filter(None, extra))
            check.append('summary')
        doc['contact'] = doc['contact'][:limits['contact']]
        if len(doc['summary']) > limits['field']:
            doc['sections'].insert(0, dict(title='SUMMARY', blocks=[(dict(kind='paragraph', text=doc['summary'], date='', bullet=False), ['text'])]))
            doc['summary'], check = '', [at for at in check if at != 'summary']
        first, over = doc['sections'][:limits['sections']], doc['sections'][limits['sections']:]
        for section in over:
            first[-1]['blocks'] += [(dict(kind='paragraph', text=section['title'], date='', bullet=False), ['text']), *section['blocks']]
        for s, section in enumerate(first):
            found, blocks = section['blocks'], []
            if len(found) > limits['blocks']:
                # more lines than the editor takes: at the end several share one
                kept, share = limits['blocks'] // 2, math.ceil(2.5 * len(found) / limits['blocks'])
                found = found[:kept] + [(dict(kind='paragraph', text=' '.join(filter(None, (part for block, _ in found[n:n + share] for part in (block['text'], block['date'])))),
                                              date='', bullet=False), ['text']) for n in range(kept, len(found), share)]
            for block, wrong in found:
                while len(block['text']) > limits['field']:
                    cut = max(block['text'].rfind(' ', 0, limits['field']), 0) or limits['field']
                    blocks.append((dict(block, text=block['text'][:cut]), wrong))
                    block = dict(block, text=block['text'][cut:].strip(), kind='paragraph', date='')
                blocks.append((block, wrong))
            section['blocks'] = [block for block, _ in blocks]
            check += [f'{s}.{b}' + ('.date' if part == 'date' else '') for b, (_, wrong) in enumerate(blocks) for part in wrong]
        doc['sections'] = first
        return doc, list(dict.fromkeys(check))


def read(kind, content):
    """The text of a résumé, its document, the fields to check, and whether it was cut off at a limit."""
    if kind == 'json':
        import resume_json  # it reads this module
        return resume_json.read(content)
    broken = True
    if kind == 'pdf':
        lines, cut, broken = layout.pdf(content)
    else:
        lines, cut = layout.docx(content) if kind == 'docx' else layout.pasted(content.decode())
    text = '\n'.join(('• ' if line.bullet else '') + '\t'.join(cell.text for cell in line.cells) for line in lines)
    if not re.search(r'\w', text):
        return dict(text='', document=None, check=[], cut=cut)
    document, check = Reader(lines, broken).document()
    return dict(text=text[:layout.limits['text']], document=document, check=check, cut=cut or len(text) > layout.limits['text'])


class Unreadable(ValueError):
    pass


def ask(kind, content):
    """read() in a process of its own, so a hostile file can neither hold the app nor crash it."""
    try:
        done = subprocess.run([sys.executable, '-E', '-s', '-B', '-X', 'utf8', Path(__file__).resolve(), kind], input=content, capture_output=True, timeout=limits['seconds'],
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        raise Unreadable('timeout') from None
    if done.returncode:
        raise Unreadable(done.stderr.decode('utf-8', 'replace').strip().rpartition('\n')[2][:200])
    return json.loads(done.stdout)


if __name__ == '__main__':
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (limits['seconds'], limits['seconds']))
        if sys.platform == 'linux':
            resource.setrlimit(resource.RLIMIT_AS, (limits['memory'], limits['memory']))
    sys.stdout.write(json.dumps(read(sys.argv[1], sys.stdin.buffer.read())))
