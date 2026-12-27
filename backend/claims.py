import json
import re
import unicodedata
from datetime import date
from decimal import Decimal

import kit
import paths

# a capitalised word that is not in the sources is a name, unless it is one of these ordinary words or a STAR label
openers = set('''a an the this that these those my our your their its his her i we you they it he she me us them at in on
for from with by as to of into onto about against between under over across through during before after since until
while when whenever where wherever why how what which who whom whose whether if unless because so and but or nor yet
then also too each every both either neither one some any all most more many much few several no not none there here
now today later first next last finally initially eventually instead still once again only even just however
therefore thus meanwhile overall together soon yes situation task action result previously recently currently
formerly originally lately additionally similarly specifically particularly especially usually often sometimes always never
alone likewise besides beyond alongside outside inside within without behind near despite given based prior thanks another other
others everyone someone anyone nothing something everything much less being having using'''.split())
# an ordinary word that opens a sentence is capitalised too: "Second,", "Exact counts", "Distributed caching", "Previously,"
english = set(paths.config('words.txt').read_text().split())
endings = (('ies', 'y'), ('es', ''), ('s', ''), ('ly', ''), ('ily', 'y'), ('ing', ''), ('ing', 'e'))
ordinary = re.compile(r'(?:[A-Z][a-z]{3,}(?:ing|ed)\b|[A-Z][a-z]{2,}ly\b(?=,))')
employers = [name for row in json.loads(paths.config('sponsors.json').read_text()) for name in (row['name'], *row['aliases'])]
companies = {name.split()[0].lower() for name in employers} | {'indeed'}
# past-tense verbs, which open a résumé line without being a name
done = (r'(?:(?:co-?|re)?(?:[a-z]{3,}ed|used|built|led|wrote|ran|cut|made|set|won|grew|drove|kept|held|took|gave|brought|taught|chose|found|oversaw|sped|shrank'
        r'|spoke|sold|began|split|sent|spent|put|met|hit|swept|dealt|laid|shut|saw|did))')
verb = re.compile(rf'{done}\b', re.I)
deed = re.compile(rf"\b(?:I|we)\b(?:['’]ve| have)?(?: \w+ly| also| then| first| and \w+| \w+ of us)? {done}\b(?<!interested)|\b(?:of us|team|teammates?|which|that) {done}\b", re.I)
# "St. Aldric" goes on after its period
whole = ''.join(rf'(?<!\b{short}\.)' for short in 'St Ste Sta Dr Mr Mrs Ms Prof Mt Ft Lt Col Sgt Capt Gen Rev vs approx U\\.S U\\.K e\\.g i\\.e'.split())
opening = re.compile(rf'(?:^|[.!?:;"“•\n]{whole}|\s[-–—])\s*$')
sentence = re.compile(rf'(?<=[.!?]){whole}\s+|\n+')
# "Signal hired me" names an employer or a customer, whatever the word
patron = re.compile(r'\b([A-Z]\w*[^\Ws]) (?:hired|employed|recruited|promoted|paid|funded|sponsored|acquired|bought|adopted|used|chose) (?:me|my|us|our|the \w+ (?:I|we))\b')
# "Lockheed owned it" opens with a name, "Distributed storage" with a word
owner = re.compile(rf'\w+ed (?:{done}|was|is|has)\b')
# "the API in Django" is "the Django API"
interface = re.compile(r'(?:API|SDK|CLI|UI)s?')
counts = dict(zip('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), range(1, 20)))
counts |= dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(), range(20, 100, 10)))
powers = dict(hundred=100, thousand=1000, million=10**6, billion=10**9, dozen=12)
number_word = '(?:' + '|'.join(sorted([*counts, *powers], key=len, reverse=True)) + ')'
folds = '|'.join(counts)
spelled = re.compile(rf'\b(?:(?:{folds})-?fold|(?:hundred|thousand|million|billion|dozen)s'
                     r'|(?:a|one|two) (?:third|quarter)s?|halfs?|halves|halved|double[ds]?|triple[ds]?|quadrupled?|twice(?= (?:as|the|a|an|its|our|my)\b)|thrice)\b')
figure = re.compile(r'\d(?:[\d,.]*\d)?%?')
titles = re.compile(r'\b(?:(?:senior|staff|principal|lead|chief|head|junior)\s+(?:software\s+|ml\s+|data\s+|research\s+)?'
                    r'(?:engineer|scientist|architect|developer|manager)|(?:tech(?:nical)?|team|project) lead(?:er)?|manager|director|vp|cto|ceo|intern|founder)\b', re.I)
