import json
import shutil
from pathlib import Path
from unittest import mock

import kit
import resume
import user

# a fictional candidate, so tests never need or assert on the owner's own résumé and data
persona = Path(__file__).with_name('persona')


def load(name):
    return json.loads((persona / name).read_text())


def targets():
    return mock.patch.multiple(kit, profiles=load('resume-targets.json'), portfolio=load('portfolio.json'))


def profile(**changes):
    """The persona's profile in place of the data directory's, with any top-level field changed."""
    found = user.validate(dict(load('profile.json'), **changes))
    return mock.patch.object(user, 'current', lambda: found)


def install(folder):
    """The persona's data files in `folder` (the working directory the app reads) and its résumé as master version 1."""
    for path in persona.glob('*.json'):
        shutil.copy(path, folder)
    doc = load('original.json')
    resume.record(1, doc, 'Original résumé', resume.render(doc))
