import re
from decimal import Decimal

import db
import store

filler = [
    r'seamless(?:ly)?', r'without manual intervention', r'in a timely manner', r'day-to-day', r'as needed',
    r'a (?:wide )?(?:variety|range) of', r'various', r'and more\b(?! than)', r'\betc\b',
    r'passionate', r'cutting[- ]edge', r'state[- ]of[- ]the[- ]art', r'world[- ]class', r'best[- ]in[- ]class',
    r'innovative', r'revolutionary', r'game[- ]chang\w+', r'results[- ](?:driven|oriented)', r'proven track record',
    r'highly (?:skilled|motivated|scalable|experienced)', r'expert in', r'leverag\w+', r'utiliz(?:e[sd]?|ing)\b', r'spearhead\w+',
    r'synerg\w+', r'robust\b',
]
weak = [
    r'responsible for', r'duties includ\w+', r'tasked with', r'worked on', r'helped', r'assisted (?:with|in)',
    r'participated in', r'involved in',
    r'\w+-person team', r'team of (?:\d+|two|three|four|five|six|seven|eight|nine|ten)\b',
]
team_size = re.compile(r'Banned phrase "(?:[\w-]+-person team|team of )', re.I)
courtesy = [
    r'hope (?:this|you)\b[^.!?\n]{0,40}\bwell', r'pick your brain', r'(?:huge|big) fan', r'reach(?:ing|ed)? out', r'touch base',
    r'circle back', r'just (?:wanted|checking)', r'quick (?:question|favou?r|chat|call)', r'i know you(?:\'re| are)[^.!?\n]*busy',
    r'would love', r'thrilled', r'excit\w+', r'amazing', r'incredibl\w+', r'fantastic', r'impress(?:ed|ive|ively)\b',
    r'admir(?:e|ed|es|ing|ation)\b', r'inspir(?:ing|ational)\b', r'inspired by', r'dream (?:job|company|role)',
    r'(?:perfect|great|ideal) (?:fit|match)', r'perfect candidate', r'fast learner', r'(?:great|wonderful|exciting) opportunity',
    r'sorry to bother', r'at your earliest convenience', r'thanks in advance', r'thank you so much', r'any help would be',
    r'greatly appreciate\w*', r'(?:don.t|do not) hesitate', r'kindly', r'honou?red', r'humbled',
    r'look(?:ing)? forward to hearing', r'truly', r'deeply',
]
banned = filler + weak
pattern = re.compile(r'(?<!\w)(?:'+'|'.join(banned)+')', re.I)
message_pattern = re.compile(r'(?<!\w)(?:'+'|'.join(filler+courtesy)+')|!!+', re.I)
link = re.compile(r'https?://\S+')
contact = re.compile(r'[\w.+-]+@[\w-]+\.\w+|https?://|\bwww\.|(?<![\w-])\+?\d[\d ().-]{8,}\d')
visa_terms = re.compile(r'\b(?:H-1B|H-4|I-140|I-983|L-1|O-1|E-3|F-1)\b', re.I)
kinds = dict(reply=dict(words=90, links=False, visa=True, extra=[r'!']),
             decline=dict(words=60, links=False, visa=False, extra=[r'!', r"[Ii](?:['’]m| am) open to"]),
             note=dict(words=90, links=False, visa=False, extra=[r'!']),
             referral=dict(words=150, links=True, visa=False, extra=[]),
             answer=dict(words=120, links=False, visa=False, extra=[]),
             cover=dict(words=180, links=False, visa=False, extra=[]))
# what reads as a form letter in an application answer
kinds['answer']['extra'] = kinds['cover']['extra'] = [
    r'!', r"(?i)\bI(?:['’]m| am) (?:writing|applying|confident|eager|keen)", r'(?i)\bI believe I (?:would|will|could)',
    r"(?i)\bI(?:['’]d| would) (?:love|welcome)", r'(?i)\b(?:eager|keen)\b', r'(?i)\baligns? (?:\w+ )?with', r'(?i)\bresonat\w+',
    r'(?i)\bdrawn to', r'(?i)\bmake an? (?:\w+ )?impact', r'(?i)\bfast[- ]paced', r'(?i)\bhit the ground running',
    r'(?i)\bstrong fit', r'(?i)\bunique(?:ly)? (?:opportunity|positioned)', r'(?i)\bwealth of', r'(?i)\bdeep understanding',
    r'(?i)\bwelcome the (?:chance|opportunity)', r'(?i)\bdynamic\b', r'(?i)\bworked on', r'(?i)\bhelped\b',
    r'(?i)\blook(?:ing)? forward', r'(?i)\bdear\b', r'(?i)\bto whom it may concern']
