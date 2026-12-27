import json
import re
import unicodedata
from zoneinfo import ZoneInfo

import db
import importer
import paths

tiers = ('core', 'adjacent', 'ml', 'general', 'far')
reasons = ('adjacent', 'ml', 'general', 'far', 'function', 'thin')
persona_fields = ('work', 'field', 'notAFit', 'family', 'builds', 'wrong')
most = 10
cache = {}
# major US metros: the setup wizard's choices, LinkedIn's names for them and the DOL worksite cities of each sponsor region
catalogue = json.loads(paths.config('markets.json').read_text())
# the kinds of work a persona may call wrong: the words it says each with, the role families that mean it was chosen, and
# what names it in a résumé's titles or skills. Research has none, since a past research job does not say more of it is wanted
subjects = json.loads(paths.config('subjects.json').read_text())


def current():
    """The profile in the database, else the shipped generic one in the browser's time zone. Read again after any write to the database, since a read
    of the database costs far more than the many calls scoring makes."""
    key = db.file.absolute(), db.generation
    if cache.get('key') != key:
        shipped = json.loads((paths.defaults / 'profile.json').read_text())
        found = importer.document('profile') or dict(shipped, timezone=importer.document('timezone', shipped['timezone']))
        cache.update(key=key, value=validate(found))
    return cache['value']


def markets():
    found = current()
    return ({'Remote': found['remote']['pattern']} if found['remote'] else {}) | {m['name']: m['pattern'] for m in found['markets']}


def named_places():
    """The patterns that find a place in a text: the user's own markets and the catalogue's."""
    return list(dict.fromkeys([*markets().values(), *(m['pattern'] for m in catalogue)]))


def weights():
    found = current()
    return ({'Remote': found['remote']['weight']} if found['remote'] else {}) | {m['name']: m['weight'] for m in found['markets']}


def places():
    found = current()
    return ({'Remote': found['remote']['places']} if found['remote'] else {}) | {m['name']: m['places'] for m in found['markets']}


def regions():
    return {m['name']: m['region'] for m in current()['markets'] if m.get('region')}


def linkedin():
    known = {m['name']: m['linkedin'] for m in catalogue if 'linkedin' in m}
    return {m['name']: m.get('linkedin') or known.get(m['name'], m['name']) for m in current()['markets']}


def band():
    """'entry' or 'mid' for a profile at one of those levels, else None: titles are then read for senior levels and up."""
    return current()['level'].get('band')


def level():
    return current()['level']['label'] + ('-level' if band() else '')


def wanted():
    return f"a hands-on {level()} individual-contributor engineering role building {current()['persona']['work']}."


def without(text, says):
    """A list in prose without the items that say something."""
    text, cut = re.subn(says, '\0', text)
    if not cut:
        return text
    for pattern, left in ((r'\0 (?:and|or) (?=\w)', ''), (r' (?:and|or) \0(?= \w)', ''), (r'(\s*)[^,;:().\0]*\0[^,;:().]*', r'\1\0'), (r'\s*\(\0\)', ''),
                          (r'[,;]\s*\0(?=\s*(?:[,;).]|$))', ''), (r':\s*\0(?=\.|$)', ''), (r'\0[,;]\s*', ''), (r'\s*\0', '')):
        text = re.sub(pattern, left, text)
    return re.sub(r'^(?:and|or) ', '', text)


def consistent(persona, families, titles=(), skills=()):
    """The persona without calling wrong what the person chose or did: a chosen role family, or work that a title or a skill
    of their résumé names. One that calls nothing of the kind wrong comes back as it was."""
    for subject in subjects:
        if set(families) & set(subject['families']) or 'shows' in subject and any(re.search(subject['shows'], text, re.I) for text in (*titles, *skills)):
            persona = dict(persona, **{name: without(persona[name], subject['says']) for name in ('notAFit', 'wrong')},
                           kinds={name: without(text, subject['says']) if name == 'domain' else text for name, text in persona['kinds'].items()})
    return persona


def file_stem(*parts):
    """A file name that starts with the person's: the profile's name, or the résumé's while setup has not asked for one."""
    name = current()['name'] or next((row['document'].get('name', '') for row in db.rows('resume_versions', 'ORDER BY number DESC LIMIT 1')), '')
    return '-'.join([*re.sub(r'[\\/:*?"<>|]', ' ', name).split(), *parts])


def bare(name):
    """A name's letters, vowel signs and digits in any script, for comparing it with another."""
    return ''.join(char for char in unicodedata.normalize('NFKC', name).lower() if unicodedata.category(char)[0] in 'LMN')


def blocked():
    return list(filter(None, map(bare, current()['blockedCompanies'])))


