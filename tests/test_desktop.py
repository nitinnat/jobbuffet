import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from time import monotonic, sleep
from urllib.request import Request, urlopen

import desktop
import paths


class Desktop(unittest.TestCase):
    """The server as desktop/main.js starts it: on a loopback port, with its stdin held open."""

    def setUp(self):
        self.data = self.enterContext(tempfile.TemporaryDirectory())
        with socket.create_server(('127.0.0.1', 0)) as probe:
            self.port = probe.getsockname()[1]

    def start(self, demo=''):
        env = dict(os.environ, DESKTOP='1', DEMO=demo, PORT=str(self.port), ALLOWED_HOSTS=f'127.0.0.1:{self.port}')
        process = subprocess.Popen([sys.executable, '-B', '-X', 'utf8', str(paths.backend / 'server.py')], cwd=self.data, env=env,
                                   stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.addCleanup(process.stdin.close)
        for _ in range(300):
            try:
                if self.get('/health')['ok']:
                    return process
            except OSError:
                sleep(0.1)
        self.fail('the server did not start')

    def get(self, path, **options):
        with urlopen(Request(f'http://127.0.0.1:{self.port}{path}', **options), timeout=10) as response:
            return json.loads(response.read())

    def switch(self, on):
        return self.get('/setup/demo', data=json.dumps(dict(on=on)).encode(),
                        headers={'Origin': f'http://127.0.0.1:{self.port}', 'Content-Type': 'application/json'})

    def test_it_stops_when_the_shell_closes_its_stdin(self):
        process = self.start()
        self.assertTrue((Path(self.data) / 'jobbasaur.db').exists())
        process.stdin.close()
        self.assertEqual(process.wait(15), 0)

    def test_it_does_not_wait_long_for_a_request_in_flight(self):
        process = self.start()
        with socket.create_connection(('127.0.0.1', self.port)) as slow:
            slow.sendall(f'POST /leads HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nOrigin: http://127.0.0.1:{self.port}\r\n'
                         'Content-Type: application/json\r\nContent-Length: 10\r\n\r\n'.encode())
            sleep(0.5)
            began = monotonic()
            process.stdin.close()
            self.assertEqual(process.wait(15), 0)
        self.assertLess(monotonic() - began, desktop.patience + 2)

    def test_switching_the_demo_exits_with_the_code_that_asks_the_shell_to_start_it_again(self):
        process = self.start()
        self.assertTrue(self.switch(True)['restarting'])
        self.assertEqual(process.wait(15), desktop.restarts[True])
        process = self.start('try')
        self.assertTrue(self.get('/setup')['demo']['on'])
        self.switch(False)
        self.assertEqual(process.wait(15), desktop.restarts[False])


if __name__ == '__main__':
    unittest.main()