clause = re.compile(r'[,:;]| and (?=\w+ed\b|built\b|wrote\b|led\b|ran\b|made\b|set\b|cut\b)| (?:so|that|into) | to (?=[a-z])')
glue = set('and or with the a an in for via on of & connector connectors integration integrations plugin plugins support'.split())
number = re.compile(r'(?:\d[\d,.]*\d|\d)[KMB%x]?')
# a figure is compared by value: "10,000", "10K" and "10 thousand" are one claim, "7+" is "7", and "55–60%" is "55%" to "60%"
units = r'(?:\s*(?:%|percent\b|thousand\b|million\b|billion\b)|[kmbx]\b)'
figure = re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)(' + units + ')?', re.I)
spread = re.compile(r'(\d)(?=\s*(?:[–—-]|to)\s*~?\d+(?:\.\d+)?(' + units + '))', re.I)
scales = dict(k=1000, thousand=1000, m=10**6, million=10**6, b=10**9, billion=10**9)
limit = 240
shortest = 8


def contacts(text):
    """Emails, links and phone numbers: 10 to 15 digits, not a date, a range or a number grouped in thousands."""
    return [m for m in contact.finditer(text) if not re.match(r'[+\d]', m.group())
            or 10 <= len(re.findall(r'\d', m.group())) <= 15 and not re.fullmatch(r'\d{1,3}(?: \d{3})+', m.group())]


def uncontact(text):
    for m in reversed(contacts(text)):
        text = text[:m.start()] + text[m.end():]
    return text


class Rejected(ValueError):
    pass


def plain(text):
    return re.sub('</?[bi]>', '', text)


def strings(doc):
    return [text for _, text, _ in lines(doc)]


def figures(text):
    text = spread.sub(lambda m: m[1] + m[2].strip(), re.sub(r'(?<=\d),(?=\d{3}\b)', '', plain(text)))
    found = {}
    for m in figure.finditer(text):
        unit = (m[2] or '').strip().lower()
        value = Decimal(m[1]) * scales.get(unit, 1)
        found.setdefault(format(value.normalize(), 'f') + ('%' if unit in ('%', 'percent') else unit if unit == 'x' else ''), m[0].strip())
    return found


def claims(texts):
    """The figures and bold phrases of the texts, each under the key it is compared by, with the words it was written in."""
    found = {}
    for text in texts:
        found |= {key: said for key, said in figures(text).items() if key not in found}
        found |= {('bold', ' '.join(plain(v).lower().split())): plain(v) for v in re.findall('<b>(.*?)</b>', text)}
    return found


def unclaimed(texts, sources):
    """What the texts claim that the sources do not: a figure they never state, or a bold phrase they never say."""
    known, said = claims(sources), ' '.join(' '.join(plain(text).lower().split()) for text in sources)
    return sorted(written for key, written in claims(texts).items()
                  if key not in known and not (isinstance(key, tuple) and key[1] in said))


def length(text):
    """How many words a text has. In a script without spaces between words, two characters count as one."""
    together = re.compile('[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u2e80-\ua4cf\uf900-\ufaff]')
    return len(together.sub(' ', text).split()) + len(together.findall(text)) // 2


def wording(text, bullet=False):
    text = plain(text)
    if not text.strip():
        return []
    quote = text if len(text) < 60 else text[:57]+'...'
    found = [f'Banned phrase "{m.group(0)}" in "{quote}"' for m in pattern.finditer(text)]
    if bullet:
        objects = [w.strip('()') for w in clause.split(text.strip('.'))[0].split()[1:]]
        # a capital letter marks a tool's name in English only
        english = all(char.isascii() for char in text if char.isalpha())
        if english and any(w[:1].isupper() for w in objects) and all(w[:1].isupper() or w in glue for w in objects):
            found.append(f'Bullet leads with a verb and a tool: "{quote}"')
        if length(text) < shortest and not re.search(r'\d', text):
            found.append(f'Bullet is under {shortest} words and has no number: "{quote}"')
        if len(text) > limit:
            found.append(f'Bullet is {len(text)} characters, over the limit of {limit}: "{quote}"')
    return found


def worse(before, after, bullet):
    """What the rules refuse in a reworded line: filler always, and a bad shape only when the line did not have it before. A team size
    is a fact, so it is only ever a suggestion."""
    had = {found.split(':')[0] for found in wording(before, bullet)}
    return [found for found in wording(after, bullet) if (not team_size.match(found) if found.startswith('Banned') else found.split(':')[0] not in had)]


