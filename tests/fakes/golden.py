"""The pages of the fixture résumés, drawn without a layout of their own. golden.json holds the hashes from before layouts
existed: a stored résumé keeps drawing exactly these bytes, and a role whose résumé was sent under the first rule (kit.earlier)
keeps its lines. Run this file to print them."""
import copy
import json
import sys
from hashlib import sha256
from pathlib import Path
from unittest import mock

from reportlab import rl_config

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import fixtures
import kit
import resume

file = Path(__file__).with_name('golden.json')


def documents():
    from test_editor import master
    from test_resume import bullet, career, plainer
    long = master()
    long['sections'][0]['blocks'] += [bullet(plainer)] * 60
    varied = master()
    varied['sections'] += [
        dict(title='SELECTED PROJECT', blocks=[dict(kind='paragraph', text='<b>Ledger:</b> a <i>small</i> tool & its <tests>', date='', bullet=False)]),
        dict(title='EDUCATION', blocks=[dict(kind='line', text='Springfield University', date='', bullet=False),
                                        dict(kind='role', text='BS, Computer Science', date='2011 – 2015', bullet=False)]),
        dict(title='AWARDS', blocks=[])]
    return dict(persona=fixtures.load('original.json'), master=master(), career=career(), long=long, varied=varied)


def hashes():
    found = {}
    with mock.patch.multiple(rl_config, invariant=1, pageCompression=0), fixtures.targets(), mock.patch.object(kit, 'earlier', return_value=True):
        for name, doc in documents().items():
            content, room = resume.draw(copy.deepcopy(doc))
            found[name] = [sha256(content).hexdigest(), round(room, 4)]
        for target in kit.profiles:
            with mock.patch.object(resume, 'read', lambda number: dict(document=copy.deepcopy(documents()['persona']))):
                doc = kit.compose(dict(title=kit.profiles[target]['name'], target=target), 1)[0]
            found[target] = [sha256(resume.draw(doc)[0]).hexdigest()]
    return found


if __name__ == '__main__':
    with fixtures.workdir():
        print(json.dumps(hashes(), indent=1))
