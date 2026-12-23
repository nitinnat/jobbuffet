"""Prints the owner's identifiers, one per line, from the data directory (the working directory): profile, the résumé
master, preferences, network names and research facts. Stores come from the newest daily backup's database, read through a
temporary copy, and from their JSON files when the backup does not hold them. Lines below MANUAL in an existing
pii-denylist.txt are kept, for terms no data file holds. scripts/build-denylist.sh writes the result to DATA_DIR/pii-denylist.txt."""
import json
import re
import shutil
import sqlite3
import tempfile
from datetime import date
from pathlib import Path

MANUAL = '# manual: kept across rebuilds'


def read(name, empty):
    path = Path(name)
    return json.loads(path.read_text()) if path.exists() else empty


def backup(folder):
    """The newest daily backup's database, copied into folder and opened read-only. The live file is never opened here:
    the Mac cannot share it with the app safely (docs/data.md). None when there is no backup."""
    newest = max(Path('backups/daily').glob('*/jobbasaur.db'), key=lambda path: path.parent.name, default=None)
    if newest is None:
        return None
    copied = Path(folder, 'jobbasaur.db')
    shutil.copy(newest, copied)
    return sqlite3.connect(f'file:{copied}?mode=ro', uri=True)


def imported(copy, name):
    return copy is not None and copy.execute('SELECT 1 FROM imports WHERE store = ?', (name,)).fetchone() is not None


def stored(copy, name, empty):
    """A single-document store as the backup holds it, or its JSON file when the backup does not import it."""
    if imported(copy, name):
        row = copy.execute('SELECT value FROM documents WHERE name = ?', (name,)).fetchone()
        return json.loads(row[0]) if row else empty
    return read(f'{name}.json', empty)


def network_rows(copy):
    """The imported network rows. network.json stays behind as the original, so both are read: a row only ever adds an identifier."""
    if not imported(copy, 'network'):
        return []
    return copy.execute("SELECT coalesce(name, ''), coalesce(url, '') FROM connections "
                        "UNION ALL SELECT coalesce(name, ''), coalesce(url, '') FROM conversations").fetchall()


def names(full):
    parts = full.split()
    if len(parts) < 2:
        return set()
    return {full, ' '.join(parts), ''.join(parts), '-'.join(parts), '.'.join(parts), '_'.join(parts), *parts}


def phones(text):
    digits = re.sub(r'\D', '', text)
    if len(digits) < 10:
        return set()
    a, b, c = digits[-10:-7], digits[-7:-4], digits[-4:]
    return {text, digits, digits[-10:], f'{a}-{b}-{c}', f'{a}.{b}.{c}', f'({a}) {b}-{c}', f'{a} {b} {c}'}


def dates(iso):
    d = date.fromisoformat(iso)
    return {iso, d.strftime('%Y/%m/%d'), d.strftime('%m/%d/%Y'), f'{d.month}/{d.day}/{d.year}',
            f'{d.strftime("%b")} {d.day}, {d.year}', f'{d.strftime("%B")} {d.day}, {d.year}', f'{d.day} {d.strftime("%b")} {d.year}'}


def slug(url, kind):
    m = re.search(rf'{kind}\.com/(?:in/)?([\w-]{{6,}})', url or '')
    return {m.group(1)} if m else set()


def terms(copy):
    out = set()
    profile, master, prefs = stored(copy, 'profile', {}), stored(copy, 'original', {}), stored(copy, 'preferences', {})
    network = read('network.json', {})
    for full in {profile.get('name', ''), master.get('name', '')}:
        out |= names(full)
    out |= set(profile.get('links', {}).values())
    for market in profile.get('markets', []):
        if profile.get('baseline') in market.get('places', []):
            out |= {market['name'], market.get('region', market['name'])}
    for text, href in master.get('contact', []):
        if '@' in text:
            out |= {text, text.split('@')[0]}
        elif re.search(r'\d{3}\D*\d{4}', text):
            out |= phones(text)
        elif ',' in text:
            out |= {text, text.split(',')[0]}
        out |= slug(href, 'linkedin') | slug(href, 'github')
        if href.startswith('http') and 'linkedin' not in href and 'github' not in href:
            out.add(re.sub(r'^https?://(www\.)?', '', href).rstrip('/'))
    for section in master.get('sections', []):
        blocks = section.get('blocks', [])
        if section.get('title', '').upper().startswith('EXPERIENCE'):
            out |= {b['text'] for b in blocks[:1] if b['kind'] == 'line'}
        if section.get('title', '').upper().startswith('EDUCATION'):
            out |= {b['text'].split('/')[0].strip() for b in blocks if b['kind'] == 'role'}
    out |= {prefs[k] for k in ('secContact',) if prefs.get(k)}
    for iso in {prefs.get('i140ApprovedOn'), prefs.get('immigration', {}).get('priorityDate')} - {None}:
        out |= dates(iso)
    people = [(person.get('name', ''), person.get('url')) for person in network.get('connections', []) + network.get('messages', [])]
    for name, url in people + network_rows(copy):
        if len(name.split()) >= 2 and len(name) >= 7:
            out.add(name)
        out |= slug(url, 'linkedin')
    research = Path('research/RESEARCH.md')
    for line in research.read_text().splitlines() if research.exists() else []:
        if re.search(r'PERM|I-140', line):
            for iso in re.findall(r'\b\d{4}-\d{2}-\d{2}\b', line):
                out |= dates(iso)
        out |= set(re.findall(r'Prof\. ([A-Z]\w+ [A-Z]\w+)', line))
    return {t.strip() for t in out if len(t.strip()) >= 3}


if __name__ == '__main__':
    existing = Path('pii-denylist.txt')
    manual = existing.read_text().split(MANUAL, 1)[1].strip() if existing.exists() and MANUAL in existing.read_text() else ''
    with tempfile.TemporaryDirectory() as folder:
        copy = backup(folder)
        found = terms(copy)
        if copy:
            copy.close()
    print('# generated by scripts/build-denylist.sh from DATA_DIR; one identifier per line, matched case-insensitively as a whole word')
    print('\n'.join(sorted(found, key=str.lower)))
    print(MANUAL)
    if manual:
        print(manual)
