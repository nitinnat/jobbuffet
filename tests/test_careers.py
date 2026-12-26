import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import careers
import db
import discover
import fixtures
import score
import user


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())
    unittest.enterModuleContext(fixtures.workdir())


acme = dict(platform='Workday', slug='acme.wd1/Careers', name='Acme AI')
shop = dict(platform='Amazon', slug='USA', name='Shop Co')
duties = '<p>Build the agent runtime: tool calling, memory and evaluation harnesses.</p><p>We sponsor visas.</p>'
facets = [dict(facetParameter='jobFamilyGroup', values=[dict(descriptor='Engineering', id='eng'), dict(descriptor='Sales', id='sales')]),
          dict(facetParameter='locationMainGroup', values=[dict(facetParameter='locations', descriptor='Locations', values=[
              dict(descriptor='Boston, MA', id='bos'), dict(descriptor='London', id='lon'), dict(descriptor='US Remote', id='rem')])])]


def failure(code, **headers):
    message = Message()
    for name, value in headers.items():
        message[name.replace('_', '-')] = value
    return HTTPError('https://example.com', code, 'refused', message, io.BytesIO())


def listed(id, title):
    return dict(title=title, externalPath=f'/job/Boston/{title.replace(" ", "-")}_{id}', locationsText='2 Locations')


def detail(title, **extra):
    return dict(jobPostingInfo=dict(title=title, jobDescription=duties, location='Boston, MA', additionalLocations=['Cambridge, MA'],
                                    startDate='2026-12-10', externalUrl='https://acme.wd1.myworkdayjobs.com/Careers/job/'+title.replace(' ', '-'),
                                    **extra))


class Site:
    """Stands in for urlopen: answers from `routes` (path -> payload, exception or callable) and records the calls.
    `now` is the clock every site shares."""
    now = 0

    def __init__(self, **routes):
        self.routes = dict({'/robots.txt': 'User-agent: *\nDisallow: /refreshFacet/\n'}, **routes)
        self.calls, self.times = [], []

    def __call__(self, request, timeout=None):
        path, body = urlsplit(request.full_url).path, json.loads(request.data) if request.data else None
        self.calls.append((path, body or parse_qs(urlsplit(request.full_url).query)))
        self.times.append(Site.now)
        self.agents = {request.get_header('User-agent')}
        answer = self.routes[path]
        if callable(answer):
            answer = answer(self.calls[-1][1])
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer.encode() if isinstance(answer, str) else json.dumps(answer).encode())

    def paths(self, prefix):
        return [path for path, _ in self.calls if path.startswith(prefix)]


class Adapter(unittest.TestCase):
    def setUp(self):
        careers.hosts.clear()
        Site.now, self.cache = 0, careers.Store()

    def patched(self, site):
        def wait(seconds):
            Site.now += seconds
        return mock.patch.multiple(careers, urlopen=site, sleep=wait, clock=lambda: Site.now)

    def scan(self, site, source=acme, stored=()):
        with self.patched(site):
            return discover.scan(source, self.cache, stored)

    def workday(self, rows, total=None, **routes):
        def jobs(body):
            if not body['searchText']:
                return dict(total=500, facets=facets, jobPostings=[])
            return dict(total=len(rows) if total is None else total, jobPostings=rows) if not body['offset'] or total else dict(total=0, jobPostings=[])
        return Site(**{'/wday/cxs/acme/Careers/jobs': jobs, **{'/wday/cxs/acme/Careers'+row['externalPath']: detail(row['title'])
                                                               for row in rows}, **routes})


