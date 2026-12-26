import io
import json
import shutil
import unittest
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import urlsplit

import canned
import careers
import db
import discover
import fixtures
import outbound
import paths
import pipeline
import server
import sources
import test_integrity
from test_careers import Site, facets, failure
from test_discover import agents


def greenhouse(*ids, name='acme'):
    return dict(jobs=[dict(id=n, title='Senior AI Engineer', location=dict(name='Boston, MA' if n < 90 else 'Oslo'),
                           content=f'{agents} Team {n}. ' + f'Our group {n} builds this. ' * 10 * n,
                           absolute_url=f'https://job-boards.greenhouse.io/{name}/jobs/{n}') for n in ids])


ashby = dict(jobs=[dict(id='a-1', title='Senior AI Engineer', location='Boston, MA', jobUrl='https://jobs.ashbyhq.com/hooli/a-1', descriptionPlain=agents)])
lever = [dict(id='l-1', text='Senior AI Engineer', categories=dict(location='Boston, MA'), hostedUrl='https://jobs.lever.co/hooli/l-1', descriptionPlain=agents)]
smart = dict(id='s1', name='Senior AI Engineer', location=dict(fullLocation='Boston, MA'), company=dict(name='Hooli', identifier='hooli'))
workable = dict(name='Hooli', jobs=[dict(shortcode='W1', title='Senior AI Engineer', locations=[dict(city='Boston', region='MA')], url='https://apply.workable.com/j/W1')])


class Case(test_integrity.Http):
    """The app with one shipped board, Acme on Greenhouse. `answers` holds what an address returns; anything else is a 404."""
    base = [dict(platform='Greenhouse', slug='acme', name='Acme')]

    def setUp(self):
        super().setUp()
        self.enterContext(fixtures.profile())
        shutil.copytree(paths.defaults, 'defaults')
        self.enterContext(mock.patch.object(paths, 'defaults', Path.cwd() / 'defaults'))
        (paths.defaults / 'sources.json').write_text(json.dumps(self.base))
        self.enterContext(mock.patch.object(discover, 'offers', {}))
        self.enterContext(mock.patch('community_boards.sources', return_value=[]))
        self.enterContext(mock.patch('setup.needed', return_value=False))
        self.enterContext(mock.patch.object(server.judge, 'start'))
        self.enterContext(mock.patch.object(outbound, 'resolve', lambda host, port: ['10.0.0.8' if host.endswith('.internal') else '93.184.216.34']))
        self.gates, self.asked, self.pages = {}, [], {}
        self.answers = {'boards-api.greenhouse.io/v1/boards/acme/jobs': greenhouse(1, 2)}
        self.enterContext(mock.patch.object(discover, 'urlopen', side_effect=self.answer))
        self.enterContext(mock.patch.object(outbound, 'get', side_effect=self.page))

    def tearDown(self):
        for gate in self.gates.values():
            gate.set()
        self.until(lambda: not server.scan_lock.locked())
        super().tearDown()

    def answer(self, request, timeout):
        parts = urlsplit(request.full_url)
        name = parts.netloc + parts.path
        self.asked.append(name)
        if name in self.gates:
            self.gates[name].wait(20)
        if name not in self.answers:
            raise HTTPError(request.full_url, 404, 'Not Found', {}, None)
        return io.BytesIO(json.dumps(self.answers[name]).encode())

    def page(self, url, **_):
        outbound.target(url)
        found = self.pages.get(url)
        if isinstance(found, Exception):
            raise found
        return found if isinstance(found, outbound.Response) else outbound.Response(200 if found else 404, url, {}, (found or '').encode())

    def idle(self):
        end = monotonic() + 20
        while server.scan_lock.locked() or discover.unread():
            self.assertLess(monotonic(), end)
            sleep(0.01)

    def until(self, holds):
        end = monotonic() + 20
        while not holds():
            self.assertLess(monotonic(), end)
            sleep(0.01)

    def scan(self):
        self.until(server.start_scan)
        self.idle()

    def post(self, action, **item):
        status, body = self.call('POST', f'/sources/{action}', item)
        return status, body if status == 200 else json.loads(body)

    def add(self, url):
        status, body = self.post('find', url=url)
        self.assertEqual(status, 200, body)
        status, rows = self.post('add', key=body['found']['key'], name=body['found']['name'])
        self.assertEqual(status, 200, rows)
        return body['found']

    def initech(self, *ids):
        self.answers |= {'boards-api.greenhouse.io/v1/boards/initech': dict(name='Initech'),
                         'boards-api.greenhouse.io/v1/boards/initech/jobs': greenhouse(*ids, name='initech')}
        return 'https://boards.greenhouse.io/initech'

    def roles(self):
        status, feed = self.call('GET', '/feed')
        self.assertEqual(status, 200)
        return sorted(row['id'] for row in feed['jobs'])

    def new(self):
        feed = discover.load()
        return sorted(row['id'] for row in feed['jobs'] if row['firstSeen'] > feed['first'])

    def row(self, key):
        return next((row for row in self.call('GET', '/sources')[1]['boards'] if row['key'] == key), None)


