import contextlib
import copy
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Event, Thread
from time import sleep
from unittest import mock

import discover
import fixtures
import links
import pipeline
import score
import server


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())


NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)

# every company, person and posting below is invented
TEXT = ('You will build the tool-calling runtime and evaluation harnesses for our LLM agents.\n'
        'Requirements:\n- 6+ years building backend systems in Python\n- Experience shipping LLM agents with tool use')
POSTINGS = [
    dict(id='gh-northwind-4417', postingId='4417', company='Northwind Robotics', title='Senior Agent Engineer',
         url='https://boards.greenhouse.io/northwind/jobs/4417?gh_jid=4417', location='Seattle, WA', cities=['Seattle'],
         pay='$210,000 - $250,000', posted='2026-12-10', description=TEXT, descriptionCut=False, visaText='',
         source='Greenhouse · Northwind Robotics',
         alternates=[dict(id='gh-northwind-4418', url='https://boards.greenhouse.io/northwind/jobs/4418', location='Remote')]),
    dict(id='ashby-olive-1', postingId='a1', company='Olive Labs Inc.', title='Staff  AI Engineer, Evals', url='https://jobs.ashbyhq.com/olive/a1',
         location='Remote', cities=['Remote'], pay='', posted='2026-12-12', description=TEXT + '\nEvals.', source='Ashby · Olive Labs'),
    dict(id='ashby-globex-1', postingId='g1', company='Globex', title='Software Engineer, Platform', url='https://jobs.ashbyhq.com/globex/g1',
         location='Remote', cities=['Remote'], posted='2026-12-12', description='Platform one.', source='Ashby · Globex'),
    dict(id='ashby-globex-2', postingId='g2', company='Globex', title='Software Engineer, Platform', url='https://jobs.ashbyhq.com/globex/g2',
         location='Remote', cities=['Remote'], posted='2026-12-12', description='Platform two.', source='Ashby · Globex'),
    dict(id='wd-initech-R77-1', postingId='R77-1', company='Initech', title='Senior LLM Platform Engineer', url='https://initech.wd1.example.com/R77-1',
         location='Boston, MA', cities=['Boston'], posted='2026-12-11', description='LLM platform.', source='Workday · Initech'),
    dict(id='wd-initech-R77-2', postingId='R77-2', company='Initech', title='Senior LLM Platform Engineer', url='https://initech.wd1.example.com/R77-2',
         location='Seattle, WA', cities=['Seattle'], posted='2026-12-11', description='LLM platform.', source='Workday · Initech'),
]


def lead(id, company, title, url, **fields):
    return dict(dict(id=id, company=company, title=title, url=url, location='', pay='', visa='', notes='', next='', source='Added by hand',
                     stage='Saved', version=1, events=[dict(at='2026-11-01', type='saved', note='')]), **fields)


LEADS = [
    lead('northwind', 'Northwind Robotics', 'Agent Engineer (typed by hand)', 'https://job-boards.greenhouse.io/northwind/jobs/4418',
         pay='$230k', notes='Referral from a friend'),
    lead('olive', 'Olive Labs', 'Staff AI Engineer, Evals', 'https://olive.example.com/careers/staff-ai-engineer-evals'),
    lead('globex', 'Globex', 'Software Engineer, Platform', 'https://globex.example.com/careers'),
    lead('initech', 'Initech', 'Senior LLM Platform Engineer', 'https://initech.example.com/careers'),
    lead('hooli', 'Hooli', 'Staff Engineer', 'https://hooli.example.com/1'),
]