def message(text, kind, sources=None, status=None):
    """The wording gate for a note to a person. `kind` picks the limits: a reply to a recruiter, a referral request or
    an answer on an application form. A reply must state what the immigration status needs, when it needs anything."""
    rules = kinds[kind]
    prose = link.sub('', text) if rules['links'] else text
    phrases = [m.group(0).lower() for pattern in (message_pattern, *map(re.compile, rules['extra'])) for m in pattern.finditer(prose)]
    found = [f'Phrase "{phrase}"' for phrase in dict.fromkeys(phrases)]
    words = length(text)
    if words > rules['words']:
        found.append(f'Message is {words} words, over the limit of {rules["words"]}')
    if not rules['links'] and contacts(text):
        found.append('Message includes a link or contact details')
    if rules['visa'] and status and status['mention'] and not re.search(status['mention'], text, re.I):
        found.append(f"Message does not state that you need {status['need']}")
    if sources is not None:
        found += [f'"{claim}" is not in the message or your local data'
                  for claim in unclaimed([uncontact(visa_terms.sub('', prose))], [visa_terms.sub('', source) for source in sources])]
    return found


def lines(doc):
    yield 'headline', doc['headline'], False
    yield 'summary', doc['summary'], False
    for s, section in enumerate(doc['sections']):
        for b, block in enumerate(section['blocks']):
            yield f'{s}.{b}', block['text'], bool(block.get('bullet'))
            if block.get('date'):
                yield f'{s}.{b}.date', block['date'], False


def place(doc, at):
    """A line's address as the owner reads it: "Summary", or "Experience, bullet 2 under <role>"."""
    if '.' not in at:
        return at.capitalize()
    s, b = map(int, at.split('.')[:2])
    section = doc['sections'][s]
    blocks, title = section['blocks'], section.get('name', section['title']).capitalize()
    if blocks[b]['kind'] != 'paragraph':
        return f'{title}, {"dates of " if at.endswith(".date") else ""}{plain(blocks[b]["text"])}'
    head = next((i for i in range(b, -1, -1) if blocks[i]['kind'] != 'paragraph'), -1)
    under = f' under {plain(blocks[head]["text"])}' if head >= 0 else ''
    return f'{title}, {"bullet" if blocks[b].get("bullet") else "row"} {b - head}{under}'


def around(line, claim):
    """A claim with the words around it."""
    start = line.rfind(' ', 0, next((i for i in (line.find(claim), line.find(claim.rstrip('%KMBkmbx'))) if i >= 0), 0)) + 1
    before, after = line[:start].split(), line[start:].split()
    return ' '.join(['…'] * (len(before) > 4) + before[-4:] + after[:5] + ['…'] * (len(after) > 5))


def facts(doc, sources):
    """Each line's claims that are not in the master's lines (sources), with where it is and the words around it."""
    found = []
    for at, text, _ in lines(doc):
        line = plain(text)
        for claim in unclaimed([text], sources):
            found.append(dict(at=at, text=f'"{claim}" is not in the master résumé', where=place(doc, at), quote=around(line, claim)))
    return found


def line(doc, at):
    """The key a line keeps in the master (compose gives each line one), or its address when it has none."""
    if at.count('.') == 0:
        return at
    s, b = map(int, at.split('.')[:2])
    key = doc['sections'][s]['blocks'][b].get('key')
    return key + '.date' * at.endswith('.date') if key else at


def located(doc, sources):
    """What a tailored copy claims that its sources do not say. Only these stop a download; wording never does."""
    return [dict(fact, text=f'{fact["text"]} ({fact["where"]}: "{fact["quote"]}")', line=line(doc, fact['at'])) for fact in facts(doc, sources)]


def advice(doc):
    """The wording and bullet-shape rules a document breaks, line by line: suggestions for the person's own text, and a
    gate for text the app writes."""
    return [dict(at=at, text=violation, line=line(doc, at)) for at, text, bullet in lines(doc) for violation in wording(text, bullet)]


def check(doc, sources):
    return [violation['text'] for violation in located(doc, sources)]


def bag(text):
    return sorted(re.findall(r'[^\s,]+', plain(text)))


def written(doc, own):
    """The suggestions about lines the app wrote: those the person's own texts do not hold. A skills row in another order is
    still theirs."""
    theirs = [bag(text) for text in own]
    texts = {at: text for at, text, _ in lines(doc)}
    return [found for found in advice(doc) if bag(texts[found['at']]) not in theirs]


kept = 500


def dismissed():
    return db.document('dismissed-suggestions', [])


def suggestions(doc):
    """What could read better in a document and was not dismissed."""
    gone = set(dismissed())
    return [found for found in advice(doc) if found['text'] not in gone]


@store.locked
def dismiss(text, gone):
    """A suggestion quotes the words it is about, so a dismissed one comes back once they change."""
    found = [other for other in dismissed() if other != text]
    db.put_document('dismissed-suggestions', ([*found, text] if gone else found)[-kept:])
