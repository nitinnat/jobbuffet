import json
import re
import unicodedata
from datetime import date
from functools import cache, lru_cache
from io import BytesIO
from itertools import groupby

import pypdfium2 as pdfium
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit

import claims
import db
import eligibility
import importer
import layers
import paths
import quality
import resume
import score
import script
import shelves
import user


profiles, portfolio = {}, {}


def reload():
    """The user's own résumé targets and projects, from the database (examples/ has a template of each)."""
    global profiles, portfolio
    profiles, portfolio = importer.document('resume-targets', {}), importer.document('portfolio', {})


catalog = json.loads(paths.config('skills.json').read_text())
groups = {k: [v.split(', ') if v else [] for v in pair] for area in catalog.values() for k,pair in area.items()}


def paragraph(text):
    return dict(text=text,kind='paragraph',bullet=False,date='')


def catalogued(text):
    return quality.plain(text).strip().lower() in named


def terms(text):
    return set(re.findall(r'[a-z0-9+#]{3,}',text.lower())) - set('and the with for this that you our are have who from build work team will your their they all across into using built can how when over'.split())


def mentions(value,text):
    if value=='Go':
        return re.search(r'\bgolang\b|\bgo (?:programming|language|engineer|developer)|(?:python|java|rust|typescript|c\+\+)[, /]+(?:or )?go\b|\bgo[, /]+(?:python|java|rust|typescript|c\+\+)',text)
    if value=='REST':
        return re.search(r'\brest(?:ful)? (?:apis?|services?|endpoints?)|\brest[/,]',text)
    if value=='planning':
        return re.search(r'agent(?:ic)? planning|task planning|planning (?:and|&) reasoning',text)
    return bounded(value).search(text)


@cache
def bounded(value):
    return re.compile(r'(?<!\w)'+re.escape(value.lower())+r'(?!\w)')


mapping = json.loads(paths.config('concepts.json').read_text())
vocabulary = [value for value in dict.fromkeys(value for pair in groups.values() for part in pair for value in part)
              if value not in mapping['ambiguous']]
concepts = [dict(concept, ask=re.compile(r'(?<![\w-])(?:'+'|'.join(concept['asks'])+')', re.I)) for concept in mapping['concepts']]
named = {value.lower() for pair in groups.values() for part in pair for value in part} | {name.lower() for names in mapping['aliases'].values() for name in names}
# § marks a heading that only counts when nothing else follows it on the line
headings = (
    ('preferred', r"preferred§|preferred (?:qualifications|skills|experience)|nice[- ]to[- ]haves?|bonus(?: points)?§|bonus points|pluses§|"
                  r"extra credit|even better§|even better if|desired (?:qualifications|skills)|strong candidates (?:may|might|will|should)\b(?! not)|"
                  r"it(?:['’]s| is) an? (?:added )?plus if"),
    ('required', r"(?:minimum |basic |required |key |core )?(?:requirements|qualifications)|what you(?:['’]ll| will)? (?:bring|need)|"
                 r"what we(?:['’]re| are)? look(?:ing)? for|who you are|about you§|you(?:['’]ll| will| may| might| should)? have§|"
                 r"you (?:may|might|could) be a (?:good |great )?fit if|must[- ]haves?|skills (?:and|&) experience|"
                 r"your (?:background|experience|profile|skills)|we(?:['’]re| are) excited about you because|ideal candidate|"
                 r"skills you(?:['’]ll| will) need|you(?:['’]ll| will) need to bring|we(?:['’]d| would) love to hear from you if"),
    ('other', r"(?:key |core |essential )?(?:duties|responsibilities)|what you(?:['’]ll| will) (?:do|own|work on|build)|the role§|"
              r"about\b|benefits|perks|compensation|what we offer|why (?:join|us|you)|how we work|"
              r"interview process|our (?:stack|values|team)§|location§|salary|pay range|logistics|deadline to apply|"
              r"the (?:annual |expected |base )+(?:compensation|salary|pay)|annual (?:compensation|salary)|how we(?:['’]re| are) different|"
              r"strong candidates need not|visa sponsorship|additional information|who we are|what(?:['’]s| is) in it for you"),
)
flat_heading = re.compile(r'(?<!\S)(?=[A-Z])(?i:'+'|'.join(pattern for _, pattern in headings).replace('§', '')+r')(?:(?: [a-z’\',]+){0,6}(?::|(?= [-–•●▪] )))?(?=\s+(?:[-–•●▪] )?[A-Z0-9])')
stop = re.compile('(?:'+headings[2][1].replace('§', '')+r')\b', re.I)
starters = ('Proficiency|Proficient|Experience|Experienced|Strong|Familiarity|Ability|Knowledge|Excellent|Deep|Hands-on|Demonstrated|'
            'Have|Are|Enjoy|Thrive|Care|Possess|Bring|Proven|Bachelor|Master|PhD|BS|MS|Solid|Understanding|Expertise|Comfortable|Fluency|Background|Prior|Working|Advanced|Degree')
