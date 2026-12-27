"""Résumés as JSON. Reads the JSON Resume format (https://jsonresume.org/schema) and what Reactive Resume exports, version 4
and later, into the document the editor takes, and writes a document as JSON Resume.

`write` puts the words in standard fields. What those can't hold, such as a section's own title, the spelling of a date or
which lines are bullets, goes beside them in `custom.jobbuffet`, so reading the file gives the same document. A note there
that no longer fits the standard fields, because another program changed them, is ignored."""
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import quote

import resume_file
import resume_layout as layout

schema = 'https://raw.githubusercontent.com/jsonresume/jsonresume.org/master/packages/schema/schema.json'
limits = dict(depth=30, text=layout.limits['text'], field=resume_file.limits['field'])


@dataclass
class Kind:
    title: str
    heads: tuple = ()  # the fields a role line is made of, in order
    body: str = 'summary'
    date: str = ''  # the field of a single date; without one there is a start and an end
    bullets: bool = False
    more: dict = field(default_factory=dict)  # the other standard fields, each written as a line "Label: value"
    row: tuple = ()  # name, level and keywords, for the kinds that are rows and not entries


kinds = dict(
    work=Kind('EXPERIENCE', ('position', 'name', 'location'), bullets=True, more=dict(type=str, keywords=list)),
    projects=Kind('PROJECTS', ('name', 'entity'), 'description', bullets=True, more=dict(type=str, roles=list, keywords=list)),
    skills=Kind('TECHNICAL SKILLS', row=('name', 'level', 'keywords')),
    education=Kind('EDUCATION', ('studyType', 'area', 'institution', 'location'), more=dict(score=str, courses=list)),
    certificates=Kind('CERTIFICATIONS', ('name', 'issuer'), date='date', more=dict(credentialId=str)),
    awards=Kind('AWARDS', ('title', 'awarder'), date='date'),
    publications=Kind('PUBLICATIONS', ('name', 'publisher'), date='releaseDate', more=dict(authors=list, type=str, volume=str, issue=str, pages=str)),
    volunteer=Kind('VOLUNTEERING', ('position', 'organization', 'location'), bullets=True),
    languages=Kind('LANGUAGES', row=('language', 'fluency', '')),
    interests=Kind('INTERESTS', row=('name', '', 'keywords')),
    references=Kind('REFERENCES', ('name', 'relationship', 'organization'), 'reference', date='date'),
)
named = dict(experience='work', projects='projects', skills='skills', tools='skills', education='education', certifications='certificates', awards='awards',
             publications='publications', speaking='publications', volunteer='volunteer', languages='languages', interests='interests', references='references')
older = dict(company='name', website='url')

blocks = 'address article blockquote br dd div dl dt figure footer h1 h2 h3 h4 h5 h6 header hr li ol p pre section table td th tr ul'.split()
inline = 'a abbr b button code del em embed font form i iframe img input ins kbd label link mark meta object s script small span strike strong style sub sup svg u video'.split()
block_tag = re.compile(rf'</?(?:{"|".join(blocks)})(?:\s[^<>]*)?/?>', re.I)
inline_tag = re.compile(rf'</?(?:{"|".join(inline)})(?:\s[^<>]*)?/?>', re.I)
strong = re.compile(r'\*\*([^\s*](?:[^*]*[^\s*])?)\*\*')
unseen = re.compile('[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]')
glyph = re.compile(rf'^(?:[{re.escape(layout.glyphs)}]\s*)+')

months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
spellings = ('jan(?:uary)?', 'feb(?:ruary)?', 'mar(?:ch)?', 'apr(?:il)?', 'may', 'june?', 'july?', 'aug(?:ust)?', 'sept?(?:ember)?', 'oct(?:ober)?',
             'nov(?:ember)?', 'dec(?:ember)?')
