import contextlib
import io
import json
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest import mock

import db
import discover
import fixtures
import score
import sponsors
import user


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())
    unittest.enterModuleContext(fixtures.workdir())


agents = 'Build the agent runtime: tool calling, memory, evaluation harnesses and the serving path for enterprise customers.'
billing = 'Own quote-to-cash systems: pricing, invoicing and revenue reporting pipelines for the finance organisation.'


def job(id, company='Acme AI', title='Senior AI Engineer', location='Boston, MA', cities=('Boston',), firstSeen='2026-12-01',
        source='Ashby · Acme AI', description=agents, **extra):
    return dict(id=id, company=company, title=title, url=f'https://jobs.example.com/acme/{id}', location=location,
                cities=list(cities), firstSeen=firstSeen, source=source, description=description, **extra)


class Description(unittest.TestCase):
    duties = ''.join(f'<li>Own billing pipeline number {i} from intake to the monthly close for the finance team.</li>' for i in range(90))
    html = ('<p>We bill 40 utilities.</p><h3>About the role</h3><ul>'+duties+'</ul><h3>Qualifications</h3>'
            '<ul><li>5+ years of ledger work</li><li>Strong <b>Python</b> &amp; SQL</li></ul><p>We are an equal opportunity employer.</p>')

    def test_qualifications_survive_past_the_old_cap(self):
        body = discover.lines(self.html)
        text, cut = discover.trimmed(body)
        self.assertGreater(text.index('Qualifications'), 6000)
        self.assertIn('Qualifications\n5+ years of ledger work\nStrong Python & SQL', text)
        self.assertFalse(cut)
        self.assertEqual(discover.description(body), text)

    def test_the_equal_opportunity_cut_takes_only_a_short_lead_in(self):
        benefits = ('Full medical, dental and vision coverage, a 401(k) match, sixteen weeks of paid parental leave, a home office '
                    'stipend, learning budgets, wellness reimbursements and flexible time off that people actually take ') * 4
        for body, kept in [
            ('Build ranking models.\nAcme is an equal opportunity employer.', 'Build ranking models.'),
            ('Build ranking models.\nThe annual base salary range for this position is $200,000-$300,000 USD Our Commitment to '
             'Inclusion: Acme is an equal opportunity employer.',
             'Build ranking models.\nThe annual base salary range for this position is $200,000-$300,000 USD Our Commitment to Inclusion:'),
            ('Build ranking models.\n' + benefits + 'and we are an equal opportunity employer.',
             'Build ranking models.\n' + benefits + 'and we are an'),
        ]:
            self.assertEqual(discover.trimmed(body)[0], kept)

    def test_a_longer_posting_is_cut_and_reported(self):
        text, cut = discover.trimmed(discover.lines(self.html.replace(self.duties, self.duties*3)))
        self.assertEqual((len(text) <= discover.cap, cut), (True, True))
        self.assertNotIn('Qualifications', text)

    def test_scan_keeps_lines_in_the_description_only(self):
        row = dict(id=7, title='Senior AI Engineer', location=dict(name='Boston, MA'), absolute_url='https://example.com/7',
                   content=self.html, first_published='2026-12-01', updated_at='2026-12-02')
        with mock.patch.object(discover, 'urlopen', return_value=io.BytesIO(json.dumps(dict(jobs=[row])).encode())):
            status, (found,) = discover.scan(dict(platform='Greenhouse', slug='acme', name='Acme AI'))
        self.assertTrue(status['ok'])
        self.assertIn('Qualifications\n5+ years of ledger work', found['description'])
        self.assertFalse(found['descriptionCut'])
        self.assertNotIn('\n', found['body'] + found['notes'])