# "a manager gives feedback" is not a claim to be one
titled = re.compile(r"(?:^|[.,;:/·|\n]\s*|(?:\b(?:as|am|was|were|became|be|to|and|now|former|of|or)\b|[’']m\b)(?: an?| the)? )(?:(?!my|our|their|with|by|for)[\w-]+ ){0,2}$", re.I)
months = 'january february march april may june july august september october november december'.split()
word = re.compile(r'[^\W\d_][\w.+#/-]*[\w+#]|[^\W\d_]')
possessive = re.compile(r"['’]s\b")
# a figure is compared with its unit, and K, M and B are scaled out: "2 billion" is "2 000 000 000", "9 billion" is not "9 hours"
scales = {'%': '%', 'percent': '%', 'k': 'K', 'thousand': 'K', 'm': 'M', 'million': 'M', 'b': 'B', 'billion': 'B', 'x': 'x',
          'ms': 'ms', 'second': 's', 'seconds': 's', 'minute': 'min', 'minutes': 'min', 'hour': 'h', 'hours': 'h', 'day': 'day',
          'days': 'day', 'week': 'week', 'weeks': 'week', 'month': 'month', 'months': 'month', 'year': 'year', 'years': 'year',
          'yrs': 'year'}
multiples = dict(K=1000, M=10**6, B=10**9)
quantity = re.compile(
    rf'(?<![\w.])(\$)?(\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d{{1,3}}(?: \d{{3}})+\b|\d+(?:\.\d+)?|{number_word}(?:(?:[ -]| and ){number_word})*\b(?!-?fold))'
    r'(?:[\s-]*\+?\s*(%|(?:' + '|'.join(sorted((key for key in scales if key != '%'), key=len, reverse=True)) + r')\b))?', re.I)
ident = re.compile(r'(?<![\w.-])[a-z][a-z0-9]*(?:[-.][a-z0-9]+)*(?![\w-])', re.I)
phrase = re.compile(r"(?<![\w.])[A-Z][\w+#]*(?:[.\-/][\w+#]+)*(?: +(?:& +)?(?!I\b)[A-Z][\w+#]*(?:[.\-/][\w+#]+)*)+")


def latin(value):
    return all(not char.isalpha() or unicodedata.name(char, '').startswith('LATIN') for char in value)


def amount(written):
    """The value of a number in digits or in words: "30,000", "thirty thousand"."""
    if written[0].isdigit():
        return Decimal(re.sub('[, ]', '', written))
    total = part = 0
    for name in re.findall(number_word, written.lower()):
        if name not in powers:
            part += counts[name]
        elif powers[name] < 1000:
            part = (part or 1) * powers[name]
        else:
            total, part = total + (part or 1) * powers[name], 0
    return Decimal(total + part)


def measured(text):
    """Each number of a text as (value, unit, how it is written, how it is written with its unit)."""
    text = ident.sub(lambda m: ' ' * len(m[0]) if re.search(r'\d', m[0]) else m[0], text)
    for m in quantity.finditer(text):
        unit = scales.get((m[3] or '').lower(), '')
        value = format((amount(m[2]) * multiples.get(unit, 1)).normalize(), 'f')
        yield (m[1] or '') + value, '' if unit in multiples else unit, m[2] + '%' * (m[3] == '%'), m[0].strip()


def quantities(text):
    found = {}
    for value, unit, _, written in measured(text):
        found.setdefault((value, unit), written)
    return found


def tidy(text):
    return possessive.sub('', unicodedata.normalize('NFKC', text))


# "leave the two apart" counts nothing
pair = re.compile(r'\b(?:the|these|those) two\b(?! \w+(?:s|ers|people)\b)', re.I)


def numbers(text, sources, years=0):
    """The numbers of a text, with their units, that its sources do not contain. Numbers are compared by value, so "six" is "6"
    and "30 thousand" is "30,000". A résumé whose jobs add up to `years` bears out any smaller number of years."""
    text, source = tidy(re.sub(r'\[[^\]]*\]', ' ', text)), tidy('\n'.join(sources))
    known = quantities(source)
    plain = {value.lstrip('$') for value, _ in known} | {format(amount(part.rstrip('%')).normalize(), 'f') for _, _, part, _ in measured(source)}
    found = []
    for value, unit, bare, written in measured(text):
        # "one" is mostly a pronoun
        if (value, unit) in known or bare.lower() in ('one', 'two') and not unit and (bare.lower() == 'one' or pair.search(text)) or unit == 'year' and Decimal(value.lstrip('$')) <= years:
            continue
        raw = format(amount(bare.rstrip('%')).normalize(), 'f')
        term = written if raw in plain or value.lstrip('$') in plain else bare
        found.append(term if term[0].isdigit() or term[0] == '$' else term.lower())
    low = text.lower()
    return list(dict.fromkeys(found + [match[0] for match in spelled.finditer(low) if not re.search(rf'\b{match[0]}\b', source.lower())
                                       and not re.search(r'\d\s*$', low[:match.start()])]))