iso = re.compile(r'([12]\d{3})(?:-(0[1-9]|1[0-2])(?:-(0[1-9]|[12]\d|3[01]))?)?')
point = r'(?:[a-z]{3,9}\.? (?:\d{1,2}, ?)?[12]\d{3}|(?:0?[1-9]|1[0-2])/[12]\d{3}|[12]\d{3}-(?:0[1-9]|1[0-2])(?:-\d\d)?(?!\d)|[12]\d{3})'
now = r'(?:present|current|now|today)'
span = re.compile(rf'({point})(?: ?(?:[-–—−‒]|\bto\b|\bthrough\b|\buntil\b) ?({point}|{now}))?', re.I)
web = re.compile(r'(?i:https?)://[^\s"<>\\^`{|}\x7f-\U0010ffff]+')
email = re.compile(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+')
levels = re.compile(r'(.+) \((native|fluent|beginner|elementary|basic|novice|intermediate|proficient|advanced|expert|master)\)', re.I)


# words

def tidy(value):
    """One line of plain text: no markup, control characters or doubled spaces."""
    text, before = value[:2 * limits['text']], None
    while text != before:
        before = text
        text = strong.sub(r'\1', inline_tag.sub('', block_tag.sub(' ', unseen.sub('', text.replace('\t', ' ')))))
    return re.sub(r'\s+', ' ', text).strip()


def label(name):
    return tidy(re.sub(r'(?<=[a-z0-9])(?=[A-Z])|[_-]', ' ', str(name))).capitalize()


def words(value):
    """What any JSON value says, on one line."""
    if isinstance(value, bool) or value is None:
        return ''
    if isinstance(value, dict):
        return ', '.join(f'{label(key)}: {said}' for key, item in value.items() if key not in ('id', 'custom') and (said := words(item)))
    if isinstance(value, list):
        return ', '.join(filter(None, map(words, value)))
    return tidy(str(value))


def listed(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def lines(value):
    """The lines of a text field, each with whether it is a bullet."""
    found = []
    for text in listed(value):
        for part in block_tag.sub('\n', text[:2 * limits['text']]).splitlines() if isinstance(text, str) else [words(text)]:
            said = tidy(part)
            plain = glyph.sub('', said)
            if plain:
                found.append((plain, plain != said))
    return found


class Html(HTMLParser):
    """The lines of a rich text field."""
    def __init__(self, text):
        super().__init__()
        self.found, self.text, self.bullet, self.quiet = [], '', False, False
        self.feed(text[:4 * limits['text']])
        self.close()
        self.cut()

    def cut(self):
        for text, bullet in lines(self.text):
            self.found.append((text, bullet or self.bullet))
            self.bullet = False
        self.text = ''

    def handle_starttag(self, tag, attrs):
        if tag in blocks:
            self.cut()
        if tag == 'li':
            self.bullet = True
        if tag in ('script', 'style'):
            self.quiet = True

    def handle_endtag(self, tag):
        if tag in blocks:
            self.cut()
        if tag == 'li':
            self.bullet = False
        if tag in ('script', 'style'):
            self.quiet = False

    def handle_data(self, data):
        if not self.quiet:
            self.text += re.sub(r'\s+', ' ', data)


def hints(item):
    """The notes `write` left on an item."""
    found = item.get('custom')
    found = found.get('jobbuffet') if isinstance(found, dict) else None
    return found if isinstance(found, dict) else {}


def note(item, **found):
    item.setdefault('custom', dict(jobbuffet={}))['jobbuffet'].update(found)


def paragraph(text, bullet=False):
    return dict(kind='paragraph', text=text, date='', bullet=bullet)


# dates

def pretty(value):
    """An ISO date as a résumé writes it; anything else as it is."""
    text = words(value)
    if not (found := iso.fullmatch(text)):
        return text
    year, month, day = found.groups()
    return ' '.join(filter(None, (month and months[int(month) - 1], day and f'{int(day)},', year)))


def spelled(kind, item):
    """The date of an item, and whether "Present" in it is only the format's meaning of a missing end."""
    if kind.date:
        return pretty(item.get(kind.date)), False
    start, end = pretty(item.get('startDate')), pretty(item.get('endDate'))
    if start and end and start != end:
        return f'{start} – {end}', False
    return (f'{start} – Present', True) if start and not end else (end, False)


def standard(text):
    """One written date in ISO form, or None."""
    if iso.fullmatch(text):
        return text
    if found := re.fullmatch(r'(\d{1,2})/(\d{4})', text):
        return f'{found[2]}-{int(found[1]):02}'
    found = re.fullmatch(r'([a-z]+)\.? (?:(\d{1,2}), ?)?(\d{4})', text, re.I)
    month = found and next((n for n, name in enumerate(spellings, 1) if re.fullmatch(name, found[1], re.I)), None)
    if not month or found[2] and not 1 <= int(found[2]) <= 31:
        return None
    return f'{found[3]}-{month:02}' + (f'-{int(found[2]):02}' if found[2] else '')


def dated(kind, text, school=False):
    """The date fields for a written date, and whether they say all of it."""
    found = span.fullmatch(text)
    whole = bool(found)
    start, end = found.groups() if found else (None, None)
    if not found or standard(start) is None or end and not re.fullmatch(now, end, re.I) and standard(end) is None:
        whole, years = False, re.findall(r'(?<!\d)(?:19|20)\d\d(?!\d)', text)
        start, end = (years[0], years[-1] if len(years) > 1 else 'now' if re.search(rf'\b{now}\b', text, re.I) else None) if years else (None, None)
    if not start:
        return {}, not text
    first, last = standard(start), None if not end or re.fullmatch(now, end, re.I) else standard(end)
    if kind.date:
        return {kind.date: first}, whole and not end
    if end:
        return dict(startDate=first, **(dict(endDate=last) if last else {})), whole
    return dict(endDate=first) if school else dict(startDate=first, endDate=first), whole


# contact details

def bare(url):
    return re.sub(r'^(?:https?://|mailto:|tel:)', '', url, flags=re.I).rstrip('/')


def address(value):
    """A web, mail or phone address, or nothing for any other kind."""
    text = re.sub(r'\s', '', tidy(value)) if isinstance(value, str) else ''
    return quote(resume_file.Reader.safe(text), safe="%/:=&?~#+!$,;'@()*[]") if text else ''


def link(name, value):
    url = address(value)
    return [name or bare(tidy(value)), url] if url else [name, '']


def phoned(text):
    digits = re.sub(r'\D', '', re.split(r'(?i)x|ext', text)[0])
    return [text, ('tel:' + '+' * ('+' in text) + digits) if len(digits) > 4 else '']


def profile(item):
    if not isinstance(item, dict):
        return [words(item), '']
    site = item.get('website')
    url = item.get('url') or site
    url = url.get('url') or url.get('href') if isinstance(url, dict) else url
    user = words(item.get('username'))
    return link(': '.join(filter(None, (words(item.get('network')), user if user.lower() not in address(url).lower() else ''))), url)


def placed(value):
    if not isinstance(value, dict):
        return words(value)
    order = ('address', 'city', 'region', 'postalCode', 'countryCode')
    return ', '.join(filter(None, (words(value[key]) for key in (*order, *(key for key in value if key not in order)) if key in value)))


# reading

def bag(text):
    return sorted(re.findall(r'\w+', text))


def entry(key, item, body=None, date=None):
    """The blocks of one item of work, study and the like, each with the parts to check."""
    kind = kinds[key]
    if not isinstance(item, dict):
        item = {kind.heads[0]: item}
    item = {older[name] if name in older and older[name] not in item else name: value for name, value in item.items()}
    known = hints(item)
    parts = [placed(item.get(name)) for name in kind.heads]
    text = ', '.join(filter(None, parts))
    if isinstance(known.get('text'), str) and bag(known['text']) == bag(text):
        text = tidy(known['text'])
    said = [part for name in dict.fromkeys(('description', 'summary', kind.body)) for part in lines(item.get(name))]
    said = list(dict.fromkeys(said)) if item.get('description') and item.get('summary') else said
    shape = known.get('as')
    if shape == 'paragraph':
        return [(paragraph(': '.join(filter(None, (text, *(line for line, _ in said)))), known.get('bullet') is True), [])]
    when, assumed = spelled(kind, item) if date is None else (date, False)
    if isinstance(known.get('date'), str):
        written = tidy(known['date'])
        fields, whole = dated(kind, written, key == 'education')
        if fields == {name: words(item[name]) for name in ('startDate', 'endDate', kind.date) if item.get(name)}:
            when, assumed = written, False
            said = said[1:] if not whole and said and said[0][0] == written else said
    marked = lambda name: {n for n in listed(known.get(name)) if type(n) is int}
    said = [(line, bullet or n in marked('bullets')) for n, (line, bullet) in enumerate(said)]
    points = [(line, n not in marked('lines')) for n, (line, _) in enumerate(lines(item.get('highlights')))]
    found = []
    if text or when:
        whole = parts[0] and parts[1] if key == 'work' else parts[2] if key == 'education' else text
        wrong = ['text'] * (not whole) + ['date'] * (assumed or not when and key in ('work', 'education'))
        found.append((dict(kind='line' if shape == 'line' else 'role', text=text, date=when, bullet=False), wrong))
    if address(item.get('url')):
        found.append((paragraph(tidy(item['url'])), []))
    found += [(paragraph(*line), []) for line in [*said, *(body or []), *points]]
    used = {*kind.heads, kind.body, kind.date, 'summary', 'description', 'highlights', 'startDate', 'endDate', 'url', 'id', 'image', 'custom'}
    for name, value in item.items():
        said = words(value) or (value is True and label(name))
        if name in used or not said or name == 'type' and said == known.get('section'):
            continue
        found.append((paragraph(said if value is True else f'{label(name)}: {said}'), ['text'] * (name not in kind.more)))
    return found


def skill(text):
    """A row of skills with the label the app's own résumés have."""
    found = re.fullmatch(r'<b>(.+?)[: ]*</b>[: ]*(\S.*)', text) or re.fullmatch(r'((?:[^:：,()]|\([^()]*\)){1,60})(?:: |：)[: ]*(\S.*)', tidy(text))
    colon = '：' if found and '：' in text[:found.start(2)] else ':'
    return f'<b>{tidy(found[1]).rstrip(":： ")}{colon}</b> {tidy(found[2])}' if found and tidy(found[1]).strip(':： ') and tidy(found[2]) else tidy(text)


def rows(key, items):
    """Skills, languages and interests: a row for each group of keywords, and one row for names alone."""
    name, level, keywords = kinds[key].row
    write = skill if key == 'skills' else tidy
    found, loose, bullet = [], [], False

    def flush():
        if loose:
            found.append((paragraph(write(', '.join(loose)), bullet), []))
            loose.clear()
    for item in items:
        item = item if isinstance(item, dict) else {name: item}
        known = hints(item)
        text, rank, words_in = words(item.get(name)), words(item.get(level)), words(item.get(keywords))
        text = f'{text} ({rank})' if text and rank else text or rank
        if known.get('row') is True or known.get('as'):
            flush()
            bullet = known.get('bullet') is True
        if known.get('as'):
            found.append((paragraph(write(text), bullet), []))
        elif words_in:
            flush()
            title = text.rstrip(': ')
            found.append((paragraph(write(f'<b>{title}:</b> {words_in}' if key == 'skills' and title else ': '.join(filter(None, (title, words_in)))),
                                    known.get('bullet') is True), []))
        elif text:
            loose.append(text)
        rest = {part: value for part, value in item.items() if part not in (name, level, keywords, 'id', 'custom')}
        if said := words(rest):
            flush()
            found.append((paragraph(write(said)), ['text']))
    flush()
    return found


def items(key, value):
    if kinds[key].row:
        return rows(key, value)
    return [block for item in value for block in entry(key, item)]


def json_resume(data):
    basics = data.get('basics')
    basics = basics if isinstance(basics, dict) else dict(summary=words(basics))
    basics = {older[name] if name == 'website' and 'url' not in basics else name: value for name, value in basics.items()}
    mail = words(basics.get('email'))
    contact = [[placed(basics.get('location')), ''], phoned(words(basics.get('phone'))), [mail, f'mailto:{mail}' if email.fullmatch(mail) else ''],
               link('', basics.get('url')), *map(profile, listed(basics.get('profiles')))]
    known = hints(data)
    for item, said in zip(contact[1:3], ('phone', 'email')):
        if item[1] and isinstance(known.get(said), str):
            item[0] = tidy(known[said]) or item[0]
    order = [name for name in listed(known.get('contact')) if isinstance(name, str)]
    contact.sort(key=lambda item: order.index(item[0]) if item[0] in order else len(order))
    summary = [' '.join(text for text, _ in lines(basics.get('summary')))]
    used = {'name', 'label', 'image', 'picture', 'email', 'phone', 'url', 'summary', 'location', 'profiles', 'custom'}
    rest = words({name: value for name, value in basics.items() if name not in used})
    sections = {}
    for key, kind in kinds.items():
        for title, value in grouped(key, listed(data.get(key))):
            sections.setdefault(title, []).extend(items(key, value))
    for name, value in data.items():
        if name not in kinds and name not in ('$schema', 'basics', 'meta', 'custom', 'id'):
            sections.setdefault(label(name).upper(), []).extend((paragraph(text), ['text']) for text in map(words, listed(value)) if text)
    order = [title for title in listed(known.get('sections')) if isinstance(title, str)]
    titles = sorted(sections, key=lambda title: order.index(title) if title in order else len(order))
    return dict(name=words(basics.get('name')), headline=words(basics.get('label')), contact=contact, summary=' '.join(filter(None, [*summary, rest])),
                sections=[dict(title=title, blocks=sections[title]) for title in titles]), ['summary'] * bool(rest)


def grouped(key, value):
    """The items by the section each is in."""
    found = {}
    for item in value:
        title = hints(item).get('section') if isinstance(item, dict) else None
        found.setdefault(tidy(title) if isinstance(title, str) and tidy(title) else kinds[key].title, []).append(item)
    return found.items()


# version 5's name for a field, or version 4's, and JSON Resume's
renamed = dict(work=dict(company='name'), education=dict(school='institution', degree='studyType', grade='score'), certificates=dict(title='name'), publications=dict(title='name'),
               references=dict(position='relationship'), skills=dict(proficiency='level'),
               languages=dict(name='language'))
short = dict(skills='level', languages='fluency', references='relationship')
silent = ('id', 'hidden', 'visible', 'icon', 'iconColor', 'level', 'dates', 'period', 'date', 'website', 'url', 'description', 'summary', 'roles', 'content', 'recipient', 'options')


def shown(item):
    return isinstance(item, dict) and item.get('hidden') is not True and item.get('visible') is not False


def rich(value):
    return Html(value).found if isinstance(value, str) else lines(value)


def reactive_items(key, value):
    """The blocks of one section's items, in the shape of JSON Resume's."""
    found, kind = [], kinds[key]
    for item in filter(shown, listed(value)):
        fields = {renamed.get(key, {}).get(name, name): text for name, text in item.items() if name not in silent}
        body = [*rich(item.get('recipient')), *rich(item.get('content')), *rich(item.get('summary'))]
        if 'visible' not in item:  # version 5
            body += rich(item.get('description'))
        elif key in short:
            fields[short[key]] = item.get('description')
        else:
            body = lines(item.get('description')) + body
        site = item.get('website') or item.get('url')
        if isinstance(site, dict) and address(url := site.get('url') or site.get('href')):
            name = words(site.get('label'))
            if name and bare(name) != bare(tidy(url)):
                body.insert(0, (f'{name}: {tidy(url)}', False))
            else:
                fields['url'] = url
        if kind.row:
            found.append((fields, body))
            continue
        roles = [role for role in listed(item.get('roles')) if isinstance(role, dict)]
        when = words(item.get('period') or item.get('date'))
        if not roles or words(fields.get('position')) or when or body or 'url' in fields:
            found += entry(key, fields, body, when)
        for role in roles:
            found += entry(key, dict(position=role.get('position'), name=fields.get('name'), location=fields.get('location')), rich(role.get('description')), words(role.get('period')))
    if kind.row:
        return rows(key, [fields for fields, _ in found]) + [(paragraph(*line), []) for _, body in found for line in body]
    return found


def titled(value, key):
    """A section's title: the app's usual one where the file's only says as much."""
    text, kind = tidy(value) if isinstance(value, str) else '', next(name for name, other in named.items() if other == key)
    usual = key in ('work', 'skills', 'education') and layout.heading(text) and resume_file.Reader.plainly(text, kind)
    return kinds[key].title if usual or not text else text.upper()


def reactive(data):
    basics, parts = data['basics'], dict(data['sections'])
    summary = data.get('summary') if isinstance(data.get('summary'), dict) else parts.pop('summary', None)
    custom = parts.pop('custom', None)
    mail = words(basics.get('email'))
    site = basics.get('website') or basics.get('url')
    site = site if isinstance(site, dict) else dict(url=site)
    contact = [[words(basics.get('location')), ''], phoned(words(basics.get('phone'))), [mail, f'mailto:{mail}' if email.fullmatch(mail) else ''],
               link(words(site.get('label')), site.get('url') or site.get('href')),
               *(link(words(item.get('text')), item.get('link')) for item in listed(basics.get('customFields')) if isinstance(item, dict))]
    found = {}
    for name, section in parts.items():
        if name == 'profiles' and shown(section):
            contact += map(profile, filter(shown, listed(section.get('items'))))
        elif (key := named.get(name)) and shown(section):
            found[name] = titled(section.get('title') or section.get('name'), key), reactive_items(key, section.get('items'))
    for name, section in custom.items() if isinstance(custom, dict) else []:
        if shown(section):
            value = [dict(item, entity=item.get('location'), location=None) for item in listed(section.get('items')) if isinstance(item, dict)]
            found[f'custom.{name}'] = titled(section.get('name'), 'projects'), reactive_items('projects', value)
    for n, section in enumerate(listed(data.get('customSections'))):
        if shown(section) and section.get('type') == 'profiles':
            contact += map(profile, filter(shown, listed(section.get('items'))))
        elif shown(section):
            key = named.get(section.get('type') if isinstance(section.get('type'), str) else '', 'projects')
            found[str(section.get('id') or n)] = titled(section.get('title'), key), reactive_items(key, section.get('items'))
    metadata = data.get('metadata')
    order = printed(metadata.get('layout') if isinstance(metadata, dict) else None)
    sections = {}
    for name in sorted(found, key=lambda name: order.index(name) if name in order else len(order)):
        title, value = found[name]
        sections.setdefault(title, []).extend(value)
    about = ' '.join(text for text, _ in rich(summary.get('content'))) if shown(summary) else ''
    return dict(name=words(basics.get('name')), headline=words(basics.get('headline')), contact=contact, summary=about,
                sections=[dict(title=title, blocks=value) for title, value in sections.items()]), []


def printed(value):
    """The section names of a page layout, in reading order."""
    if isinstance(value, str):
        return [value]
    return [name for part in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else []) for name in printed(part)]


def capped(document):
    """The document up to the length a résumé may have, and whether that cut it."""
    room, cut = limits['text'], False

    def take(text, most=limits['text']):
        nonlocal room, cut
        kept = text[:min(room, most)].strip()
        cut |= len(kept) < len(text)
        room -= len(kept)
        return kept
    document['name'], document['headline'] = take(document['name'], limits['field']), take(document['headline'], limits['field'])
    contact, document['contact'] = [item for item in document['contact'] if item[0]], []
    for name, url in contact:
        if room and (name := take(name, limits['field'])):
            document['contact'].append([name, url if len(url) <= 2000 else ''])
        else:
            cut = True
    document['summary'] = take(document['summary'])
    for section in document['sections']:
        section['title'], kept = section['title'][:limits['field']].strip(), []
        for block, wrong in section['blocks']:
            block = dict(block, text=take(block['text']), date=take(block['date'], limits['field']))
            if block['text'] or block['date']:
                kept.append((block, wrong))
            if not room:
                cut = True
                break
        section['blocks'] = kept
    document['sections'] = [section for section in document['sections'] if section['blocks']]
    return document, cut


def deep(data):
    """Whether lists and objects go further down than any résumé's do."""
    level = [data]
    for _ in range(limits['depth']):
        level = [value for item in level for value in (item.values() if isinstance(item, dict) else item) if isinstance(value, (dict, list))]
        if not level:
            return False
    return True


def text_of(document):
    found = [document['name'], document['headline'], ' | '.join(name for name, _ in document['contact']), document['summary']]
    for section in document['sections']:
        found += ['', section['title'], *('• ' * block['bullet'] + '\t'.join(filter(None, (re.sub('</?b>', '', block['text']), block['date']))) for block in section['blocks'])]
    return '\n'.join(found).strip()


def convert(data):
    """The document of a parsed file, the fields to check and whether it was cut, or None for JSON of another kind."""
    if not isinstance(data, dict):
        return None
    parts = data.get('sections')
    if isinstance(data.get('basics'), dict) and isinstance(parts, dict) and isinstance(parts.get('experience'), dict):
        document, check = reactive(data)
    elif isinstance(data.get('basics'), dict) or any(isinstance(data.get(key), list) for key in kinds):
        document, check = json_resume(data)
    else:
        return None
    document, cut = capped(document)
    document, check = resume_file.Reader.fit(document, [*check, *['name'] * (not document['name'])])
    return document, check, cut


def read(content):
    refused = lambda error: dict(text='', document=None, check=[], cut=False, error=error)
    try:
        data = json.loads(content, parse_constant=lambda _: None)
    except RecursionError:
        return refused('This JSON is nested too deeply to be a résumé.')
    except ValueError:
        return refused('This file isn’t valid JSON.')
    if isinstance(data, (dict, list)) and deep(data):
        return refused('This JSON is nested too deeply to be a résumé.')
    if not (found := convert(data)):
        return refused('This JSON is not a résumé from JSON Resume or Reactive Resume (version 4 or later).')
    document, check, cut = found
    if not (text := text_of(document)):
        return refused('This résumé has no text.')
    return dict(text=text[:limits['text']], document=document, check=check, cut=cut)


# writing

def kind_of(section):
    title, found = section['title'], section['blocks']
    heads = [block for block in found if block['kind'] != 'paragraph']
    key = named.get((layout.heading(title) or (layout.hint(title),))[0])
    if not key:
        key = 'work' if heads and all(', ' in block['text'] for block in heads) else 'skills' if all(block['text'].startswith('<b>') for block in found) else 'projects'
    return 'projects' if kinds[key].row and heads else key


def split(key, text):
    """A role line as the format's fields."""
    kind, pieces = kinds[key], text.split(', ')
    if key in ('awards', 'certificates', 'publications') and len(pieces) > 1:
        cut = -2 if resume_file.suffix.fullmatch(pieces[-1]) and len(pieces) > 2 else -1
        return {kind.heads[0]: ', '.join(pieces[:cut]), kind.heads[1]: ', '.join(pieces[cut:])}
    if key not in ('work', 'volunteer', 'education'):
        return {kind.heads[0]: text}
    study, where = key == 'education', ''
    if (found := resume_file.tail.search(text)) and text[:found.start('place')].endswith(', '):
        where, text = found['place'], text[:found.start('place') - 2]
    pieces = re.split(r', | / ' if study else ', ', text)
    title, group = (resume_file.degrees, resume_file.schools) if study else (resume_file.titles, resume_file.companies)
    # "Inc." belongs to the piece before it
    owners = [n - bool(n > 1 and resume_file.suffix.fullmatch(piece)) for n, piece in enumerate(pieces) if group.search(piece) and (study or not title.search(piece))]
    at = next((n for n, piece in enumerate(pieces) if title.search(piece) and n not in owners), None)
    if at or at is None and owners[:1] == [0]:
        # the employer or school comes first
        rest, first = pieces[:at], pieces[at:] if at else []
    else:
        plain = [] if study else [n for n, piece in enumerate(pieces) if n and not title.search(piece)]
        cut = next((n for n in [*owners, *plain] if n), max(len(pieces) - 1, 1))
        first, rest = pieces[:cut], pieces[cut:]
    said = [first[0] if first else '', ', '.join(first[1:])] if study else [', '.join(first)]
    return {name: value for name, value in zip(kind.heads, [*said, ', '.join(rest), where]) if value}


def body_of(kind, group, date):
    """The lines under a role in the fields other programs know, for the usual order of lines."""
    found, group = {}, list(group)
    if group and web.fullmatch(group[0]['text']) and not group[0]['bullet']:
        found['url'] = group.pop(0)['text']
    more, names = [], {label(name): name for name in kind.more}
    while group and not group[-1]['bullet'] and (said := re.fullmatch(r'([^:]+): (.+)', group[-1]['text'])) and said[1] in names:
        name = names[said[1]]
        more.insert(0, (name, said[2].split(', ') if kind.more[name] is list else said[2]))
        group.pop()
    leading = next((n for n, block in enumerate(group) if block['bullet']), len(group)) if kind.bullets else len(group)
    if text := '\n'.join([*date, *(block['text'] for block in group[:leading])]):
        found[kind.body] = text
    if group[leading:]:
        found['highlights'] = [block['text'] for block in group[leading:]]
    return dict(found, **dict(more))


def noted(kind, group, date):
    """The lines under a role in any order, with a note of which are bullets."""
    leading = next((n for n, block in enumerate(group) if block['bullet']), len(group)) if kind.bullets else len(group)
    found = {kind.body: '\n'.join([*date, *(block['text'] for block in group[:leading])]), 'highlights': [block['text'] for block in group[leading:]]}
    marks = dict(bullets=[n for n, block in enumerate(group[:leading]) if block['bullet']], lines=[n for n, block in enumerate(group[leading:]) if not block['bullet']])
    item = {name: value for name, value in found.items() if value}
    if marks := {name: value for name, value in marks.items() if value}:
        note(item, **marks)
    return item


def single(key, block, title):
    """A line that stands on its own, such as an award with no date."""
    kind = kinds[key]
    pair = re.fullmatch(r'([^:]{0,79}[^:\s]): (.+)', block['text']) if key == 'projects' else None
    item = {kind.heads[0]: pair[1], kind.body: pair[2]} if pair else {kind.heads[0]: block['text']}
    note(item, **{'as': 'paragraph'}, **(dict(bullet=True) if block['bullet'] else {}))
    return own(key, item, title)


def own(key, item, title):
    if title != kinds[key].title:
        note(item, section=title)
        if key == 'projects' and layout.hint(title) == 'other':
            item['type'] = title
    return item


def written(key, group, title):
    """One item for a role with the lines under it: the first of the ways to write it that reads back the same."""
    kind = kinds[key]
    head = group[0] if group[0]['kind'] != 'paragraph' else None
    rest = group[1:] if head else group
    when = head['date'] if head else ''
    fields, whole = dated(kind, when, key == 'education')
    date = [] if whole or not when else [when]
    names = split(key, head['text']) if head and head['text'] else {}
    for names, body in ((names, body_of), (names, noted), ({kind.heads[0]: head['text']} if head else {}, noted)):
        item = {**names, **fields}
        for name, value in body(kind, rest, date).items():
            item[name] = value
        if head and ', '.join(names.values()) != head['text']:
            note(item, text=head['text'])
        if when and spelled(kind, item) != (when, False):
            note(item, date=when)
        if head and head['kind'] == 'line':
            note(item, **{'as': 'line'})
        own(key, item, title)
        if [block for block, _ in entry(key, item)] == group:
            break
    return item


def entries(key, found, title):
    groups, alone = [], key not in ('work', 'education', 'volunteer')
    for block in found:
        if not groups or block['kind'] != 'paragraph' or alone and groups[-1][0]['kind'] == 'paragraph':
            groups.append([])
        groups[-1].append(block)
    return [single(key, group[0], title) if alone and group[0]['kind'] == 'paragraph' else written(key, group, title) for group in groups]


def listing(key, found, title):
    """Rows of skills, languages or interests as items, again the first way that reads back the same."""
    name, level, keywords = kinds[key].row

    def cut(text):
        pieces = text.split(', ')
        return pieces if all(pieces) else [text]

    def ranked(text):
        rank = re.fullmatch(r'(.+?) \(([^()]+)\)', text) if key == 'languages' else levels.fullmatch(text) if level else None
        return {name: rank[1], level: rank[2]} if rank else {name: text}

    def way(rowed, whole):
        out = []
        for block in found:
            pair = re.fullmatch(r'<b>(.+?):</b> (.+)' if key == 'skills' else r'([^:,]*[^:,\s]): (.+)', block['text']) if keywords else None
            made = [dict(ranked(pair[1]), **{keywords: cut(pair[2])})] if pair else [{name: block['text']}] if whole else [ranked(text) for text in cut(block['text'])]
            if whole and not pair:
                note(made[0], **{'as': 'paragraph'})
            elif rowed:
                note(made[0], row=True)
            if block['bullet']:
                note(made[0], bullet=True)
            out += [own(key, item, title) for item in made]
        return out
    for made in (way(False, False), way(True, False), way(False, True)):
        if [block for block, _ in rows(key, made)] == found:
            break
    return made


def located(text):
    first, *rest = text.split(', ')
    street = [first] if rest and re.search(r'\d', first) else []
    city, *rest = rest if street else [first, *rest]
    country = [rest.pop()] if len(rest) > 1 and re.fullmatch('[A-Z]{2}', rest[-1]) else []
    code = [rest.pop()] if len(rest) > 1 and re.search(r'\d', rest[-1]) else []
    found = dict(address=', '.join(street), city=city, region=', '.join(rest), postalCode=', '.join(code), countryCode=', '.join(country))
    return {name: value for name, value in found.items() if value}


def reach(contact):
    """The contact row as basics' fields."""
    found, profiles = {}, []
    for name, url in contact:
        if (url.startswith('mailto:') or not url) and 'email' not in found and email.fullmatch(mail := name if email.fullmatch(name) else url[7:]):
            found['email'] = mail
        elif url.startswith('tel:') and 'phone' not in found:
            found['phone'] = name if re.search(r'\d', name) else url[4:]
        elif web.fullmatch(url) and 'url' not in found and name == bare(url):
            found['url'] = url
        elif not url and 'location' not in found:
            found['location'] = where if placed(where := located(name)) == name else dict(city=name)
        else:
            pair = re.fullmatch(r'([^:]+): (\S+)', name)
            profiles.append(dict(network=pair[1], username=pair[2]) if pair else dict(network=name))
            if re.fullmatch(r'(?i:https?://|mailto:|tel:)[!-~]+', url):
                profiles[-1]['url'] = url
    return dict(found, **(dict(profiles=profiles) if profiles else {}))


def write(document):
    """The document as JSON Resume."""
    flat = lambda text: tidy(re.sub('</?[bi]>', '', text))
    sections = []
    for section in document['sections']:
        found = [dict(kind=block['kind'], text=flat(block['text']), date=flat(block.get('date', '')) if block['kind'] != 'paragraph' else '', bullet=bool(block.get('bullet')))
                 for block in section['blocks']]
        title = flat(section.get('name', section['title']))
        # a section made as one of the usual kinds stays that kind under any name
        key = kind_of(dict(section, title=flat(section['title']) if layout.heading(section['title']) else title))
        if key == 'skills':
            found = [dict(block, text=skill(old['text'])) for block, old in zip(found, section['blocks'])]
        if found := [block for block in found if block['text'] or block['date']]:
            sections.append((title or kinds[key].title, key, found))
    contact = [[flat(name), url] for name, url in document['contact'] if flat(name)]
    basics = dict(name=flat(document['name']), label=flat(document['headline']), summary=flat(document['summary']), **reach(contact))
    data = {'$schema': schema, 'basics': {name: value for name, value in basics.items() if value}}
    for title, key, found in sections:
        data.setdefault(key, []).extend((listing if kinds[key].row else entries)(key, found, title))
    back, _ = json_resume(data)
    titles, names = list(dict.fromkeys(title for title, _, _ in sections)), [name for name, _ in contact]
    if [section['title'] for section in back['sections']] != titles:
        note(data, sections=titles)
    for said, scheme in (('phone', 'tel:'), ('email', 'mailto:')):
        name = next((name for name, url in contact if url.startswith(scheme)), None)
        if said in basics and name != basics[said]:
            note(data, **{said: name})
    back, _ = json_resume(data)
    if [name for name, _ in back['contact'] if name] != names:
        note(data, contact=names)
    return data