def quiet(call, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return call(*args)


class Store(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.folder = tempfile.TemporaryDirectory()
        os.chdir(self.folder.name)
        Path('sponsors.json').write_text('[]')
        self.write(POSTINGS, LEADS)

    def tearDown(self):
        os.chdir(self.cwd)
        self.folder.cleanup()

    def write(self, jobs, leads=None):
        discover.save(dict(checked=NOW.isoformat(), jobs=jobs, sources=[]))
        if leads is not None:
            pipeline.save(copy.deepcopy(leads))

    def run_links(self, jobs=POSTINGS):
        return {row['id']: row for row in quiet(links.run, copy.deepcopy(jobs))}

    def leads(self):
        return {lead['id']: lead for lead in pipeline.load()}


class Link(Store):
    def test_by_url_copy_across_greenhouse_hosts(self):
        report = self.run_links()
        found = self.leads()['northwind']
        self.assertEqual((report['northwind']['result'], found['link']['id'], found['link']['url']),
                         ('linked by url', 'gh-northwind-4417', POSTINGS[0]['url']))
        self.assertEqual((found['description'], found['posted'], found['cities'], found['postingId']), (TEXT, '2026-12-10', ['Seattle'], '4417'))

    def test_never_overwrites_what_the_owner_typed(self):
        self.run_links()
        found = self.leads()['northwind']
        before = LEADS[0]
        self.assertEqual({name: found[name] for name in ('title', 'url', 'pay', 'notes', 'events')},
                         {name: before[name] for name in ('title', 'url', 'pay', 'notes', 'events')})
        self.assertEqual(found['location'], 'Seattle, WA')
        self.assertNotIn('pay', found['link']['filled'])
        self.assertEqual(found['version'], 2)

    def test_by_exact_company_and_title(self):
        report = self.run_links()
        self.assertEqual((report['olive']['result'], self.leads()['olive']['link']['id']), ('linked by title', 'ashby-olive-1'))

    def test_two_postings_with_one_title_are_not_guessed(self):
        report = self.run_links()
        self.assertEqual(report['globex']['result'], '2 live postings share this title')
        self.assertEqual(self.leads()['globex'], LEADS[2])
        self.assertEqual(report['hooli']['result'], 'no live posting with this URL or title')
        self.assertEqual(self.leads()['hooli'], LEADS[4])

    def test_one_requisition_in_two_locations_links(self):
        report = self.run_links()
        self.assertEqual((report['initech']['result'], self.leads()['initech']['link']['id']), ('linked by title', 'wd-initech-R77-1'))

    def test_a_requisition_named_on_the_lead_picks_its_posting(self):
        self.write(POSTINGS, [lead('globex', 'Globex', 'Software Engineer, Platform', 'https://globex.example.com/careers', postingId='g2')])
        self.assertEqual(self.run_links()['globex']['result'], 'linked by title')
        self.assertEqual(self.leads()['globex']['link']['id'], 'ashby-globex-2')

    def test_a_linked_lead_is_left_alone_and_a_rerun_changes_nothing(self):
        self.run_links()
        once = pipeline.load()
        report = self.run_links()
        self.assertEqual(pipeline.load(), once)
        self.assertEqual(report['northwind'], dict(report['northwind'], result='linked, posting live', filled=[]))
        moved = [dict(posting, url=posting['url'] + '-moved', title='Renamed') for posting in POSTINGS]
        self.run_links(moved)
        self.assertEqual(self.leads()['olive']['link']['id'], 'ashby-olive-1')

    def test_a_posting_saved_as_its_own_lead_is_not_linked_again(self):
        self.write(POSTINGS, [dict(POSTINGS[1], stage='Saved', version=1, events=[]), LEADS[1]])
        self.assertEqual(self.run_links()['olive']['result'], 'posting ashby-olive-1 is already saved')
        self.assertNotIn('link', self.leads()['olive'])

    def test_the_snapshot_survives_the_posting_closing(self):
        self.run_links()
        closed = [dict(posting, stale=True) for posting in POSTINGS]
        report = self.run_links(closed)
        found = self.leads()['northwind']
        self.assertEqual((report['northwind']['result'], found['link']['id'], found['description']), ('linked, posting closed', 'gh-northwind-4417', TEXT))
        self.assertEqual(self.run_links([])['northwind']['result'], 'linked, posting closed')
        rated = links.scored(self.leads().values(), closed, NOW.date())
        self.assertFalse(next(lead for lead in rated if lead['id'] == 'northwind')['link']['live'])

    def test_no_title_link_when_the_scanned_board_lost_the_posting(self):
        mine = lead('team', 'Northwind Robotics', 'Senior Agent Engineer', 'https://job-boards.greenhouse.io/northwind/jobs/9001')
        stale = dict(POSTINGS[0], id='gh-northwind-9001', postingId='9001', url='https://boards.greenhouse.io/northwind/jobs/9001',
                     alternates=[], stale=True)
        report = links.link([mine], [stale, POSTINGS[0]])
        self.assertEqual((report[0]['result'], 'link' in mine), ('its posting is not live on a board the scanner reads', False))

    def test_no_title_link_when_an_ashby_posting_is_gone(self):
        mine = lead('gone', 'Olive Labs', 'Staff AI Engineer, Evals', 'https://jobs.ashbyhq.com/olive/retired-77')
        report = links.link([mine], POSTINGS)
        self.assertEqual((report[0]['result'], 'link' in mine), ('its posting is not live on a board the scanner reads', False))

    def test_no_title_link_across_markets(self):
        london = dict(POSTINGS[1], location='London, UK', cities=[])
        mine = lead('olive', 'Olive Labs', 'Staff AI Engineer, Evals', 'https://olive.example.com/careers/1', location='New York, NY')
        self.assertEqual(links.link([mine], [london])[0]['result'], 'no live posting with this URL or title')
        self.assertNotIn('link', mine)
        self.assertEqual(links.link([dict(mine, location='Remote US or New York')], [dict(london, location='Remote', cities=['Remote'])])[0]['result'],
                         'linked by title')

    def test_copied_fields_follow_the_posting_until_the_owner_edits_them(self):
        self.run_links()
        changed = [dict(POSTINGS[0], description=TEXT + '\nNew line.', posted='2026-12-14'), *POSTINGS[1:]]
        self.assertEqual(self.run_links(changed)['northwind']['filled'], ['description', 'posted'])
        leads = pipeline.load()
        found = next(lead for lead in leads if lead['id'] == 'northwind')
        pipeline.edited(found, dict(posted='2026-12-01', location='Seattle, WA', link=dict(id='x')), NOW)
        self.assertEqual(found['link']['id'], 'gh-northwind-4417')
        found['posted'] = '2026-12-01'
        pipeline.save(leads)
        self.run_links([dict(changed[0], posted='2026-12-15'), *POSTINGS[1:]])
        self.assertEqual(self.leads()['northwind']['posted'], '2026-12-01')
        self.assertNotIn('posted', self.leads()['northwind']['link']['filled'])


class Feed(Store):
    def setUp(self):
        super().setUp()
        self.run_links()
        self.jobs = copy.deepcopy(POSTINGS)

    def test_linked_postings_carry_the_stage_and_leave_today(self):
        leads = list(self.leads().values())
        rows = {row['id']: row for row in score.rows(score.feed(self.jobs, {}, leads, NOW), {}, leads)}
        self.assertEqual((rows['ashby-olive-1']['status'], rows['gh-northwind-4417']['status']), ('Saved', 'Saved'))
        self.assertIsNone(rows['ashby-globex-1']['status'])
        linked = {'ashby-olive-1', 'gh-northwind-4417', 'wd-initech-R77-1'}
        self.assertLessEqual(linked, {job['id'] for job in score.today(copy.deepcopy(POSTINGS), {}, [], NOW)['jobs']})
        self.assertFalse(linked & {job['id'] for job in score.today(copy.deepcopy(POSTINGS), {}, leads, NOW)['jobs']})

    def test_a_lead_says_whether_its_posting_is_live(self):
        own = [dict(POSTINGS[2]), lead('hand', 'Contoso', 'Engineer', 'https://contoso.example.com/1'), lead('bare', 'Contoso', 'Engineer', '')]
        self.assertEqual([row['posting'] for row in links.scored(own, self.jobs, NOW.date())], ['live', 'unchecked', None])
        gone = [dict(job, stale=True) for job in self.jobs]
        self.assertEqual(links.scored([dict(POSTINGS[2])], gone, NOW.date())[0]['posting'], 'closed')

    def test_a_linked_lead_scores_as_its_posting(self):
        leads = links.scored(list(self.leads().values()), self.jobs, NOW.date())
        rows = {row['id']: row['score'] for row in score.rows(score.feed(copy.deepcopy(POSTINGS), {}, leads, NOW), {}, leads)}
        found = {lead['id']: lead for lead in leads}
        self.assertEqual(found['olive']['score'], rows['ashby-olive-1'])
        self.assertEqual(found['northwind']['score'], rows['gh-northwind-4417'])
        self.assertTrue(found['olive']['link']['live'])
        self.assertEqual(found['hooli']['score'], score.score(LEADS[4], NOW.date())[0])


class Http(Store):
    def setUp(self):
        super().setUp()
        self.run_links()
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, url, body=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port)
        connection.request(method, url, body and json.dumps(body), {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741',
                                                                    'Content-Type': 'application/json'})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, json.loads(content) if content and response.headers['Content-Type'] == 'application/json' else None

    def test_leads_show_the_link_and_unlink_drops_what_it_added(self):
        found = {lead['id']: lead for lead in self.call('GET', '/leads')[1]}
        self.assertEqual({key: found['olive']['link'][key] for key in ('by', 'live')}, dict(by='title', live=True))
        version = found['olive']['version']
        self.assertEqual(self.call('POST', '/leads/olive/unlink', dict(version=version - 1))[0], 409)
        status, body = quiet(self.call, 'POST', '/leads/olive/unlink', dict(version=version))
        self.assertEqual((status, body['unlinked'], body['version']), (200, ['ashby-olive-1'], version + 1))
        self.assertEqual({key: body.get(key) for key in ('description', 'posted', 'link', 'notes', 'url')},
                         dict(description=None, posted=None, link=None, notes='', url=LEADS[1]['url']))
        self.assertEqual(self.call('POST', '/leads/olive/unlink', dict(version=version + 1))[0], 409)
        sibling = dict(POSTINGS[1], id='ashby-olive-2', postingId='a2', url='https://jobs.ashbyhq.com/olive/a2')
        self.assertEqual(self.run_links([*POSTINGS, sibling])['olive']['result'], 'unlinked by the owner')
        self.write([*POSTINGS[2:], sibling])
        status, body = quiet(self.call, 'POST', '/leads/olive/link', dict(version=version + 1))
        self.assertEqual((status, body['link']['id'], body.get('unlinked'), body['description']), (200, 'ashby-olive-2', None, sibling['description']))
        self.write(POSTINGS[2:])
        quiet(self.call, 'POST', '/leads/olive/unlink', dict(version=body['version']))
        self.assertEqual(self.call('POST', '/leads/olive/link', dict(version=body['version'] + 1)),
                         (404, dict(error='no live posting with this URL or title')))

    def test_a_field_the_owner_clears_stays_cleared(self):
        found = self.leads()['northwind']
        self.assertEqual(found['location'], 'Seattle, WA')
        self.assertEqual(quiet(self.call, 'POST', '/leads', dict(id='northwind', version=found['version'], location=''))[0], 204)
        self.run_links([dict(POSTINGS[0], description=TEXT + ' Updated.'), *POSTINGS[1:]])
        found = self.leads()['northwind']
        self.assertEqual((found['location'], found['edits'], found['description']), ('', ['location'], TEXT + ' Updated.'))
        self.assertNotIn('location', found['link']['filled'])

    def test_a_link_step_never_loses_an_owner_save(self):
        load, started = pipeline.load, Event()

        def slow():
            leads = load()
            started.set()
            sleep(0.5)
            return leads
        self.write(POSTINGS, LEADS)
        with mock.patch.object(pipeline, 'load', slow):
            step = Thread(target=quiet, args=(links.run, copy.deepcopy(POSTINGS)))
            step.start()
            started.wait()
            status, _ = quiet(self.call, 'POST', '/leads', dict(id='hooli', version=1, notes='Synthetic note'))
            step.join()
        found = self.leads()
        self.assertEqual((status, found['hooli']['notes'], found['hooli']['version']), (204, 'Synthetic note', 2))
        self.assertEqual(found['olive']['link']['id'], 'ashby-olive-1')

    def test_the_owner_cannot_write_the_link(self):
        found = self.leads()['olive']
        status, _ = quiet(self.call, 'POST', '/leads', dict(id='olive', version=found['version'], link=dict(id='ashby-globex-1'), unlinked=['x']))
        self.assertEqual(status, 204)
        self.assertEqual((self.leads()['olive']['link']['id'], self.leads()['olive'].get('unlinked')), ('ashby-olive-1', None))

    def test_tailoring_reads_the_linked_text(self):
        self.assertEqual(server.stored('olive')['description'], POSTINGS[1]['description'])


if __name__ == '__main__':
    unittest.main()
