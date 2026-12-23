import contextlib
import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import db
import importer
import kit
import resume
import user

# a fictional candidate, so tests never need or assert on the owner's own résumé and data
persona = Path(__file__).with_name('persona')


@contextlib.contextmanager
def workdir():
    """A temporary working directory, so the database the app opens there is never the checkout's."""
    with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
        yield folder


def load(name):
    return json.loads((persona / name).read_text())


def targets():
    return mock.patch.multiple(kit, profiles=load('resume-targets.json'), portfolio=load('portfolio.json'))


def profile(**changes):
    """The persona's profile in place of the data directory's, with any top-level field changed."""
    found = user.validate(dict(load('profile.json'), **changes))
    return mock.patch.object(user, 'current', lambda: found)


def install(folder, **changed):
    """The persona's data files in `folder` (the working directory the app reads) and its résumé as master version 1.
    `changed` replaces files by stem; they are all in place before the first use of the database, which imports them."""
    for path in persona.glob('*.json'):
        shutil.copy(path, folder)
    for name, value in changed.items():
        Path(folder, f'{name}.json').write_text(json.dumps(value, indent=2))
    doc = load('original.json')
    resume.record(1, doc, 'Original résumé', resume.render(doc))


def master(number, entry):
    """A stored master version with these fields and no PDF, replacing one with the same number."""
    with db.transaction():
        db.put('resume_versions', dict(entry, number=number))


def imported(store, value):
    """`value` as the JSON file this store had before the database, imported into the open one."""
    Path(importer.stores[store].files[0]).write_text(json.dumps(value))
    with db.transaction():
        importer.stores[store].load()