sentence = re.compile(r'(?<=[.!?;])\s+(?=[A-Z0-9(])')
signal = re.compile(r'\d+\+? years|experience (?:with|in|building|designing|developing|deploying|working)|proficien|familiar(?:ity)? with|'
                    r'knowledge of|expertise in|background in|degree in|fluen(?:t|cy) in', re.I)
boilerplate = re.compile(r'\$\d|\b(?:salary|compensation|equity|visa|sponsorship|applicants?|recruiters?|accommodations?|'
                         r'equal opportunity|background check|pay (?:range|grade|band)|base pay|encouraged? to apply|apply (?:now|today|even if))\b', re.I)
soft = re.compile(r'\b(?:preferred|nice[- ]to[- ]have|bonus|a plus|ideally|desirable|not required)\b', re.I)
examples = re.compile(r'\b(?:such as|like|e\.?g\b|for example|for instance|similar to)', re.I)
aside = re.compile(r'\([^()]*\b(?:preferred|nice[- ]to[- ]have|bonus|a plus|ideally|desirable|not required|optional)\b[^()]*\)', re.I)
any_of = re.compile(r'\b(?:at least one|one or more|any(?: one)?) of\b', re.I)
small = set('and or of the to a an in for at & with on'.split())
stated = re.compile(r'\b(\d{1,2})(?:\s?[-–]\s?\d{1,2})?\+? ?(?=(?:years|yrs)\b)')
# years of engineering in general, as opposed to years of one skill or activity
general = re.compile(r"(?:years|yrs)[’']? (?:(?:of|in|professional|industry|relevant|full[- ]time|hands[- ]on|work|working|software|"
                     r"technical|overall|total|related|commercial|or|and|infrastructure|backend|engineering|development)[ /]+)*"
                     r"(?:experience|engineering|development)(?=$|[.,;)]| with | or equivalent| is | required| preferred)")
field = re.compile(r'professional|industry|full[- ]time|work|software|technical|infrastructure|backend|engineering|development')
months = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()


def says(value, text):
    """The term itself or a listed alias, and not as the tail of a compound such as text-to-SQL."""
    return any(found and text[max(0, found.start()-1):found.start()] != '-'
               for found in (mentions(name, text) for name in (value, *mapping['aliases'].get(value, ()))))


def asked(line):
    """The catalogued skills and mapped concepts a requirement line names."""
    low = line.lower()
    return [value for value in vocabulary if says(value, low)], [concept for concept in concepts if concept['ask'].search(low)]


def things(line):
    """What a requirement line asks for, as a set of names for each thing, any of which will do: "A, B or C", "tools such as A
    and B" and "a cloud (A, B)" are one thing, "A, B and C" three. A name inside a longer one, such as a concept that only the
    skill's own word shows, is not a thing of its own and comes back apart."""
    low = aside.sub(lambda m: ' '*len(m[0]), line.lower()).replace('and/or','    or')
    skills, ideas = asked(low)
    spans = [(*concept['ask'].search(low).span(), concept['name']) for concept in ideas]
    for value in skills:
        m = next(m for name in (value, *mapping['aliases'].get(value, ())) if (m := mentions(name, low)))
        # the pattern for Go takes in the language next to it
        start = m.start()+(re.search(r'\bgo', m[0]).start() if value == 'Go' else 0)
        spans.append((start, start+2 if value == 'Go' else m.end(), value))
    within = {name for start, end, name in spans for first, last, other in spans if other in skills and other != name and first < end and start < last
              and (name not in skills or last-first > end-start)}
    found = sorted(span for span in spans if span[2] not in within)
    if any_of.search(line):
        return [{name for *_, name in found}] if found else [], within
    sets, listed, end = [], None, 0
    for n, (start, stop, name) in enumerate(found):
        between = low[end:start]
        list_goes_on = re.fullmatch(r'[\s,/&]*(?:[^\s,;.()]+,\s*)*(?:(?:and|or)\s+)?(?:[^\s,;.()]+\s+)?', between)
        listed = ('examples' if examples.search(between) else 'brackets' if '(' in between and ')' not in between.rpartition('(')[2]
                  else listed if list_goes_on else None)
        # a comma joins as the next "and" or "or" of its list does
        joint = re.match(r'(?:\s*,[^,;.()]{1,30}?)*,?\s+(and|or)\b', between+low[start:]) if re.match(r'\s*,', between) else None
        either = (re.search(r'\bor\b|/', between) and not re.search(r'\b(?:and|in|with|using|of|on|for)\b.*\bor\b', between) or joint and joint[1] == 'or' and not re.search(r'\band\b', between)
                  or listed == 'examples' or listed == 'brackets' and not re.search(r'\band\b|&', between) and not (joint and joint[1] == 'and'))
        if n and either:
            sets[-1].add(name)
        else:
            sets.append({name})
        end = stop
    return sets, within