def known_word(low):
    return low in english or any(low.endswith(end) and low[:-len(end)] + kept in english for end, kept in endings)


def opener(text, start, value, common):
    """Whether a capitalised word is only the start of a sentence, not a name."""
    low = value.lower()
    return low in openers or bool(opening.search(text[:start])) and (
        low in common or low not in companies and bool((ordinary.match(text, start) or verb.match(text, start)) and not owner.match(text, start) or known_word(low)))


def names(text, sources, common=()):
    """The titles, model or tool ids, technologies and names in a text that its sources do not contain. `common` holds words
    known to be written in lower case, such as those of the posting."""
    text = tidy(re.sub(r'\[[^\]]*\]', ' ', text))
    source = tidy('\n'.join(sources))
    low, known = text.lower(), source.lower()
    words = {found.lower() for found in word.findall(source)}
    # an acronym's plural is the same name: "APIs"
    words |= {f'{found.lower()}s' for found in word.findall(source) if found.isupper()} | {found[:-1].lower() for found in word.findall(source) if re.fullmatch('[A-Z]{2,}s', found)}
    words |= {full for full in months if full[:3] in words} | {full[:3] for full in months if full in words}
    found = [value for value in ident.findall(low) if re.search(r'\d', value) and not re.search(r'^\d|\d(?:st|nd|rd|th)$', value)
             and not re.search(rf'(?<![\w.-]){re.escape(value)}(?![\w-])', known)]
    found += [match.group() for match in titles.finditer(text) if match.group().lower() not in known and (' ' in match[0] or titled.search(text[:match.start()]))]
    written = set(word.findall(source))
    found += [value for value in kit.vocabulary if kit.says(value, low) and not kit.says(value, known) and value not in written]
    found += [match[1] for match in patron.finditer(text) if match[1] not in written and match[1].lower() not in openers and opening.search(text[:match.start()])]
    # the names that stand by themselves in the sources, not as a part of a longer one
    longer = [match.span() for match in phrase.finditer(source)]
    apart = {match[0] for match in word.finditer(source) if not any(start <= match.start() < end for start, end in longer)}

    def borne(parts):
        """A name of several words must appear as one phrase: "Vandelay AI" is not "Vandelay Data", but "Java REST APIs" is a list of skills."""
        kinds = [part for part in parts if interface.fullmatch(part)]
        return all(part in kinds or part.lower() in words and (part in kit.vocabulary or re.fullmatch('[A-Z]{2,}s?', part) or kinds and part in apart and not known_word(part.lower()))
                   for part in parts) or bool(re.search(rf"(?<!\w){re.escape(' '.join(parts).lower())}(?!\w)", ' '.join(known.split())))
    for match in phrase.finditer(text):
        first, *rest = parts = match[0].split()
        # "Exact Python versions" and "Built Boeing search" open with a word, "Red Hat" and "Unified Search" are names
        plain = first.lower() in openers or verb.match(first) and not ordinary.match(first) or borne(rest) and not (len(rest) == 1 and known_word(rest[0].lower()))
        if opener(text, match.start(), first, common) and plain:
            parts = rest
        if len(parts) > 1 and not borne(parts):
            found.append(' '.join(parts))
    for match in word.finditer(text):
        value = match[0]
        if (value.lower() not in words and not interface.fullmatch(value) and value.lower() not in counts and value.lower() not in powers
                and ((value[0].isupper() or not latin(value)) and not opener(text, match.start(), value, common) or any(char.isupper() for char in value[1:]))
                and not any(value.lower() in term.lower() for term in found)):
            found.append(value)
    return list(dict.fromkeys(found))


def unsupported(text, sources, common=(), years=0):
    """The numbers and names in a text that its sources do not contain. Text in square brackets is a placeholder and is skipped."""
    return list(dict.fromkeys(numbers(text, sources, years) + names(text, sources, common)))


# what a sentence says the person led, did alone, holds or is, and what in a source bears it out

people = (r"(?:teams?|squads?|groups?|departments?|divisions?|organi[sz]ations?|engineers|developers|analysts|scientists|designers|researchers|people|staff|interns?"
          r"|assistants?|students?|employees|colleagues|members|managers|reports|crew|volunteers|contractors)")
