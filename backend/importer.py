"""Moves each store from its JSON files into the database, once. A store marked `ported` is imported the first time the
database opens and lives there from then on; the JSON files of the others stay authoritative. The files are never changed.

`python /app/backend/importer.py` in the data directory imports everything into a throwaway database and prints the counts."""
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import namedtuple
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import db
import paths
import store

Store = namedtuple('Store', 'load files tables ported')
stores = {}
# what stays a file: secrets, the user's own copies of the shipped lists, documents, downloads and the app's folders
staying = {'llm-settings.json', 'jobbasaur.db', 'resumes', 'uploads', 'models', 'backups', 'research', 'skill-logos',
           *(path.name for path in paths.defaults.iterdir())}
unexpected = AttributeError, KeyError, TypeError, ValueError, RecursionError, sqlite3.IntegrityError


class Refused(ValueError):
    """A file that cannot be imported as it is. Nothing from the run is kept."""


def moves(name, *files, tables=(), ported=False):
    def add(load):
        stores[name] = Store(load, files, tables, ported)
        return load
    return add


def document(name, default=None):
    """A single-document store by its file's stem, from the database once it is ported and from its JSON file until then."""
    return db.document(name, default) if stores[name].ported else read(f'{name}.json', default)


def matching(name):
    return sorted(path for pattern in stores[name].files for path in Path().glob(pattern))


def stamp(name):
    """Changes whenever the store does, wherever it lives."""
    found = stores[name]
    if not found.ported:
        files = matching(name)
        # a folder's files are written once; the single ones change within milliseconds of each other, so by content
        return (files, store.stamp(*files)) if '*' in found.files[0] else [sha256(path.read_bytes()).digest() for path in files]
    if not found.tables:
        return db.document(name)
    return tuple(tuple(row) for row in db.connect().execute(
        f'SELECT name, count FROM revisions WHERE name IN ({", ".join("?" * len(found.tables))})', found.tables).fetchall())


def read(name, default=None):
    path = Path(name)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except ValueError as error:
        raise Refused(f'{path} is not readable as JSON: {error}') from None


def listed(name, value):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise Refused(f'{name} is not a list of records')
    return value


def keep(table, rows, **own):
    for key, row in rows.items():
        db.put(table, row, _id=key, **own)


for name, ported in {
        'preferences': False,
        'profile': False,
        'resume-targets': False,
        'portfolio': False,
        'insights-inputs': False,
        'voice-settings': False,
        'original': True}.items():
    @moves(name, f'{name}.json', ported=ported)
    def single(name=name):
        if (value := read(f'{name}.json')) is not None:
            db.put_document(name, value)


@moves('leads', 'leads.json', tables=('leads', 'lead_events', 'lead_interviews', 'lead_resumes'), ported=True)
def leads():
    import pipeline
    found = listed('leads.json', read('leads.json', []))
    if len({row.get('id') for row in found}) < len(found):
        raise Refused('leads.json has two leads with one id')
    pipeline.save(found)


@moves('openings', 'openings.json', tables=('openings', 'openings_excluded', 'openings_sources'), ported=True)
def openings():
    import discover
    feed = read('openings.json', {})
    discover.save(feed | {field: listed(f'openings.json {field}', feed.get(field, [])) for field in discover.tables})


@moves('details', 'details.json', tables=('posting_details',), ported=True)
def details():
    """A cache of fetched postings: what cannot be read is fetched again."""
    try:
        found = read('details.json', {})
    except Refused:
        found = {}
    keep('posting_details', {key: row for key, row in found.items() if isinstance(row, dict)} if isinstance(found, dict) else {})


@moves('decisions', 'opportunity-decisions.json', tables=('decisions',), ported=True)
def decisions():
    keep('decisions', read('opportunity-decisions.json', {}))


@moves('judgments', 'judgments.json', tables=('judgments',), ported=True)
def judgments():
    keep('judgments', read('judgments.json', {}))


@moves('screens', 'screens.json', tables=('screens',), ported=True)
def screens():
    keep('screens', read('screens.json', {}))


@moves('cascade', 'cascade.json', tables=('cascade_reads',), ported=True)
def cascade():
    keep('cascade_reads', read('cascade.json', {}))


@moves('usage', 'llm-usage.json', tables=('usage',), ported=True)
def usage():
    keep('usage', read('llm-usage.json', {}))


@moves('network', 'network.json', tables=('connections', 'conversations'), ported=True)
def network():
    if found := read('network.json'):
        db.fill('connections', listed('network.json connections', found.pop('connections', [])))
        db.fill('conversations', listed('network.json messages', found.pop('messages', [])))
        db.put_document('network', found)