class Workday(Adapter):
    rows = [listed('R100', 'Senior AI Engineer'), listed('R200', 'AI Sales Manager'), listed('R300-1', 'Staff AI Platform Engineer')]

    def test_list_and_detail_are_normalised(self):
        site = self.workday(self.rows)
        status, jobs = self.scan(site, dict(acme, limits=dict(queries=['AI agent'])))
        self.assertEqual((status['ok'], status['total'], status['requests'], status['key']), (True, 3, 5, 'wd-acme-'))
        self.assertEqual(sorted(status['ids']), ['R100', 'R300-1'])
        job = jobs[0]
        self.assertEqual((job['id'], job['postingId'], job['company'], job['source'], job['title'], job['location'], job['cities'], job['posted'],
                          job['url'], job['visa']),
                         ('wd-acme-R100', 'R100', 'Acme AI', 'Workday · Acme AI', 'Senior AI Engineer', 'Boston, MA · Cambridge, MA', ['Boston'],
                          '2026-12-10', 'https://acme.wd1.myworkdayjobs.com/Careers/job/Senior-AI-Engineer', 'Conditional'))
        self.assertEqual((job['description'], job['descriptionCut']),
                         ('Build the agent runtime: tool calling, memory and evaluation harnesses.\nWe sponsor visas.', False))
        self.assertEqual(job['body'], 'Build the agent runtime: tool calling, memory and evaluation harnesses. We sponsor visas.')
        self.assertEqual(site.agents, {'JobDiscovery/1.0'})

    def test_searches_are_narrowed_to_the_markets(self):
        site = self.workday(self.rows)
        self.scan(site, dict(acme, limits=dict(queries=['AI agent']), facets={'jobFamilyGroup': 'engineering'}))
        searches = [body for path, body in site.calls if path.endswith('/jobs')]
        self.assertEqual([(body['searchText'], body['appliedFacets']) for body in searches],
                         [('', {}), ('AI agent', {'jobFamilyGroup': ['eng'], 'locations': ['bos', 'rem']})])

    def test_other_markets_look_the_location_ids_up_again(self):
        site = self.workday(self.rows)
        self.scan(site)
        with fixtures.profile(remote=None):
            self.scan(site)
        searches = [body for path, body in site.calls if path.endswith('/jobs')]
        self.assertEqual([body['appliedFacets'] for body in searches if not body['searchText']], [{}, {}])
        self.assertEqual(searches[-1]['appliedFacets'], {'locations': ['bos']})

    def test_a_profile_changed_under_the_read_stops_it(self):
        site = self.workday(self.rows)
        with self.patched(site):
            status, jobs = discover.scan(acme, self.cache, halt=lambda: len(site.calls) == 3)
        self.assertEqual((status['ok'], len(site.calls), jobs), (False, 3, []))

    def test_no_search_without_a_market_location(self):
        site = self.workday(self.rows)
        site.routes['/wday/cxs/acme/Careers/jobs'] = dict(total=9, facets=facets[:1], jobPostings=[])
        status, jobs = self.scan(site)
        self.assertEqual((status['ok'], status['requests'], jobs), (True, 2, []))

    def test_detail_only_for_wanted_titles(self):
        site = self.workday(self.rows)
        self.scan(site)
        self.assertEqual(sorted(site.paths('/wday/cxs/acme/Careers/job/')),
                         ['/wday/cxs/acme/Careers/job/Boston/Senior-AI-Engineer_R100',
                          '/wday/cxs/acme/Careers/job/Boston/Staff-AI-Platform-Engineer_R300-1'])

    def test_paging_stops_at_the_cap(self):
        site = self.workday([listed(f'R{n}', 'Account Executive') for n in range(20)], total=1000)
        status, _ = self.scan(site, dict(acme, limits=dict(queries=['AI agent', 'LLM'])))
        self.assertEqual([body['offset'] for _, body in site.calls if body and body.get('searchText')], [0, 20]*2)
        self.assertTrue(status['ok'])

    def test_request_budget_ends_the_scan_quietly(self):
        site = self.workday([listed(f'R{n}', 'Senior AI Engineer') for n in range(20)])
        status, jobs = self.scan(site)
        self.assertEqual((status['ok'], status['requests'], len(site.calls), len(jobs)), (True, 8, 8, 4))
        again = self.workday([listed(f'R{n}', 'Senior AI Engineer') for n in range(20)])
        status, jobs = self.scan(again)
        self.assertEqual((status['requests'], len(again.paths('/wday/cxs/acme/Careers/job/')), len(jobs)), (8, 6, 10))

    def test_stored_detail_robots_and_facets_are_not_refetched(self):
        self.scan(self.workday(self.rows))
        site = self.workday(self.rows)
        status, jobs = self.scan(site)
        self.assertEqual(site.paths(''), ['/wday/cxs/acme/Careers/jobs']*2)
        self.assertEqual([body['appliedFacets'] for _, body in site.calls], [{'locations': ['bos', 'rem']}]*2)
        self.assertEqual(sorted(job['id'] for job in jobs), ['wd-acme-R100', 'wd-acme-R300-1'])

    def test_robots_and_facets_are_read_again_after_a_day(self):
        self.scan(self.workday(self.rows))
        site = self.workday(self.rows)
        with mock.patch.object(careers.time, 'time', return_value=careers.time.time() + careers.day + 1):
            self.scan(site)
        self.assertEqual(site.paths('')[:2], ['/robots.txt', '/wday/cxs/acme/Careers/jobs'])
        self.assertEqual(site.calls[1][1]['searchText'], '')

    def test_unlisted_posting_leaves_a_complete_listing(self):
        self.scan(self.workday(self.rows))
        status, jobs = self.scan(self.workday(self.rows[:1]), stored={'wd-acme-R300-1'})
        self.assertEqual((status['ids'], list(self.cache['wd-acme-']['postings'])), (['R100'], ['R100']))

    def test_cut_short_listing_asks_for_stored_postings(self):
        self.scan(self.workday(self.rows + [listed('R400', 'Senior LLM Engineer')]))
        gone = '/wday/cxs/acme/Careers/job/Boston/Senior-LLM-Engineer_R400'
        site = self.workday(self.rows[:1], total=1000, **{
            '/wday/cxs/acme/Careers/job/Boston/Staff-AI-Platform-Engineer_R300-1': detail('Staff AI Platform Engineer'),
            gone: failure(404)})
        status, jobs = self.scan(site, stored={'wd-acme-R300-1', 'wd-acme-R400'})
        self.assertEqual(sorted(site.paths('/wday/cxs/acme/Careers/job/')), sorted([gone, gone.replace('Senior-LLM-Engineer_R400', 'Staff-AI-Platform-Engineer_R300-1')]))
        self.assertEqual((status['ok'], sorted(status['ids'])), (True, ['R100', 'R300-1']))

    def test_remote_type_is_added_to_the_location(self):
        site = self.workday(self.rows[:1])
        site.routes['/wday/cxs/acme/Careers'+self.rows[0]['externalPath']] = detail(
            'Senior AI Engineer', remoteType='Remote', country=dict(descriptor='United States of America'))
        _, jobs = self.scan(site)
        self.assertEqual((jobs[0]['location'], jobs[0]['cities']),
                         ('Boston, MA · Cambridge, MA (Remote, United States of America)', ['Remote', 'Boston']))


