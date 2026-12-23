import json
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest import mock
from urllib.parse import quote

import llm
import pipeline
import resume
import server
import test_llm
import test_pipeline
from test_pipeline import APPLIED, LEGACY

HEADERS = {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'}
ROOT = Path(__file__).resolve().parents[1]


class Http(test_pipeline.Store):
    def setUp(self):
        super().setUp()
        pipeline.migrate()
        self.server = server.Server(('127.0.0.1', 0), server.Dashboard)
        self.serving = Thread(target=self.server.serve_forever, daemon=True)
        self.serving.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, url, body=None, headers=HEADERS):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=30)
        connection.request(method, url, None if body is None else json.dumps(body).encode(), headers)
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, json.loads(content) if response.status == 200 and 'json' in response.getheader('Content-Type') else content

    def raw(self, head, parts, pause=0.0):
        """Sends a request in pieces and returns the status line."""
        with socket.create_connection(('127.0.0.1', self.server.server_port), timeout=30) as sock:
            sock.sendall(head)
            for part in parts:
                sleep(pause)
                try:
                    sock.sendall(part)
                except OSError:
                    break
            return sock.makefile('rb').readline()

    def head(self, url, length):
        lines = [f'POST {url} HTTP/1.1', *(f'{name}: {value}' for name, value in HEADERS.items()), f'Content-Length: {length}']
        return ('\r\n'.join(lines) + '\r\n\r\n').encode()

    def apply(self, lead_id, **body):
        return self.call('POST', f'/leads/{lead_id}/apply', body)


class Bodies(Http):
    def test_oversized_body_is_refused_before_it_is_read(self):
        before = pipeline.path.read_bytes()
        with mock.patch.dict(server.limits, body=1000):
            status, _ = self.call('POST', '/leads', dict(id='big', company='x' * 2000))
        self.assertEqual(status, 413)
        self.assertEqual(pipeline.path.read_bytes(), before)

    def test_slow_body_hits_the_total_deadline(self):
        before = pipeline.path.read_bytes()
        body = json.dumps(dict(id='slow', company='Hooli', stage='Saved')).encode()
        started = monotonic()
        with mock.patch.dict(server.limits, seconds=1):
            line = self.raw(self.head('/leads', len(body)), [body[i:i + 1] for i in range(len(body))], pause=0.2)
        self.assertIn(b' 408 ', line)
        self.assertLess(monotonic() - started, 4)
        self.assertEqual(pipeline.path.read_bytes(), before)
        self.assertEqual(self.call('GET', '/followups')[0], 200)

    def test_length_is_required_and_the_body_must_be_an_object(self):
        for length in ('x', '²', '-1', '1.5'):
            self.assertIn(b' 411 ', self.raw(self.head('/leads', length), []), length)
        for body in ([], 'text', None):
            self.assertEqual(self.call('POST', '/leads', body)[0], 422, body)

    def test_malformed_field_types_on_leads_are_refused_before_any_write(self):
        before = pipeline.path.read_bytes()
        for bad in [dict(id='n', url=5), dict(id='n', company=['Hooli']), dict(id='n', version='1'), dict(id='n', stage='Hired'),
                    dict(id='n', notes=None), dict(id='n', tags=[{}]), dict(id='n', extra={'nested': 1}), dict(id=''),
                    dict(id=7), dict(company='Hooli'), dict(id='n', deleted='yes'), dict(id='1-2-3-4', version=3, events='x')]:
            self.assertEqual(self.call('POST', '/leads', bad)[0], 422, bad)
        self.assertEqual(pipeline.path.read_bytes(), before)
        self.assertEqual(self.call('POST', '/leads', dict(id='n', company='Hooli', url='https://example.com/n', stage='Saved',
                                                         tags=['ai'], score=90, referral=dict(key='hooli')))[0], 204)
        self.assertEqual(pipeline.load()[0]['url'], 'https://example.com/n')

    def test_text_that_cannot_be_stored_is_refused(self):
        before = pipeline.path.read_bytes()
        for url, body in [('/leads', dict(id='n', notes='\ud800')), ('/leads/n/apply', dict(requestId='r1', job=dict(title='\ud800'))),
                          ('/leads/1-2-3-4/event', dict(type='note', note='a\udfff')), ('/preferences', dict(schools=['\ud800']))]:
            self.assertEqual(self.call('POST', url, body)[0], 422, url)
        self.assertEqual(pipeline.path.read_bytes(), before)
        self.assertEqual([path.name for path in Path('.').glob('*.tmp')], [])
        self.assertFalse(Path('preferences.json').exists())

    def test_document_body_is_checked_before_publishing(self):
        for bad in [dict(base='1', restore=1), dict(base=1, restore='1'), dict(base=1, document=[], label='x'), dict(base=1, document={})]:
            self.assertEqual(self.call('POST', '/document', bad)[0], 422, bad)


