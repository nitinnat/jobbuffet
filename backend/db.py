"""The app's one database, jobbasaur.db in the working directory. docs/data.md describes the tables and how a module moves
onto them."""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import local

import paths
import store

file = Path('jobbasaur.db')
migrations = sorted((paths.backend / 'migrations').glob('*.sql'))
here = local()
ready = set()
fields = {}
# counts every committed write and every switch of file, so a cache of the database's contents can tell when it is stale
generation = 0

sqlite3.register_converter('JSON', json.loads)
sqlite3.register_converter('BOOLEAN', lambda value: value == b'1')


def packed(value):
    """JSON text SQLite can hold: half of a broken emoji cannot be UTF-8, so a value with one is spelled in ASCII."""
    text = json.dumps(value, ensure_ascii=False)
    return text if holds(text) else json.dumps(value)


def holds(text):
    try:
        return text.isascii() or bool(text.encode())
    except UnicodeEncodeError:
        return False


# what each column type gives back exactly as it was stored; any other value goes to _extra
fits = dict(TEXT=lambda value: isinstance(value, str) and holds(value), BOOLEAN=lambda value: type(value) is bool, JSON=lambda value: value is not None,
            INTEGER=lambda value: type(value) is int and -2 ** 63 <= value < 2 ** 63,
            REAL=lambda value: type(value) is float and value == value)


def opened(path):
    """A rollback journal, not WAL: WAL's shared memory does not reach across Docker Desktop's file sharing, where two
    containers silently lost half of each other's writes (docs/data.md)."""
    if not path.exists():
        path.touch(0o600)
    db = sqlite3.connect(path, timeout=30, isolation_level=None, detect_types=sqlite3.PARSE_DECLTYPES)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode = DELETE')
    db.execute('PRAGMA foreign_keys = ON')
    # a write stays in memory until its commit; written out early, a scan's would lock readers out for half a second
    db.execute('PRAGMA cache_spill = OFF')
    return db


def connect():
    """This thread's connection to the working directory's database. The first use in a process migrates it and imports the
    ported stores; until that succeeds every use tries again and raises importer.Refused."""
    path = file.absolute()
    if getattr(here, 'path', None) != path:
        here.db, here.path, here.reading = opened(path), path, False
    if path not in ready and not getattr(here, 'preparing', False):
        import importer
        with store.lock:
            here.preparing = True
            try:
                migrate()
                importer.run(name for name, found in importer.stores.items() if found.ported)
                ready.add(path)
                bump()
            finally:
                here.preparing = False
    return here.db


def bump():
    global generation
    with store.lock:
        generation += 1


@contextmanager
def transaction():
    """All or nothing, under store.lock. A nested one is a savepoint: caught outside it, its error undoes only its own writes."""
    with store.lock:
        db = connect()
        if here.reading:
            raise RuntimeError('a write inside db.reading() could wait on itself')
        begin, commit, undo = (('SAVEPOINT nested', 'RELEASE nested', ('ROLLBACK TO nested', 'RELEASE nested')) if db.in_transaction
                               else ('BEGIN IMMEDIATE', 'COMMIT', ('ROLLBACK',)))
        db.execute(begin)
        try:
            yield db
            db.execute(commit)
            bump()
        except BaseException:
            # a full disk has already rolled everything back
            for step in undo if db.in_transaction else ():
                db.execute(step)
            raise


@contextmanager
def reading():
    """Several SELECTs that see the same moment. Takes no lock; keep it short, since a write waits for it to end."""
    db = connect()
    if db.in_transaction:
        yield db
        return
    db.execute('BEGIN')
    here.reading = True
    try:
        yield db
    finally:
        here.reading = False
        db.execute('COMMIT')


def statements(script):
    found = ''
    for line in script.splitlines(keepends=True):
        found += line
        if sqlite3.complete_statement(found):
            yield found
            found = ''