class Sources(unittest.TestCase):
    def test_entries_are_unique_and_named(self):
        for field in ['slug', 'name']:
            repeats = [key for key, count in Counter((b['platform'], b[field]) for b in discover.base()).items() if count > 1]
            self.assertEqual(repeats, [], field)
        for board in discover.base():
            self.assertIn(board['platform'], discover.platforms)
            self.assertTrue(board['slug'] and board['name'].strip() == board['name'], board)

    def test_companies_stay_distinct_after_normalisation(self):
        repeats = [name for name, count in Counter(sponsors.normalize(b['name']) for b in discover.base()).items() if count > 1]
        self.assertEqual(repeats, [])

    def test_id_prefixes_do_not_overlap(self):
        for a in discover.base():
            for b in discover.base():
                self.assertFalse(a is not b and a['platform'] == b['platform'] and b['slug'].startswith(a['slug']+'-'), (a, b))

    def test_only_explicit_lowercase_names(self):
        self.assertEqual([b['name'] for b in discover.base() if b['name'] == b['name'].lower()], ['fal'])

    def test_dead_boards_removed(self):
        listed = {(b['platform'], b['slug']) for b in discover.base()}
        for slug in 'abnormalsecurity rippling deepmind notion twosigma runwayml huggingface aikido'.split():
            self.assertNotIn(('Greenhouse', slug), listed)
        self.assertNotIn(('Ashby', 'echo'), listed)

    def test_new_boards_join_sponsor_records(self):
        names = {b['name'] for b in discover.base()}
        for name in ['Sierra', 'Decagon', 'Fireworks AI', 'Thinking Machines', 'Abridge', 'Writer', 'Cresta',
                     'Reflection AI', 'Hippocratic AI', 'Notion', 'Character.AI']:
            self.assertIn(name, names)
            self.assertEqual(sponsors.attach([dict(company=name)])[0]['sponsor']['name'], name)

    def test_static_merges_gone(self):
        self.assertNotIn('search.json', (Path(__file__).resolve().parents[1] / 'backend' / 'server.py').read_text())


