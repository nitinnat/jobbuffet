import json
import unittest
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import test_prep


class Hardening(test_prep.Server):
    def call(self, method, path, body=None, **headers):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=10)
        connection.request(method, path, body and json.dumps(body), {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741',
                                                                     'Content-Type': 'application/json', **headers})
        response = connection.getresponse()
        response.read()
        connection.close()
        return response

    def test_every_response_forbids_sniffing_framing_referrers_and_foreign_scripts(self):
        for response in (self.call('GET', '/leads'), self.call('GET', '/nothing-here'), self.call('GET', '/leads', Host='evil.example'),
                         self.call('GET', '/nothing-here', Accept='text/html'), self.call('POST', '/leads', {}, Origin='http://evil.example')):
            self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
            self.assertEqual(response.getheader('X-Frame-Options'), 'DENY')
            self.assertEqual(response.getheader('Referrer-Policy'), 'no-referrer')
            policy = response.getheader('Content-Security-Policy')
            self.assertIn("default-src 'self'", policy)
            self.assertIn("frame-ancestors 'none'", policy)

    def test_a_body_of_the_wrong_shape_is_refused_and_changes_nothing(self):
        lead = json.loads(Path('leads.json').read_text())[0]['id']
        before = Path('leads.json').read_text()
        for path, body in ((f'/leads/{lead}/followup', dict(kind=[], action='snooze')), ('/document/copy', dict(target=[])),
                           ('/document/copy/draft', dict(target={}))):
            self.assertEqual(self.call('POST', path, body).status, 422, path)
        self.assertEqual(Path('leads.json').read_text(), before)


if __name__ == '__main__':
    unittest.main()