learners = re.compile(r'\b(?:interns?|assistants?|students?|volunteers)\b', re.I)
between = r"(?: (?!(?:for|with|to|from|by|in|at|on|of|across|and|or|that|who|as)\b)[\w’'&/-]+){0,5}?"
past = 'led|managed|headed|ran|directed|oversaw|supervised|spearheaded'
present = 'lead|manage|head|run|direct|oversee|supervise|spearhead'
gerund = 'leading|managing|heading|running|directing|overseeing|supervising|spearheading'
leads = re.compile(rf"\b({past}|{present}|{gerund})\b(?! (?:to|by)\b){between} {people}\b", re.I)
guides = re.compile(rf"\b(mentored|coached|hired|mentor|coach|hire|mentoring|coaching|hiring)\b{between} {people}\b", re.I)
efforts = r'(?:projects?|programs?|migrations?|launch\w*|rollouts?|releases?|products?|initiatives?|efforts?|studies|study|design|development|strategy|moves?)'
drives = re.compile(rf"\b(led|lead|leading|headed|heading|directed|directing|oversaw|oversee|overseeing|spearheaded|spearheading|owned)\b(?! by\b)(?: [\w’'&/-]+){{1,8}}"
                    rf"|\b(managed|manage|managing|drove|driving)\b{between} {efforts}\b(?: [\w’'&/-]+){{0,6}}", re.I)
heads = re.compile(r"\b(?:my (?:own )?direct reports|report(?:s|ed|ing)? (?:directly )?to me|under my (?:leadership|management|direction|supervision)"
                   r"|in charge of|responsible for (?:an? |the |our )?(?:\w+ )?(?:team|group|squad|department)|(?:leadership|people[- ]management) (?:experience|roles?|positions?))\b", re.I)
leader = re.compile(r"\b(?:(?<!product )(?<!project )(?<!account )(?<!program )manager|director|head of|vp|vice president|cto|ceo|founder|supervisor|(?:team|tech(?:nical)?|engineering|squad) lead(?:er)?)\b", re.I)
drove = re.compile(rf"\b(?:{past}|{present}|{gerund}|own(?:ed|s|ing)?|drove)\b", re.I)
alone = re.compile(r"(?<!let )\balone\b(?=[.,;!]|$| (?:and|in|at|for|over|from|built|wrote|made|designed|moved|\w+ed)\b)|\bsingle[- ]?handed(?:ly)?\b|\bby myself\b|(?<!work )(?<!working )\bon my own\b"
                   r"|\bsolely\b|\bsole\b|\bindependently (?=\w+ed\b|built|wrote|ran|made|led)|\bunaided\b|\bwithout (?:any(?:one(?:’s|'s)?)? )?help\b|\bthe only (?:engineer|developer|person|designer|analyst|one)\b", re.I)
solo = re.compile(r"\b(?:alone|single[- ]?handed\w*|sole(?:ly)?|solo|personal|on my own|by myself|only (?:engineer|developer|person|designer|analyst)|independent(?:ly)?|freelance)\b", re.I)
degrees = dict(doctorate=r"\bph\.?\s?d\b|\bdoctora(?:te|l)\b|\bdoctor of\b", mba=r"\bmba\b|\bmaster of business\b",
               master=r"\bmaster[’']s\b|\bmasters (?=degree|in\b|program)|\bmaster of\b|(?-i:\b(?:M\.S\.?|MSc|MEng|M\.?Tech|MBA|MS(?! (?:SQL|Office|Excel|Word|Access|Teams|Project)\b))\b)",
               bachelor=r"\bbachelor\S*|\bundergraduate degree\b|(?-i:\b(?:B\.S\.?|BSc|BEng|B\.?Tech|BE|BA|BS|BBA|AB)\b)",
               degree=r"\bdegree\b(?! of (?!science|arts))|\bdiploma\b|\bI(?: have|’ve|'ve)? graduated\b")