class Naming(unittest.TestCase):
    def scan(self, source, payload):
        with mock.patch.object(discover, 'urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
            return discover.scan(source)

    def test_ashby_uses_configured_name(self):
        status, jobs = self.scan(dict(platform='Ashby', slug='harvey', name='Harvey'), {'jobs': [dict(
            id='1', title='Senior AI Engineer', location='New York', jobUrl='https://jobs.ashbyhq.com/harvey/1')]})
        self.assertEqual(status['name'], 'Ashby · Harvey')
        self.assertEqual([(j['id'], j['company'], j['source']) for j in jobs], [('ashby-harvey-1', 'Harvey', 'Ashby · Harvey')])

    def test_greenhouse_prefers_configured_name(self):
        _, jobs = self.scan(dict(platform='Greenhouse', slug='doordashusa', name='DoorDash'), {'jobs': [dict(
            id=2, title='Staff ML Engineer', location={'name': 'Seattle, WA'}, company_name='DoorDash USA',
            absolute_url='https://job-boards.greenhouse.io/doordashusa/jobs/2')]})
        self.assertEqual(jobs[0]['company'], 'DoorDash')

    def test_lever_uses_configured_name_and_board_tags(self):
        _, jobs = self.scan(dict(platform='Lever', slug='lyrahealth', name='Lyra Health', tags=['Neurotechnology']), [dict(
            id='3', text='Senior AI Platform Engineer', categories={'location': 'San Francisco'},
            hostedUrl='https://jobs.lever.co/lyrahealth/3')])
        self.assertEqual(jobs[0]['company'], 'Lyra Health')
        self.assertIn('Neurotechnology', jobs[0]['tags'])


class Platforms(unittest.TestCase):
    def sr(self, id, name, city, remote=False):
        return dict(id=id, name=name, company=dict(identifier='Acme'), releasedDate='2026-12-10T09:00:00.000Z',
                    location=dict(city=city, country='us', remote=remote, fullLocation=f'{city}, United States'))

    def test_smartrecruiters_pages_the_listing_and_reads_only_wanted_postings(self):
        pages = {0: [self.sr('1', 'Senior AI Engineer', 'Seattle, WA'), self.sr('2', 'Account Executive', 'Seattle, WA')],
                 2: [self.sr('3', 'Staff Machine Learning Engineer', 'Austin, TX', remote=True)]}
        detail = dict(self.sr('1', 'Senior AI Engineer', 'Seattle, WA'), postingUrl='https://jobs.smartrecruiters.com/Acme/1-ai',
                      jobAd=dict(sections=dict(jobDescription=dict(text='<p>Build agents.</p>'),
                                               qualifications=dict(text='<ul><li>Python</li></ul>'), additionalInformation={})))
        remote = dict(self.sr('3', 'Staff Machine Learning Engineer', 'Austin, TX', remote=True),
                      postingUrl='https://jobs.smartrecruiters.com/Acme/3-ml', jobAd=dict(sections={}))
        asked = []

        def answer(request, timeout):
            asked.append(url := request.full_url)
            offset = url.partition('offset=')[2]
            payload = dict(content=pages[int(offset)], totalFound=3) if offset else {'1': detail, '3': remote}[url.rsplit('/', 1)[1]]
            return io.BytesIO(json.dumps(payload).encode())

        with mock.patch.object(discover, 'urlopen', side_effect=answer):
            status, jobs = discover.scan(dict(platform='SmartRecruiters', slug='Acme', name='Acme'))
        base = 'https://api.smartrecruiters.com/v1/companies/Acme/postings'
        self.assertEqual(sorted(asked), [base+'/1', base+'/3', base+'?country=us&limit=100&offset=0', base+'?country=us&limit=100&offset=2'])
        self.assertEqual(status['ids'], ['1', '2', '3'])
        self.assertEqual([(j['id'], j['location'], j['cities'], j['url'], j['posted']) for j in jobs], [
            ('sr-Acme-1', 'Seattle, WA, United States', ['Seattle'], 'https://jobs.smartrecruiters.com/Acme/1-ai', '2026-12-10'),
            ('sr-Acme-3', 'Austin, TX, United States (Remote)', ['Remote'], 'https://jobs.smartrecruiters.com/Acme/3-ml', '2026-12-10')])
        self.assertEqual(jobs[0]['description'], 'Build agents.\nPython')

    def test_workable_reads_locations_remote_and_description(self):
        row = dict(title='Senior ML Engineer', shortcode='AB12', url='https://apply.workable.com/j/AB12', telecommuting=True,
                   published_on='2026-12-09', description='<p>Train models.</p>', locations=[
                       dict(city='New York', region='New York', country='United States', hidden=False),
                       dict(city='Paris', region='', country='France', hidden=True)])
        with mock.patch.object(discover, 'urlopen', return_value=io.BytesIO(json.dumps(dict(jobs=[row])).encode())):
            status, (found,) = discover.scan(dict(platform='Workable', slug='acme', name='Acme'))
        self.assertEqual(status['url'], 'https://apply.workable.com/api/v1/widget/accounts/acme?details=true')
        self.assertEqual((found['id'], found['location'], found['cities'], found['description'], found['posted']),
                         ('wk-acme-AB12', 'New York, New York, United States (Remote)', ['Remote', 'NYC'], 'Train models.', '2026-12-09'))


class Dedupe(unittest.TestCase):
    def test_same_role_collapses_across_locations(self):
        rows = discover.dedupe([
            job('b', location='New York, NY', cities=['NYC']),
            job('a'),
            job('c', company='acme', title='senior AI engineer ', location='Remote (US) · Boston, MA', cities=['Remote', 'Boston']),
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['id'], 'a')
        self.assertEqual(rows[0]['locations'], ['Boston, MA', 'New York, NY', 'Remote (US)'])
        self.assertEqual(rows[0]['location'], 'Boston, MA · New York, NY · Remote (US)')
        self.assertEqual(rows[0]['cities'], ['Remote', 'NYC', 'Boston'])
        self.assertEqual([(a['id'], a['url']) for a in rows[0]['alternates']],
                         [('b', 'https://jobs.example.com/acme/b'), ('c', 'https://jobs.example.com/acme/c')])

    def test_earliest_seen_is_kept(self):
        rows = discover.dedupe([job('a', firstSeen='2026-12-10'), job('b', firstSeen='2026-12-02')])
        self.assertEqual([r['id'] for r in rows], ['b'])

    def test_same_title_on_different_teams_stays_apart(self):
        rows = discover.dedupe([job('a', location='Mountain View, CA'), job('b', location='Mountain View, CA', description=billing),
                                job('c', location='Seattle, WA', description=billing)])
        self.assertEqual([(r['id'], r['locations'], [a['id'] for a in r['alternates']]) for r in rows],
                         [('a', ['Mountain View, CA'], []), ('b', ['Mountain View, CA', 'Seattle, WA'], ['c'])])

    def test_repost_in_same_city_merges(self):
        rows = discover.dedupe([job('a'), job('b', description=agents+' Pay range for Boston: $200K.')])
        self.assertEqual([(r['id'], r['locations'], [a['id'] for a in r['alternates']]) for r in rows], [('a', ['Boston, MA'], ['b'])])

    def test_same_name_after_normalisation_needs_same_description(self):
        rows = discover.dedupe([job('a', company='Magic'), job('b', company='Magic.dev')])
        self.assertEqual(len(rows), 2)

    def test_employer_board_beats_aggregator(self):
        rows = discover.dedupe([job('a', company='Acme', source='Jobicy', firstSeen='2026-11-01', location='Remote · USA'),
                                job('b')])
        self.assertEqual([(r['id'], r['company'], r['location'], r['cities'], [a['id'] for a in r['alternates']]) for r in rows],
                         [('b', 'Acme AI', 'Boston, MA', ['Boston'], ['a'])])

    def test_same_url_collapses(self):
        rows = discover.dedupe([
            job('a', title='Agent Engineer'),
            dict(job('b', company='Other', title='Agent Engineer II'), url='https://JOBS.example.com/acme/a/?utm_source=hn#apply'),
        ])
        self.assertEqual([(r['id'], r['alternates']) for r in rows], [('a', [])])

    def test_query_identifies_posting(self):
        rows = discover.dedupe([
            dict(job('a', title='Agent Engineer'), url='https://example.com/careers?gh_jid=1'),
            dict(job('b', title='Platform Engineer'), url='https://example.com/careers?gh_jid=2'),
        ])
        self.assertEqual(len(rows), 2)

    def test_distinct_roles_and_companies_stay(self):
        rows = discover.dedupe([job('a'), job('b', title='Staff AI Engineer'), job('c', company='Other')])
        self.assertEqual(sorted(r['id'] for r in rows), ['a', 'b', 'c'])
        self.assertEqual(rows[0]['locations'], ['Boston, MA'])

    def test_unnamed_companies_are_not_merged(self):
        self.assertEqual(len(discover.dedupe([job('a', company=''), job('b', company='')])), 2)

    def test_live_posting_replaces_stale_copy(self):
        rows = discover.dedupe([job('a', stale=True, firstSeen='2026-11-01'), job('b', location='Seattle, WA', cities=['Seattle'])])
        self.assertEqual([(r['id'], r['locations'], r['alternates'], r['firstSeen']) for r in rows], [('b', ['Seattle, WA'], [], '2026-11-01')])


class Refresh(unittest.TestCase):
    board = dict(platform='Greenhouse', slug='acme', name='Acme')
    listed = {'jobs': [dict(id=1, title='Senior AI Engineer', location={'name': 'Boston, MA'}, content=agents,
                            absolute_url='https://job-boards.greenhouse.io/acme/jobs/1')]}

    def refresh(self, response):
        with mock.patch.object(discover, 'base', return_value=[self.board]), mock.patch('community_boards.sources', return_value=[]), \
                mock.patch.object(discover, 'urlopen', side_effect=response):
            discover.refresh()
        return discover.load()['jobs']

    def test_nothing_is_new_until_a_scan_after_the_first(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            self.refresh(OSError('offline'))
            second = {'jobs': [*self.listed['jobs'], dict(self.listed['jobs'][0], id=2, title='Staff AI Engineer', absolute_url='https://job-boards.greenhouse.io/acme/jobs/2')]}
            for listed, fresh in ((self.listed, 0), (self.listed, 0), (second, 1)):
                reply = json.dumps(listed).encode()
                jobs = self.refresh(lambda *_, **__: io.BytesIO(reply))
                found = score.pick([], jobs, datetime.now(timezone.utc), discover.load()['first'])
                self.assertEqual((found['scanned'], found['fresh']), (len(listed['jobs']), fresh))
            self.assertEqual(discover.progress(), dict(total=1, done=1, matches=2))

    def test_renamed_board_keeps_rows_when_first_scan_fails(self):
        old = [dict(job(f'gh-acme-{n}', company='acme', title=f'Senior AI Engineer {n}', source='Greenhouse · acme',
                         firstSeen='2026-12-01T10:34:00+00:00'), postingId=str(n)) for n in (1, 2)]
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            discover.save(dict(checked='2026-12-01T10:34:00+00:00', jobs=old))
            failed = self.refresh(OSError('timed out'))
            self.assertEqual([(r['id'], r['company'], r['source'], r['stale'], r['archiveReason'], r['firstSeen']) for r in failed],
                             [(f'gh-acme-{n}', 'Acme', 'Greenhouse · Acme', True, 'Source unavailable', '2026-12-01T10:34:00+00:00')
                              for n in (1, 2)])
            back = {r['id']: r for r in self.refresh(lambda *a, **k: io.BytesIO(json.dumps(self.listed).encode()))}
            self.assertNotIn('stale', back['gh-acme-1'])
            self.assertEqual(back['gh-acme-1']['firstSeen'], '2026-12-01T10:34:00+00:00')
            self.assertEqual((back['gh-acme-2']['stale'], back['gh-acme-2']['archiveReason']), (True, 'No longer listed'))


class FirstScan(unittest.TestCase):
    """Boards answer when the test lets them; the scan runs in its own thread."""
    boards = [dict(platform='Greenhouse', slug=name, name=name.title()) for name in ('acme', 'initech', 'hooli')]

    def setUp(self):
        self.enterContext(fixtures.workdir())
        self.enterContext(mock.patch.multiple(discover, base=lambda: self.boards, soon=0, step=0))
        self.enterContext(mock.patch('community_boards.sources', return_value=[]))
        self.answers = {name: Event() for name in ('acme', 'initech', 'hooli')}
        self.failing, self.asked = set(), Counter()
        self.enterContext(mock.patch.object(discover, 'urlopen', side_effect=self.answer))
        self.profile = fixtures.load('profile.json')
        self.enterContext(mock.patch.object(user, 'current', lambda: self.profile))

    def tearDown(self):
        for event in self.answers.values():
            event.set()

    def answer(self, request, timeout):
        name = request.full_url.split('/')[-2]
        self.asked[name] += 1
        if not self.answers[name].wait(20) or name in self.failing:
            raise OSError('timed out')
        cities = ('Boston, MA', 'Denver, CO')
        return io.BytesIO(json.dumps(dict(jobs=[dict(
            id=n, title='Senior AI Engineer', location=dict(name=city), content=f'{agents} {name} {city}' + ' Our team is in this city.' * 20 * n,
            absolute_url=f'https://job-boards.greenhouse.io/{name}/jobs/{n}') for n, city in enumerate(cities)])).encode())

    def start(self):
        thread = Thread(target=discover.refresh, daemon=True)
        thread.start()
        return thread

    def until(self, holds):
        end = monotonic() + 15
        while not holds(feed := discover.load()):
            self.assertLess(monotonic(), end, feed)
            sleep(0.02)
        return feed

    def finish(self, thread):
        for event in self.answers.values():
            event.set()
        thread.join(20)
        self.assertFalse(thread.is_alive())
        return discover.load()

    def denver(self):
        self.profile = dict(self.profile, markets=[dict(name='Denver', pattern='denver', weight=10, places=[])], remote=None)

    ids = staticmethod(lambda feed: sorted(row['id'] for row in feed['jobs']))
    fresh = staticmethod(lambda feed: score.pick([], feed['jobs'], datetime.now(timezone.utc), feed['first'])['fresh'])

    def test_boards_show_as_they_answer_and_none_is_new(self):
        scan = self.start()
        self.answers['acme'].set()
        feed = self.until(lambda feed: feed['jobs'])
        self.assertEqual((self.ids(feed), feed['checked'], self.fresh(feed)), (['gh-acme-0'], None, 0))
        self.assertEqual(discover.progress(), dict(total=3, done=1, matches=1))
        feed = self.finish(scan)
        self.assertEqual((self.ids(feed), self.fresh(feed)), (['gh-acme-0', 'gh-hooli-0', 'gh-initech-0'], 0))
        self.assertTrue(feed['checked'])
        self.assertEqual({row.get('stale') for row in feed['jobs']}, {None})

    def test_a_scan_stopped_halfway_is_finished_by_the_next_start(self):
        feed = dict(checked=None, first='2026-12-01T10:00:00+00:00', draft=discover.keeps(), jobs=[
            dict(job(f'gh-{name}-0', company=name.title(), firstSeen='2026-12-01T09:59:00+00:00', source=f'Greenhouse · {name.title()}', description=agents + name),
                 postingId='0') for name in ('acme', 'initech')])
        discover.save(feed)
        with db.transaction():
            db.put('decisions', dict(reason='Pay', date='2026-12-01', keys=[]), _id='kept')
        scan = self.start()
        self.answers['hooli'].set()
        feed = self.until(lambda feed: len(feed['jobs']) == 3)
        self.assertEqual({row.get('stale') for row in feed['jobs']}, {None})
        self.failing.add('initech')
        feed = self.finish(scan)
        self.assertEqual({row['id']: (row.get('archiveReason'), row['firstSeen'][:10] == '2026-12-01') for row in feed['jobs']},
                         {'gh-acme-0': (None, True), 'gh-initech-0': ('Source unavailable', True), 'gh-hooli-0': (None, False)})
        self.assertEqual((self.fresh(feed), list(db.keyed('decisions'))), (0, ['kept']))

    def test_a_failed_board_does_not_hold_back_the_others(self):
        self.failing.add('acme')
        feed = self.finish(self.start())
        self.assertEqual(self.ids(feed), ['gh-hooli-0', 'gh-initech-0'])
        self.assertEqual({source['name']: source['ok'] for source in feed['sources']},
                         {'Greenhouse · Acme': False, 'Greenhouse · Initech': True, 'Greenhouse · Hooli': True})

    def test_a_profile_saved_during_the_scan_sifts_what_was_read_without_asking_again(self):
        scan = self.start()
        self.answers['acme'].set()
        self.until(lambda feed: self.ids(feed) == ['gh-acme-0'])
        self.denver()
        feed = self.until(lambda feed: self.ids(feed) == ['gh-acme-1'])
        self.assertEqual((feed['checked'], feed['jobs'][0]['cities']), (None, ['Denver']))
        feed = self.finish(scan)
        self.assertEqual((self.ids(feed), self.fresh(feed)), (['gh-acme-1', 'gh-hooli-1', 'gh-initech-1'], 0))
        self.assertEqual(self.asked, dict(acme=1, initech=1, hooli=1))

    def test_a_profile_saved_after_the_scan_makes_the_next_one_the_first(self):
        self.finish(self.start())
        self.assertFalse(discover.outdated(db.document('feed')))
        self.denver()
        self.assertTrue(discover.outdated(db.document('feed')))
        for event in self.answers.values():
            event.clear()
        scan = self.start()
        self.until(lambda feed: not feed['checked'] and not feed['jobs'])
        feed = self.finish(scan)
        self.assertEqual((self.ids(feed), self.fresh(feed)), (['gh-acme-1', 'gh-hooli-1', 'gh-initech-1'], 0))
        self.assertFalse(discover.outdated(db.document('feed')))

    def test_jobs_of_a_forum_are_sifted_again_like_those_of_a_board(self):
        found = lambda title, city: dict(job('hn-1', title=title, source='Hacker News · Who Is Hiring'), cities=[city], tags=['AI products'])
        kept = lambda *rows: [(row['title'], row['cities']) for row in discover.refitted(rows, {})]
        rows = found('Senior AI Engineer', 'Remote'), found('Senior AI Engineer', 'Denver'), found('Payroll Analyst', 'Remote')
        self.assertEqual(kept(*rows), [('Senior AI Engineer', ['Remote'])])
        self.denver()
        self.assertEqual(kept(*rows), [('Senior AI Engineer', ['Denver'])])

    def test_an_early_career_level_counts_as_a_change(self):
        import setup
        used, amazon = discover.keeps(), dict(platform='Amazon', slug='USA', name='Shop')
        name = discover.asked(amazon)
        self.profile = dict(self.profile, level=next(level for level in setup.catalog['levels'].values() if level.get('band') == 'entry'))
        self.assertNotEqual(discover.keeps(), used)
        self.assertNotEqual(discover.asked(amazon), name)
        self.assertEqual(discover.asked(self.boards[0]), ('gh-acme-', None))

    def test_a_narrowed_board_is_read_again_and_a_refusal_keeps_its_answer(self):
        with mock.patch.object(discover, 'narrowed', ('Greenhouse',)):
            scan = self.start()
            self.answers['acme'].set()
            self.until(lambda feed: self.ids(feed) == ['gh-acme-0'])
            self.failing.add('acme')
            self.profile = dict(self.profile, blockedCompanies=['Hooli'])
            feed = self.finish(scan)
        self.assertEqual((self.ids(feed), self.asked['acme']), (['gh-acme-0', 'gh-initech-0'], 2))

    def test_a_read_stopped_by_a_profile_change_leaves_its_rows_alone(self):
        discover.save(dict(checked=None, draft=discover.keeps(), jobs=[dict(job('gh-acme-0', source='Greenhouse · Acme'), postingId='0')]))
        scan, reads = discover.scan, []

        def slow(source, details, seen, raw, halt):
            if source['slug'] != 'acme' or reads.append(1) or len(reads) > 1:
                return scan(source, details, seen, raw, halt)
            while not halt():
                sleep(0.02)
            return dict(name='Greenhouse · Acme', key='gh-acme-', url='', checked='', ok=False, result='stopped'), []

        with mock.patch.object(discover, 'narrowed', ('Greenhouse',)), mock.patch.object(discover, 'scan', slow):
            thread = self.start()
            self.answers['hooli'].set()
            self.until(lambda feed: len(feed['jobs']) == 2)
            self.profile = dict(self.profile, blockedCompanies=['Initech'])
            self.until(lambda feed: feed['draft'] == discover.keeps() and len(reads) == 2)
            self.assertEqual([row.get('stale') for row in discover.load()['jobs']], [None, None])
            self.assertEqual(self.ids(self.finish(thread)), ['gh-acme-0', 'gh-hooli-0'])

    def test_a_later_scan_saves_once_and_counts_what_it_adds_as_new(self):
        with mock.patch('setup.needed', return_value=False):
            self.finish(self.start())
            feed = discover.load()
            for row in feed['jobs']:
                row['firstSeen'] = '2026-12-01T10:00:00+00:00'
            first = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
            discover.save(dict(feed, first=first, jobs=[row for row in feed['jobs'] if row['id'] != 'gh-acme-0']))
            self.denver()
            self.assertFalse(discover.outdated(db.document('feed')))
            self.profile = fixtures.load('profile.json')
            with mock.patch.object(discover, 'save', wraps=discover.save) as save:
                feed = self.finish(self.start())
        self.assertEqual((save.call_count, feed['first'], self.fresh(feed)), (1, first, 1))
        self.assertNotIn('draft', feed)

    def test_nothing_the_first_scan_under_other_targets_finds_is_new(self):
        with mock.patch('setup.needed', return_value=False):
            before = self.finish(self.start())
            self.profile = dict(self.profile, markets=[*self.profile['markets'], dict(name='Denver', pattern='denver', weight=10, places=[])])
            changed = self.finish(self.start())
            self.assertEqual((len(before['jobs']), len(changed['jobs']), self.fresh(changed), changed['first']), (3, 6, 0, changed['checked']))
            discover.save(dict(changed, jobs=[row for row in changed['jobs'] if row['id'] != 'gh-acme-1']))
            later = self.finish(self.start())
        self.assertEqual((self.fresh(later), later['first']), (1, changed['first']))

    def test_targets_changed_during_a_scan_leave_the_next_one_nothing_new(self):
        with mock.patch('setup.needed', return_value=False):
            self.finish(self.start())
            for event in self.answers.values():
                event.clear()
            scan = self.start()
            self.answers['acme'].set()
            while discover.progress()['done'] != 1:
                sleep(0.02)
            self.profile = dict(self.profile, markets=[*self.profile['markets'], dict(name='Denver', pattern='denver', weight=10, places=[])])
            during = self.finish(scan)
            after = self.finish(self.start())
        self.assertEqual([(len(feed['jobs']), self.fresh(feed)) for feed in (during, after)], [(5, 0), (6, 0)])


if __name__ == '__main__':
    unittest.main()
