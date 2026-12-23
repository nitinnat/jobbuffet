import gzip
import json
import shutil
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock

import companies
import score
import scored
import sponsors
import test_integrity
from test_integrity import HEADERS, ROOT
from test_score import EVIDENCE


def posting(n, company, title='Senior Software Engineer, Agents', **fields):
    return dict(dict(id=f'gh-{n}', company=company, title=title, url=f'https://example.com/jobs/{10000 + n}', location='Remote - US',
                     cities=['Remote'], posted=datetime.now(timezone.utc).date().isoformat(), pay='$250K - $300K',
                     description=EVIDENCE), **fields)


JOBS = [posting(1, 'Google'), posting(2, 'Google', description=EVIDENCE + ' Second team.'), posting(3, 'Meta', 'Staff AI Engineer'),
        posting(4, 'Adobe', 'Backend Engineer'), posting(5, 'Apple', 'Senior ML Platform Engineer'),
        posting(6, 'LinkedIn', 'Senior Software Engineer, Agents', stale=True)]


class Cache(test_integrity.Http):
    def setUp(self):
        super().setUp()
        for name in ('sponsors.json', 'careers.json', 'sources.json'):
            shutil.copy(ROOT / 'defaults' / name, '.')
        self.write('openings.json', dict(checked=None, sources=[], jobs=JOBS))
        self.write('opportunity-decisions.json', {})
        self.rate = self.enterContext(mock.patch.object(score, 'rate', wraps=score.rate))
        self.queue = self.enterContext(mock.patch.object(score, 'unclaimed', wraps=score.unclaimed))

    def write(self, name, value):
        Path(name).write_text(json.dumps(value))

    def get(self, url):
        status, body = self.call('GET', url)
        self.assertEqual(status, 200, url)
        return body

    def today(self):
        return [job['id'] for job in self.get('/today')['jobs']]

    def status(self, posting_id):
        return next(row['status'] for row in self.get('/feed')['jobs'] if row['id'] == posting_id)

    def test_screens_share_one_scoring_pass_and_agree(self):
        today, feed, rows, prep = self.get('/today'), self.get('/feed'), self.get('/companies'), self.get('/prep')
        self.get('/today')
        self.assertEqual((self.rate.call_count, self.queue.call_count), (1, 1))
        scores = {row['id']: row['score'] for row in feed['jobs']}
        self.assertEqual({job['id']: job['score'] for job in today['jobs']}, {key: scores[key] for key in self.today()})
        roles = [role for row in rows for role in row['openRoles']['roles']]
        self.assertEqual({role['id']: role['score'] for role in roles}, {role['id']: scores[role['id']] for role in roles})
        self.assertEqual([role['id'] for role in prep['roles'] if role['stage'] == 'Today'], self.today())

    def test_answers_match_scoring_from_scratch(self):
        self.write('opportunity-decisions.json', {score.key(JOBS[2]): {}})
        jobs, leads = sponsors.attach(json.loads(json.dumps(JOBS))), json.loads(Path('leads.json').read_text())
        decisions = json.loads(Path('opportunity-decisions.json').read_text())
        expected = companies.attach(score.today(jobs, decisions, leads)['jobs'], named=False)
        live = [job for job in jobs if not job.get('stale')]
        rows = list(score.rows(score.feed(live, decisions, leads), decisions, leads))
        self.assertEqual(self.get('/today')['jobs'], json.loads(json.dumps(expected)))
        self.assertEqual(self.get('/feed')['jobs'], json.loads(json.dumps(rows)))

    def test_passes_saves_and_applies_reach_the_next_answer_without_rescoring(self):
        first, = [job for job in self.get('/today')['jobs'] if job['id'] == 'gh-1']
        calls = self.rate.call_count
        self.assertEqual(self.call('POST', '/decision', dict(key=first['key'], action='pass'))[0], 200)
        self.assertNotIn('gh-1', self.today())
        self.assertEqual(self.status('gh-1'), 'Passed')
        self.assertEqual(self.call('POST', '/decision', dict(key=first['key'], action='restore'))[0], 200)
        self.assertIn('gh-1', self.today())
        self.assertEqual(self.call('POST', '/leads', dict(id='gh-3', stage='Saved'))[0], 204)
        self.assertNotIn('gh-3', self.today())
        self.assertEqual(self.status('gh-3'), 'Saved')
        self.assertEqual(self.call('POST', '/leads/gh-5/apply', dict(requestId='r1', job={}))[0], 200)
        self.assertNotIn('gh-5', self.today())
        self.assertEqual(self.status('gh-5'), 'Applied')
        self.assertEqual(self.rate.call_count, calls)

    def test_new_postings_sponsor_records_and_the_day_rescore(self):
        self.assertNotIn('gh-7', self.today())
        self.write('openings.json', dict(checked=None, sources=[], jobs=JOBS + [posting(7, 'Meta', 'Senior AI Engineer, Agents')]))
        self.assertIn('gh-7', self.today())
        rows = json.loads(Path('sponsors.json').read_text())
        next(row for row in rows if row['name'] == 'Meta')['tier'] = 'none'
        self.write('sponsors.json', rows)
        self.assertFalse({'gh-3', 'gh-7'} & set(self.today()))
        scored.current(datetime.now(timezone.utc) + timedelta(days=1))
        self.assertEqual(self.rate.call_count, 4)

    def test_ai_read_inputs_rebuild_only_the_queue(self):
        self.today()
        self.assertEqual(self.call('POST', '/preferences', dict(locations=['Remote']))[0], 204)
        self.today()
        Path('judgments.json').write_text('{}')
        self.today()
        Path('llm-settings.json').write_text('{}')
        self.today()
        self.assertEqual((self.rate.call_count, self.queue.call_count), (1, 4))

    def test_openings_are_parsed_once_per_write(self):
        reads = self.enterContext(mock.patch.object(scored, 'read', wraps=scored.read))
        opened = lambda: sum(call.args[0] == Path('openings.json') for call in reads.call_args_list)
        self.get('/leads'), self.get('/health'), self.today()
        self.assertEqual(self.call('POST', '/leads', dict(id='gh-3', stage='Saved'))[0], 204)
        self.assertEqual(self.get('/leads')[0]['company'], 'Meta')
        self.assertEqual(opened(), 1)
        self.write('openings.json', dict(checked='2026-01-02T00:00:00+00:00', sources=[], jobs=JOBS))
        self.assertEqual(self.get('/health')['checked'], '2026-01-02T00:00:00+00:00')
        self.assertEqual(opened(), 2)

    def test_json_is_gzipped_and_revalidated(self):
        plain = self.call('GET', '/feed')[1]
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=30)

        def get(**headers):
            connection.request('GET', '/feed', headers={**HEADERS, 'Accept-Encoding': 'gzip', **headers})
            response = connection.getresponse()
            return response, response.read()

        response, body = get()
        self.assertEqual(response.getheader('Content-Encoding'), 'gzip')
        self.assertEqual(json.loads(gzip.decompress(body)), plain)
        tag = response.getheader('ETag')
        connection.close()
        response, body = get(**{'If-None-Match': tag})
        self.assertEqual((response.status, body), (304, b''))
        connection.close()
        self.assertEqual(self.call('POST', '/decision', dict(key=score.key(JOBS[0]), action='pass'))[0], 200)
        response, body = get(**{'If-None-Match': tag})
        self.assertEqual(response.status, 200)
        self.assertNotEqual(response.getheader('ETag'), tag)
        connection.close()


if __name__ == '__main__':
    unittest.main()