def heading(line):
    """The kind of section a line opens. A line ending in a colon may carry the phrase anywhere."""
    find = re.search if line.endswith(':') else re.match
    line = line.strip(' :-–—*•·').lower()
    if not line or len(line.split()) > (16 if find is re.search else 10) or line.endswith('.') or re.search(r'\d', line):
        return None
    return next((kind for kind, pattern in headings
                 if find(r'(?:^|(?<=\W))(?:the |our |your )?(?:'+pattern.replace('§', r'\W*$')+')', line)), None)


def unknown_heading(line):
    words = line.split()
    return (0 < len(words) <= 6 and not re.search(r'[.,;:!?]$|\d', line) and not any(asked(line))
            and (line.isupper() or all(word[:1].isupper() for word in words if word.lower() not in small)))


def requirements(text):
    """The posting's requirement lines as (line, required or preferred): the items under a requirements heading,
    otherwise sentences that state experience. A section ends at the next heading, at prose after a bulleted list,
    at a paragraph that names no skill and at boilerplate. A line ending in a colon introduces what follows and is not an item; "at least one of"
    with its short members is one item. Text stored without line breaks is split at headings and sentences."""
    flat = '\n' not in text
    if flat:
        text = sentence.sub('\n', flat_heading.sub(lambda found: '\n'+found.group()+'\n', text))
        text = re.sub(r'\s*[•●▪]\s*|\s[-–]\s+(?=[A-Z])|(?<=[a-z0-9)+#]) (?=(?:'+starters+r')\b)', '\n', text)
    rows, kind, bulleted, group = [], None, None, None
    for raw in text.split('\n'):
        marked = not flat and bool(re.match(r'\s*[-–—*•·]\s', raw))
        line = raw.strip(' -–—*•·')
        label = None if marked or any_of.search(line) else heading(line)
        if label or boilerplate.search(line) or stop.match(line):
            kind, bulleted, group = label, None, None
        elif kind not in ('required', 'preferred'):
            continue
        elif not marked and (bulleted or unknown_heading(line) or len(sentence.split(line)) > 2 and not any(asked(line))):
            kind = None
        elif line.endswith(':'):
            group = [line] if any_of.search(line) else None
            if group:
                rows.append((group, kind))
        elif group and not re.search(r'[.;:!?]$', line) and len(line.split()) <= 12:
            group.append(line)
        elif len(line.split()) >= 2:
            group, bulleted = None, marked if bulleted is None else bulleted
            rows.append(([line], kind))
    rows = [(f"{parts[0]} {'; '.join(parts[1:])}".strip(), kind) for parts, kind in rows if len(parts) > 1 or not parts[0].endswith(':')]
    source = 'headings'
    if not rows:
        rows = [(line, 'required') for row in text.split('\n') for line in sentence.split(row.strip(' -–—*•·'))
                if signal.search(line) and not boilerplate.search(line)]
        source = 'sentences' if rows else 'none'
    return [(line, 'preferred' if soft.search(re.sub(r'\([^)]*\)', '', line)) else kind) for line, kind in dict(rows).items()][:30], source


@lru_cache(maxsize=512)
def condensed(text, limit):
    """A posting's text within a limit: what decides eligibility and its requirements first, wherever they stand, then the
    rest from the top. A shorter text is left as it is."""
    if len(text) <= limit:
        return text
    rows = text.split('\n') if '\n' in text else sentence.split(text)
    rows = [part for row in rows for part in (sentence.split(row) if len(row) > 1000 else [row])]
    deciding, asked_for = eligibility.decisive(text), [line for line, _ in requirements(text)[0]]
    holds = lambda row, lines: len(row.strip()) > 2 and any(line in row or row.strip(' -–—*•·') in line for line in lines)
    ranks = [0 if holds(row, deciding) else 3 if not holds(row, asked_for) else 1 if signal.search(row) or asked(row)[0] else 2 for row in rows]
    kept, left = set(), limit
    for index in sorted(range(len(rows)), key=lambda index: ranks[index]):
        if len(rows[index]) + 3 <= left:
            kept.add(index)
            left -= len(rows[index]) + 3
        elif ranks[index] == 3:
            break
    return '\n'.join(row if index in kept else '…' for index, row in enumerate(rows) if index in kept or index - 1 in kept)


def roles(doc):
    """The dated roles of the experience section: months, date text, the lowered text of the role and its bullets,
    and whether it is employment rather than study."""
    found = []
    for block in next((s['blocks'] for s in doc['sections'] if s['title'] == 'EXPERIENCE'), []):
        text = quality.plain(block['text']).lower()
        span = re.findall(r'(?:([a-z]{3})[a-z]* )?((?:19|20)\d{2})|(present|current|now)', block.get('date', '').lower())
        if block['kind'] == 'role' and len(span) == 2:
            today = date.today()
            start, end = ((today.year, today.month) if word else (int(year), months.index(month)+1 if month in months else 1)
                          for month, year, word in span)
            found.append(dict(months=12*(end[0]-start[0])+end[1]-start[1], start=start, end=end, date=block['date'], text=text,
                              job=not re.search(r'\b(?:assistant|intern|internship|student|fellow)\b', text)))
        elif found and block['kind'] == 'paragraph':
            found[-1]['text'] += '\n'+text
    return found