class Links(unittest.TestCase):
    def test_every_kind_of_link_names_its_board(self):
        for url, board in {
            'https://boards.greenhouse.io/initech': ('Greenhouse', 'initech'),
            'https://job-boards.greenhouse.io/initech/jobs/412?gh_src=x': ('Greenhouse', 'initech'),
            'https://boards.greenhouse.io/embed/job_board/js?for=initech': ('Greenhouse', 'initech'),
            'https://boards.greenhouse.io/embed/job_app?token=4&for=initech': ('Greenhouse', 'initech'),
            'https://jobs.ashbyhq.com/Merge%20Labs/1b2c': ('Ashby', 'Merge%20Labs'),
            'https://jobs.ashbyhq.com/magic.dev': ('Ashby', 'magic.dev'),
            'https://jobs.lever.co/hooli/9d-1/apply': ('Lever', 'hooli'),
            'https://jobs.smartrecruiters.com/Hooli/74-engineer': ('SmartRecruiters', 'Hooli'),
            'https://careers.smartrecruiters.com/Hooli': ('SmartRecruiters', 'Hooli'),
            'https://apply.workable.com/hooli/j/AB12/': ('Workable', 'hooli'),
            'https://hooli.workable.com': ('Workable', 'hooli'),
            'https://hooli.wd5.myworkdayjobs.com/en-US/Careers/job/Boston/Engineer_R1': ('Workday', 'hooli.wd5/Careers'),
            'https://HOOLI.wd5.myworkdayjobs.com/Careers': ('Workday', 'hooli.wd5/Careers'),
        }.items():
            self.assertEqual(sources.locate(url), board, url)

    def test_other_links_name_none(self):
        for url in ('https://hooli.com/careers', 'https://boards.greenhouse.io/', 'https://apply.workable.com/j/AB12', 'https://www.workable.com/',
                    'https://boards.greenhouse.io@10.0.0.8/initech', 'https://boards.greenhouse.io.evil.example/initech', 'https://evil.example/boards.greenhouse.io/initech',
                    'https://jobs.lever.co/..%2f..%2fadmin', 'https://jobs.lever.co/%7Bx%7D', 'https://[bad'):
            self.assertIsNone(sources.locate(url), url)