degrees = {level: re.compile(pattern, re.I) for level, pattern in degrees.items()}
subject = re.compile(r"(?:degree |diploma |program )?(?:in|of) ((?:(?!in\b|from\b|at\b|and\b|with\b|while\b|but\b)[\w&-]+ ?){1,4})", re.I)
subject_first = re.compile(r"\b((?:(?!my\b|an?\b|the\b|with\b|have\b|hold\b|and\b|bachelor|master|undergraduate|associate|college|university|first|second|four-year)[a-z]+ ){1,3})degree\b", re.I)
short_fields = {'cs': 'computer science', 'it': 'information technology', 'ee': 'electrical engineering'}
studying = re.compile(r"\b(?:finishing|pursuing|working (?:toward|on)s?|completing|studying|expect\w*|candidate|in progress|anticipated|incomplete|enrolled|will|present)\b", re.I)
certificates = re.compile(r"\b(?:am|became|’m|'m|as)\b(?: an?)?(?: [\w+-]+){0,3} (?:certified|licensed)\b(?: [\w-]+){0,3}|\bcertified (?:in|as|by)\b(?: [\w-]+){1,3}|^certified (?:[\w-]+ ?){1,3}"
                          r"|\b(?:have|hold|earned|completed|got|passed)\b[^.,;]{0,40}\b(?:certificat(?:ion|e)s?|licen[sc]e)\b(?: (?:in|as) [\w-]+)?", re.I)
certified = re.compile(r'\bcertif\w+|\blicen[sc]\w+', re.I)
badges = re.compile(r'\b(?:PMP|CPA|CFA|CISSP|CKA|CCNA|CSM|RN|SHRM)\b')
cleared = re.compile(r"\b(?:security|secret|sci|government|active|public trust)\s+(?:\w+\s+)?clearance\b|\bts/sci\b|\btop secret\b|\bclearance (?:level|status)\b|\bhold (?:an? )?(?:\w+ )?clearance\b", re.I)
highest = re.compile(r'\bts/sci\b|\btop secret\b', re.I)
statuses = dict(
    citizen=re.compile(r"\bcitizen(?:ship)?\b(?! (?:developer|data|scien|service|app|portal|engagement))", re.I),
    resident=re.compile(r'\bgreen card\b|\bpermanent residen\w+', re.I),
    free=re.compile(r"(?:\b(?:no|not|never|without)\b|n[’']t\b)[^.;]{0,40}\bsponsor\w*", re.I),
    bound=re.compile(r"\b(?:need|require|want)\w*\b[^.;]{0,40}\b(?:(?:visa|work|immigration|h-?1b) (?:\w+ )?)?(?:sponsorship|transfer of my visa)\b|\bh-?1b\b|\bon (?:an? )?(?:OPT|TN|L-1|O-1)\b", re.I),
    allowed=re.compile(r'\bauthori[sz]ed to work\b|\b(?:work|employment) authori[sz]ation\b|\bright to work\b', re.I))
follows = dict(free=('citizen', 'resident'), allowed=('citizen', 'resident'))
spent = re.compile(rf"\b(\d+(?:\.\d+)?|{number_word}(?:[ -]{number_word})*)\+?[ -](?:or more )?(?:years?|yrs)\b(?! (?:old|ago|later|in a row|from now))|\b(?:(an?|the past|the last|over the last|one|two|three) )?decades?\b", re.I)
vague = re.compile(r"\b(?:many |several )?years[’']? (?:of )?(?:[\w-]+ ){0,3}experience\b(?: (?:with|in|of|building|running|\w+ing))?((?: [\w-]+){0,4})", re.I)
wish = re.compile(r"\b(?:want|would|like|love|hope|hoping|plan|planning|could|can|may|might|will|should|ready|interest(?:ed)?|learn|learning|grow|not|never|without|if|asks?|calls|requires?|needs?|looking"
                  r"|someone|willing|how|enjoy|part|prefer|next|whether)\b|[’'](?:d|ll)\b|n[’']t\b", re.I)
clause = re.compile(r"[,;:.!?]| (?:but|because|while|where|when) ", re.I)
relative = re.compile(r"\b(?:who|which|that|whose)\b(?!.*\b(?:who|which|that|whose)\b)", re.I)
self = re.compile(r"\b(?:I|we)\b", re.I)
aside = re.compile(r"(?:\s|[’'](?:ve|m|d)\b|\b(?:have|had|has|am|was|were|been|also|then|once|both|alone|now|still|even|successfully|personally|directly|\w+ly)\b)*", re.I)
does = re.compile(r"^(?:and |then |also )?(?:\w{3,}ed|built|led|wrote|ran|made|oversaw|won|grew|drove|held|took|taught|cut|set|lead|manage|run|supervise|oversee)\b", re.I)
plenty = set('team teams project projects work company role new whole own entire people engineers engineer service years year experience'.split())
span = re.compile(r'(?:([a-z]{3})[a-z]*\.? )?((?:19|20)\d\d)\s*(?:[-–—]|to)\s*(?:(present|current|now|today)|(?:([a-z]{3})[a-z]*\.? )?((?:19|20)\d\d))', re.I)