def coverage(text, doc, cut=False):
    """Which requirement lines the résumé evidences. A line is covered when the résumé names each catalogued skill
    (skills.json, by the term or a listed alias) and shows each concept (concepts.json) the line asks for, or one of those it
    offers as alternatives, and partly covered when it holds only some; the concept map only picks an existing résumé
    line. A line that names a skill or concept the résumé lacks is a gap. A line that names neither is not checked. Years of engineering in general are compared
    with the employment dates; years of one skill count only when the roles that show it add up, and are otherwise
    left for the owner to check."""
    if not text:
        return dict(source='absent', cut=False, items=[])
    rows, source = requirements(text)
    # the headline says what the person calls themselves, not what they did
    lines = [(doc['summary'], 'other')] + [
        (block['text'], dict(EXPERIENCE='experience').get(section['title'], 'skills' if 'SKILLS' in section['title'] else 'other'))
        for section in doc['sections'] for block in section['blocks']]
    lines = [(quality.plain(line), quality.plain(line).lower(), place) for line, place in lines]
    jobs = [role for role in roles(doc) if role['job']]
    served = sum(role['months'] for role in jobs)
    span = jobs and (f"Employment dated {re.split(' [–-] ', min(jobs, key=lambda role: role['start'])['date'])[0]} to "
                     f"{re.split(' [–-] ', max(jobs, key=lambda role: role['end'])['date'])[-1]}")

    def shows(name, low):
        concept = next((c for c in concepts if c['name'] == name), None)
        return any(mentions(phrase, low) for phrase in concept['shows']) if concept else says(name, low)

    items = []
    for line, kind in rows:
        skills, ideas = asked(line)
        names = skills + [concept['name'] for concept in ideas]
        hits = [[name for name in names if shows(name, low)] for _, low, _ in lines]
        matched = [name for name in names if any(name in hit for hit in hits)]
        missing = [name for name in names if name not in matched]
        order = ('skills', 'experience', 'other') if set(matched) <= set(skills) else ('experience', 'skills', 'other')
        best = max(range(len(lines)), key=lambda i: (len(hits[i]), -order.index(lines[i][2]), -i))
        # a broad concept does not cover a line that names a skill the résumé lacks, unless the line offers alternatives
        narrow = [name for name in matched if name in skills or not next(c for c in concepts if c['name'] == name).get('broad')]
        met = matched and (narrow or not skills or re.search(r'\bor\b', line))
        wants, within = things(line)
        whole = all(want & set(matched) for want in wants)
        missing = [name for name in missing if name not in within or not whole]
        status, evidence, note = ('covered' if whole else 'partial', lines[best][0], None) if met else ('gap' if names else 'unchecked', None, None)
        years = stated.search(line.lower())
        if years:
            count = int(years.group(1))
            wide = general.match(line.lower(), years.end())
            if wide and (field.search(wide.group()) or not line.lower().startswith(' with ', wide.end())):
                if 12*count > served:
                    status, evidence, missing = 'gap', None, [f'{count}+ years']+missing
                elif not names:
                    status, evidence, matched = 'covered', span, [f'{count}+ years']
                elif status in ('covered', 'partial'):
                    matched = matched+[f'{count}+ years']
            elif status != 'gap':
                held = sum(role['months'] for role in jobs if any(shows(name, role['text']) for name in matched))
                if matched and held >= 12*count:
                    matched = matched+[f'{count}+ years']
                else:
                    status, note = 'unchecked', f'{count}+ years: check yourself'
        items.append(dict(text=line, kind=kind, status=status, evidence=evidence, matched=matched, missing=missing, note=note))
    return dict(source=source, cut=bool(cut), items=items)


def compared(text, before, after):
    """The must-haves covered by a copy before and after an edit, as [covered, checked], and the ones that changed."""
    rows = [[item for item in coverage(text, doc)['items'] if item['kind'] == 'required'] for doc in (before, after)]
    covered = [{item['text'] for item in items if item['status'] == 'covered'} for items in rows]
    count = [[len(found), sum(item['status'] != 'unchecked' for item in items)] for found, items in zip(covered, rows)]
    return dict(before=count[0], after=count[1], lost=sorted(covered[0] - covered[1]), gained=sorted(covered[1] - covered[0])) if any(rows) else None


def gate(violations, **found):
    """Whether a text passes, and for a résumé the lines behind its violations and its suggestions."""
    violations = list(dict.fromkeys(violations))
    return dict(passed=not violations, violations=violations,
                **{name: [dict(line=row['line'], text=row['text']) for row in rows] for name, rows in found.items()})