class Amazon(Adapter):
    @staticmethod
    def row(id, title, age=8, **extra):
        spots = [dict(type='ONSITE', normalizedLocation='Seattle, Washington, USA', countryIso2a='US'),
                 dict(type='VIRTUAL', normalizedLocation='USA', countryIso2a='US')]
        return dict(dict(id_icims=str(id), title=title, location='US, WA, Seattle', locations=[json.dumps(spot) for spot in spots],
                         job_path=f'/en/jobs/{id}/role', posted_date=(date.today() - timedelta(age)).strftime('%B %e, %Y'),
                         description='Build agent runtimes.<br/>Own evals.', basic_qualifications='- 5+ years of software development',
                         preferred_qualifications='- LLM serving', is_manager=None, is_intern=None), **extra)

    def site(self, rows, hits=None):
        return Site(**{'/en/search.json': lambda query: dict(hits=len(rows) if hits is None else hits, jobs=rows)})

    def test_rows_are_normalised_and_managers_filtered_by_the_site(self):
        site = self.site([self.row(1, 'Senior Applied AI Engineer')])
        status, jobs = self.scan(site, dict(shop, limits=dict(queries=['AI agent'])))
        self.assertEqual((status['ok'], status['total'], status['requests'], status['ids'], status['partial']), (True, 1, 2, ['1'], False))
        self.assertEqual(site.calls[1], ('/en/search.json', {
            'base_query': ['AI agent'], 'country': ['USA'], 'category[]': ['software-development'], 'is_manager[]': ['0'],
            'result_limit': ['100'], 'offset': ['0'], 'sort': ['recent']}))
        job = jobs[0]
        self.assertEqual((job['id'], job['company'], job['source'], job['location'], job['cities'], job['posted'], job['url']),
                         ('amzn-1', 'Shop Co', 'Amazon · Shop Co', 'Seattle, Washington, USA · Remote (US)', ['Remote', 'Seattle'],
                          (date.today() - timedelta(8)).isoformat(), 'https://www.amazon.jobs/en/jobs/1/role'))
        self.assertEqual((job['description'], job['descriptionCut']), (
            'Build agent runtimes.\nOwn evals.\nBasic qualifications\n- 5+ years of software development\n'
            'Preferred qualifications\n- LLM serving', False))

    def test_long_description_is_cut_at_the_shared_cap(self):
        site = self.site([self.row(1, 'Senior Applied AI Engineer', description='Build agent runtimes.<br/>'*6000,
                                   preferred_qualifications=self.paid)])
        _, jobs = self.scan(site, dict(shop, limits=dict(queries=['AI agent'])))
        self.assertEqual((len(jobs[0]['description']) <= discover.cap, jobs[0]['descriptionCut']), (True, True))

    # the shape of a US posting's preferred qualifications on amazon.jobs: the pay lines follow the equal-opportunity statement
    paid = ('- LLM serving<br/><br/>Amazon is an equal opportunity employer and does not discriminate.<br/><br/><p><span class="x">The base '
            'salary range for this position is listed below.</span></p><br/><br/>USA, WA, Seattle - 143,700.00 - 194,400.00 USD annually'
            '<br/>USA, CA, Sunnyvale - 165,200.00 - 223,600.00 USD annually')

    def test_pay_lines_survive_the_equal_opportunity_cut_and_are_scored(self):
        site = self.site([self.row(1, 'Senior Applied AI Engineer', preferred_qualifications=self.paid),
                          self.row(2, 'Senior LLM Engineer')])
        _, jobs = self.scan(site, dict(shop, limits=dict(queries=['AI agent'])))
        paid, unpaid = jobs
        self.assertEqual((paid['pay'], paid['descriptionCut']), ('$143,700 – $223,600', False))
        self.assertEqual(paid['description'], 'Build agent runtimes.\nOwn evals.\nPay\nUSA, WA, Seattle - 143,700.00 - 194,400.00 USD annually\n'
                         'USA, CA, Sunnyvale - 165,200.00 - 223,600.00 USD annually\nBasic qualifications\n'
                         '- 5+ years of software development\nPreferred qualifications\n- LLM serving')
        self.assertEqual(score.pay(paid), (0, 'Base $143.7K-$194.4K, Seattle range'))
        self.assertEqual((unpaid['pay'], score.pay(unpaid)), ('See posting', (3, 'Base pay not posted')))

    def test_paging_follows_hits_up_to_the_cap(self):
        rows = [self.row(n, 'Account Executive') for n in range(100)]
        site = self.site(rows, hits=150)
        status, _ = self.scan(site, dict(shop, limits=dict(queries=['AI agent'])))
        self.assertEqual([query['offset'] for _, query in site.calls[1:]], [['0'], ['100']])
        self.assertFalse(status['partial'])
        site = self.site(rows, hits=5000)
        status, _ = self.scan(site, dict(shop, limits=dict(queries=['AI agent', 'LLM'])))
        self.assertEqual([query['offset'][0] for _, query in site.calls], [str(n*100) for n in range(9)]*2)
        self.assertEqual((status['ok'], status['requests'], status['partial']), (True, 18, True))

    def test_paging_stops_at_postings_past_the_window(self):
        pages = {'0': [self.row(1, 'Senior Applied AI Engineer'), self.row(2, 'Senior AI Engineer', age=91)],
                 '100': [self.row(3, 'Senior LLM Engineer', age=120)]}
        site = Site(**{'/en/search.json': lambda query: dict(hits=5000, jobs=pages[query['offset'][0]])})
        status, jobs = self.scan(site, dict(shop, limits=dict(queries=['AI agent'])))
        self.assertEqual([query['offset'] for _, query in site.calls[1:]], [['0'], ['100']])
        self.assertEqual((status['ids'], status['partial'], status['since']), (['1'], False, (date.today() - timedelta(90)).isoformat()))