def validate(value):
    """The profile as given, or a ValueError naming the first field that is wrong."""
    def need(ok, message):
        if not ok:
            raise ValueError(message)

    def text(item, where, empty=False):
        need(isinstance(item, str) and (empty or item.strip()) and len(item) <= 2000, f'{where} must be text')

    def pattern(item, where):
        text(item, where)
        try:
            re.compile(item)
        except re.error as error:
            raise ValueError(f'{where} is not a valid regular expression: {error}')

    def number(item, where, low, high):
        need(type(item) is int and low <= item <= high, f'{where} must be a whole number from {low:,} to {high:,}')

    def fields(item, names, where, optional=()):
        need(isinstance(item, dict) and set(names) <= set(item) <= {*names, *optional},
             f"{where} must have the fields {', '.join(names)}")

    places = json.loads(paths.config('insights-reference.json').read_text())['places']

    def market(item, where):
        number(item['weight'], f'{where}.weight', 0, most)
        pattern(item['pattern'], f'{where}.pattern')
        need(isinstance(item['places'], list) and all(place in places for place in item['places']),
             f'{where}.places must be places from insights-reference.json')

    fields(value, ('name', 'links', 'timezone', 'currency', 'baseline', 'remote', 'markets', 'elsewhere', 'pay', 'level', 'roles',
                   'blockedCompanies', 'persona'), 'profile', optional=('version',))
    text(value['name'], 'name', empty=True)
    fields(value['links'], ('github',), 'links')
    need(isinstance(value['links']['github'], str) and re.fullmatch(r'[A-Za-z0-9-]{0,39}', value['links']['github']),
         'links.github must be a GitHub user name')
    text(value['timezone'], 'timezone')
    try:
        ZoneInfo(value['timezone'])
    except (ValueError, KeyError):
        raise ValueError('timezone must be an IANA name such as America/New_York')
    need(value['currency'] == 'USD', 'currency: only USD is supported')
    need(value['baseline'] in places, 'baseline must be a place from insights-reference.json')
    if value['remote'] is not None:
        fields(value['remote'], ('weight', 'pattern', 'places'), 'remote')
        market(value['remote'], 'remote')
    need(isinstance(value['markets'], list), 'markets must be a list')
    for n, item in enumerate(value['markets']):
        fields(item, ('name', 'pattern', 'weight', 'places'), f'markets[{n}]', optional=('region', 'linkedin'))
        text(item['name'], f'markets[{n}].name')
        need(item['name'] != 'Remote', 'Remote is set under remote, not markets')
        market(item, f'markets[{n}]')
        if 'region' in item:
            known = [m['region'] for m in catalogue if m.get('region')]
            need(item['region'] in known, f"markets[{n}].region must be one of {', '.join(known)}")
        if 'linkedin' in item:
            text(item['linkedin'], f'markets[{n}].linkedin')
    need(len({item['name'] for item in value['markets']}) == len(value['markets']), 'market names must be unique')
    number(value['elsewhere'], 'elsewhere', 0, most)
    fields(value['pay'], ('target', 'floor'), 'pay')
    floor, target = value['pay']['floor'], value['pay']['target']
    if floor is not None:
        number(floor, 'pay.floor', 0, 10_000_000)
    if target is not None:
        number(target, 'pay.target', (floor or 0) + 1, 10_000_000)
    banded = isinstance(value['level'], dict) and 'band' in value['level']
    fields(value['level'], ('label', 'senior', 'stretch', 'junior', *(('band', 'above') if banded else ())), 'level')
    text(value['level']['label'], 'level.label')
    need(not banded or value['level']['band'] in ('entry', 'mid'), 'level.band must be entry or mid')
    for name in ('senior', 'stretch', 'junior', *(('above',) if banded else ())):
        pattern(value['level'][name], f'level.{name}')
    roles = value['roles']
    fields(roles, ('titles', 'tags', 'families', 'research', 'function', 'functionText', 'domain', 'topics', 'avoidTitle', 'avoidText', 'reasons'),
           'roles')
    for name in ('titles', 'research', 'function', 'functionText', 'domain', 'avoidTitle', 'avoidText'):
        pattern(roles[name], f'roles.{name}')
    need(isinstance(roles['families'], list) and roles['families'], 'roles.families must be a list of families')
    for n, item in enumerate(roles['families']):
        fields(item, ('name', 'tier', 'pattern'), f'roles.families[{n}]')
        text(item['name'], f'roles.families[{n}].name')
        need(item['tier'] in tiers, f"roles.families[{n}].tier must be one of {', '.join(tiers)}")
        pattern(item['pattern'], f'roles.families[{n}].pattern')
    for group in ('tags', 'topics'):
        need(isinstance(roles[group], dict), f'roles.{group} must map a name to a regular expression')
        for name, item in roles[group].items():
            pattern(item, f'roles.{group}.{name}')
    fields(roles['reasons'], reasons, 'roles.reasons')
    for name in reasons:
        text(roles['reasons'][name], f'roles.reasons.{name}')
    need(isinstance(value['blockedCompanies'], list), 'blockedCompanies must be a list of names')
    for n, name in enumerate(value['blockedCompanies']):
        text(name, f'blockedCompanies[{n}]')
    fields(value['persona'], (*persona_fields, 'kinds'), 'persona')
    for name in persona_fields:
        text(value['persona'][name], f'persona.{name}')
    need(isinstance(value['persona']['kinds'], dict) and value['persona']['kinds'], 'persona.kinds must map a kind of work to its description')
    for name, item in value['persona']['kinds'].items():
        text(item, f'persona.kinds.{name}')
    return value