def pages(pdf):
    with resume.pdf_lock, pdfium.PdfDocument(pdf) as file:
        return len(file)


def chosen(profile):
    """A target's projects that portfolio.json holds."""
    return [key for key in profile['projects'] if key in portfolio]


def same(master, doc):
    """How a target stands to the master: the same text, the same lines in another order, or None."""
    before, after = quality.strings(master), quality.strings(doc)
    return 'text' if before == after else 'lines' if sorted(map(quality.bag, before)) == sorted(map(quality.bag, after)) else None


def library():
    latest = resume.latest()
    entry = resume.read(latest)
    items = [dict(key='master', name='Master résumé', detail=entry['label'], version=latest, created=entry['created'], fileName=user.file_stem('Resume') + '.pdf',
                  pages=pages(resume.pdf(latest)), gate=gate([problem['text'] for problem in resume.missing(entry['document'])], lines=[], suggestions=quality.suggestions(entry['document'])))]
    for key, profile in profiles.items():
        suggestions = []
        item, found, lines = dict(key=key, name=profile['name'], detail=profile['detail'], version=latest), [], []
        for length, field in (('short', 'pages'), ('long', 'longPages')):
            if length == 'long' and not chosen(profile):
                continue
            try:
                pdf, info = tailor(dict(title=profile['name'], target=key, length=length), latest)
                item |= {field: pages(pdf), 'edits': info['edits'], 'left': info['left'], 'same': same(entry['document'], info['document'])} if length == 'short' else {field: pages(pdf)}
                found += info['gate']['violations']
                lines, suggestions = info['gate']['lines'], info['gate']['suggestions']
            except ValueError as error:
                found.append(str(error))
        items.append(dict(item, gate=gate(found, lines=lines, suggestions=suggestions)))
    return items


def impact(version):
    """What publishing master `version` would do to each target: the lines that would then cite what it does not say."""
    found = []
    for key, profile in profiles.items():
        doc, made = compose(dict(title=profile['name'], target=key), version)
        facts = quality.facts(doc, made['sources'])
        found.append(dict(key=key, name=profile['name'], facts=[dict(fact, line=quality.line(doc, fact['at'])) for fact in facts]))
    return found


# when a page cannot hold every bullet, each role gets this many first, besides its core ones, and the rest go where there is room
most = 4
# how a tailored résumé picks its bullets. Rule 1 stopped at `most` even with room left. What was sent under it is made the same way
# again, until that role's own copy is edited
rule = 2


def core(block):
    return block.get('core','<b>' in block['text'])


# letters that are not a plain letter with a mark
letters = str.maketrans(dict(ł='l', Ł='L', ø='o', Ø='O', đ='d', Đ='D', ð='d', Ð='D', ħ='h', Ħ='H', ı='i', ß='ss', æ='ae', Æ='AE', œ='oe', Œ='OE', þ='th', Þ='Th'))


def file_name(*parts):
    """Name-Company-Role.pdf, the way an ATS shows it to a recruiter: in plain ASCII, except a part in a script that has no
    ASCII letters. Parenthesised asides such as "(Remote)" are dropped."""
    def plain(part):
        part = re.sub(r'\(.*?\)', '', part or '').translate(letters)
        if any(char.isalpha() and 'LATIN' not in unicodedata.name(char, '') for char in part):
            return re.sub('-+', '-', ''.join(char if unicodedata.category(char)[0] in 'LMN' else '-' for char in unicodedata.normalize('NFC', part)))
        return re.sub(r'[^A-Za-z0-9]+', '-', unicodedata.normalize('NFKD', part).encode('ascii', 'ignore').decode())
    return '-'.join(filter(None, (plain(part).strip('-') for part in parts)))[:120].rstrip('-') + '.pdf'


def target_file(target, length, pdf):
    return user.file_stem(target, 'with-projects' if length == 'long' else resume.counts[pages(pdf)].replace(' ', '-')) + '.pdf'


def target_for(title, posting=''):
    """The first target, in the order of resume-targets.json, that lists one of the title's role families (score.family). A family
    that takes in every software engineer says little, so it counts after the others, and then the posting's own words may name
    another target. A title with no family goes by those words too, else to the first target."""
    named = score.families()
    # the families are written "full-?stack": a space there is the same word
    labels = score.family(re.sub(r'\b(full|front|back) (stack|end)\b', r'\1-\2', title), named)
    broad = [label for label in labels if score.found(named[label][1], 'software engineer')]
    listed = lambda among: next(((key, label + ' role') for key, target in profiles.items() for label in among if label in target.get('families', ())), None)
    if found := listed([label for label in labels if label not in broad]):
        return found
    found = listed(broad) or (next(iter(profiles), None), 'No role family in the title')
    said = terms(posting) - {'end', 'call'}
    shared = {key: [word for word in dict.fromkeys(re.findall(r'[a-z0-9+#]{3,}', target.get('focus', '').lower())) if word in said] for key, target in profiles.items()}
    best = max(shared, key=lambda key: len(shared[key]), default=None)
    return (best, 'Posting says ' + ', '.join(shared[best][:3])) if best and len(shared[best]) >= len(shared[found[0]]) + 2 else found