class Politeness(Adapter):
    rows = Workday.rows

    def test_requests_are_spaced(self):
        site = self.workday(self.rows)
        status, _ = self.scan(site)
        self.assertGreater(len(site.times), 4)
        self.assertTrue(all(later - earlier >= careers.limits['Workday']['gap'] for earlier, later in zip(site.times, site.times[1:])), site.times)

    def test_scans_of_one_host_share_the_queue(self):
        site = self.workday(self.rows)
        self.scan(site)
        self.scan(site)
        self.assertTrue(all(later - earlier >= careers.limits['Workday']['gap'] for earlier, later in zip(site.times, site.times[1:])))

    def test_disallowed_robots_path_disables_the_source(self):
        site = self.workday(self.rows, **{'/robots.txt': 'User-agent: *\nDisallow: /wday/\n'})
        status, jobs = self.scan(site)
        self.assertEqual((status['ok'], status['result'], status['requests'], jobs),
                         (False, 'robots.txt disallows /wday/cxs/acme/Careers/jobs', 1, []))
        self.assertEqual(site.paths(''), ['/robots.txt'])

    def test_missing_robots_file_allows(self):
        status, _ = self.scan(self.workday(self.rows, **{'/robots.txt': failure(404)}))
        self.assertTrue(status['ok'])

    def later(self, seconds):
        return mock.patch.object(careers.time, 'time', return_value=careers.time.time() + seconds)

    def test_refusal_stops_the_source_and_backs_off(self):
        site = self.workday(self.rows, **{'/wday/cxs/acme/Careers'+self.rows[0]['externalPath']: failure(429)})
        status, jobs = self.scan(site, dict(acme, limits=dict(queries=['AI agent'])))
        self.assertEqual((status['ok'], status['result'], status['requests'], jobs), (False, 'HTTP 429, stopped for this scan', 4, []))
        made = len(site.calls)
        with self.later(careers.backoff - 60):
            status, _ = self.scan(site)
        self.assertEqual((status['ok'], status['requests'], len(site.calls)), (False, 0, made))
        self.assertIn('refused earlier, next try', status['result'])
        with self.later(careers.backoff + 60):
            status, _ = self.scan(self.workday(self.rows))
        self.assertTrue(status['ok'])

    def test_longer_retry_after_is_honoured(self):
        site = self.workday(self.rows, **{'/robots.txt': failure(403, Retry_After=str(careers.backoff*2))})
        self.scan(site)
        with self.later(careers.backoff*2 - 60):
            self.assertFalse(self.scan(site)[0]['ok'])
        self.assertEqual(len(site.calls), 1)
        with self.later(careers.backoff*2 + 60):
            self.assertTrue(self.scan(self.workday(self.rows))[0]['ok'])


