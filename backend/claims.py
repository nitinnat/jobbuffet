import re
import unicodedata
from decimal import Decimal

import kit

# a capitalised word that is not in the sources is a name, unless it is one of these ordinary words or a STAR label
openers = set('''a an the this that these those my our your their its his her i we you they it he she me us them at in on
for from with by as to of into onto about against between under over across through during before after since until
while when whenever where wherever why how what which who whom whose whether if unless because so and but or nor yet
then also too each every both either neither one some any all most more many much few several no not none there here
now today later first next last finally initially eventually instead still once again only even just however
therefore thus meanwhile overall together soon yes situation task action result'''.split())
spelled = re.compile(r'\b(?:(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen'
                     r'|(?:twen|thir|for|fif|six|seven|eigh|nine)ty)(?:-?fold)?|(?:hundred|thousand|million|billion|dozen)s?'
                     r'|(?:a|one|two) (?:third|quarter)s?|halfs?|halves|halved|double[ds]?|triple[ds]?|quadrupled?|twice|thrice)\b')
figure = re.compile(r'\d(?:[\d,.]*\d)?%?')
titles = re.compile(r'\b(?:(?:senior|staff|principal|lead|chief|head|junior)\s+(?:software\s+|ml\s+|data\s+|research\s+)?'
                    r'(?:engineer|scientist|architect|developer|manager)|tech lead|team lead|manager|director|vp|cto|ceo|intern|founder)\b', re.I)
word = re.compile(r'[^\W\d_][\w.+#/-]*[\w+#]|[^\W\d_]')
possessive = re.compile(r"['’]s\b")
# a figure is compared with its unit, and K, M and B are scaled out: "2 billion" is "2 000 000 000", "9 billion" is not "9 hours"
scales = {'%': '%', 'percent': '%', 'k': 'K', 'thousand': 'K', 'm': 'M', 'million': 'M', 'b': 'B', 'billion': 'B', 'x': 'x',
          'ms': 'ms', 'second': 's', 'seconds': 's', 'minute': 'min', 'minutes': 'min', 'hour': 'h', 'hours': 'h', 'day': 'day',
          'days': 'day', 'week': 'week', 'weeks': 'week', 'month': 'month', 'months': 'month', 'year': 'year', 'years': 'year',
          'yrs': 'year'}
multiples = dict(K=1000, M=10**6, B=10**9)
quantity = re.compile(r'(?<![\w.])(\$)?(\d+(?:\.\d+)?)(?:\s*\+?\s*(%|(?:' + '|'.join(sorted((key for key in scales if key != '%'), key=len, reverse=True))
                      + r')\b))?', re.I)
ident = re.compile(r'(?<![\w.-])[a-z][a-z0-9]*(?:[-.][a-z0-9]+)*(?![\w-])', re.I)
phrase = re.compile(r"(?<![\w.])[A-Z][\w+#]*(?:[.\-/][\w+#]+)*(?: +(?:& +)?(?!I\b)[A-Z][\w+#]*(?:[.\-/][\w+#]+)*)+")


def latin(value):
    return all(not char.isalpha() or unicodedata.name(char, '').startswith('LATIN') for char in value)


def quantities(text):
    text = ident.sub(lambda m: ' ' if re.search(r'\d', m[0]) else m[0], text)
    text = re.sub(r'(?<=\d),(?=\d{3}\b)', '', text)
    text = re.sub(r'\b\d{1,3}(?: \d{3})+\b', lambda m: m[0].replace(' ', ''), text)
    found = {}
    for m in quantity.finditer(text):
        unit = scales.get((m[3] or '').lower(), '')
        value = format((Decimal(m[2]) * multiples.get(unit, 1)).normalize(), 'f')
        found.setdefault(((m[1] or '') + value, '' if unit in multiples else unit), m[0].strip())
    return found


def unsupported(text, sources):
    """The numbers (with their units), spelled-out quantities, titles, model or tool ids, technologies and names in a
    text that its sources do not contain. Text in square brackets is a placeholder and is skipped."""
    text = possessive.sub('', re.sub(r'\[[^\]]*\]', ' ', unicodedata.normalize('NFKC', text)))
    source = possessive.sub('', unicodedata.normalize('NFKC', '\n'.join(sources)))
    low, known = text.lower(), source.lower()
    words = {found.lower() for found in word.findall(source)}
    numbers = {found.replace(',', '').rstrip('%') for found in figure.findall(source)}
    found = [value for value in figure.findall(text) if value.replace(',', '').rstrip('%') not in numbers]
    found += [match.group() for match in spelled.finditer(low) if not re.search(rf'\b{match.group()}\b', known)
              and not re.search(r'\d\s*$', low[:match.start()])]
    reported = {re.sub(r'\D', '', value) for value in found}
    found += [written for key, written in quantities(text).items()
              if key not in quantities(source) and re.sub(r'\D', '', written) not in reported]
    found += [value for value in ident.findall(low) if re.search(r'\d', value) and not re.search(r'^\d|\d(?:st|nd|rd|th)$', value)
              and not re.search(rf'(?<![\w.-]){re.escape(value)}(?![\w-])', known)]
    found += [match.group() for match in titles.finditer(text) if match.group().lower() not in known]
    found += [value for value in kit.vocabulary if kit.says(value, low) and not kit.says(value, known)]
    # a name of several words must appear as one phrase: "Vandelay AI" is not "Vandelay Data"
    found += [name for match in phrase.finditer(text)
              for name in [' '.join(match.group().split()[match.group().split()[0].lower() in openers:])]
              if ' ' in name and not re.search(rf'(?<!\w){re.escape(name.lower())}(?!\w)', ' '.join(known.split()))]
    found += [value for value in word.findall(text)
              if value.lower() not in words and ((value[0].isupper() or not latin(value)) and value.lower() not in openers
                                                 or any(char.isupper() for char in value[1:]))
              and not any(value.lower() in term.lower() for term in found)]
    return list(dict.fromkeys(found))