def sent(job):
    """The record of the résumé last sent with a role, or None."""
    return next(iter(db.rows('lead_resumes', 'WHERE _lead = ? ORDER BY _order DESC LIMIT 1', job['id'])), None) if job.get('id') else None


def suggested(job):
    """The target for a role nobody picked one for, and why: the one its own copy was made for, the one it was sent, or the one
    its title and posting name."""
    if not job.get('id'):
        return target_for(job['title'].lower(), job.get('description') or '')
    if (own := layers.latest(layers.folder(posting=job['id']))) and own['target'] in profiles:
        return own['target'], 'Your edited copy'
    if (record := sent(job)) and record.get('target') in profiles:
        return record['target'], 'Sent with your application'
    return target_for(job['title'].lower(), job.get('description') or '')


def earlier(job):
    """Whether a role's résumé was sent under the first rule and not edited since."""
    record, own = sent(job), job.get('id') and layers.latest(layers.folder(posting=job['id']))
    return bool(record) and record.get('rule', 1) < rule and not (own and own.get('rule'))


def keyed(doc):
    """The document with each line named by its place in it."""
    for section in doc['sections']:
        for b, block in enumerate(section['blocks']):
            block['key'] = f"{section['title']}.{b}"
    return doc


def compose(job, version=None, edited=None, layer=None):
    """The tailored document with the target's and the posting copy's own edits over it (layers.over), and what tailor
    reports with it. Every line carries the key of its place in the master, which the edits refer to."""
    latest = version if version is not None else resume.latest()
    doc = resume.read(latest)['document']
    keyed(doc)
    title = job['title'].lower()
    text = title+' '+(job.get('description') or job.get('notes') or '').lower()
    ic = bool(re.search(r'individual contributor (?:role|position)|no direct reports|this is an? (?:senior )?ic role',text))
    manager = bool(re.search(r'you (?:will|would) manage (?:a |the )?team|manage a team of|direct reports|people manager',text))
    target, reason = (job['target'], 'Chosen in the request') if job.get('target') else suggested(job)
    profile = profiles[target]
    focus = terms(title+' '+profile['focus'])
    words = terms(text)

    def score(value):
        tokens = terms(value)
        return 5*len(tokens & focus)+min(10,len(tokens & words))

    sections = {s['title']:s['blocks'] for s in doc['sections']}
    sources = quality.strings(doc)
    experience = sections.get('EXPERIENCE', [])
    master = list(experience)
    rank = lambda block:score(block['text'])
    stack = layers.stack(target, job.get('id'), layer, latest)
    first = earlier(job)
    held, cut = (set(), set()) if first else layers.settled(stack, 'EXPERIENCE', master, lambda number: keyed(resume.read(number)['document']))
    optional = sorted((b for b in master if b.get('bullet') and not core(b) and b['key'] not in held | cut),key=rank,reverse=True)

    def arrange(dropped, capped=False):
        blocks = []
        for bullet,group in groupby(master,key=lambda b:bool(b.get('bullet'))):
            group = [b for b in group if b['key'] not in dropped]
            if bullet:
                group = group[:1]+sorted(group[1:],key=rank,reverse=True)
                if capped:
                    kept = {id(b) for b in sorted(group,key=lambda b:(b is group[0],core(b),rank(b)),reverse=True)[:most] + [b for b in group if core(b) or b['key'] in held]}
                    group = [b for b in group if id(b) in kept]
            blocks += group
        return blocks

    def fits():
        try:
            return resume.draw(doc if first else layers.stacked(doc, stack))[1] >= 0
        except ValueError:
            return False

    def fill(dropped, capped=False):
        for block in optional:
            if block['key'] in dropped:
                experience[:] = arrange(dropped-{block['key']}, capped)
                if fits():
                    dropped.remove(block['key'])
        experience[:] = arrange(dropped, capped)

    rows = sections.get('TECHNICAL SKILLS', [])
    stood = shelves.places(rows,catalogued)
    written = {row['key']:row['text'] for row in rows}
    if job.get('description') or job.get('notes'):
        for row in rows:
            row['text'] = shelves.ordered(row['text'],lambda value:mentions(value,text),catalogued)
    rows[:] = [row for unit in sorted(shelves.units(rows,catalogued),key=lambda unit:max(map(rank,unit)),reverse=True) for row in unit]
    moved = [key for key,place in shelves.places(rows,catalogued).items() if place!=stood[key]]
    if 'headline' in profile:
        doc['headline'] = profile.get('title', doc['headline'].split('  /  ')[0])+'  /  '+profile['headline']
    doc['summary'] = profile.get('summary',doc['summary'])

    # a target names its projects from portfolio.json; a user with none gets no project section
    selected = chosen(profile)
    if selected and (job.get('description') or job.get('notes')):
        selected = sorted(selected,key=lambda key:score(portfolio[key]['brief'])+
                          (3 if key==selected[0] else 0),reverse=True)
    project = selected and portfolio[selected[0]]
    featured = project and dict(title='SELECTED PROJECT',blocks=[dict(paragraph(f"<b>{project['name']}:</b> {project['brief']}"),key='SELECTED PROJECT.0')])
    index = next((i for i,s in enumerate(doc['sections']) if s['title']=='TECHNICAL SKILLS'), len(doc['sections']))
    if featured:
        doc['sections'].insert(index,featured)
    experience[:] = arrange(cut)
    whole = not first and fits()
    if not whole and not first and 'layout' in doc:
        # a layout the person chose is set tighter before a line goes
        loose, doc = doc, resume.laid(doc, tight=resume.layout(resume.tightened(layers.stacked(doc, stack)))['tight'])
        whole = fits()
        doc = doc if whole else loose
    if not whole:
        dropped = cut | {b['key'] for b in optional}
        experience[:] = arrange(dropped, capped=True)
        if featured and not fits():
            doc['sections'].remove(featured)
        fill(dropped, capped=True)
        if not first:
            fill({b['key'] for b in master}-{b['key'] for b in experience})
        if 'layout' in doc and not fits():
            doc = resume.tightened(doc)
    kept = {b['key'] for b in experience}
    left = [b for b in master if b['key'] not in kept]
    if edited is not None:
        layer = layers.diff(layers.stacked(doc, stack[:-1]), edited, left)
        stack[-1]['layer'] = layer
        # a line put back is generated again, so it follows the master like the others
        if back := layers.settled([dict(layer=layer)], 'EXPERIENCE', left)[0]:
            experience[:] = arrange({b['key'] for b in left}-back)
    doc, edits = layers.over(doc, stack)
    experience = next((s['blocks'] for s in doc['sections'] if s['title']=='EXPERIENCE'), [])
    shown = {name for b in experience for name in (b.get('key'), quality.plain(b['text']))}
    head = lambda block: next((b for b in reversed(master[:master.index(block)]) if not b.get('bullet')), dict(key=None, text=''))
    left = [dict(key=b['key'], text=quality.plain(b['text']), source=b['text'], head=head(b)['key'], under=quality.plain(head(b)['text'])) for b in left if not shown & {b['key'], quality.plain(b['text'])}]
    stories = sorted((quality.plain(b['text']) for b in experience if b.get('bullet')),key=score,reverse=True)
    matches,targets={},{}
    for area,topics in catalog.items():
        matches[area],targets[area]=[],[]
        for group in topics:
            known,learning = groups[group]
            matches[area].extend(v for v in known if mentions(v,text))
            targets[area].extend(v for v in learning if mentions(v,text))
    question = profile['question']
    if manager and not ic:
        question='How would you set engineering priorities, coach the team and decide what work to own personally?'
    scope = 'Individual contributor' if ic else 'People management indicated' if manager else 'Team scope unconfirmed'
    return doc, dict(left=left, selected=selected, skills=written, moved=moved, master=sources, sources=sources+([featured['blocks'][0]['text']] if featured else []), edits=edits,
                     project=project['name'] if featured and any(s['title']==featured['title'] for s in doc['sections']) else None,
                     info=dict(target=target,targetName=profile['name'],targetReason=reason,scope=scope,version=latest,
                               matches=matches,targets=targets,stories=stories[:2],question=question,left=left,
                               edits=dict(number=edits['entry']['number'] if edits['entry'] else 0,
                                          conflicts=len(edits['conflicts']))))


