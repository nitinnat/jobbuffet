import json
import re
import shutil
import statistics
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from xml.etree.ElementTree import iterparse

import paths
import sponsors
import store

downloads = Path('research/dol')
year = 'FY2026'
# OFLC performance data (https://www.dol.gov/agencies/eta/foreign-labor/performance). From FY2026 each LCA file holds one
# quarter's determinations, while the Q4 PERM file covers the year. dol.gov refuses some automated clients, so the Wayback
# Machine's unmodified copies (id_) of either address are the fallback
files = dict(lca=[f'LCA_Disclosure_Data_{year}_Q{quarter}.xlsx' for quarter in range(1, 5)], perm=[f'PERM_Disclosure_Data_{year}_Q4.xlsx'])
mirrors = ['https://www.dol.gov/media/{}', 'https://web.archive.org/web/2026id_/https://www.dol.gov/media/{}',
           'https://web.archive.org/web/2026id_/https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/{}']
columns = dict(lca=('EMPLOYER_NAME', 'SOC_CODE', 'WAGE_RATE_OF_PAY_FROM', 'WAGE_UNIT_OF_PAY'),
               perm=('EMP_BUSINESS_NAME', 'PWD_SOC_CODE', 'JOB_OPP_WAGE_FROM', 'JOB_OPP_WAGE_PER'))
certified = {'certified', 'certified - withdrawn', 'certified-withdrawn', 'certified-expired', 'certified - expired'}
counts = ('h1b', 'h1bCertified', 'h1bDecided', 'perm', 'permCertified', 'permDecided')
annual = {'year': 1, 'hour': 2080, 'week': 52, 'bi-weekly': 26, 'month': 12}
# software and ML occupations whose counts and median offered wages a company view lists
roles = {'15-1252': 'Software developers', '15-1221': 'Research scientists', '15-2051': 'Data scientists',
         '15-1299': 'Other computer roles', '15-1253': 'Software QA engineers'}
# app company -> DOL employer names that neither it nor its sponsor record's names normalize to
aliases = {
    'Amazon': ['Amazon Data Services, Inc.', 'Amazon Dev Center U.S., Inc.'],
    'Chime': ['Chime Financial, Inc.'],
    'ElevenLabs': ['Eleven Labs, Inc.'],
    'fal': ['fal - Features & Labels, Inc.'],
    'hims & hers': ['Hims, Inc.'],
    'Instacart': ['Maplebear Inc.'],
    'Mercor': ['Mercor.io Corporation'],
    'Monte Carlo': ['Monte Carlo Data, Inc.'],
    'Motional': ['Motional AD Inc.'],
    'Oscilar.com': ['Oscilar, Inc.'],
    'Pinecone': ['Pinecone Systems, Inc.'],
    'Upstart': ['Upstart Network, Inc.'],
    'Braintrust': ['Braintrust Data, Inc.'],
}


def tech(code):
    return code.startswith('15-1') or code.startswith('15-2051')


def wage(amount, unit):
    try:
        return float(str(amount).replace('$', '').replace(',', '')) * annual[unit.strip().lower()]
    except (ValueError, KeyError):
        return None


def rows(path):
    """The first sheet's rows as dicts, streamed from the workbook XML so a file of a million rows fits in memory."""
    with zipfile.ZipFile(path) as book:
        strings = []
        if 'xl/sharedStrings.xml' in book.namelist():
            for _, node in iterparse(book.open('xl/sharedStrings.xml')):
                if node.tag.endswith('}si'):
                    strings.append(''.join(text.text or '' for text in node.iter() if text.tag.endswith('}t')))
                    node.clear()
        header = None
        for _, node in iterparse(book.open('xl/worksheets/sheet1.xml')):
            if not node.tag.endswith('}row'):
                continue
            cells = {}
            for cell in node:
                kind = cell.get('t')
                text = ''.join(part.text or '' for part in cell.iter() if part.tag.endswith(('}v', '}t')))
                cells[re.match(r'[A-Z]+', cell.get('r')).group()] = strings[int(text)] if kind == 's' and text else text
            node.clear()
            if header is None:
                header = cells
            else:
                yield {name: cells.get(column, '') for column, name in header.items()}