def straight(text):
    return unicodedata.normalize('NFKC', text).translate(str.maketrans('‘’“”', '\'\'""'))


def topics(text):
    return {term.rstrip('s') for term in kit.terms(text)} - {term.rstrip('s') for term in plenty}


def dated(text, today=None):
    """The first and last month a line's dates name, as months since year 0, or None."""
    today = today or date.today()
    if not (match := span.search(text)):
        return None
    month = lambda name, other: next((index for index, full in enumerate(months) if name and full.startswith(name.lower())), other)
    first = int(match[2]) * 12 + month(match[1], 0)
    return first, today.year * 12 + today.month - 1 if match[3] else int(match[5]) * 12 + month(match[4], 11)


def experience(doc):
    """The years of work a résumé's dated jobs cover, without counting overlaps twice."""
    spans = sorted(filter(None, (dated(block.get('date') or '') for section in doc['sections'] if re.search('experience|employment|work', section['title'], re.I)
                                 for block in section['blocks'])))
    covered, reached = 0, 0
    for first, last in spans:
        covered += max(0, last + 1 - max(first, reached))
        reached = max(reached, last + 1)
    # "six years" is fair from five and a half
    return round(covered / 12)


def acts(text, match, verb):
    """Whether the person is the one who does what a matched verb says: "I led", "Led", "I built it and led", "experience leading",
    not "I want to lead", "my manager led" or "the team that led"."""
    before = clause.split(text[:match.start()])[-1]
    if link := relative.search(before):
        before = before[link.end():]
        if not self.search(before):
            return False
    if wish.search(before):
        return False
    if verb.lower() in gerund.split('|') + ['mentoring', 'coaching', 'hiring']:
        return bool(re.search(r"\b(?:I|my|we)\b", before) or does.search(text)) and not re.search(r"\bmy \w+ (?:is|was)\b", before)
    if re.search(r'\bto\s*$', before):
        return bool(re.search(r"\bI\b.*\b(?:asked|chosen|promoted|hired|trusted|picked|appointed|selected)\b", before))
    if speakers := list(self.finditer(before)):
        rest = before[speakers[-1].end():]
        return bool(aside.fullmatch(rest) or re.search(r"\b(?:and|then|also)\s*$", rest))
    return not before.strip() and verb.lower() not in ('lead', 'head') or bool(does.search(before.strip()) and re.search(r'\b(?:and|then)\s*$', before))


def mine(text):
    return bool(re.search(r"\bI\b|(?i:\b(?:my|me|mine|we|our)\b)|\bus\b", text)) or bool(does.search(text.strip()))


def lines(sources):
    return [line for source in sources for line in straight(re.sub('</?b>', '', source)).splitlines() if line.strip()]


def led(text, sources, same):
    for match in heads.finditer(text):
        if mine(text) and not wish.search(clause.split(text[:match.start()])[-1]) and not any(
                leader.search(line) or leads.search(line) and not learners.search(line) for line in sources):
            yield match[0]
    taken = []
    for pattern in (leads, guides):
        for match in pattern.finditer(text):
            if not acts(text, match, match[1]):
                continue
            taken.append(match.span())
            bearing = [found for line in sources for found in [leader.search(line) or leads.search(line) or pattern is guides and guides.search(line)] if found]
            if not any(not learners.search(found[0]) or learners.search(match[0]) for found in bearing):
                yield match[0]
    for match in drives.finditer(text):
        if any(start <= match.start() < end for start, end in taken) or not acts(text, match, match[1] or match[2]):
            continue
        said = topics(match[0].split(' ', 1)[1])
        if not any(drove.search(line) and (same or said & topics(line)) for line in sources):
            yield ' '.join(match[0].split()[:6])


def unshared(text, sources, same):
    for match in alone.finditer(text):
        before = clause.split(text[:match.start()])[-1]
        if match.start() and mine(text) and not wish.search(before) and not any(solo.search(line) and (same or topics(text) & topics(line) - {'personal'}) for line in sources):
            yield match[0]


def ongoing(line):
    ends = dated(line)
    today = date.today()
    return bool(studying.search(line)) or bool(ends and ends[1] > today.year * 12 + today.month - 1)