class Find(Case):
    def found(self, url):
        status, body = self.post('find', url=url)
        self.assertEqual(status, 200, body)
        found = body['found']
        return found['platform'], found['name'], found['total'], found.get('matches')

    def refused(self, url):
        status, body = self.post('find', url=url)
        self.assertEqual(status, 422)
        return body['error']

    def test_each_system_shows_its_name_postings_and_matches(self):
        self.initech(1, 2, 90)
        self.assertEqual(self.found('boards.greenhouse.io/initech/jobs/1'), ('Greenhouse', 'Initech', 3, 2))
        self.answers |= {
            'api.ashbyhq.com/posting-api/job-board/hooli': ashby, 'api.lever.co/v0/postings/hooli': lever,
            'api.smartrecruiters.com/v1/companies/hooli/postings': dict(totalFound=1, content=[smart]),
            'api.smartrecruiters.com/v1/companies/hooli/postings/s1': smart, 'apply.workable.com/api/v1/widget/accounts/hooli': workable}
        self.pages = {'https://jobs.ashbyhq.com/hooli': '<title>Hooli Jobs</title>', 'https://jobs.lever.co/hooli': '<title>Hooli &amp; Co</title>'}
        self.assertEqual(self.found('https://jobs.ashbyhq.com/hooli'), ('Ashby', 'Hooli', 1, 1))
        self.assertEqual(self.found('https://jobs.lever.co/hooli/l-1'), ('Lever', 'Hooli & Co', 1, 1))
        self.assertEqual(self.found('https://jobs.smartrecruiters.com/hooli/s1'), ('SmartRecruiters', 'Hooli', 1, 1))
        self.assertEqual(self.found('https://apply.workable.com/hooli/'), ('Workable', 'Hooli', 1, 1))
        self.pages = {}
        self.assertEqual(self.found('https://jobs.lever.co/hooli')[1], 'Hooli')
        self.assertIsNone(db.document('sources'))

    def test_the_employers_own_page_leads_to_its_board(self):
        self.initech(1)
        for page in ('<script src="https://boards.greenhouse.io/embed/job_board/js?a=1&amp;for=initech"></script>',
                     '<a href="//job-boards.greenhouse.io/initech/jobs/1">', r'{"url":"https:\/\/boards.greenhouse.io\/initech\/jobs\/1"}',
                     '<a href="https://jobs.lever.co/gone">' + '<a href="https://boards.greenhouse.io/initech">'):
            self.pages = {'https://initech.example/careers': page}
            self.assertEqual(self.found('initech.example/careers')[:2], ('Greenhouse', 'Initech'), page)
        self.pages = {'https://initech.example/go': outbound.Response(200, 'https://boards.greenhouse.io/initech', {}, b'')}
        self.assertEqual(self.found('https://initech.example/go')[1], 'Initech')

    def test_a_page_that_leads_nowhere_says_so(self):
        self.pages = {'https://initech.example/': 'About us', 'https://slow.example/': TimeoutError('slow'), 'https://big.example/': outbound.TooLarge('big')}
        self.assertIn('No job board', self.refused('https://initech.example/'))
        self.assertIn('error 404', self.refused('https://initech.example/none'))
        self.assertIn('slow.example couldn’t be read', self.refused('https://slow.example/'))
        self.assertIn('big.example couldn’t be read', self.refused('https://big.example/'))

    def test_private_addresses_and_other_schemes_are_refused(self):
        for url in ('http://wiki.internal/careers', 'http://metadata.internal', 'ftp://initech.example/x', 'file://initech.example/etc/passwd'):
            self.assertIn('public website', self.refused(url), url)
        self.assertEqual(self.asked, [])

    def test_links_that_are_no_board_are_refused(self):
        self.assertIn('no Greenhouse board', self.refused('https://boards.greenhouse.io/nobody'))
        self.answers['api.smartrecruiters.com/v1/companies/nobody/postings'] = dict(totalFound=0, content=[])
        self.assertIn('no US postings', self.refused('https://jobs.smartrecruiters.com/nobody'))
        for url in ('', '   ', 'initech', 'https://' + 'x' * 2001, 7, None, 'https://[bad'):
            self.assertIn('Paste a link', self.refused(url), url)

    def test_sites_that_forbid_reading_are_never_opened(self):
        for url, name in {'https://www.linkedin.com/company/initech/jobs': 'LinkedIn', 'indeed.com/cmp/initech': 'Indeed', 'https://uk.indeed.com/x': 'Indeed',
                          'https://www.glassdoor.co.uk/x': 'Glassdoor'}.items():
            self.assertIn(name + ' doesn’t let apps read it', self.refused(url))
        outbound.get.assert_not_called()
        self.pages = {'https://initech.example/jobs': outbound.Response(200, 'https://www.linkedin.com/company/initech', {}, b'boards.greenhouse.io/initech')}
        self.assertIn('LinkedIn', self.refused('https://initech.example/jobs'))

    def test_a_board_on_the_list_is_not_asked(self):
        status, body = self.post('find', url='https://boards.greenhouse.io/ACME/jobs/1')
        self.assertEqual((status, body['listed']['name'], body['listed']['on'], self.asked), (200, 'Acme', True, []))

    def test_an_answer_too_large_is_a_failure(self):
        self.initech(1)
        with mock.patch.dict(discover.most, bytes=100):
            self.assertIn('didn’t answer', self.refused('https://boards.greenhouse.io/initech'))