def build(lca, perm):
    found = defaultdict(lambda: dict(names=Counter(), tech=False, h1b=0, h1bCertified=0, h1bDecided=0, perm=0, permCertified=0,
                                     permDecided=0, wages=defaultdict(list)))
    for program, table, counted in (('lca', lca, 'h1b'), ('perm', perm, 'perm')):
        name, soc, amount, unit = columns[program]
        for row in table:
            if not row['CASE_STATUS'] or program == 'lca' and row['VISA_CLASS'] != 'H-1B':
                continue
            employer = found[sponsors.normalize(row[name])]
            employer['names'][row[name].strip()] += 1
            status = row['CASE_STATUS'].strip().lower()
            code = row[soc].strip()[:7]
            employer['tech'] |= tech(code)
            employer[counted] += 1
            employer[counted + 'Certified'] += status in certified
            employer[counted + 'Decided'] += status != 'withdrawn'
            if code in roles and status in certified and (pay := wage(row[amount], row[unit])):
                employer['wages'][code].append(pay)
    return dict(fiscalYear=year, roles=roles,
                employers={key: summary(employer) for key, employer in sorted(found.items()) if key and employer['tech']})


def summary(employer):
    """Counts of zero and an empty role list are left out to keep the file small."""
    top = ranked([code, len(pays), thousands(statistics.median(pays))] for code, pays in employer['wages'].items())
    return dict(name=employer['names'].most_common(1)[0][0], **{field: employer[field] for field in counts if employer[field]},
                **({'top': top} if top else {}))


def ranked(found):
    return sorted(found, key=lambda role: -role[1])[:3]


def thousands(amount):
    return round(amount / 1000) * 1000


def fetch(name):
    target = downloads / name
    if target.exists():
        return target
    downloads.mkdir(parents=True, exist_ok=True)
    for mirror in mirrors:
        try:
            request = urllib.request.Request(mirror.format(name), headers={'User-Agent': 'jobbuffet-dol-build'})
            with urllib.request.urlopen(request, timeout=900) as response, open(f'{target}.tmp', 'wb') as file:
                shutil.copyfileobj(response, file)
            Path(f'{target}.tmp').replace(target)
            print(f'[dol] downloaded {name} from {mirror.format(name)}')
            return target
        except OSError as error:
            print(f'[dol] {mirror.format(name)}: {error}')
    sys.exit(f'[dol] could not download {name}')


def output():
    return paths.config('dol.json')


def data():
    return load(store.stamp(output()))


@lru_cache(maxsize=1)
def load(stamp):
    return json.loads(output().read_text()) if output().exists() else dict(fiscalYear=year, roles=roles, employers={})


def merge(records):
    total = {field: sum(record.get(field, 0) for record in records) for field in counts}
    top = defaultdict(lambda: [0, 0])
    for record in records:
        for code, count, pay in record.get('top', []):
            top[code][0] += count
            top[code][1] += count * pay
    return dict(total, top=ranked([code, count, thousands(paid / count)] for code, (count, paid) in top.items()))


def keys(company, lookup):
    """The DOL employer keys of a company: its own name, its sponsor record's names and the alias table's entities."""
    known = {sponsors.normalize(name): entities for name, entities in aliases.items()}
    row = lookup.get(sponsors.normalize(company))
    names = [company, *(row and [row['name'], *row['aliases']] or [])]
    names += [entity for name in names for entity in known.get(sponsors.normalize(name), [])]
    return {sponsors.normalize(name) for name in names} - {''}


def evidence(company, lookup, built=None):
    built = built or data()
    found = [built['employers'][key] for key in sorted(keys(company, lookup)) if key in built['employers']]
    if not found:
        return None
    total = merge(found)
    rate = lambda program: round(total[program + 'Certified'] / total[program + 'Decided'], 3) if total[program + 'Decided'] else None
    return dict(year=built['fiscalYear'], h1b=total['h1b'], perm=total['perm'], h1bCertified=rate('h1b'), permCertified=rate('perm'),
                entities=[record['name'] for record in found],
                roles=[dict(title=built['roles'][code], count=count, wage=pay) for code, count, pay in total['top']])


if __name__ == '__main__':
    built = build(*((row for name in files[program] for row in rows(fetch(name))) for program in ('lca', 'perm')))
    target = paths.defaults / 'dol.json'
    target.write_text(json.dumps(built, ensure_ascii=False, separators=(',', ':')) + '\n')
    print(f"[dol] wrote {len(built['employers'])} employers, {target.stat().st_size / 1e6:.1f} MB")