def migrate():
    db = here.db
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version > len(migrations):
        raise RuntimeError(f'{file} was written by a newer version of the app ({version}, this one knows {len(migrations)})')
    if version == len(migrations):
        return
    if version:
        copy(Path('backups') / f'before-migration-{version + 1}-{datetime.now():%Y%m%dT%H%M%S}.db')
    with transaction():
        for path in migrations[version:]:
            for statement in statements(path.read_text()):
                db.execute(statement)
        watched = {row['tbl_name'] for row in db.execute("SELECT tbl_name FROM sqlite_master WHERE type = 'trigger'")}
        for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
            if (table := row['name']) in watched | {'revisions', 'imports', 'documents'}:
                continue
            db.execute('INSERT OR IGNORE INTO revisions (name) VALUES (?)', (table,))
            for action in ('INSERT', 'UPDATE', 'DELETE'):
                db.execute(f"CREATE TRIGGER {table}_{action.lower()} AFTER {action} ON {table} "
                           f"BEGIN UPDATE revisions SET count = count + 1 WHERE name = '{table}'; END")
        db.execute(f'PRAGMA user_version = {len(migrations)}')
    fields.clear()
    print('[db] migrated from', version, 'to', len(migrations))


def copy(path):
    """A consistent copy of the database, taken while the app runs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(0o600)
    target = sqlite3.connect(path)
    try:
        connect().backup(target)
    finally:
        target.close()


def columns(table):
    """The table's JSON fields with their types, and its primary key."""
    if table not in fields:
        found = connect().execute(f'PRAGMA table_info({table})').fetchall()
        fields[table] = ({row['name']: re.match(r'\w+', row['type'])[0] for row in found if not row['name'].startswith('_')},
                         [row['name'] for row in found if row['pk']])
    return fields[table]


def put(table, item, **own):
    """Writes the dict as one row, replacing the row with its key. `own` sets columns starting with _. Call it in a transaction."""
    kinds, key = columns(table)
    row, extra = dict(own, **dict.fromkeys(kinds)), {}
    for name, value in item.items():
        if name in kinds and fits[kinds[name]](value):
            row[name] = packed(value) if kinds[name] == 'JSON' else value
        else:
            extra[name] = value
    row['_extra'] = packed(extra) if extra else None
    names = [f'"{name}"' for name in row]
    changes = ', '.join(f'{name} = excluded.{name}' for name in names)
    connect().execute(f'INSERT INTO {table} ({", ".join(names)}) VALUES ({", ".join("?" * len(row))}) '
                      f'ON CONFLICT ({", ".join(key)}) DO UPDATE SET {changes}', tuple(row.values()))


def fill(table, items, **own):
    """Replaces the list held by the rows matching `own` (the whole table without it), in order."""
    with transaction() as db:
        db.execute(f'DELETE FROM {table}' + (' WHERE ' + ' AND '.join(f'{name} = ?' for name in own) if own else ''), tuple(own.values()))
        for order, item in enumerate(items):
            put(table, item, **own, _order=order)


def unpacked(row):
    found = {name: row[name] for name in row.keys() if not name.startswith('_') and row[name] is not None}
    return found | (row['_extra'] or {})


def rows(table, rest='', *values):
    """The rows as the dicts put() was given; `rest` is what follows FROM <table>."""
    return [unpacked(row) for row in connect().execute(f'SELECT * FROM {table} {rest}', values).fetchall()]


def keyed(table):
    """{_id: row}, in the order the keys were first written."""
    return {row['_id']: unpacked(row) for row in connect().execute(f'SELECT * FROM {table} ORDER BY rowid').fetchall()}


def lists(table, owner):
    """{owner: [row, ...]} for a table of ordered children, such as lists('lead_events', '_lead')."""
    found = {}
    for row in connect().execute(f'SELECT * FROM {table} ORDER BY {owner}, _order').fetchall():
        found.setdefault(row[owner], []).append(unpacked(row))
    return found


def document(name, default=None):
    row = connect().execute('SELECT value FROM documents WHERE name = ?', (name,)).fetchone()
    return json.loads(row['value']) if row else default


def put_document(name, value):
    with transaction() as db:
        db.execute('INSERT INTO documents VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET value = excluded.value',
                   (name, packed(value)))