@moves('team-reads', 'people-reads.json', tables=('team_reads',), ported=True)
def team_reads():
    keep('team_reads', read('people-reads.json', {}))


@moves('companies', 'companies.json', tables=('companies', 'contacts'), ported=True)
def companies():
    for key, row in read('companies.json', {}).items():
        contacts = row.pop('contacts', None)
        db.put('companies', row | (dict(contacts=[]) if contacts == [] else {}), _id=key)
        db.fill('contacts', listed('companies.json contacts', contacts or []), _company=key)


@moves('captures', 'captures.json', 'people-captures.json', tables=('captures',), ported=True)
def captures():
    for box, file in (('posting', 'captures.json'), ('people', 'people-captures.json')):
        db.fill('captures', listed(file, read(file, [])), _box=box)


@moves('answers', 'answers.json', tables=('answer_drafts', 'answer_edits'), ported=True)
def answers():
    found = read('answers.json', {})
    keep('answer_drafts', found.get('drafts', {}))
    for key, edits in found.get('edits', {}).items():
        for kind, text in edits.items():
            db.put('answer_edits', dict(kind=kind, text=text), _id=key)


@moves('prep', 'prep.json', 'prep-likely.json', tables=('prep_stories', 'prep_companies', 'prep_practice', 'prep_questions'), ported=True)
def prep():
    found = read('prep.json', {})
    for table in ('stories', 'companies', 'practice'):
        keep(f'prep_{table}', found.get(table, {}))
    keep('prep_questions', read('prep-likely.json', {}))


@moves('reports', 'vetted/*.json', tables=('reports',), ported=True)
def reports():
    for path in matching('reports'):
        db.put('reports', read(path) | dict(key=path.stem))


@moves('resumes', 'resume-history/*.json', 'resume-history/*.pdf', 'resume-history/targets/*/*.json', 'resume-history/postings/*/*.json',
       'applications/*.pdf', tables=('pdfs', 'resume_versions', 'resume_layers'), ported=True)
def resumes():
    """The PDFs are copied into resumes/ beside the database: masters as master-<number>.pdf, sent copies under their name,
    linked to the application that sent them. A PDF without its version was never published and is left out."""
    folder = db.file.absolute().parent / 'resumes'

    def add(path, name):
        folder.mkdir(exist_ok=True)
        shutil.copyfile(path, folder / name)
        content = path.read_bytes()
        if (folder / name).read_bytes() != content:
            raise Refused(f'{path} could not be copied')
        db.connect().execute('INSERT INTO pdfs VALUES (?, ?)', (name, sha256(content).hexdigest()))

    for path in Path('applications').glob('*.pdf'):
        add(path, path.name)
    for path in matching('resumes'):
        if path.suffix != '.json':
            continue
        entry = read(path) | dict(number=int(path.stem))
        if path.parent.name != 'resume-history':
            db.put('resume_layers', entry, _copy=path.parent.relative_to('resume-history').as_posix())
        elif path.with_suffix('.pdf').exists():
            add(path.with_suffix('.pdf'), f'master-{path.stem}.pdf')
            db.put('resume_versions', entry, _pdf=f'master-{path.stem}.pdf')
        else:
            db.put('resume_versions', entry)
    db.connect().execute('''UPDATE lead_events SET resumePdf = (
        SELECT pdfs.file FROM lead_resumes AS sent JOIN pdfs ON pdfs.file = sent.file || '.pdf'
        WHERE sent._lead = lead_events._lead AND sent.request = lead_events.request) WHERE type = 'applied' AND resumePdf IS NULL''')


@moves('studio', 'studio-history.json', tables=('studio_edits',), ported=True)
def studio():
    db.fill('studio_edits', listed('studio-history.json', read('studio-history.json', [])))


# --- research files, some rewritten by a daily task: read again whenever they change


def merge(table, file, rows, *key):
    """Updates the rows already stored under the same key and adds the others; a row the file dropped stays, but `listing` no
    longer returns it. Rows sharing a key are told apart by their content, then by their order."""
    seen, stored = datetime.now(timezone.utc).isoformat(), {}
    named = lambda row: json.dumps([row.get(name) for name in key])
    for row in db.connect().execute(f'SELECT * FROM {table} WHERE _file = ? ORDER BY _row', (file,)).fetchall():
        found = db.unpacked(row) | (dict(_id=row['_id']) if '_id' in key else {})
        stored.setdefault(named(found), []).append((row['_row'], found))
    left = []
    for order, row in enumerate(rows):
        same = stored.get(named(row), [])
        match = next((old for old in same if old[1] == row), None)
        if match:
            same.remove(match)
        left.append((order, row, match and match[0]))
    for order, row, number in left:
        if number is None and (same := stored.get(named(row))):
            number = same.pop(0)[0]
        own = dict(_id=row['_id']) if '_id' in key else {}
        db.put(table, {name: value for name, value in row.items() if name not in own}, **own, _row=number, _file=file, _order=order, _seen=seen)