class Workday(Case):
    row = dict(title='Senior AI Agent Engineer', externalPath='/job/Boston/Engineer_R1')

    def setUp(self):
        super().setUp()
        self.site = Site(**{
            '/wday/cxs/hooli/Careers/jobs': lambda body: dict(total=1 if body['searchText'] else 812, facets=facets, jobPostings=[self.row] if body['searchText'] else []),
            '/wday/cxs/hooli/Careers/job/Boston/Engineer_R1': dict(jobPostingInfo=dict(
                title=self.row['title'], location='Boston, MA', externalUrl='https://hooli.wd5.myworkdayjobs.com/Careers/job/R1', jobDescription=agents, startDate='2026-12-01'))})
        self.now = [1000.0]
        self.enterContext(mock.patch.multiple(careers, hosts={}, clock=lambda: self.now[0], sleep=lambda seconds: self.now.__setitem__(0, self.now[0] + seconds),
                                              urlopen=self.site))

    def test_it_is_counted_in_two_requests_and_read_once_added(self):
        self.scan()
        found = self.add('https://hooli.wd5.myworkdayjobs.com/en-US/Careers')
        self.idle()
        self.assertEqual((found['total'], 'matches' in found), (812, False))
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'wd-hooli-R1'])
        # robots.txt and the unfiltered request are not repeated
        self.assertEqual(len(self.site.paths('/robots.txt')), 1)
        self.assertEqual(sum(body.get('searchText') == '' for _, body in self.site.calls), 1)

    def test_a_site_that_refuses_is_left_alone(self):
        self.site.routes['/robots.txt'] = failure(403)
        for _ in range(2):
            status, body = self.post('find', url='https://hooli.wd5.myworkdayjobs.com/Careers')
            self.assertEqual((status, 'refused to answer' in body['error']), (422, True))
        self.assertEqual(len(self.site.calls), 1)

    def test_a_site_whose_robots_file_forbids_reading_is_not_read(self):
        self.site.routes['/robots.txt'] = 'User-agent: *\nDisallow: /'
        status, body = self.post('find', url='https://hooli.wd5.myworkdayjobs.com/Careers')
        self.assertEqual((status, 'doesn’t allow' in body['error'], len(self.site.calls)), (422, True, 1))

    def test_an_added_site_is_searched_by_the_persons_own_families(self):
        with fixtures.profile() as current:
            core = [family['name'] for family in current()['roles']['families'] if family['tier'] == 'core'][:2]
            source = dict(platform='Workday', slug='hooli.wd5/Careers', name='Hooli')
            self.assertEqual(careers.limits_for(dict(source, added=True))['queries'], core)
            self.assertEqual(careers.limits_for(source)['queries'], careers.limits['Workday']['queries'])


