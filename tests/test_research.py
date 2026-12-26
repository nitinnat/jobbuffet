import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import db
import discover
import importer
import research
import scored
import server
import test_server_cache
from test_server_cache import JOBS, posting

NOW = datetime(2026, 3, 20, 18, tzinfo=timezone.utc)


def found(n, company='Initech', title='Senior AI Engineer, Agents', **fields):
    return dict(dict(id=f'research-{n}', company=company, title=title, pay='$200,000 - $240,000', location='Remote (United States)', visa='Unknown',
                     url=f'https://careers.example.org/{n}', notes=f'Research note {n}', source='Job board', stage='Saved', next='Ask about the team',
                     posted=datetime.now(timezone.utc).date().isoformat(), description='Build LLM agents in Python.'), **fields)


class Research(test_server_cache.Cache):
    def research(self, *jobs, name='boardsearch'):
        self.write(name + '.json', dict(sources=[], jobs=list(jobs)))

    def feed(self):
        return {row['id']: row for row in self.get('/feed')['jobs']}

    def left_out(self):
        return self.get('/feed').get('leftOut', [])

    def test_without_files_the_feed_is_the_scans_own(self):
        self.assertIs(scored.openings(), scored.parsed['feed'])
        body = self.get('/feed')
        self.assertNotIn('leftOut', body)
        self.assertFalse(any('research' in row for row in body['jobs']))
        self.assertEqual(self.get('/community'), dict(notes=[]))

    def test_research_jobs_join_and_leave_the_scans_roles_as_they_were(self):
        before = self.get('/feed')['jobs']
        self.research(found(1))
        self.research(found(2, title='Staff AI Engineer', visa='Whether they take an H-1B transfer is unclear.'), name='startupsearch')
        rows = self.get('/feed')['jobs']
        self.assertEqual([row for row in rows if 'research' not in row], before)
        self.assertEqual({row['id'] for row in rows if row.get('research')}, {'research-1', 'research-2'})
        self.assertIn('research-1', self.today())
        self.assertIn('research-1', {job['id'] for job in server.judge_feed()})
        role = self.get('/role/research-2')
        self.assertEqual((role['researchNotes'], role['researchVisa'], role['visaText']), ('Research note 2', 'Whether they take an H-1B transfer is unclear.', ''))

    def test_a_job_both_found_is_the_scans_record_with_the_research(self):
        discover.save(dict(checked=None, sources=[], jobs=[*JOBS, posting(8, 'Initech', 'Senior AI Engineer, Agents')]))
        plain = self.feed()
        self.research(found(1, 'Google', url=JOBS[0]['url'] + '?utm_source=x'), found(2), found(3, location='Berlin'))
        rows = self.feed()
        self.assertEqual(set(rows) - set(plain), {'research-3'})
        self.assertEqual([rows[key]['score'] for key in ('gh-1', 'gh-8')], [plain[key]['score'] for key in ('gh-1', 'gh-8')])
        role = self.get('/role/gh-8')
        self.assertEqual((role['researchNotes'], role['description'], role['url']), ('Research note 2', JOBS[0]['description'], 'https://example.com/jobs/10008'))
        self.assertEqual(self.get('/role/research-2')['id'], 'gh-8')

    def test_the_same_job_in_two_files_shows_once(self):
        self.research(found(1))
        self.research(found(2, url='https://careers.example.org/1/'), name='marketsearch')
        self.assertEqual([key for key, row in self.feed().items() if row.get('research')], ['research-1'])

    def test_decisions_hold_when_the_scan_later_finds_the_job(self):
        self.research(found(1), found(2, title='Staff AI Engineer'))
        self.assertEqual(self.call('POST', '/decision', dict(key=self.feed()['research-1']['key'], action='pass', reason='Pay'))[0], 200)
        self.assertEqual(self.call('POST', '/leads', dict(id='research-2', stage='Saved'))[0], 204)
        self.assertEqual((self.status('research-1'), self.status('research-2')), ('Passed', 'Saved'))
        discover.save(dict(checked=None, sources=[], jobs=[*JOBS, posting(8, 'Initech', 'Senior AI Engineer, Agents'), posting(9, 'Initech', 'Staff AI Engineer')]))
        rows = self.feed()
        self.assertEqual((rows['gh-8']['status'], rows['gh-8']['reason'], rows['gh-9']['status']), ('Passed', 'Pay', 'Saved'))
        self.assertEqual(self.call('POST', '/decision', dict(key=rows['gh-8']['key'], action='restore'))[0], 200)
        self.assertIsNone(self.status('gh-8'))

    def test_every_action_works_and_a_scan_keeps_the_jobs(self):
        self.research(found(1), found(2, title='Staff AI Engineer'))
        row = self.feed()['research-1']
        self.assertEqual(self.call('POST', '/leads/research-1/apply', dict(requestId='r1', job=row))[0], 200)
        with mock.patch.object(discover, 'base', return_value=[]), mock.patch('community_boards.sources', return_value=[]):
            discover.refresh()
        self.assertEqual({key: row['status'] for key, row in self.feed().items()}, {'research-1': 'Applied', 'research-2': None})
        version = next(lead for lead in self.get('/leads') if lead['id'] == 'research-1')['version']
        self.assertEqual(self.call('POST', '/leads/research-1/undo', dict(requestId='r1', version=version))[0], 200)
        self.assertIsNone(self.status('research-1'))
        for url in ('/people/role/research-2', '/role/research-2'):
            self.assertEqual(self.call('GET', url)[0], 200, url)
        self.assertIn('research-2', {role['id'] for row in self.get('/companies') for role in row['openRoles']['roles']})

    def test_a_removed_job_goes_unless_it_was_saved(self):
        self.research(found(1), found(2, title='Staff AI Engineer'))
        self.assertEqual(self.call('POST', '/leads', dict(id='research-1', stage='Saved'))[0], 204)
        self.research()
        rows = self.feed()
        self.assertEqual((rows['research-1']['status'], rows['research-1']['research']), ('Saved', True))
        self.assertNotIn('research-2', rows)
        self.assertEqual(self.get('/role/research-1')['researchNotes'], 'Research note 1')
        self.assertEqual({row['id'] for row in db.rows('research_jobs')}, {'research-1', 'research-2'})

    def test_a_posting_the_scan_closed_stays_with_a_warning(self):
        discover.save(dict(checked=None, sources=[], jobs=[posting(8, 'Initech', stale=True, archiveReason='No longer listed')]))
        self.research(found(1, url='https://example.com/jobs/10008'))
        self.assertEqual(self.get('/role/research-1')['researchClosed'], 'No longer listed')

    def test_a_rule_leaves_a_job_out_with_its_reason(self):
        db.put_document('preferences', dict(immigration=dict(status='h1b_transfer')))
        ruled = dict(id='gh-9', company='Initech', title='Senior AI Engineer', url='https://careers.example.org/3', reasons=['Security clearance required'])
        discover.save(dict(checked=None, sources=[], jobs=JOBS, excluded=[ruled]))
        self.research(found(1, title='Engineering Manager, AI'), found(2, visa='Employer states no visa sponsorship. The rest is unknown.'), found(3),
                      found(4, title='AI Engineer', visa='The posting does not mention sponsorship.'),
                      found(5, title='Senior ML Engineer', visa='The form asks whether you can work without sponsorship.'))
        self.assertEqual({row['id']: row['reasons'] for row in self.left_out()},
                         {'research-1': ['People-management title'], 'research-2': ['No visa sponsorship'], 'research-3': ['Security clearance required']})
        self.assertEqual({key for key, row in self.feed().items() if row.get('research')}, {'research-4', 'research-5'})
        db.put_document('preferences', dict(immigration=dict(status='citizen')))
        self.assertIn('research-2', self.feed())

    def test_hostile_and_malformed_entries_do_not_break_the_feed(self):
        bad = [None, 5, 'text', [], {}, found(1, url='javascript:alert(1)'), found(2, url='http://[bad'), found(3, url='https:///x'), found(4, url='https://a@b.example/x'),
               found(5, company=None), found(6, title=['x']), found(7, url=dict(a=1)), found(8, url='https://e.example/' + 'x' * 3000)]
        odd = [found(20, title='Staff AI Engineer', description='<script>alert(1)</script> \ud800\u202e' + 'x' * 150_000, tags=[{}, 'a'], posted='soon', visa=7, notes='n' * 9000),
               found(21, title='AI Engineer', id='gh-1'), found(22, title='Senior ML Engineer', id='../<b>'),
               found(23, title='Staff ML Platform Engineer', id=['x'], _id='x', _file='x', _row='x', _extra=dict(url='x'))]
        self.research(*bad, *odd)
        self.write('marketsearch.json', [1, 2])
        self.write('startupsearch.json', dict(jobs='x'))
        rows = [row for row in self.feed().values() if row.get('research')]
        self.assertEqual(len(rows), 4)
        self.assertEqual(self.feed()['gh-1']['company'], 'Google')
        role = self.get('/role/research-20')
        self.assertTrue(role['description'].startswith('<script>alert(1)</script> xxx'))
        self.assertEqual((len(role['description']), len(role['researchNotes']), role['posted'], role['tags']), (100_000, 2000, '', ['a']))
        left = self.left_out()
        self.assertTrue(all(row['url'] == '' or row['url'].startswith('https://') for row in left))
        self.assertEqual({reason for row in left for reason in row['reasons']}, {research.unreadable})
        self.assertGreaterEqual(len(left), 9)
        self.assertEqual(self.call('POST', '/leads', dict(id='research-20', stage='Saved'))[0], 204)

    def test_an_edit_shows_at_once_and_a_broken_file_keeps_the_last_read(self):
        self.research(found(1))
        self.assertIn('research-1', self.feed())
        calls = self.rate.call_count
        self.feed()
        self.assertEqual(self.rate.call_count, calls)
        self.research(found(1), found(2, title='Staff AI Engineer'))
        self.assertIn('research-2', self.today())
        for broken in ('{"jobs": [', '[' * 100000, '{"jobs": "x"}', '7'):
            Path('boardsearch.json').write_text(broken)
            importer.checked.clear()
            self.assertLessEqual({'research-1', 'research-2'}, set(self.feed()), broken[:20])
        os.remove('boardsearch.json')
        self.assertNotIn('research-1', self.feed())

    def test_community_notes_are_newest_first_with_their_age(self):
        note = lambda date, **fields: dict(dict(source='Forum', date=date, title=str(date), insight='Insight', action='Do it', url='https://example.com/n'), **fields)
        self.write('community.json', [note('2024'), note('Mar 2026'), note('someday'), note('Mar 18, 2026'), note('2025-10-01'), note('Mar 20, 2026', url='javascript:x'),
                                      note('Mar 19, 2026'), 7, note('Mar 1, 2026', insight=None), note('May 2021')])
        rows = research.notes(NOW)
        self.assertEqual([(row['title'], row['age']) for row in rows], [
            ('Mar 20, 2026', 'Today'), ('Mar 19, 2026', '1 day old'), ('Mar 18, 2026', '2 days old'), ('Mar 2026', 'This month'), ('2025-10-01', '5 months old'),
            ('2024', '2 years old'), ('May 2021', '4 years old'), ('someday', 'Age unknown')])
        self.assertEqual(rows[0]['url'], '')
        self.assertEqual(len(self.get('/community')['notes']), 8)


if __name__ == '__main__':
    unittest.main()