research = {
    **{f'{name}search.json': (('jobs', 'research_jobs', ('id',)), ('sources', 'research_sources', ('name', 'url')))
       for name in ('board', 'market', 'startup')},
    'community.json': ((None, 'community_notes', ('url', 'title')),),
    'updates.json': ((None, 'research_updates', ('date', 'summary')),),
    'feedback.json': ((None, 'feedback', ('id',)),),
    'opportunity-evidence.json': ((None, 'opportunity_evidence', ('_id',)),)}
checked = {}


def refresh():
    """Imports each research file that changed since it was last read. One that cannot be read keeps the rows last read from it
    until it changes again, and so does a list in it that is no list; one that is gone lists nothing."""
    for file, parts in research.items():
        path = Path(file).absolute()
        if checked.get(path) != (stamp := store.stamp(path)):
            with store.lock:
                reread(file, parts)
                checked[path] = stamp


def reread(file, parts):
    row = db.connect().execute('SELECT file, counts FROM imports WHERE store = ?', (file,)).fetchone()
    try:
        content = Path(file).read_bytes() if Path(file).exists() else None
        digest = content if content is None else sha256(content).hexdigest()
        if digest == (row and row['file']):
            return
        with db.transaction():
            if content is None:
                return record(file, {})
            # a lone surrogate, which JSON can spell and the database cannot hold, is dropped
            found = json.loads(json.dumps(json.loads(content), ensure_ascii=False).encode(errors='ignore'))
            counts = json.loads(row['counts']) if row else {}
            for field, table, key in parts:
                rows = found.get(field, []) if field else [dict(row, _id=name) for name, row in found.items()] if '_id' in key else found
                if not isinstance(rows, list):
                    print('[import] skipped', file, field or '', 'not a list')
                    continue
                merge(table, file, [row if isinstance(row, dict) else {} for row in rows], *key)
                counts[table] = len(rows)
            record(file, counts, digest)
    except (OSError, *unexpected) as error:
        print('[import] skipped', file, type(error).__name__, error)


def listing(file, table):
    """What the file held when it was last read, in its order: the rows that import saw."""
    with db.reading() as connection:
        row = connection.execute('SELECT counts FROM imports WHERE store = ?', (file,)).fetchone()
        return db.rows(table, 'WHERE _file = ? ORDER BY _seen DESC, _order LIMIT ?', file, json.loads(row['counts']).get(table, 0) if row else 0)


def record(name, counts, content=None):
    db.connect().execute('INSERT OR REPLACE INTO imports VALUES (?, ?, ?, ?)',
                         (name, datetime.now(timezone.utc).isoformat(), content, json.dumps(counts)))
    print('[import]', name, ', '.join(f'{table} {count}' for table, count in counts.items()) or 'done')


def run(names):
    """Imports the stores not imported before, all of them or none."""
    with db.transaction() as connection:
        done = {row['store'] for row in connection.execute('SELECT store FROM imports')}
        for name in names:
            if name in done:
                continue
            try:
                stores[name].load()
            except Refused:
                raise
            except unexpected as error:
                raise Refused(f'{", ".join(stores[name].files)}: {type(error).__name__} {error}') from error
            record(name, {table: connection.execute(f'SELECT count(*) FROM {table}').fetchone()[0] for table in stores[name].tables})


def unknown():
    """What the data directory holds that is neither imported nor known to stay a file."""
    known = staying | {pattern.split('/')[0] for found in stores.values() for pattern in found.files} | set(research)
    return sorted(path.name for path in Path().iterdir() if path.name not in known and not path.name.startswith('.'))


def check():
    with tempfile.TemporaryDirectory() as folder:
        db.file = Path(folder, 'check.db')
        try:
            run(stores)
        except Refused as error:
            sys.exit(f'[import] refused, nothing imported: {error}')
        refresh()
        print('[import] left as files:', ', '.join(unknown()) or 'nothing')


if __name__ == '__main__':
    # as a module, so db.connect() finds the same registry
    import importer
    importer.check()