class Apply(Http):
    job = dict(company='Initech AI', title='Agent Engineer', url='https://example.com/initech/1', score=88, referral=dict(key='initech'))

    def test_create_and_apply_is_one_write(self):
        with mock.patch.object(pipeline, 'save', wraps=pipeline.save) as save:
            status, lead = self.apply('gh-initech-1', requestId='r1', job=self.job)
        self.assertEqual((status, save.call_count, lead['stage'], lead['version']), (200, 1, 'Applied', 1))
        self.assertEqual([(event['type'], event['request']) for event in lead['events']], [('saved', 'r1'), ('applied', 'r1')])
        self.assertFalse({'score', 'referral'} & set(pipeline.load()[0]))

    def test_interrupted_apply_leaves_no_half_state_and_a_retry_lands_once(self):
        before = pipeline.path.read_bytes()
        with mock.patch.object(Path, 'replace', side_effect=OSError('killed mid-write')):
            with self.assertRaises(OSError):
                pipeline.post('/leads/gh-initech-1/apply', dict(requestId='r1', job=dict(company='Initech AI')), APPLIED)
        self.assertEqual(pipeline.path.read_bytes(), before)
        first = self.apply('gh-initech-1', requestId='r1', job=self.job)
        lost_response_retry = self.apply('gh-initech-1', requestId='r1', job=self.job)
        self.assertEqual(first, lost_response_retry)
        leads = [lead for lead in pipeline.load() if lead['id'] == 'gh-initech-1']
        self.assertEqual([[event['type'] for event in lead['events']] for lead in leads], [['saved', 'applied']])
        self.assertEqual(leads[0]['version'], 1)

    def test_existing_lead_needs_its_current_version(self):
        self.assertEqual(self.apply('1-2-3-4', requestId='r1', version=2)[0], 409)
        status, lead = self.apply('1-2-3-4', requestId='r1', version=3, at='2026-11-02')
        self.assertEqual((status, lead['appliedAt'], lead['version']), (200, '2026-11-02', 4))
        self.assertEqual(self.apply('1-2-3-4', requestId='r1', version=3), (200, lead))
        for bad in [dict(), dict(requestId=''), dict(requestId=5), dict(requestId='r2', at='tomorrow')]:
            self.assertEqual(self.apply('1-2-3-4', **bad)[0], 422, bad)
        self.assertEqual(self.apply('new', requestId='r3', job=dict(url=5))[0], 422)
        self.assertIsNone(pipeline.find(pipeline.load(), 'new'))

    def test_stale_undo_keeps_a_reply_recorded_in_another_tab(self):
        _, applied = self.apply('1-2-3-4', requestId='r1', version=3)
        _, replied = self.call('POST', '/leads/1-2-3-4/event', dict(type='recruiter_reply', version=applied['version']))
        before = pipeline.path.read_bytes()
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/undo', dict(requestId='r1', version=applied['version']))[0], 409)
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/undo', dict(requestId='r1'))[0], 422)
        self.assertEqual(pipeline.path.read_bytes(), before)
        status, undone = self.call('POST', '/leads/1-2-3-4/undo', dict(requestId='r1', version=replied['version']))
        self.assertEqual(status, 200)
        self.assertEqual([event['type'] for event in undone['events']], ['saved', 'recruiter_reply'])
        self.assertEqual((undone['stage'], undone.get('appliedAt')), ('Recruiter', None))
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/undo', dict(requestId='r1', version=undone['version']))[0], 409)

    def test_undo_of_a_created_lead_removes_it(self):
        _, lead = self.apply('gh-initech-1', requestId='r1', job=self.job)
        self.assertEqual(self.call('POST', '/leads/gh-initech-1/undo', dict(requestId='r1', version=lead['version'])),
                         (200, dict(id='gh-initech-1', deleted=True)))
        self.assertEqual([lead['id'] for lead in pipeline.load()], [row['id'] for row in LEGACY])
        self.assertEqual(self.call('POST', '/leads/gh-initech-1/undo', dict(requestId='r1', version=1))[0], 404)


