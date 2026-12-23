import os
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

scanner = Path(__file__).resolve().parents[1] / 'scripts' / 'pii_scan.py'
credit = 'Copyright 2026 Avery Quill and the example contributors'


class Allow(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        Path('denylist').write_text('Avery Quill\n')
        Path('.pii-scan-allow').write_text(f'# exact lines\nNOTICE {sha256(credit.encode()).hexdigest()}\n')

    def scan(self, *args, diff=None):
        done = subprocess.run([sys.executable, scanner, 'denylist', *args], input=diff, capture_output=True, text=True)
        return done.returncode, done.stdout.split()

    def test_an_allowed_line_passes_only_in_its_file(self):
        Path('NOTICE').write_text(f'example\n  {credit}\n')
        Path('README.md').write_text(f'{credit}\n')
        self.assertEqual(self.scan('NOTICE', 'README.md'), (1, ['README.md:1']))

    def test_the_name_on_any_other_line_of_the_allowed_file_is_found(self):
        Path('NOTICE').write_text(f'{credit}\nOriginally created by Avery Quill.\n{credit}, 2027\n')
        self.assertEqual(self.scan('NOTICE'), (1, ['NOTICE:2', 'NOTICE:3']))

    def test_staged_diff_honours_the_same_exemption(self):
        diff = f'+++ b/NOTICE\n@@ -0,0 +1,2 @@\n+{credit}\n+by Avery Quill\n+++ b/LICENSE\n@@ -0,0 +1 @@\n+{credit}\n'
        self.assertEqual(self.scan('--diff', diff=diff), (1, ['NOTICE:2', 'LICENSE:1']))

    def test_nothing_named_nothing_found(self):
        Path('NOTICE').write_text(f'{credit}\n')
        self.assertEqual(self.scan('NOTICE'), (0, []))


if __name__ == '__main__':
    unittest.main()