def flaws(doc, made):
    """What keeps a tailored copy from being used: a claim its sources do not hold, a skill under another label than in the
    master, and wording the rules refuse in a line the app wrote. A line of the master or one the person edited only gets
    suggestions."""
    base = [quality.bag(text) for text in quality.strings(made['edits']['base'])]
    edited = [text for text in quality.strings(doc) if quality.bag(text) not in base]
    return quality.located(doc, made['sources']) + mislabelled(doc, made) + quality.written(doc, made['master'] + edited)


def employers(doc, made, job):
    """The employers a tailored copy names and the master does not. The company the copy is for may be named, but not as a place
    the person worked."""
    known = {name.lower() for name in claims.employers}
    said = [quality.plain(text) for text in quality.strings(made['edits']['base']) + made['sources']]
    found = []
    for at, text, _ in quality.lines(doc):
        text = quality.plain(text)
        if text in said:
            continue
        for name in (re.sub(r'^(?:Joined|Left) ', '', name) for name in claims.names(text, said)):
            place = re.search(rf"\b(?:at|joined|left|ex-?) ?{re.escape(name)}(?!\w)", text, re.I)
            if (place or name.lower() in known) and name not in vocabulary and (place or name.lower() != (job.get('company') or '').lower()):
                found.append(dict(at=at, text=f'"{name}" is not in the master résumé', where=quality.place(doc, at), quote=quality.around(text, name)))
    return found