class Reload(Http):
    def test_reload_finishes_the_request_in_flight(self):
        body = json.dumps(dict(id='late', company='Hooli', stage='Saved')).encode()
        result = {}
        sending = Thread(target=lambda: result.update(line=self.raw(self.head('/leads', len(body)), [body[:10], body[10:]], pause=1)))
        sending.start()
        sleep(0.3)
        with mock.patch.object(server, 'code_hash', return_value='changed'):
            watcher = Thread(target=server.watch_code, args=(self.server,))
            watcher.start()
            watcher.join(10)
        sending.join(10)
        self.assertFalse(self.serving.is_alive())
        self.assertIn(b' 204 ', result['line'])
        self.assertEqual(pipeline.load()[0]['id'], 'late')
        self.serving = Thread(target=self.server.serve_forever, daemon=True)
        self.serving.start()

    def test_reload_waits_for_every_request_in_flight(self):
        bodies = [json.dumps(dict(id=f'late-{n}', company='Hooli', stage='Saved')).encode() for n in range(3)]
        lines = []
        senders = [Thread(target=lambda body=body: lines.append(self.raw(self.head('/leads', len(body)), [body[:10], body[10:]], pause=1)))
                   for body in bodies]
        for sender in senders:
            sender.start()
        sleep(0.3)
        with mock.patch.object(server, 'code_hash', return_value='changed'):
            server.watch_code(self.server)
        self.server.server_close()
        self.assertEqual(sorted(lead['id'] for lead in pipeline.load() if lead['id'].startswith('late')), ['late-0', 'late-1', 'late-2'])
        for sender in senders:
            sender.join(10)
        self.assertEqual(lines, [b'HTTP/1.0 204 No Content\r\n'] * 3)


class Concurrent(Http):
    def setUp(self):
        super().setUp()
        shutil.copy(ROOT / 'defaults' / 'sponsors.json', '.')
        Path('opportunity-decisions.json').write_text('{}')
        for n in range(40):
            self.assertEqual(self.call('POST', '/leads', dict(id=f'lead-{n}', company=f'Company {n}', title='Agent Engineer', stage='Saved'))[0], 204)

    def parallel(self, requests):
        with ThreadPoolExecutor(len(requests)) as pool:
            return [status for status, _ in pool.map(lambda request: self.call(*request), requests)]

    def test_parallel_writes_to_one_store_lose_nothing(self):
        statuses = self.parallel([('POST', '/leads', dict(id=f'lead-{n}', version=1, notes=f'note {n}')) for n in range(20)]
                                 + [('POST', f'/leads/lead-{n + 20}/event', dict(type='note', note=f'event {n}')) for n in range(20)]
                                 + [('POST', '/decision', dict(key=f'posting-{n}', action='pass')) for n in range(20)]
                                 + [('POST', f'/companies/{quote(f"Company {n}")}', dict(note=f'company {n}')) for n in range(20)])
        self.assertEqual(statuses, [204] * 20 + [200] * 60)
        leads = {lead['id']: lead for lead in pipeline.load()}
        self.assertEqual(len(leads), 42)
        for n in range(20):
            edited, noted = leads[f'lead-{n}'], leads[f'lead-{n + 20}']
            self.assertEqual((edited['notes'], edited['version'], noted['events'][-1]['note'], noted['version']), (f'note {n}', 2, f'event {n}', 2))
        self.assertEqual(sorted(json.loads(Path('opportunity-decisions.json').read_text())), sorted(f'posting-{n}' for n in range(20)))
        self.assertEqual(sorted(row['note'] for row in json.loads(Path('companies.json').read_text()).values()),
                         sorted(f'company {n}' for n in range(20)))

    def test_parallel_edits_of_one_version_let_exactly_one_through(self):
        statuses = self.parallel([('POST', '/leads', dict(id='lead-0', version=1, notes=f'note {n}')) for n in range(20)])
        self.assertEqual(sorted(statuses), [204] + [409] * 19)
        lead = pipeline.find(pipeline.load(), 'lead-0')
        self.assertEqual((lead['version'], lead['notes']), (2, f'note {statuses.index(204)}'))

    def test_a_slow_header_does_not_hold_other_requests(self):
        with socket.create_connection(('127.0.0.1', self.server.server_port), timeout=30) as sock:
            sock.sendall(b'GET /followups HTTP/1.1\r\nHost: localhost:8741\r\n')
            started = monotonic()
            self.assertEqual(self.call('GET', '/followups')[0], 200)
            self.assertLess(monotonic() - started, 1)
            sock.sendall(b'\r\n')
            self.assertIn(b' 200 ', sock.makefile('rb').readline())