class Refresh(Adapter):
    rows = Workday.rows

    def refresh(self, site):
        with mock.patch.object(discover, 'base', return_value=[dict(acme, limits=dict(queries=['AI agent']))]), mock.patch('community_boards.sources', return_value=[]), \
                self.patched(site):
            discover.refresh()
        return {row['id']: row for row in discover.load()['jobs']}

    def test_refusal_keeps_rows_until_the_next_good_scan(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            first = self.refresh(self.workday(self.rows))
            self.assertEqual(sorted(first), ['wd-acme-R100', 'wd-acme-R300-1'])
            self.assertEqual(first['wd-acme-R100']['sponsor'], None)
            seen = first['wd-acme-R100']['firstSeen']
            refused = self.workday(self.rows)
            refused.routes['/wday/cxs/acme/Careers/jobs'] = lambda body: failure(429) if body['searchText'] else dict(total=1, facets=facets, jobPostings=[])
            failed = self.refresh(refused)
            self.assertEqual({(row['stale'], row['archiveReason'], row['firstSeen']) for row in failed.values()},
                             {(True, 'Source unavailable', seen)})
            self.assertEqual(sorted(failed), sorted(first))
            good = self.workday(self.rows)
            with mock.patch.object(careers.time, 'time', return_value=careers.time.time() + careers.backoff + 60):
                back = self.refresh(good)
            self.assertEqual([('stale' in row, row['firstSeen']) for row in back.values()], [(False, seen)]*2)
            self.assertEqual(good.paths('/wday/cxs/acme/Careers/job/'), [])


class Cache(Adapter):
    rows = Workday.rows

    def test_source_is_saved_when_it_finishes(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            self.cache = careers.Store(kept=True)
            self.scan(self.workday(self.rows))
            self.assertEqual(sorted(db.keyed('posting_details')['wd-acme-']['postings']), ['R100', 'R300-1'])
            self.cache = careers.Store(kept=True)
            site = self.workday(self.rows)
            self.scan(site)
            self.assertEqual(site.paths('/wday/cxs/acme/Careers/job/'), [])

    def test_refusal_is_on_disk_before_the_scan_ends(self):
        refused = self.workday(self.rows, **{'/wday/cxs/acme/Careers'+self.rows[2]['externalPath']: failure(429)})
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), \
                mock.patch.object(discover, 'base', return_value=[acme]), mock.patch('community_boards.sources', side_effect=RuntimeError('down')), \
                self.patched(refused):
            with self.assertRaises(RuntimeError):
                discover.refresh()
            entry = db.keyed('posting_details')['wd-acme-']
            self.assertGreater(entry['retry'], careers.time.time() + careers.backoff - 60)
            self.assertEqual(list(entry['postings']), ['R100'])
            made = len(refused.calls)
            with self.assertRaises(RuntimeError):
                discover.refresh()
            self.assertEqual(len(refused.calls), made)

    def test_malformed_file_is_ignored_and_replaced(self):
        for text in ['{"wd-acme-": {"postings": {"R1', '[1, 2]', '']:
            with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
                Path('details.json').write_text(text)
                self.cache = careers.Store(kept=True)
                self.assertEqual(self.cache, {})
                status, _ = self.scan(self.workday(self.rows))
                self.assertTrue(status['ok'])
                self.assertEqual(sorted(db.keyed('posting_details')['wd-acme-']['postings']), ['R100', 'R300-1'])


class Archive(Adapter):
    def refresh(self, rows, hits):
        site = Site(**{'/en/search.json': lambda query: dict(hits=hits, jobs=rows)})
        with mock.patch.object(discover, 'base', return_value=[dict(shop, limits=dict(queries=['AI agent'], pages=1))]), \
                mock.patch('community_boards.sources', return_value=[]), self.patched(site):
            discover.refresh()
        return {row['id']: row for row in discover.load()['jobs']}

    def test_rows_past_the_page_cap_stay_and_old_or_delisted_rows_are_archived(self):
        rows = [Amazon.row(1, 'Senior Applied AI Engineer'), Amazon.row(2, 'Senior LLM Engineer', age=30),
                Amazon.row(3, 'Senior AI Platform Engineer', age=80)]
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            self.assertEqual(sorted(self.refresh(rows, 3)), ['amzn-1', 'amzn-2', 'amzn-3'])
            capped = self.refresh(rows[:1], 5000)
            self.assertEqual([('stale' in row) for row in capped.values()], [False]*3)
            later = date.today() + timedelta(20)
            with mock.patch.object(careers, 'datetime', mock.Mock(wraps=careers.datetime, now=lambda zone: careers.datetime(
                    later.year, later.month, later.day, tzinfo=zone))):
                done = self.refresh(rows[:1], 1)
            self.assertEqual({id: row.get('archiveReason') for id, row in done.items()},
                             {'amzn-1': None, 'amzn-2': 'No longer listed', 'amzn-3': 'Older than the search window'})


class Sources(unittest.TestCase):
    def test_new_sources_join_sponsor_records(self):
        named = {board['name']: board['platform'] for board in discover.base()}
        for name, platform in {'Salesforce': 'Workday', 'Capital One': 'Workday', 'Amazon': 'Amazon', 'Snowflake': 'Ashby'}.items():
            self.assertEqual(named[name], platform)
            self.assertEqual(discover.sponsors.attach([dict(company=name)])[0]['sponsor']['name'], name)

    def test_refusing_sites_are_not_read(self):
        self.assertFalse({board['name'] for board in discover.base()} & {'NVIDIA', 'AT&T', 'Adobe', 'Google', 'Microsoft', 'Netflix'})

    def test_boston_market_covers_cambridge_and_somerville(self):
        for place in ['Cambridge, MA', 'Somerville, MA', 'Boston']:
            self.assertRegex(place.lower(), user.markets()['Boston'])


if __name__ == '__main__':
    unittest.main()
