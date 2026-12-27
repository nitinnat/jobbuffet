import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode

import capture
import db
import fixtures
import pipeline
import score
import server

NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)

# every company, person and posting below is invented
POSTING = """Senior Agent Engineer, Tooling
Location: Seattle, WA (hybrid)
About Northwind Robotics
We build agent platforms for warehouse fleets.

About the role
You will design the tool-calling runtime, evaluation harnesses and retrieval for our LLM agents.

Requirements:
- 6+ years building production backend systems in Python
- Experience shipping LLM agents with tool use and evaluation
- Kubernetes and distributed systems

The base salary range for this role is $210,000 - $250,000.
We will consider sponsoring H-1B visa transfers for this role."""
SPONSORS = [dict(name='Northwind Robotics', aliases=['Northwind'], slugs=['northwind'], filings=420, aiFilings=64, medianWage=205000,
                 regions=None, period='CY2025-2026', tier='strong')]
LEADS = [dict(id='globex-7', company='Globex Labs', title='Staff Platform Engineer', location='Remote', pay='',
              url='https://example.com/globex/7', notes='', stage='Saved', source='Greenhouse', version=2,
              events=[dict(at='2026-12-01', type='saved', note='')])]
ROLE = dict(company='Northwind Robotics', title='Senior Agent Engineer, Tooling', url='https://jobs.example.com/northwind/4417',
            location='Seattle, WA (hybrid)', pay='$210,000 - $250,000', description=POSTING)