class Master(Http):
    def test_download_is_the_latest_committed_version(self):
        resume.folder.mkdir()
        for number in (1, 2):
            resume.save_file(resume.folder / f'{number}.pdf', b'%PDF version ' + bytes([48 + number]))
            resume.save_file(resume.folder / f'{number}.json', b'{}')
        resume.save_file(resume.folder / '3.pdf', b'%PDF never committed')
        resume.save_file(resume.master_pdf(), b'%PDF stale master')
        self.assertEqual(self.call('GET', '/resume'), (200, b'%PDF version 2'))
        shutil.rmtree(resume.folder)
        self.assertEqual(self.call('GET', '/resume')[0], 404)


class Legacy(test_pipeline.Store):
    def test_invalid_records_are_left_alone_and_the_rest_migrate(self):
        bad = [dict(LEGACY[1], id='bad-version', version='v3'), dict(LEGACY[0], id='bad-events', events='none'),
               dict(LEGACY[0], id='bad-url', url=5), dict(LEGACY[0], id='bad-stage', stage='Hired')]
        pipeline.path.write_text(json.dumps(LEGACY + bad))
        self.assertEqual(pipeline.migrate(), 2)
        leads = pipeline.load()
        self.assertEqual(leads[2:], bad)
        self.assertEqual([lead['events'][0]['type'] for lead in leads[:2]], ['saved', 'saved'])
        self.assertEqual(pipeline.migrate(), 0)

    def test_text_version_and_missing_history_together(self):
        pipeline.path.write_text(json.dumps([dict(LEGACY[1], version='3')]))
        self.assertEqual(pipeline.migrate(), 1)
        self.assertEqual({key: value for key, value in pipeline.load()[0].items() if key != 'events'}, dict(LEGACY[1], version=3, interviews=[]))


