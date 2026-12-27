import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import db
import discover
import eligibility
import fixtures
import judge
import paths
import pipeline
import resume
import scored
import server
import user

PERSONA = fixtures.load('profile.json')
# a second fictional user: a data engineer in Chicago, a US citizen, who wants nothing the persona wants
OTHER = dict(
    PERSONA, name='Riley Example', links=dict(github='riley-example'), timezone='America/Chicago', baseline='seattle',
    remote=dict(PERSONA['remote'], weight=4),
    markets=[dict(name='Chicago', pattern=r'chicago|evanston|oak brook', weight=10, places=[])],
    elsewhere=0, pay=dict(target=210_000, floor=140_000),
    level=dict(PERSONA['level'], label='senior', senior=r'\bsenior\b|\bsr\b', stretch=r'\bstaff\b|\bprincipal\b'),
    roles=dict(
        PERSONA['roles'], titles=r'engineer|developer', tags={'Data': r'\bdata\b|analytics|\betl\b'},
        families=[dict(name='Data engineering', tier='core', pattern=r'\bdata (?:engineer|platform|pipelines?)|analytics engineer|\betl\b'),
                  dict(name='Backend', tier='general', pattern=r'back-?end|software engineer')],
        research=r'research|scientist', function=r'front-?end|android|\bios\b|\bsales\b|support engineer', domain=r'robot|hardware|chip',
        topics=dict(pipelines=r'pipelines?|airflow|\bdbt\b|spark|kafka', warehouses=r'warehouse|snowflake|bigquery'),
        avoidTitle=r'crypto', avoidText=r'crypto|blockchain',
        reasons=dict(adjacent='Adjacent to data engineering', ml='General ML role', general='General backend role',
                     far='Title is outside data engineering', function='A different job function from data engineering',
                     thin=' by title, but the posting barely mentions pipelines or warehouses')),
    blockedCompanies=['Contoso Data'],
    persona=dict(work='data pipelines, warehouses and streaming systems', field='data',
                 notAFit='machine learning research, people management, sales, and frontend or mobile work',
                 family='data pipeline and warehouse', builds='data pipelines, warehouses or streaming systems',
                 wrong='machine learning research, people management, sales, frontend or mobile work',
                 kinds=dict(pipelines='Building data pipelines, warehouses or streaming systems.',
                            ml='Machine learning or AI engineering.', other='None of the above clearly fits.')))
TODAY = datetime.now(timezone.utc).date().isoformat()


def posting(id, company, title, location, cities, description):
    return dict(id=id, postingId=id, company=company, title=title, url=f'https://boards.example.com/{id}', location=location,
                cities=cities, tags=[], source='Greenhouse · ' + company, pay='$190,000 - $230,000', visa='Unknown', visaText='',
                posted=TODAY, updated=TODAY, description=description)


FEED = [
    posting('data-chicago', 'Fabrikam', 'Senior Data Engineer', 'Chicago, IL', ['Chicago'],
            'Own our Airflow and dbt pipelines into the Snowflake warehouse, and the Kafka streams behind them.'),
    posting('agents-nyc', 'Tailspin Toys', 'Senior Software Engineer, Agents', 'New York, NY', ['NYC'],
            'Build LLM agents with tool calling, retrieval and evals for our support assistant.'),
    posting('agents-remote', 'Wingtip AI', 'Staff Engineer, LLM Platform', 'Remote (US)', ['Remote'],
            'Build the LLM platform: agents, retrieval, evals and model routing.'),
]


class Schema(unittest.TestCase):
    def test_the_shipped_and_persona_profiles_are_valid(self):
        for found in (json.loads((paths.defaults / 'profile.json').read_text()), PERSONA, OTHER):
            self.assertEqual(user.validate(found), found)

    def test_the_shipped_profile_names_nobody(self):
        shipped = json.loads((paths.defaults / 'profile.json').read_text())
        self.assertEqual((shipped['name'], shipped['links']['github'], shipped['timezone']), ('', '', 'UTC'))

    def test_each_wrong_field_is_named(self):
        for change, named in [
            (dict(timezone='Mars/Olympus'), 'timezone'), (dict(currency='EUR'), 'currency'), (dict(baseline='atlantis'), 'baseline'),
            (dict(markets=[*PERSONA['markets'], PERSONA['markets'][0]]), 'unique'),
            (dict(markets=[dict(PERSONA['markets'][0], pattern='(')]), 'markets[0].pattern'),
            (dict(markets=[dict(PERSONA['markets'][0], weight=11)]), 'markets[0].weight'),
            (dict(markets=[dict(PERSONA['markets'][0], name='Remote')]), 'remote'),
            (dict(markets=[dict(PERSONA['markets'][0], region='Atlantis')]), 'markets[0].region'),
            (dict(markets=[dict(PERSONA['markets'][0], linkedin='')]), 'markets[0].linkedin'),
            (dict(pay=dict(target=100_000, floor=150_000)), 'pay.target'),
            (dict(roles=dict(PERSONA['roles'], families=[dict(name='X', tier='best', pattern='x')])), 'tier'),
            (dict(links=dict(github='not a user')), 'links.github'),
            (dict(persona=dict(PERSONA['persona'], work='')), 'persona.work'),
            (dict(PERSONA, extra=1), 'profile'),
        ]:
            with self.assertRaisesRegex(ValueError, named.replace('[', r'\[').replace(']', r'\]'), msg=change):
                user.validate(dict(PERSONA, **change))

    def test_linkedin_names_come_from_the_market_else_the_catalogue(self):
        markets = [dict(PERSONA['markets'][1], linkedin='Puget Sound'), PERSONA['markets'][3],
                   dict(name='Lakeview Heights', pattern='lakeview heights', weight=5, places=[])]
        with fixtures.profile(markets=markets):
            self.assertEqual(user.linkedin(), {'Seattle': 'Puget Sound', 'Boston': 'Greater Boston', 'Lakeview Heights': 'Lakeview Heights'})

    def test_no_remote_means_no_remote_market(self):
        with fixtures.profile(remote=None):
            self.assertEqual(list(user.markets()), ['NYC', 'Seattle', 'Bay Area', 'Boston'])


