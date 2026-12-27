import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import db
import discover
import fixtures
import insights
import pipeline
import server


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())


NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)
POSTING = 'Requirements\n- Experience building agents in Python\n- Proficiency in Rust\n'


def job(id, company, title, location, cities, pay, **fields):
    return dict(id=id, company=company, title=title, url=f'https://example.com/jobs/{id}', location=location, cities=cities,
                pay=pay, posted='2026-12-10', description=POSTING) | fields


JOBS = [
    job('a1', 'Initech', 'Senior Software Engineer, Agents', 'Seattle, WA', ['Seattle'], '$200,000 - $260,000'),
    job('a2', 'Initech', 'Staff Engineer, Agent Platform', 'Seattle, WA; New York, NY', ['Seattle', 'NYC'], '$240K - $320K',
        description=POSTING + 'Seattle: $230,000 - $300,000\nNew York: $250,000 - $330,000\n'),
    job('a3', 'Globex', 'Applied AI Engineer', 'Remote, US', ['Remote'], '$80 - $100 per hour'),
    job('a4', 'Hooli', 'Senior Agent Engineer', 'Boston, MA', ['Boston'], '$170K - $210K', stale=True),
]
SPONSORS = [dict(name='Initech', aliases=[], slugs=[], filings=900, aiFilings=40, medianWage=210000,
                 regions=dict(Bay=500, Sea=300, NYC=80, Oth=20), period='CY2025-2026', tier='strong')]
RESUME = dict(name='Sam Example', headline='Engineer', contact=[], summary='Builds agents in Python.', sections=[
    dict(title='EXPERIENCE', blocks=[dict(kind='role', text='Engineer, Initech', date='Jan 2018 – Present', bullet=False),
                                     dict(kind='paragraph', text='Built agents in Python.', date='', bullet=True)])])


class Taxes(unittest.TestCase):
    def test_federal_and_payroll_without_state_tax(self):
        # taxable 263,900: 1,240 + 4,560 + 12,166 + 23,058 + 17,424 + 2,686.25; payroll 11,439 + 4,060 + 720
        self.assertEqual(insights.taxes(280_000, 'seattle'), dict(federal=61134, payroll=16219, state=0, city=0))

    def test_new_york_city_adds_state_and_city(self):
        tax = insights.taxes(250_000, 'nyc')
        self.assertEqual((tax['state'], tax['city']), (13962, 9255))
        self.assertEqual(insights.net(250_000, 'nyc'), 159965)

    def test_california_counts_the_credit_and_disability_insurance(self):
        tax = insights.taxes(200_000, 'sanFrancisco')
        state = insights.bracket(200_000 - 5540, insights.reference['states']['CA']['brackets']) - 153 + 0.013 * 200_000
        self.assertEqual(tax['state'], round(state))

    def test_prices_restate_in_the_baseline(self):
        self.assertEqual(insights.in_baseline(100_000, 'nyc'), 100_000)
        self.assertEqual(insights.in_baseline(100_000, 'seattle'), round(100_000 * 113.750 / 111.934))

    def test_every_reference_figure_has_a_source(self):
        reference = insights.reference
        for section in (reference['federal'], reference['payroll'], *reference['states'].values(), *reference['cities'].values()):
            self.assertTrue(section['source'].startswith('https://') and section['year'])
        for place in reference['places'].values():
            self.assertTrue(place['rppSource'].startswith('https://') and place['state'] in reference['states'])


class Calculators(unittest.TestCase):
    @fixtures.profile(baseline='seattle')
    def test_offer_spreads_equity_and_counts_the_sign_on_once(self):
        result = insights.offer(dict(place='seattle', base=210_000, bonus=20_000, equity=200_000, years=4, signOn=30_000))
        self.assertEqual((result['recurring'], result['first'], result['net'], result['adjusted']), (280_000, 310_000, 202_647, 202_647))

    def test_relocation_break_even(self):
        move = dict(current=200_000, offered=250_000, spending=5_000, cost=8_000, **{'from': 'seattle', 'to': 'nyc'})
        result = insights.relocation(insights.clean(dict(move=move)))
        self.assertEqual(result, dict(netChange=11038, prices=973, yearly=10065, fiveYear=42323, months=9.5))

    def test_a_move_that_never_pays_back(self):
        move = dict(current=200_000, offered=200_000, spending=5_000, cost=8_000, **{'from': 'seattle', 'to': 'sanFrancisco'})
        self.assertIsNone(insights.relocation(insights.clean(dict(move=move)))['months'])

    def test_inputs_are_checked(self):
        for bad in (dict(move=dict(current='lots')), dict(move=dict(cost=-1)), dict(move=dict(offered=True)), dict(move=dict(to='mars')), dict(move=[])):
            with self.assertRaises(ValueError, msg=bad):
                insights.clean(bad)