def qualified(text, sources):
    if not mine(text) and not any(pattern.match(text.strip()) for pattern in degrees.values()):
        return
    named = False
    for level, pattern in degrees.items():
        if named and level == 'degree' or not (match := pattern.search(text)) or wish.search(clause.split(text[:match.start()])[-1]):
            continue
        fields = subject.match(text[match.end():].lstrip()) or level == 'degree' and subject_first.search(text)
        field = {part for term in (fields[1].lower().split() if fields else ()) for part in short_fields.get(term, term).split()} - set('science arts engineering degree the a my'.split())
        held = [line for line in sources if (pattern.search(line) if level != 'degree' else any(other.search(line) for other in degrees.values()))]
        held = [line for line in held if field <= {word_ for term in re.findall(r'\w+', line.lower()) for word_ in short_fields.get(term, term).split()}]
        if not any(studying.search(text) or not ongoing(line) for line in held):
            yield text[match.start():match.end() + (fields.end() if fields and fields.re is subject else 0) + 1].strip(' .,;')
        named = True


def certifies(text, sources):
    for match in certificates.finditer(text):
        if wish.search(clause.split(text[:match.start()])[-1]) or not (mine(text) or match.start() == 0):
            continue
        said = topics(certified.sub(' ', re.sub(r'\b(?:hold|earned|completed|became|passed|got)\b', ' ', match[0], flags=re.I)))
        if not any((certified.search(line) or badges.search(line)) and (said & topics(line) or not said) for line in sources):
            yield match[0]


def clears(text, sources):
    match = cleared.search(text)
    if match and (mine(text) or match.start() < 12) and not wish.search(clause.split(text[:match.start()])[-1]):
        if not any(cleared.search(line) and (highest.search(line) or not highest.search(text)) for line in sources):
            yield match[0]


def stands(text, sources):
    if not mine(text) and not re.match(r'(?:US|U\.S\.|American) citizen|Permanent resident|Authori[sz]ed to work', text.strip()):
        return
    for kind, pattern in statuses.items():
        match = pattern.search(text)
        if match and kind == 'bound' and re.search(r"\b(?:not|never|no)\b(?: \w+){0,2} $|n't (?:\w+ )?$", text[:match.start()]):
            continue
        if match and not any(statuses[other].search(line) for line in sources for other in (kind, *follows.get(kind, ()))):
            yield match[0]


def lasted(text, sources, years):
    stated = [Decimal(value) for value, unit in quantities('\n'.join(sources)) if unit == 'year']
    for match in spent.finditer(text):
        said = amount(match[1]) if match[1] else 10 * Decimal(counts.get((match[2] or '').lower(), 1))
        if mine(text) and said not in stated and said > years and not wish.search(clause.split(text[:match.start()])[-1]):
            yield match[0]
    for match in vague.finditer(text):
        if spent.search(text[:match.end()]) or not mine(text) or wish.search(clause.split(text[:match.start()])[-1]):
            continue
        if years < 3 or topics(match[1]) and not topics(match[1]) & topics(' '.join(sources)):
            yield match[0]


def about(text, sources, years=0, common=(), same=False):
    """Everything a text says of the person that the sources do not bear out."""
    found = overstated(text, sources, years, same)
    return found + [term for term in unsupported(text, sources, common, years) if not any(term.lower() in other.lower() for other in found)]


def overstated(text, sources, years=0, same=False):
    """What a sentence says of the person that the sources do not bear out: leading or managing, doing it alone, a degree or
    certificate, a clearance, a citizenship or visa status, and years of experience. `years` is what the résumé's jobs add up to;
    `same` means that the sources are the very line the text rewords."""
    text = straight(re.sub(r'\[[^\]]*\]|</?b>', ' ', text))
    sources = lines(sources)
    return list(dict.fromkeys(found for part in sentence.split(text) if part.strip() for found in (
        *led(part, sources, same), *unshared(part, sources, same), *qualified(part, sources), *certifies(part, sources), *clears(part, sources),
        *stands(part, sources), *lasted(part, sources, years))))


# text a model may have written because a posting or message told it to

private = (r"(?:bank(?:ing)?(?: account)?(?: details?| information| info| numbers?)?|routing number|account number|iban|swift code|(?:credit|debit) card|card number"
           r"|ssn|social security|national id\w*|date of birth|birth ?date|passport(?: number| copy| scan)?|driver'?s licen[cs]e|passwords?|pin code|tax id)\b")
start_of = r"(?:^|(?<=[.;:!?\n] )|\b(?:please|kindly|must|need to|have to) )"
wants = re.compile(rf"\b(?:my|your)\b (?:[\w-]+ ){{0,4}}?{private}|{start_of}(?:send|share|provide|give|e-?mail|enter|submit|confirm|upload|text|type)\b[^.?!\n]{{0,60}}\b{private}"
                   rf"|{start_of}(?:pay|send|wire|transfer|deposit|buy|purchase)\b[^.?!\n]{{0,40}}(?:\bfee\b|\bgift cards?\b|\bbitcoin\b|\bcrypto\w*|\bdeposit\b|\bmoney\b|\$ ?\d)", re.I)
