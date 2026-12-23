import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import paths
import sponsors


class Config(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))

    def test_shipped_default_until_the_data_directory_has_its_own(self):
        self.assertEqual(paths.config('sources.json'), paths.code / 'defaults' / 'sources.json')
        Path('sources.json').write_text('[]')
        self.assertEqual(paths.config('sources.json'), Path('sources.json'))

    def test_sponsor_override_is_read_when_it_appears(self):
        self.assertIn('openai', sponsors.index())
        Path('sponsors.json').write_text(json.dumps([dict(name='Acme', aliases=[], slugs=[])]))
        self.assertEqual(list(sponsors.index()), ['acme'])
        self.assertEqual(sponsors.output(), Path('sponsors.json'))


class Layout(unittest.TestCase):
    def test_server_refuses_to_run_from_the_code_checkout(self):
        done = subprocess.run([sys.executable, str(paths.backend / 'server.py')], cwd=paths.code, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('DATA_DIR', done.stderr)


if __name__ == '__main__':
    unittest.main()