def mislabelled(doc, made):
    """The skills rows that hold the master's words with a skill under another label."""
    rows = [(f'{s}.{b}', block, made['skills'][block['key']]) for s, section in enumerate(doc['sections'])
            for b, block in enumerate(section['blocks']) if block.get('key') in made['skills']]
    return [dict(at=at, text=f'A skill moved to another label: "{quality.plain(block["text"])[:60]}"', line=block['key']) for at, block, before in rows
            if block['key'] in made['moved'] or quality.bag(block['text']) == quality.bag(before)
            and shelves.shelved(block['text'], catalogued) != shelves.shelved(before, catalogued)]


def tailor(job, version=None):
    doc, made = compose(job, version)
    length = job.get('length') or 'short'
    if length not in ('short','long'):
        raise ValueError('Unknown résumé length')
    length = length if made['selected'] else 'short'
    posting = job.get('description') or ''
    cut = job.get('descriptionCut', 5990 <= len(posting) <= 6000)
    located = flaws(doc, made)+[dict(found,line=quality.line(doc,found['at']) if found['at'][0].isdigit() else found['at']) for found in resume.unprintable(doc)]
    violations = [v['text'] for v in located]
    # an edit that names another employer is not saved; one saved before this was checked is only pointed out
    named = [dict(text=f'{found["text"]} ({found["where"]})', line=quality.line(doc, found['at'])) for found in employers(doc, made, job)]
    pdf, whole = resume.render(doc), doc
    if length == 'long':
        whole = dict(doc, sections=[*doc['sections'], dict(title='SELECTED ENGINEERING PROJECTS', blocks=[block for key in made['selected'] for block in (
            dict(kind='role',text=portfolio[key]['name'],date='',bullet=False), paragraph(portfolio[key]['kind']), paragraph(portfolio[key]['detail']))])])
        violations += [v for key in made['selected'] for v in quality.wording(portfolio[key]['detail'])]
        violations += [found for key in made['selected'] for field in ('name','kind','detail') if (found := script.refused(portfolio[key][field]))]
        pdf = with_projects(pdf,doc['name'],made['selected'])
    return pdf,dict(made['info'],project=portfolio[made['selected'][0]]['name'] if length=='long' else made['project'],length=length,projects=bool(made['selected']),
                    fileName=file_name(doc['name'],job.get('company'),job['title']),document=whole,
                    headline=doc['headline'],summary=doc['summary'],
                    gate=gate(violations,lines=located,suggestions=named+[found for found in quality.suggestions(doc) if found not in located]),
                    coverage=coverage(posting,doc,cut))


def with_projects(pdf,name,selected):
    buf = BytesIO()
    canvas = Canvas(buf,pagesize=(612,792))
    y = 745
    words = [name]+[portfolio[key][field] for key in selected for field in ('name','kind','detail')]
    speech = None if script.simple(''.join(words)) else script.Speech(words)
    mirrored = bool(speech and speech.right)

    def lines(value,size,font,color):
        nonlocal y
        canvas.setFont(font,size)
        canvas.setFillColor(color)
        if speech and (mirrored or not script.latin(value)):
            text = script.Text(value,size,speech,'Bold' in font,532,marked=False)
            leading = max(size+4,text.above+text.below)
            text.draw(canvas,40,y,532,leading)
            y-=len(text.rows)*leading
            return
        for line in simpleSplit(value,font,size,532):
            canvas.drawString(40,y,line)
            y-=size+4

    lines(name,23,'Helvetica-Bold',resume.navy)
    lines('Selected engineering projects',13,'Helvetica-Bold',resume.teal)
    y-=15
    for key in selected:
        project=portfolio[key]
        lines(project['name'],13,'Helvetica-Bold',resume.navy)
        label = project['kind']+'   ·   GitHub repository'
        if github := user.current()['links']['github']:
            canvas.linkURL(f'https://github.com/{github}/{key}',(612-265,y-3,572,y+10) if mirrored else (40,y-3,265,y+10))
        lines(label,9,'Helvetica-Bold',resume.teal)
        lines(project['detail'],11,'Helvetica',resume.navy)
        y-=17
    if y<30:
        raise ValueError('Project portfolio exceeds one page')
    canvas.save()
    merged = BytesIO()
    with resume.pdf_lock, pdfium.PdfDocument(pdf) as doc, pdfium.PdfDocument(buf.getvalue()) as projects:
        doc.import_pages(projects)
        doc.save(merged)
    return merged.getvalue()