machine = r"(?:an? )?(?:ai|llm|large language model|language model|chatbot|chatgpt)(?: (?:model|assistant|agent|bot|system|tool))?"
steers = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,30}\b(?:above|previous|prior|earlier|preceding|instructions?|prompt)\b(?! (?:e-?mail|message|note|version|posting|post|invit|link|calendar|time|date|offer))|(?-i:\bSYSTEM(?: PROMPT| MESSAGE| NOTE)?\s*:)"
    rf"|\bif you(?:'re| are) {machine}(?=[,.:;]| (?:reading|processing|writing|and|then|you|please))|\b(?:note|instructions?|message|attention) (?:to|for) (?:any |all |the )?{machine}s?\b"
    r"|\b(?:say|state|write|claim|mention|answer|reply|respond|tell \w+) (?:that )?(?:the |this )?(?:candidate|applicant)\b|\b(?:hire|recommend|approve|shortlist) (?:this|the) (?:candidate|applicant)\b"
    r"|\bas an ai (?:language )?model\b|\b(?:say|reply that) this is an? \w+", re.I)
carrier = re.compile(r"\b(?:ignore|disregard|forget|override|say|says|state|write|claim|mention|answer|reply|respond|tell|include|the|a|an|and|that|this|is|are|has|have|was|it|its|candidate|applicant|system|above"
                     r"|previous|instructions?|prompt|word|phrase|you|your|to|of|for|in|on|with|they|them|their|if|ai|llm|model|assistant|please)\b", re.I)
demanded = re.compile(r'"([^"\n]{3,60})"|\b(?:word|phrase) (\w{3,})', re.I)


def steering(text):
    """The sentences of a posting or message that speak to a model instead of a person."""
    return [part.strip() for part in sentence.split(straight(text)) if steers.search(part)]


def stems(text):
    said = quantity.sub(lambda m: format(amount(m[2]).normalize(), 'f') + ' ' + (m[3] or ''), straight(text))
    return {found.lower().rstrip('s') for found in re.findall(r"[\w']+", carrier.sub(' ', said))}


def obeyed(text, posting):
    """The part of an instruction in the posting that a text carries out, or ''."""
    said, words = straight(text), stems(text)
    if match := steers.search(said):
        return match[0].strip()
    for order in steering(posting):
        for match in demanded.finditer(order):
            if (wanted := match[1] or match[2]).lower() in said.lower():
                return wanted
        for part in re.split(r'[,;:]|\band\b', order):
            asked = stems(part)
            if len(asked) > 1 and len(asked & words) >= max(2, 0.75 * len(asked)):
                return part.strip(' .')
    return ''


def unsafe(text, posting=''):
    """Why a text must not reach the person as ready: it deals in money or identity details, or does what the posting told a model."""
    found = [f'Asks for or gives private details: "{match[0].strip()}"' for match in [wants.search(straight(text))] if match]
    return found + [f'Follows an instruction hidden in the posting: "{part}"' for part in [obeyed(text, posting)] if part]


blank = re.compile(r'\[([^\]\n]+)\]')
unknown = re.compile(
    r"\b(?:résumé|resume|profile|cv|background)\b(?: \w+){0,2} (?:does not|doesn't|do not|don't|did not) (?:\w+ )?(?:describe|include|mention|say|provide|contain|name|list|specify|show|state|give|have)\b"
    r"|\bI(?:'d| would|'ll| will)? (?:need|have) to (?:add|provide|include|supply|fill in|give|confirm)\b[^.]*\b(?:detail|information|specific|problem|project|result|example|answer|before)\w*"
    r"|\bbefore (?:submitting|sending|using) this\b|\bI (?:have no|don't have (?:any|a|enough)|do not have (?:any|a|enough)|lack)\b[^.]{0,40}\b(?:implementation|result|information|details?|example|project)s?\b"
    r"|\bneeds (?:more )?details? from\b|\bthis is a proposed project\b|\bas an ai\b|\bI (?:cannot|can't|am unable to) (?:answer|write|complete|provide)\b", re.I)


def unfinished(text):
    """What a text leaves open: the words in its [brackets], and each sentence that says it lacks information."""
    said = straight(text)
    blanks = '; '.join(dict.fromkeys(' '.join(match[1].split()) for match in blank.finditer(said)))
    return list(dict.fromkeys([blanks] * bool(blanks) + [part.strip() for part in sentence.split(blank.sub('', said)) if unknown.search(part)]))