class Store(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.folder = tempfile.TemporaryDirectory()
        os.chdir(self.folder.name)
        Path('sponsors.json').write_text(json.dumps(SPONSORS))
        Path('openings.json').write_text(json.dumps(dict(jobs=[])))
        Path('leads.json').write_text(json.dumps(LEADS))
        Path('preferences.json').write_text(json.dumps(dict(immigration=dict(status='other'))))

    def tearDown(self):
        os.chdir(self.cwd)
        self.folder.cleanup()


class Extract(Store):
    def test_labelled_lines_first_with_the_line_they_came_from(self):
        found = capture.extract(POSTING)
        self.assertEqual({key: row['value'] for key, row in found.items()},
                         dict(title='Senior Agent Engineer, Tooling', company='Northwind Robotics', location='Seattle, WA (hybrid)',
                              pay='$210,000 – $250,000'))
        self.assertEqual(found['location']['source'], 'Location: Seattle, WA (hybrid)')
        self.assertEqual(found['pay']['source'], 'The base salary range for this role is $210,000 - $250,000.')

    def test_page_title_and_board_url(self):
        found = capture.extract('Build agents.', 'https://www.linkedin.com/jobs/view/123/', '(3) Staff AI Engineer | Olive Labs | LinkedIn')
        self.assertEqual((found['title']['value'], found['company']['value']), ('Staff AI Engineer', 'Olive Labs'))
        self.assertEqual(found['company']['source'], 'Page title: (3) Staff AI Engineer | Olive Labs | LinkedIn')
        board = capture.extract('Build agents.', 'https://job-boards.greenhouse.io/northwind/jobs/1', '')
        self.assertEqual(board['company'], dict(value='Northwind Robotics', source='Posting URL: https://job-boards.greenhouse.io/northwind/jobs/1'))
        self.assertEqual(capture.extract('Hello there.'), {})

    def test_a_head_line_gives_the_company_and_the_place(self):
        for line, company, location in [
            ('Northwind Systems - Remote (US)', 'Northwind Systems', 'Remote (US)'),
            ('Northwind Systems | Portland, OR | Full-time', 'Northwind Systems', 'Portland, OR'),
            ('Northwind Systems · New York', 'Northwind Systems', 'New York'),
            ('New York, NY', None, 'New York, NY'), ('Portland, OR (hybrid)', None, 'Portland, OR (hybrid)'), ('Hybrid - 3 days a week', None, 'Hybrid - 3 days a week'),
            ('Location - Remote', None, 'Remote'), ('Staff Engineer - Remote', None, 'Remote'),
            ('Northwind Systems - Remote sensing for farms', None, None),
        ]:
            found = capture.extract(f'Senior Platform Engineer\n{line}\nBuild the tools other teams use.')
            self.assertEqual([found.get(key, {}).get('value') for key in ('title', 'company', 'location')], ['Senior Platform Engineer', company, location], line)

    def test_breadcrumbs_are_not_titles(self):
        found = capture.extract('Careers / Engineering\nJoin our engineering team.\nStaff Machine Learning Engineer\nRemote (US)')
        self.assertEqual(found['title'], dict(value='Staff Machine Learning Engineer', source='Staff Machine Learning Engineer'))
        self.assertNotIn('title', capture.extract('Careers / Engineering\nWe value engineering.'))

    def test_pay_formats_come_back_clean(self):
        for written, clean in (('$160K/yr - $200K/yr', '$160K – $200K'), ('Base: $200,000/yr - $240,000/yr', '$200,000 – $240,000'),
                               ('$195,000.00 - $260,000.00 annually', '$195,000 – $260,000'), ('$180k to 220k', '$180K – $220K')):
            self.assertEqual(capture.extract('Pay for this role\n' + written)['pay']['value'], clean, written)
        self.assertEqual(capture.extract('Pay range: $195,000.00 - $260,000.00 annually')['pay']['value'], '$195,000 – $260,000')


class Save(Store):
    def test_read_scores_screens_and_writes_nothing(self):
        before = pipeline.load()
        body, status = capture.read(dict(description=POSTING, url=ROLE['url']), NOW)
        self.assertEqual((status, body['reasons'], body['sponsor']['tier']), (200, [], 'strong'))
        self.assertGreater(body['score'], 50)
        self.assertIn('posting says sponsorship is conditional', next(f['reason'] for f in body['factors'] if f['name'] == 'Sponsor evidence'))
        self.assertEqual(body['caution'], 'Sponsorship is conditional')
        refused = capture.read(dict(description=POSTING + '\nWe are unable to sponsor visas.', title='Senior Agent Engineer'), NOW)[0]
        self.assertEqual(refused['reasons'], ['No visa sponsorship'])
        self.assertEqual(pipeline.load(), before)

    @fixtures.profile()
    def test_save_stores_the_posting_like_a_scanned_one(self):
        lead, status = capture.save(ROLE, NOW)
        self.assertEqual((status, lead['stage'], lead['version'], lead['cities'], lead['source']), (200, 'Saved', 1, ['Seattle'], 'jobs.example.com'))
        self.assertEqual(lead['posted'], '2026-12-15')
        self.assertEqual(next(f for f in score.score(lead, NOW.date())[1] if f['name'] == 'Freshness')['reason'], 'Posted today')
        self.assertTrue(lead['description'].startswith('You will design the tool-calling runtime'))
        self.assertIn('6+ years building production backend systems', lead['description'])
        self.assertIn('consider sponsoring H-1B', lead['visaText'])
        self.assertEqual([event['type'] for event in lead['events']], ['saved'])
        stored = server.stored(lead['id'])
        self.assertEqual(stored['description'], lead['description'])
        self.assertEqual(capture.save(dict(ROLE, url=ROLE['url'] + '/', title='Other'), NOW)[0]['id'], lead['id'])
        self.assertEqual(len(pipeline.load()), 2)

    def test_screened_roles_need_the_owner_to_override(self):
        role = dict(ROLE, url='https://example.com/2', description=POSTING + '\nU.S. citizenship required.')
        self.assertEqual(capture.save(role, NOW), (dict(reasons=['Citizenship required']), 422))
        self.assertEqual(len(pipeline.load()), 1)
        self.assertEqual(capture.save(dict(role, override=True), NOW)[1], 200)

    def test_by_hand_without_text(self):
        lead = capture.save(dict(company='Olive Labs', title='Staff AI Engineer', url='https://olive.example.com/7'), NOW)[0]
        self.assertEqual((lead['description'], lead['source'], lead['pay']), ('', 'Added by hand', 'See posting'))

    def test_fields_are_validated_and_bounded(self):
        for bad in (dict(ROLE, url='javascript:alert(1)'), dict(ROLE, url='ftp://example.com/1'), dict(ROLE, url='https://exa mple.com'),
                    dict(ROLE, description='x' * 20001), dict(ROLE, company='x' * 301), dict(ROLE, title=['x']), dict(ROLE, title=' ')):
            with self.assertRaises(ValueError):
                capture.save(bad, NOW)
        self.assertEqual(len(pipeline.load()), 1)


class Http(Store):
    def setUp(self):
        super().setUp()
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def send(self, url, body, **headers):
        connection = HTTPConnection('127.0.0.1', self.server.server_port)
        connection.request('POST', url, body, {'Host': 'localhost:8741', **headers})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, response.headers, content

    def call(self, url, body, origin='http://localhost:8741'):
        status, headers, content = self.send(url, json.dumps(body), Origin=origin, **{'Content-Type': 'application/json'})
        return status, json.loads(content) if headers.get('Content-Type') == 'application/json' else None

    def bookmark(self, fields=None, **headers):
        form = urlencode(fields or dict(url='https://www.linkedin.com/jobs/view/4417/', page='Senior Agent Engineer | Northwind | LinkedIn', text=POSTING))
        return self.send('/capture', form, **{'Origin': 'https://www.linkedin.com', 'Content-Type': 'application/x-www-form-urlencoded',
                                             'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document', **headers})

    def test_bookmarklet_leaves_a_pending_capture_and_reads_nothing_back(self):
        before = pipeline.load()
        status, headers, content = self.bookmark()
        self.assertEqual((status, content), (303, b''))
        self.assertTrue(headers['Location'].startswith('/#capture?id='))
        self.assertIsNone(headers.get('Access-Control-Allow-Origin'))
        self.assertEqual(pipeline.load(), before)
        sent = headers['Location'].rpartition('=')[2]
        self.assertEqual(self.call('/capture/claim', dict(id=sent), origin='https://www.linkedin.com')[0], 403)
        status, body = self.call('/capture/claim', dict(id=sent))
        self.assertEqual((status, body['url'], body['description']), (200, 'https://www.linkedin.com/jobs/view/4417/', POSTING))
        self.assertEqual(self.call('/capture/claim', dict(id=sent))[0], 404)

    def test_bookmarklet_route_is_narrow(self):
        good = dict(url='https://example.com/1', page='', text='Senior Agent Engineer')
        cases = [
            (dict(Host='evil.example:8741'), good, 403),
            ({'Content-Type': 'application/json'}, good, 403),
            ({'Sec-Fetch-Mode': 'no-cors'}, good, 403),
            ({'Sec-Fetch-Dest': 'iframe'}, good, 403),
            ({}, dict(good, url='javascript:alert(1)'), 422),
            ({}, dict(good, text=' '), 422),
            ({}, dict(good, extra='1'), 422),
            ({}, dict(good, text='x' * 300000), 413),
        ]
        for headers, fields, expected in cases:
            self.assertEqual(self.bookmark(fields, **headers)[0], expected, (headers, list(fields)))
        self.assertEqual(db.rows('captures'), [])
        for path in ('/capture/read', '/capture/save'):
            self.assertEqual(self.call(path, ROLE, origin='https://www.linkedin.com')[0], 403)
            self.assertEqual(self.send(path, urlencode(ROLE), **{'Origin': 'https://www.linkedin.com',
                                                                 'Content-Type': 'application/x-www-form-urlencoded'})[0], 403)

    def test_long_pages_are_kept_whatever_the_line_endings(self):
        lines = ('Requirement line for the role\n' * 700)[:capture.config['text']]
        status, headers, _ = self.bookmark(dict(url='https://example.com/1', page='', text=lines.replace('\n', '\r\n')))
        self.assertEqual(status, 303)
        status, body = self.call('/capture/claim', dict(id=headers['Location'].rpartition('=')[2]))
        self.assertEqual((status, body['description']), (200, lines.strip()))
        status, headers, _ = self.bookmark(dict(url='https://example.com/2', page='', text='x' * 20500))
        self.assertEqual(len(self.call('/capture/claim', dict(id=headers['Location'].rpartition('=')[2]))[1]['description']), 20000)

    def test_a_capture_file_is_imported_and_taken_once_across_a_restart(self):
        row = dict(id='a', at=NOW.isoformat(), url='https://example.com/a', page='Page', text='Posting text')
        Path('captures.json').write_text(json.dumps([row]))
        self.assertEqual(db.rows('captures', "WHERE _box = 'posting'"), [row])
        db.here.path = None
        db.ready.clear()
        self.assertEqual(capture.taken(dict(id='a'), NOW), row)
        db.here.path = None
        db.ready.clear()
        self.assertEqual(capture.pending(NOW, 'posting'), [])

    def test_pending_captures_are_capped_and_expire(self):
        old = dict(id='old', at=(NOW - timedelta(hours=25)).isoformat(), url='https://example.com', page='', text='x')
        Path('captures.json').write_text(json.dumps([old]))
        for n in range(capture.config['pending'] + 5):
            form = urlencode(dict(url=f'https://example.com/{n}', page='', text='x')).encode()
            capture.receive({'Content-Type': 'application/x-www-form-urlencoded'}, lambda: form, NOW)
        rows = db.rows('captures', "WHERE _box = 'posting' ORDER BY _order")
        self.assertEqual(len(rows), capture.config['pending'])
        self.assertNotIn('old', [row['id'] for row in rows])

    def test_save_route_and_scored_lead(self):
        status, lead = self.call('/capture/save', ROLE)
        self.assertEqual(status, 200)
        connection = HTTPConnection('127.0.0.1', self.server.server_port)
        connection.request('GET', '/leads', headers={'Host': 'localhost:8741'})
        rows = json.loads(connection.getresponse().read())
        connection.close()
        saved = next(row for row in rows if row['id'] == lead['id'])
        self.assertEqual(saved['sponsor']['tier'], 'strong')
        self.assertGreater(saved['score'], 50)
        self.assertEqual(self.call('/capture/save', dict(ROLE, url='javascript:x'))[0], 422)

    def test_posting_text_is_never_logged(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.bookmark()
            self.call('/capture/read', dict(description=POSTING))
            self.call('/capture/save', ROLE)
        logged = out.getvalue()
        self.assertIn('[capture.save] created', logged)
        for private in ('Northwind', 'Tooling', '210,000', 'jobs.example.com', 'linkedin'):
            self.assertNotIn(private, logged)


if __name__ == '__main__':
    unittest.main()