class Overview(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        for name, value in {'sponsors.json': SPONSORS, 'openings.json': dict(checked=NOW.isoformat(), jobs=JOBS), 'leads.json': [],
                            'opportunity-decisions.json': {}}.items():
            Path(name).write_text(json.dumps(value))
        db.put_document('preferences', dict(floor='$220,000'))

    def test_markets_use_live_roles_and_each_market_range(self):
        view = insights.overview(NOW)
        markets = {market['name']: market for market in view['markets']}
        self.assertEqual(view['roles'], 3)
        self.assertEqual(markets['Boston']['roles'], 0)
        self.assertEqual((markets['Seattle']['roles'], markets['Seattle']['pay']['low'], markets['Seattle']['pay']['high']),
                         (2, 215_000, 280_000))
        self.assertEqual(markets['NYC']['pay']['mid'], 290_000)
        self.assertEqual(markets['Seattle']['regionFilings'], 300)
        self.assertEqual(markets['Seattle']['top'][0], dict(name='Initech', roles=2, tier='strong', filings=300))
        self.assertIsNone(markets['Remote']['pay'])
        self.assertIsNone(markets['Remote']['regionFilings'])
        self.assertEqual(markets['NYC']['places'][0]['net'], round(insights.net(290_000, 'nyc')))

    def test_a_number_counts_what_its_list_in_find_holds(self):
        twin = dict(company='Initech', title='Senior Software Engineer, Agents Core')
        jobs = JOBS + [job('a5', location='New York, NY', cities=['NYC'], pay='', **twin), job('a6', 'Umbrella', 'Engineering Manager, Agents', 'Seattle, WA', ['Seattle'], ''),
                       job('a7', 'Vandelay', 'Senior Evals Engineer, Agents', 'Seattle, WA', ['Seattle'], ''), job('a8', 'Hooli', 'Agent Engineer', 'Seattle, WA', ['Seattle'], '')]
        discover.save(dict(checked=NOW.isoformat(), jobs=jobs))
        db.put('decisions', dict(action='pass', at=NOW.isoformat()), _id='example.com/jobs/a8')
        pipeline.save([dict(id='a7', company='Vandelay', title='Senior Evals Engineer, Agents', url='https://example.com/jobs/a7', stage='Saved')])
        view = insights.overview(NOW)
        markets = {market['name']: market['roles'] for market in view['markets']}
        # a manager's role and a saved one are listed, a passed one is not, and a twin counts in the market the other isn't in
        self.assertEqual((view['roles'], markets['Seattle'], markets['NYC']), (5, 4, 2))
        self.assertEqual({row['name']: row['roles'] for row in view['families']}['Evals'], 1)

    def test_remote_pay_without_a_place_is_counted_from_the_baseline(self):
        self.assertEqual([place['place'] for place in insights.market('Remote', [], {})['places']], ['nyc'])
        self.assertEqual(insights.market('Boston', [], {})['places'], [])

    @fixtures.profile(pay=dict(target=300_000, floor=220_000))
    def test_pay_reads_the_floor_from_the_profile(self):
        pay = insights.overview(NOW)['pay']
        self.assertEqual(pay['floor'], 220_000)
        self.assertEqual({row['label']: (row['below'], row['straddle'], row['above']) for row in pay['levels']},
                         {'Senior': (0, 1, 0), 'Staff': (0, 0, 1)})

    def test_skills_without_a_master_use_the_catalog(self):
        skills = insights.overview(NOW)['skills']
        self.assertEqual(skills['source'], 'catalog')
        self.assertIn('Rust', {row['name'] for row in skills['rows']})

    def test_skills_with_a_master_use_coverage(self):
        fixtures.master(1, dict(document=RESUME))
        skills = insights.overview(NOW)['skills']
        rows = {row['name']: row for row in skills['rows']}
        self.assertEqual(skills['source'], 'resume')
        self.assertEqual((rows['Rust']['gap'], rows['Rust']['covered']), (3, False))
        self.assertTrue(rows['Python']['covered'])
        self.assertEqual(skills['learn'][0]['name'], 'Rust')

    def test_routes(self):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)

        def request(path, body=None):
            Thread(target=httpd.handle_request, daemon=True).start()
            headers = {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'}
            data = None if body is None else json.dumps(body).encode()
            with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}{path}', data, headers), timeout=10) as response:
                return json.loads(response.read())

        self.assertEqual(request('/insights')['inputs'], dict(move={}))
        db.put_document('insights-inputs', dict(offers=[dict(place='seattle', base=200_000)], move={}))
        saved = request('/insights/calculate', dict(move=dict(current=200_000, offered=250_000), offers=[]))
        self.assertEqual(saved['results']['move']['months'], 0)
        self.assertEqual(request('/insights')['inputs']['move']['offered'], 250_000)
        self.assertEqual(db.document('insights-inputs')['offers'], [dict(place='seattle', base=200_000)])
        with self.assertRaises(HTTPError) as caught:
            request('/insights/calculate', dict(move=dict(current=10 ** 9)))
        self.assertEqual(caught.exception.code, 422)


if __name__ == '__main__':
    unittest.main()
