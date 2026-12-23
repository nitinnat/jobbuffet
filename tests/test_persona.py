import json
import os
import subprocess
import sys
import tempfile
import unittest
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.request import Request, urlopen

import fixtures
import paths
import immigration
import people
import pipeline
import resume
import server


class Persona(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(resume, 'folder', Path('resume-history').absolute()))
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf').absolute()))
        self.enterContext(fixtures.targets())
        resume.folder.mkdir()
        fixtures.install(Path.cwd())
        Path('sponsors.json').write_text('[]')

    def get(self, path):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.handle_request, daemon=True).start()
        with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}{path}', headers={'Host': 'localhost:8741'})) as response:
            return json.load(response)

    def test_every_target_passes_the_gate_on_one_page_and_two(self):
        items = self.get('/resume/library')
        self.assertEqual([item['key'] for item in items], ['master', 'genai', 'retrieval', 'platform', 'applied-ml', 'founding-ai'])
        self.assertTrue(all(item['gate']['passed'] for item in items), [item['gate'] for item in items])
        self.assertEqual({(item.get('pages'), item.get('longPages')) for item in items[1:]}, {(1, 2)})

    def test_data_files_load_through_the_app(self):
        self.assertEqual([lead['id'] for lead in self.get('/leads')], [lead['id'] for lead in pipeline.load()])
        self.assertEqual({job['id'] for job in self.get('/feed')['jobs']}, {job['id'] for job in fixtures.load('openings.json')['jobs']})
        self.assertEqual(immigration.current()['key'], 'citizen')
        self.assertEqual(people.summary(people.network())['connections'], 3)

    def test_the_app_serves_a_data_directory_of_its_own(self):
        """The server as deployed: code imported from the checkout, the persona's copy as DATA_DIR, its own targets and
        profile read without a patch."""
        script = '''
import json, sys
sys.path.insert(0, sys.argv[1])
import server
from http.client import HTTPConnection
from threading import Thread
httpd = server.Server(('127.0.0.1', 0), server.Dashboard)
Thread(target=httpd.serve_forever, daemon=True).start()
found = {}
for url in ('/resume-targets.json', '/leads'):
    connection = HTTPConnection('127.0.0.1', httpd.server_port, timeout=10)
    connection.request('GET', url, headers={'Host': 'localhost:8741'})
    found[url] = json.loads(connection.getresponse().read())
print(json.dumps(found))
'''
        done = subprocess.run([sys.executable, '-c', script, str(paths.backend)], capture_output=True, text=True, timeout=60,
                              env=dict(PATH='/usr/bin:/bin', CODEX_HOME=os.getcwd(), PYTHONDONTWRITEBYTECODE='1'))
        self.assertEqual(done.returncode, 0, done.stderr)
        found = json.loads(done.stdout.splitlines()[-1])
        self.assertEqual(found['/resume-targets.json'], fixtures.load('resume-targets.json'))
        self.assertEqual([lead['id'] for lead in found['/leads']], [lead['id'] for lead in fixtures.load('leads.json')])