class DataDirectory(unittest.TestCase):
    """The app as a user runs it: their profile.json in the data directory, read without a restart, over HTTP."""

    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf').absolute()))
        self.enterContext(fixtures.targets())
        fixtures.install(Path.cwd())
        Path('sponsors.json').write_text('[]')
        discover.save(dict(checked=TODAY, sources=[], jobs=FEED))

    def request(self, path, body=None):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.handle_request, daemon=True).start()
        host = 'localhost:8741'
        headers = {'Host': host} | ({'Origin': 'http://' + host, 'Content-Type': 'application/json'} if body is not None else {})
        data = None if body is None else json.dumps(body).encode()
        with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}{path}', data=data, headers=headers)) as response:
            return json.load(response)

    def feed(self):
        """Each role as /feed lists it, with the factors behind its score."""
        factors = {job['id']: job['factors'] for job in scored.current()['live']}
        return {job['id']: dict(job, factors=factors[job['id']]) for job in self.request('/feed')['jobs']}

    def test_the_profile_in_the_data_directory_is_the_one_read(self):
        self.assertEqual(self.request('/profile'), dict(profile=PERSONA, linkedin={
            'NYC': 'New York City Metropolitan Area', 'Seattle': 'Seattle, Washington, United States',
            'Bay Area': 'San Francisco Bay Area', 'Boston': 'Greater Boston'}, searches=[target['name'] for target in db.document('resume-targets').values()], saved=True))
        with db.transaction() as connection:
            connection.execute("DELETE FROM documents WHERE name = 'profile'")
        self.assertEqual(self.request('/profile')['saved'], False)
        self.assertEqual(user.current()['name'], '')

    def test_a_bad_profile_is_refused_with_its_reason_and_nothing_is_written(self):
        with self.assertRaises(HTTPError) as caught:
            self.request('/profile', dict(PERSONA, timezone='Mars/Olympus'))
        self.assertEqual(caught.exception.code, 422)
        self.assertIn('timezone', json.load(caught.exception)['error'])
        self.assertEqual(db.document('profile'), PERSONA)

    def test_the_feed_adapts_to_a_different_user(self):
        persona = self.feed()
        self.assertEqual(self.request('/profile', OTHER), dict(profile=OTHER, linkedin={'Chicago': 'Greater Chicago Area'},
                                                                      searches=[target['name'] for target in db.document('resume-targets').values()], saved=True))
        other = self.feed()
        self.assertEqual([job['id'] for job in self.request('/feed')['jobs']][0], 'data-chicago')
        self.assertLess(persona['data-chicago']['score'], min(persona['agents-nyc']['score'], persona['agents-remote']['score']))
        self.assertGreater(other['data-chicago']['score'], max(other['agents-nyc']['score'], other['agents-remote']['score']))
        factors = {factor['name']: factor for factor in other['data-chicago']['factors']}
        self.assertEqual((factors['Role family']['reason'].split(';')[0], factors['Location']['reason']), ('Data engineering role', 'Chicago'))
        self.assertEqual(factors['Pay']['points'], factors['Pay']['max'])
        self.assertNotIn('Sponsor evidence', factors)
        agents = {factor['name']: factor for factor in other['agents-nyc']['factors']}
        self.assertEqual((agents['Role family']['reason'], agents['Location']['points']), ('General backend role', 0))
        remote = {factor['name']: factor for factor in other['agents-remote']['factors']}
        self.assertEqual((remote['Role family']['reason'], remote['Location']['points']), ('Title is outside data engineering', 4))

    def test_the_scan_keeps_only_their_markets_and_titles(self):
        db.put_document('profile', OTHER)
        self.assertTrue(discover.wanted('Senior Data Engineer', 'Chicago, IL', {}))
        self.assertFalse(discover.wanted('Senior Data Engineer', 'New York, NY', {}))
        self.assertFalse(discover.wanted('Senior Data Scientist', 'Chicago, IL', {}))
        self.assertFalse(discover.wanted('Senior Software Engineer, Agents', 'Chicago, IL', {}))
        self.assertEqual(eligibility.check('Contoso Data', 'Senior Data Engineer', 'Chicago, IL')[1], ['Blocked company'])

    def test_the_ai_read_describes_them_and_their_files_carry_their_name(self):
        db.put_document('profile', OTHER)
        system = judge.system()
        self.assertIn('What the candidate wants: a hands-on senior individual-contributor engineering role building data pipelines, '
                      'warehouses and streaming systems.', system)
        self.assertIn('Roles that are not a fit even when the title says data: machine learning research,', system)
        self.assertIn('Level: senior individual contributor.', system)
        self.assertNotIn('LLM', judge.rules()['rubric'])
        self.assertNotIn('no_sponsorship', judge.rules()['rubric'])
        self.assertEqual(list(judge.rules()['questions']['family']['criteria']), ['pipelines', 'ml', 'other'])
        self.assertEqual(user.file_stem('genai', 'short'), 'Riley-Example-genai-short')
        self.assertEqual(pipeline.local(datetime(2026, 11, 3, 3, tzinfo=timezone.utc)).isoformat(), '2026-11-02')


if __name__ == '__main__':
    unittest.main()