class CleanClone(unittest.TestCase):
    """The tracked code alone, as a fresh clone has it, with an empty data directory: the server imports, initialises and
    serves an empty state, and writes nothing into the code."""

    def test_starts_and_serves_an_empty_state(self):
        with tempfile.TemporaryDirectory() as folder:
            code, data = Path(folder, 'code'), Path(folder, 'data')
            data.mkdir()
            shutil.copytree(ROOT, code, ignore=lambda where, names: [] if where != str(ROOT) else
                            [name for name in names if name not in ('backend', 'defaults', 'examples')])
            shipped = sorted(code.rglob('*'))
            script = '''
import json, shutil, sys
sys.path.insert(0, sys.argv[1] + '/backend')
shutil.copy(sys.argv[1] + '/examples/resume-targets.json', '.')
import server
from http.client import HTTPConnection
from threading import Thread
server.init()
httpd = server.Server(('127.0.0.1', 0), server.Dashboard)
Thread(target=httpd.serve_forever, daemon=True).start()
def call(method, url, host='localhost:8799', body=None):
    connection = HTTPConnection('127.0.0.1', httpd.server_port, timeout=10)
    connection.request(method, url, body and json.dumps(body), {'Host': host, 'Origin': 'http://' + host, 'Content-Type': 'application/json'})
    response = connection.getresponse()
    body = response.read()
    return [response.status, json.loads(body) if response.headers['Content-Type'] == 'application/json' else None]
found = {url: call('GET', url) for url in ('/today', '/feed', '/leads', '/pipeline/summary', '/followups', '/health', '/companies',
                                           '/visa', '/settings', '/resume', '/document', '/preferences', '/resume/library', '/prep', '/setup')}
found['/resume-target'] = call('GET', '/resume-target/%s.pdf' % next(iter(json.load(open('resume-targets.json')))))
open('leads.json', 'w').write(json.dumps([dict(id='gh-1', title='Engineer', company='Example', url='https://example.com', description='Python')]))
found['/kit'] = call('POST', '/kit', body=dict(id='gh-1'))
found['/answers'] = call('POST', '/answers', body=dict(id='gh-1'))
found['refused'] = [call('GET', '/today', host)[0] for host in ('localhost:8741', 'evil.example:8799', 'evil.example')]
print(json.dumps(found))
'''
            done = subprocess.run([sys.executable, '-c', script, str(code)], cwd=data, capture_output=True, text=True, timeout=60,
                                  env=dict(PATH='/usr/bin:/bin', CODEX_HOME=folder, PYTHONDONTWRITEBYTECODE='1', PORT='8799'))
            self.assertEqual(done.returncode, 0, done.stderr)
            found = json.loads(done.stdout.splitlines()[-1])
            self.assertEqual(found.pop('refused'), [404, 404, 404])
            self.assertEqual([found.pop(url) for url in ('/resume-target', '/kit', '/answers')], [[422, server.no_master]] * 3)
            self.assertIs(found['/today'][1]['resume'], False)
            self.assertEqual({url: status for url, (status, _) in found.items()},
                             {'/today': 200, '/feed': 200, '/leads': 200, '/pipeline/summary': 200, '/followups': 200,
                              '/health': 200, '/companies': 200, '/visa': 200, '/settings': 200, '/resume': 404,
                              '/document': 200, '/preferences': 200, '/resume/library': 200, '/prep': 200, '/setup': 200})
            self.assertEqual((found['/setup'][1]['needed'], found['/setup'][1]['demo']), (True, dict(on=False, leave=False)))
            self.assertEqual((found['/today'][1]['jobs'], found['/feed'][1]['jobs'], found['/leads'][1], found['/resume/library'][1]),
                             ([], [], [], []))
            self.assertEqual(found['/pipeline/summary'][1]['total'], 0)
            self.assertEqual((found['/document'][1], found['/preferences'][1]), (dict(latest=None, history=[]), {}))
            self.assertEqual((found['/prep'][1]['master'], found['/prep'][1]['stories'], found['/prep'][1]['roles']), (None, [], []))
            self.assertEqual(sorted(path.name for path in Path(data, 'resume-history').iterdir()), [])
            self.assertEqual(sorted(code.rglob('*')), shipped)


class CodexStatus(test_llm.Providers):
    def test_settings_never_wait_on_the_cli(self):
        release, run = Event(), subprocess.run

        def slow(*args, **options):
            release.wait(10)
            return run(*args, **options)

        with mock.patch.object(llm.subprocess, 'run', slow):
            started = monotonic()
            statuses = [llm.public()['providers'][1]['status'] for _ in range(3)]
            self.assertLess(monotonic() - started, 1)
            self.assertEqual(statuses, ['signed-out'] * 3)
            release.set()
            with llm.refreshing:
                pass
        self.assertEqual(llm.public()['providers'][1]['status'], 'signed-in')


if __name__ == '__main__':
    unittest.main()