class Changes(Case):
    def test_an_added_board_is_read_at_once_without_a_scan(self):
        self.scan()
        checked, asked = db.document('feed')['checked'], len(self.asked)
        self.add(self.initech(1, 3))
        self.idle()
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'gh-initech-1', 'gh-initech-3'])
        # looked up once, and neither it nor another board again
        self.assertEqual(self.asked[asked:], ['boards-api.greenhouse.io/v1/boards/initech', 'boards-api.greenhouse.io/v1/boards/initech/jobs'])
        self.assertEqual(db.document('feed')['checked'], checked)
        self.assertEqual(self.new(), [])
        self.initech(1, 3, 4)
        self.scan()
        self.assertEqual(self.new(), ['gh-initech-4'])
        self.initech(1, 3)
        row = self.row('gh-initech-')
        self.assertEqual((row['added'], row['on'], row['ok'], row['total']), (True, True, True, 3))
        self.assertIn('Initech', [source['name'] for source in discover.listed()])
        self.scan()
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'gh-initech-1', 'gh-initech-3'])

    def test_it_can_be_added_under_another_name(self):
        self.scan()
        found = self.post('find', url=self.initech(1))[1]['found']
        self.post('add', key=found['key'], name='  Initech   Labs ')
        self.idle()
        row = next(job for job in discover.load()['jobs'] if job['id'] == 'gh-initech-1')
        self.assertEqual((row['company'], row['source']), ('Initech Labs', 'Greenhouse · Initech Labs'))

    def test_what_cannot_be_added(self):
        url = self.initech(1)
        self.assertEqual(self.post('add', key='gh-initech-', name='Initech')[0], 422)
        self.post('find', url=url)
        self.assertEqual(self.post('add', key='gh-initech-', name=' ')[0], 422)
        with mock.patch.dict(sources.limits, added=0):
            self.assertIn('the most', self.post('add', key='gh-initech-', name='Initech')[1]['error'])
        self.assertEqual(self.post('add', key='gh-initech-', name='Initech')[0], 200)
        self.assertIn('already', self.post('add', key='gh-initech-', name='Initech')[1]['error'])
        for action, item in (('set', dict(key='gh-nobody-', on=False)), ('set', dict(key='gh-acme-', on='no')), ('set', dict(key=['x'], on=True)),
                             ('remove', dict(key='gh-acme-')), ('remove', {})):
            self.assertEqual(self.call('POST', f'/sources/{action}', item)[0], 422, item)

    def test_off_hides_the_roles_and_on_brings_them_back_as_old(self):
        self.scan()
        with db.transaction():
            db.connect().execute("UPDATE openings SET firstSeen = '2026-12-01T10:00:00+00:00'")
        before = {row['id']: row['firstSeen'] for row in discover.load()['jobs']}
        self.assertEqual(self.post('set', key='gh-acme-', on=False)[0], 200)
        self.assertEqual((self.roles(), self.call('GET', '/today')[1]['jobs']), ([], []))
        self.assertEqual((self.row('gh-acme-')['on'], self.call('GET', '/feed')[1]['sources']), (False, []))
        asked = len(self.asked)
        self.scan()
        self.assertEqual((len(self.asked), self.roles()), (asked, []))
        self.answers['boards-api.greenhouse.io/v1/boards/acme/jobs'] = greenhouse(2, 3)
        self.post('set', key='gh-acme-', on=True)
        self.idle()
        jobs = {row['id']: row for row in discover.load()['jobs']}
        self.assertEqual({name: jobs[name]['firstSeen'] for name in before}, before)
        self.assertEqual((jobs['gh-acme-1']['stale'], self.roles()), (True, ['gh-acme-2', 'gh-acme-3']))
        self.assertEqual(self.new(), [])

    def test_saved_roles_applications_and_decisions_stay(self):
        self.scan()
        job = next(row for row in discover.load()['jobs'] if row['id'] == 'gh-acme-1')
        self.assertEqual(self.call('POST', '/leads', dict(id=job['id'], company='Acme', title=job['title'], url=job['url'], stage='Saved'))[0], 204)
        self.apply('gh-acme-1', requestId='r1')
        self.call('POST', '/decision', dict(key='kept', action='pass'))
        kept = pipeline.load(), db.keyed('decisions')
        self.post('set', key='gh-acme-', on=False)
        self.scan()
        self.assertEqual((pipeline.load(), db.keyed('decisions')), kept)
        lead = next(row for row in self.call('GET', '/leads')[1] if row['id'] == 'gh-acme-1')
        self.assertEqual(lead['posting'], 'unchecked')

    def test_a_removed_board_leaves_the_list_and_the_feed(self):
        self.scan()
        url = self.initech(1)
        self.add(url)
        self.idle()
        self.assertEqual(self.post('remove', key='gh-initech-')[0], 200)
        self.assertEqual((self.row('gh-initech-'), self.roles()), (None, ['gh-acme-1', 'gh-acme-2']))
        self.scan()
        self.assertEqual(sorted(row['id'] for row in discover.load()['jobs']), ['gh-acme-1', 'gh-acme-2'])
        self.add(url)
        self.idle()
        self.assertIn('gh-initech-1', self.roles())

    def test_boards_whose_names_begin_alike_keep_their_own_roles(self):
        self.answers |= {'boards-api.greenhouse.io/v1/boards/acme-labs/jobs': greenhouse(7, name='acme-labs')}
        self.scan()
        self.add('https://boards.greenhouse.io/acme-labs')
        self.idle()
        self.post('set', key='gh-acme-', on=False)
        self.assertEqual(self.roles(), ['gh-acme-labs-7'])
        self.post('set', key='gh-acme-', on=True)
        self.scan()
        self.assertEqual({row['id'] for row in discover.load()['jobs'] if row.get('stale')}, set())

    def test_a_failed_board_says_so(self):
        self.answers.clear()
        self.scan()
        row = self.row('gh-acme-')
        self.assertEqual((row['ok'], '404' in row['result']), (False, True))

    def test_every_reader_of_the_list_follows(self):
        import companies
        import claims
        import editor
        self.scan()
        url = self.initech(1)
        self.add(url)
        self.idle()
        self.assertEqual(next(row['boardUrl'] for row in companies.get() if row['name'] == 'Initech'), 'https://job-boards.greenhouse.io/initech')
        with mock.patch.object(claims, 'employers', []):
            doc = fixtures.load('original.json')
            line = next((at, kind, text) for at, kind, text in editor.lines(doc) if kind == 'summary')
            found = editor.review(doc, [canned.change('rewrite', line[0], 'Built search at Initech.')], 'shorten the summary')
        self.assertIn('Initech', json.dumps(found, default=str))


class Running(Case):
    """Changes made while a scan runs."""
    gate = 'boards-api.greenhouse.io/v1/boards/acme/jobs'

    def begin(self):
        self.gates[self.gate] = Event()
        self.assertTrue(server.start_scan())
        self.until(lambda: self.gate in self.asked)

    def end(self):
        self.gates[self.gate].set()
        self.idle()

    def test_an_added_board_joins_the_scan_and_shows_before_it_ends(self):
        self.scan()
        self.asked.clear()
        self.begin()
        self.add(self.initech(1))
        self.assertFalse(server.start_scan())
        self.until(lambda: 'gh-initech-1' in self.roles())
        self.assertTrue(server.scan_lock.locked())
        self.end()
        self.assertEqual((self.roles(), self.new()), (['gh-acme-1', 'gh-acme-2', 'gh-initech-1'], []))
        self.assertEqual(self.asked.count('boards-api.greenhouse.io/v1/boards/initech/jobs'), 1)

    def test_an_added_board_joins_the_first_scan_and_nothing_is_new(self):
        with mock.patch.multiple(discover, soon=0, step=0):
            self.begin()
            self.add(self.initech(1))
            self.until(lambda: 'gh-initech-1' in self.roles())
            self.assertIsNone(db.document('feed')['checked'])
            self.end()
        feed = discover.load()
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'gh-initech-1'])
        self.assertTrue(all(row['firstSeen'] <= feed['first'] for row in feed['jobs']))

    def test_a_board_turned_off_or_removed_stays_out(self):
        self.scan()
        self.add(self.initech(1))
        self.idle()
        seen = {row['id']: row['firstSeen'] for row in discover.load()['jobs']}
        self.asked.clear()
        self.begin()
        self.post('set', key='gh-acme-', on=False)
        self.post('remove', key='gh-initech-')
        self.assertEqual(self.roles(), [])
        self.end()
        self.assertEqual(self.roles(), [])
        self.scan()
        self.post('set', key='gh-acme-', on=True)
        self.idle()
        self.assertEqual({row['id']: row['firstSeen'] for row in discover.load()['jobs']}, {name: at for name, at in seen.items() if 'acme' in name})

    def test_a_board_added_as_the_scan_ends_is_read_after_it(self):
        self.scan()
        save, url = discover.save, self.initech(1)

        def late(feed):
            if not discover.listed()[1:]:
                self.post('find', url=url)
                self.post('add', key='gh-initech-', name='Initech')
            save(feed)

        with mock.patch.object(discover, 'save', late):
            server.start_scan()
            self.until(lambda: discover.listed()[1:])
            self.idle()
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'gh-initech-1'])

    def test_a_read_under_a_profile_the_feed_does_not_have_is_left_out(self):
        self.scan()
        feed = discover.load()
        discover.save(dict(feed, draft='other'))
        discover.join(discover.keeps(), *discover.scan(self.base[0] | dict(slug='nobody')), {})
        self.assertEqual(discover.load()['sources'], feed['sources'])

    def test_scans_never_overlap(self):
        self.scan()
        most, at_once, refresh, catch_up = [], [], discover.refresh, discover.catch_up

        def counted(run):
            def call():
                at_once.append(1)
                most.append(len(at_once))
                sleep(0.02)
                try:
                    return run()
                finally:
                    at_once.pop()
            return call

        with mock.patch.object(server, 'refresh', counted(refresh)), mock.patch.object(discover, 'catch_up', counted(catch_up)):
            threads = [Thread(target=self.post, args=('set',), kwargs=dict(key='gh-acme-', on=bool(n % 2))) for n in range(8)]
            threads += [Thread(target=server.start_scan) for _ in range(4)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.idle()
        self.assertEqual(max(most), 1)


class OwnList(Case):
    """A sources.json in the data folder stays the base."""
    def setUp(self):
        super().setUp()
        Path('sources.json').write_text(json.dumps([dict(platform='Greenhouse', slug='umbrella', name='Umbrella')]))
        self.answers['boards-api.greenhouse.io/v1/boards/umbrella/jobs'] = greenhouse(5, name='umbrella')

    def test_it_replaces_the_shipped_list_and_takes_changes(self):
        self.scan()
        self.assertEqual(self.roles(), ['gh-umbrella-5'])
        before = Path('sources.json').read_bytes()
        self.add(self.initech(1))
        self.add('https://boards.greenhouse.io/acme')
        self.idle()
        self.post('set', key='gh-umbrella-', on=False)
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2', 'gh-initech-1'])
        self.assertEqual(Path('sources.json').read_bytes(), before)

    def test_an_edit_counts_at_the_next_scan_and_a_broken_one_changes_nothing(self):
        self.scan()
        Path('sources.json').write_text('[{"platform": ')
        self.assertEqual([source['name'] for source in discover.listed()], ['Umbrella'])
        Path('sources.json').write_text(json.dumps(self.base))
        self.scan()
        self.assertEqual(self.roles(), ['gh-acme-1', 'gh-acme-2'])

    def test_an_update_that_ships_a_board_the_person_added_lists_it_once(self):
        Path('sources.json').unlink()
        self.add(self.initech(1))
        (paths.defaults / 'sources.json').write_text(json.dumps([*self.base, dict(platform='Greenhouse', slug='initech', name='Initech'),
                                                                          dict(platform='Ashby', slug='hooli', name='Hooli')]))
        self.assertEqual([(source['name'], source.get('added')) for source in discover.listed()], [('Acme', None), ('Initech', None), ('Hooli', None)])


if __name__ == '__main__':
    unittest.main()
