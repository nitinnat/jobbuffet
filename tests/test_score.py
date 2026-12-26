import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from unittest import mock
from urllib.request import Request, urlopen

import db
import discover
import fixtures
import immigration
import pipeline
import score
import setup
import server
import user

# these tests read the rules as an H-1B holder needing a transfer; test_immigration covers the other statuses
transfer = mock.patch('immigration.current', lambda: immigration.resolve(dict(immigration=dict(status='h1b_transfer'))))


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())
    unittest.enterModuleContext(transfer)


TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
STRONG = dict(name='Anthropic', tier='strong', filings=432, aiFilings=330, medianWage=209082, period='CY2025-2026')
SOME = dict(STRONG, name='Glean', tier='some', filings=60)


def job(title, **fields):
    base = dict(id=title, company='Acme', title=title, url='', location='San Francisco, CA', cities=['Bay Area'],
                posted='2026-12-14', pay='See posting', description='', sponsor=None)
    return dict(base, **fields)


EVIDENCE = ('Own the agent runtime: agents call tools over MCP, with retrieval and reranking, evals for every agent '
            'release, LLM routing, and sandboxed code execution on Kubernetes for multi-tenant agents.')
ROBLOX = ('For US based roles only, please note the Company may not be able to employ candidates for this role who have United '
          'States work authorization related to certain U.S. visa categories, or support future H-1B sponsorship at this time.')
CAPITAL_ONE = 'Capital One will consider sponsoring a new qualified applicant for employment authorization for this position.'
AGENT_PLATFORM = job('Senior Software Engineer, Agent Platform', company='Anthropic', sponsor=STRONG,
                     location='Remote - US', cities=['Remote'], pay='$280,000 — $320,000',
                     description=EVIDENCE)
OLD_BACKEND = job('Senior Backend Engineer', posted='2026-08-17', description='Build payment APIs.')
ANDROID = job('Android Engineer, Plugin Developer Platform', sponsor=STRONG, posted='2026-11-15', pay='$230K - $385K')
GENOMICS = job('Applied Scientist, Life Sciences - Genomics', sponsor=STRONG, location='Remote - US', cities=['Remote'],
               posted='2026-12-10')
AGENTS = job('Software Engineer, Agents', company='Glean', sponsor=SOME, posted='2026-12-01', pay='$160K - $230K')
DATA_PLATFORM = job('Principal Engineer, Data Platform', visaText='We do sponsor visas.', location='Boston, MA', cities=['Boston'],
                    posted='', pay='')


def points(item, name):
    return next(f['points'] for f in score.score(item, TODAY)[1] if f['name'] == name)


class Pinned(unittest.TestCase):
    def test_scores(self):
        for item, expected in [(AGENT_PLATFORM, 98), (OLD_BACKEND, 41), (ANDROID, 60), (GENOMICS, 60), (AGENTS, 76),
                               (DATA_PLATFORM, 40)]:
            total, factors = score.score(item, TODAY)
            self.assertEqual(total, expected, item['title'])
            self.assertEqual(min(sum(f['points'] for f in factors), factors[0].get('cap', 100)), total)
            self.assertTrue(all(0 <= f['points'] <= f['max'] and f['reason'] for f in factors))

    def test_weights_sum_to_100(self):
        self.assertEqual(sum(score.config[key]['max'] for key in ['role', 'seniority', 'sponsor', 'location', 'freshness', 'pay']), 100)

    def test_thresholds(self):
        self.assertGreaterEqual(score.score(AGENT_PLATFORM, TODAY)[0], 85)
        self.assertLess(score.score(OLD_BACKEND, TODAY)[0], 50)

    def test_target_roles_outrank_loose_titles(self):
        targets = ['Software Engineer, Agents', 'Applied AI Engineer', 'Staff Software Engineer, AI Platform',
                   'Forward Deployed Engineer, Applied AI', 'AI Engineer, Evals']
        loose = ['AI Policy Lead', 'Android Engineer, Plugin Developer Platform', 'Applied Scientist, Life Sciences - Genomics',
                 'Senior Neuroengineer', 'Senior Software Engineer, Data Platform']
        lowest = min(score.score(job(title), TODAY)[0] for title in targets)
        for title in loose:
            self.assertLess(score.score(job(title), TODAY)[0] + 10, lowest, title)


class PoorFit(unittest.TestCase):
    """The work itself decides whether a role can look like a good match."""
    text = 'Review contracts, keep the vendor list and answer questions from other teams. ' * 20

    def analyst(self):
        profile, _ = setup.build(dict(name='Sam Example', github='', track='data', targets=['analytics'], level='mid', markets=['Chicago'], remote=True, pay={}))
        return mock.patch.object(user, 'current', lambda: profile)

    def rated(self, title, description=text, **fields):
        return score.score(job(title, description=description, location='Chicago, IL', cities=['Chicago'], **fields), TODAY,
                           immigration.resolve({}))

    def test_a_shared_title_over_other_work_is_capped_and_real_work_is_not(self):
        with self.analyst():
            total, factors = self.rated('Legal Operations Analyst')
            self.assertIn('barely mentions data work', factors[0]['reason'])
            self.assertEqual((total, factors[0]['cap']), (60, 60))
            for title in ('Data Analyst', 'Analytics Engineer'):
                self.assertGreater(self.rated(title)[0], 60, title)
            total, factors = self.rated('Operations Analyst', self.text + 'SQL, dbt and Airflow pipelines into Snowflake.')
            self.assertGreater(total, 60)
            self.assertNotIn('cap', factors[0])

    def test_engineers_whose_posting_says_little_keep_their_score(self):
        for title in ('Senior AI Engineer', 'Staff Tech Lead, LLM Platform', 'Member of Technical Staff, Agents'):
            total, factors = score.score(job(title, sponsor=STRONG, description=self.text), TODAY)
            self.assertIn('barely mentions', factors[0]['reason'])
            self.assertEqual(total, sum(factor['points'] for factor in factors), title)
            self.assertGreater(total, 60)

    def test_a_connection_does_not_lift_it_over_the_cap_and_an_ai_read_may(self):
        rated = lambda **more: dict(id='a', company='Acme', score=60, factors=[dict(cap=60)], **more)
        jobs = [rated(), rated(judge=dict(fit='good'))]
        score.boost(jobs, (str.lower, dict(acme=[dict(messaged=None)])))
        self.assertEqual([job['score'] for job in jobs], [60, 63])

    def test_no_score_is_below_zero(self):
        with self.analyst():
            total, factors = self.rated('Staff Robotics Engineer', posted='2026-01-01')
        self.assertLess(sum(factor['points'] for factor in factors), 0)
        self.assertEqual(total, 0)


class ListedPay(unittest.TestCase):
    def test_a_range_for_another_country_is_passed_over(self):
        for text, expected in {
            'US based applicants: $97,600 - $139,000 USD. Toronto based applicants: $125,320 - $142,783 CAD.': '$97,600 - $139,000',
            'Canada: $120,000 - $140,000 a year. United States: $150,000 - $190,000 a year.': '$150,000 - $190,000',
            'Canada: CA$238,250 – CA$382,250 base. United States: $170,350 – $275,550 base': '$170,350 – $275,550',
            'The Canadian range is $120,000 - $140,000.': None,
            'Open to people in the US and Canada. The range is $150,000 - $190,000.': '$150,000 - $190,000',
            'Base salary $180K – $220K, and a $15,000 - $20,000 bonus': '$180K – $220K',
        }.items():
            self.assertEqual(score.listed_pay(text), expected, text)

    def test_the_market_lines_leave_out_other_currencies(self):
        text = 'Remote US: $97,600 - $139,000\nRemote Canada: $125,320 - $142,783 CAD'
        self.assertEqual(score.posted_pay(job('AI Engineer', description=text, cities=['Remote'])), ([97_600, 139_000], 'Remote'))


class RoleFamily(unittest.TestCase):
    def test_senior_alone_earns_nothing(self):
        self.assertEqual(points(job('Senior Engineer'), 'Role family'), 0)
        self.assertEqual(points(job('Senior Android Engineer'), 'Role family'), 0)
        self.assertEqual(points(job('Senior Backend Engineer'), 'Role family'), points(job('Backend Engineer'), 'Role family'))

    def test_tiers(self):
        for title, expected in {
            'Software Engineer, Agentic Runtime': 24,
            'Member of Technical Staff, Enterprise Evals Platform': 24,
            'Senior/Staff Software Engineer, Search & Retrieval Infrastructure': 24,
            'Software Engineer, Inference Platform': 16,
            'Staff Software Engineer, Developer Productivity': 16,
            'Senior Machine Learning Engineer': 10,
            'Senior Software Engineer, Distributed Systems': 5,
            'Research Engineer, Agentic Systems': 10,
            'Senior AI Software Engineer, Perception': 0,
            'Staff Machine Learning Engineer, Ads Bidding & Pacing': 0,
            'Frontend Engineer, AI Observability & Evals Platform': 5,
            'Human Neuroscientist': 0,
            'Forward Deployed Engineer, Inference': 16,
            'Partner Applied AI Engineer, Google Cloud': 5,
            'Staff Applied AI Engineer - Pre-Sales': 5,
        }.items():
            self.assertEqual(points(job(title), 'Role family'), expected, title)

    def test_other_domain_word_does_not_demote_a_backed_core_title(self):
        for title in ['Machine Learning Engineer, Enterprise Brain', 'Staff Software Engineer, Agentic Analytics']:
            self.assertEqual(points(job(title), 'Role family'), 5, title)
            self.assertEqual(points(job(title, description=EVIDENCE), 'Role family'), 28, title)
        self.assertEqual(points(job('Frontend Engineer, Agents', description=EVIDENCE), 'Role family'), 5)

    def test_research_engineer_on_agent_systems_drops_one_tier_when_backed(self):
        for title in ['Research Engineer, Agentic Systems', 'Staff Research Engineer, Multi-Agent Scaling']:
            self.assertEqual(points(job(title), 'Role family'), 10, title)
            self.assertEqual(points(job(title, description=EVIDENCE), 'Role family'), 20, title)

    def test_developer_relations_posting_is_not_core(self):
        text = EVIDENCE + ' Technical writing is a core part of the job, alongside developer relations.'
        self.assertEqual(points(job('AI Engineer', description=text), 'Role family'), 5)

    def test_description_adds_within_cap(self):
        self.assertEqual(points(job('Applied AI Engineer', description='Build agents and evals for agents.'), 'Role family'), 25)
        self.assertEqual(points(job('Applied AI Engineer', description=EVIDENCE), 'Role family'), 28)
        self.assertEqual(points(job('Software Engineer, Inference Platform', description=EVIDENCE), 'Role family'), 20)
        self.assertEqual(points(job('Senior Backend Engineer', description=EVIDENCE), 'Role family'), 5)

    def test_strong_postings_do_not_all_reach_the_cap(self):
        scores = [score.score(dict(AGENT_PLATFORM, description='Build agents. ' * count, posted=posted), TODAY)[0]
                  for count, posted in ((40, '2026-12-15'), (20, '2026-12-15'), (10, '2026-12-15'), (10, '2026-12-01'), (10, '2026-11-20'))]
        self.assertEqual(scores, [100, 99, 98, 97, 96])

    def test_core_title_needs_a_posting_that_backs_it(self):
        finance = 'Own the financial planning platform, dashboards and close cycles for the finance team. ' * 15
        self.assertEqual(points(job('AI Engineer', description=finance), 'Role family'), 16)
        self.assertEqual(points(job('AI Engineer', description=finance + EVIDENCE), 'Role family'), 28)

    def test_supply_chain_halves(self):
        self.assertEqual(points(job('Applied AI Engineer, Supply Chain'), 'Role family'), 12)
        for text in ['Harden our supply chain: SBOMs and signed artifacts. Supply chain security matters.',
                     'You will support Finance, Supply Chain and Legal. Supply Chain is our largest internal customer.']:
            total, reason = score.role(job('Applied AI Engineer', description=text))
            self.assertEqual(total, 24, text)
            self.assertNotIn('avoid', reason)


class Seniority(unittest.TestCase):
    def test_levels(self):
        for title, expected in {
            'Senior Software Engineer, Agents': 20,
            'Sr. Software Engineer, Agents': 20,
            'Staff+ Software Engineer, Agents': 20,
            'Member of Technical Staff, Agents': 20,
            'Founding AI Engineer': 20,
            'Staff / Senior Staff Software Engineer, AI Systems': 20,
            'Software Engineer, Agents': 16,
            'Principal Engineer, LLM': 12,
            'Sr. Staff Software Engineer, AI Platform': 12,
            'Data Scientist II, Applied ML': 10,
            'Junior AI Engineer': 4,
            'Distinguished Engineer, Machine Learning': 5,
            'Engineering Manager, AI Agents': 0,
            'Director of Engineering, Agents': 0,
        }.items():
            self.assertEqual(points(job(title), 'Seniority fit'), expected, title)

    def test_stated_years_apply_at_every_level(self):
        for title, text, expected in [
            ('Staff Software Engineer, Agents', '12+ years of experience.', 12),
            ('Staff Software Engineer, Agents', '8+ years of experience.', 20),
            ('Principal Engineer AI/ML Platform', '12+ years of experience.', 6),
            ('Sr. Staff Software Engineer, Agentic Applications', '12+ years of experience.', 6),
            ('Principal Engineer AI/ML Platform', '8+ years of experience.', 12),
            ('Software Engineer, API Agents', '7+ years of experience.', 20),
            ('AI Engineer - Data and Evals', '5+ years of experience.', 20),
            ('Software Engineer, Agentic Runtime', '3+ years of experience.', 16),
            ('Software Engineer, Agents', '10+ years of experience.', 12),
        ]:
            self.assertEqual(points(job(title, description=text), 'Seniority fit'), expected, (title, text))

    def test_stated_years_are_read_in_any_case(self):
        title = 'Principal Member of Technical Staff (PMTS) / Staff Software Engineer - Agentic Operations'
        self.assertEqual(score.seniority(job(title, description='10+ Years of software engineering experience.')),
                         (12, 'Member of Technical Staff IC level, but asks for 10+ years'))

    def test_lead_is_ic_level_only_for_engineers(self):
        for title, expected in {'AI Policy Lead': 10, 'Product Strategy Lead, AI': 10, 'Member of Technical Staff, Tech Lead': 20,
                                'Lead Engineer, AI Agents': 20, 'Engineering Leader, GenAI': 0}.items():
            total, reason = score.seniority(job(title))
            self.assertEqual(total, expected, title)
            self.assertNotIn('Lead IC level', reason if expected < 20 else '')


class Sponsor(unittest.TestCase):
    def test_tiers_and_posting_text(self):
        thin = dict(STRONG, tier='thin', filings=3)
        none = dict(name='GitLab', tier='none', filings=None, note='Policy: does not support H-1B transfers')
        for fields, expected in [
            (dict(sponsor=STRONG), 20), (dict(sponsor=SOME), 14), (dict(sponsor=thin), 9), (dict(sponsor=None), 6),
            (dict(sponsor=none), 0),
            (dict(sponsor=SOME, visaText='Visa sponsorship: We do sponsor visas!'), 17),
            (dict(sponsor=SOME, visa='Conditional'), 14),
            (dict(sponsor=None, visa='Unconfirmed'), 6),
            (dict(sponsor=STRONG, description=ROBLOX), 15),
            (dict(sponsor=SOME, description=CAPITAL_ONE), 14),
            (dict(sponsor=SOME, description='We support H-1B transfers for engineers already in the US.'), 19),
            (dict(sponsor=SOME, visa='Recruiter says yes'), 19),
            (dict(sponsor=STRONG, visa='Recruiter says no'), 0),
            (dict(sponsor=SOME, caution='Export-control eligibility may apply'), 11),
            (dict(sponsor=SOME, caution='Export-control eligibility may apply · Clearance preferred'), 8),
        ]:
            self.assertEqual(points(job('AI Engineer', **fields), 'Sponsor evidence'), expected, fields)

    def test_will_consider_sponsoring_is_conditional_not_an_offer(self):
        points, reason = score.sponsor(job('Staff Engineer', sponsor=SOME, description='4+ years of experience\n' + CAPITAL_ONE))
        self.assertEqual((points, reason), (14, '60 H-1B filings in 2025-26, 330 for AI or ML roles; posting says sponsorship is conditional'))

    def test_an_offer_that_cannot_promise_success_is_still_an_offer(self):
        text = "Visa sponsorship: We do sponsor visas! However, we aren't able to successfully sponsor visas for every role and every candidate."
        self.assertEqual(score.sponsor(job('AI Engineer', sponsor=SOME, description=text)),
                         (17, '60 H-1B filings in 2025-26, 330 for AI or ML roles; posting says it sponsors visas'))
        self.assertEqual(score.sponsor(job('AI Engineer', sponsor=SOME, description='We can sponsor visas for the right person.'))[0], 14)

    def test_approved_petitions_stand_in_for_missing_filings(self):
        amazon = dict(name='Amazon', tier='some', filings=None, aiFilings=None, period='CY2025-2026',
                      approvals=dict(period='FY2023', total=4983, entities={}))
        self.assertEqual(score.sponsor(job('AI Engineer', sponsor=amazon)),
                         (14, '4,983 approved H-1B petitions in FY2023, LCA filings missing from the data'))

    def test_reason_names_filings(self):
        reason = score.sponsor(job('AI Engineer', sponsor=STRONG))[1]
        self.assertEqual(reason, '432 H-1B filings in 2025-26, 330 for AI or ML roles')

    def test_a_record_from_dol_lcas_names_only_the_lcas(self):
        derived = dict(name='Acme', tier='some', filings=None, aiFilings=None, period='FY2026', approvals=None)
        filed = dict(year='FY2026', h1b=76, perm=0)
        self.assertEqual(score.sponsor(job('AI Engineer', sponsor=derived, dol=filed))[1], '76 H-1B LCAs in DOL FY2026')

    def test_employer_missing_from_the_data_is_unknown_not_a_non_filer(self):
        self.assertEqual(score.sponsor(job('AI Engineer'))[1], 'Not in the H-1B filing data, sponsorship unknown')
        listed = dict(name='Acme', tier='unknown', filings=None)
        self.assertEqual(score.sponsor(job('AI Engineer', sponsor=listed))[1], 'No H-1B filings on record')


class Others(unittest.TestCase):
    def test_location(self):
        for fields, expected in [
            (dict(cities=['Remote', 'Bay Area']), 10), (dict(cities=['NYC']), 10), (dict(cities=['Boston']), 7),
            (dict(cities=[], location='Austin, TX'), 2), (dict(cities=None, location='Remote US, occasional travel'), 10),
        ]:
            self.assertEqual(points(job('AI Engineer', **fields), 'Location'), expected, fields)

    def test_remote_flag_on_a_hybrid_office_role_scores_the_named_market(self):
        flagged = dict(location='San Francisco · Seattle · US - Remote', cities=['Remote', 'Bay Area', 'Seattle'])
        hybrid = 'This role is based in our SF or Seattle office. We use a hybrid work model of 3 days in the office per week.'
        self.assertEqual(score.location(job('AI Engineer', **flagged, description=hybrid)),
                         (7, 'Bay Area or Seattle, hybrid or in-office per the posting'))
        self.assertEqual(score.location(job('AI Engineer', **flagged, description='Work from anywhere in the US.')),
                         (10, 'Remote US'))
        self.assertEqual(score.location(job('AI Engineer', **flagged, description='Hybrid search and hybrid cloud serving.')),
                         (10, 'Remote US'))
        self.assertEqual(score.location(job('AI Engineer', location='Remote', cities=['Remote'], description=hybrid))[0], 2)
        self.assertEqual(score.location(job('AI Engineer', cities=['Seattle', 'Bay Area', 'Boston']))[1], 'Seattle, Bay Area or Boston')

    def test_freshness_loses_a_point_every_ten_days_then_decays_to_zero_at_90_and_goes_negative_after_120(self):
        for posted, expected in [('2026-12-15', 15), ('2026-12-06', 15), ('2026-12-05', 14), ('2026-11-15', 12), ('2026-10-16', 8), ('2026-09-16', 0),
                                 ('2026-08-17', 0), ('2026-08-16', -15), ('2025-01-01', -15), ('', 4)]:
            self.assertEqual(points(job('AI Engineer', posted=posted), 'Freshness'), expected, posted)
        self.assertEqual(score.freshness(job('AI Engineer'), TODAY)[1], 'Posted 1 day ago')
        self.assertEqual(score.freshness(job('AI Engineer', posted='2025-10-29'), TODAY),
                         (-15, 'Posted 412 days ago: likely evergreen or filled'))

    def test_a_stale_posting_scores_at_least_15_below_its_fresh_copy(self):
        fresh, stale = AGENT_PLATFORM, dict(AGENT_PLATFORM, posted='2025-10-29')
        self.assertGreaterEqual(score.score(fresh, TODAY)[0] - score.score(stale, TODAY)[0], 15)
        self.assertEqual(score.score(dict(AGENT_PLATFORM, posted=''), TODAY)[0], score.score(fresh, TODAY)[0] - 11)

    def test_pay(self):
        for text, expected in [('$280,000 — $320,000', 5), ('$160–200k', 0), ('$120K - $150K', 0), ('See posting', 3),
                               ('$175K–$265K + 0.75–2.25%', 2), ('£90,000 - £120,000', 3), ('CA$250K - CA$535K', 3), ('$168.4K - $252.6K', 1),
                               ('$187K - $236.5K', 1), ('$153K - $193.5K', 0), ('$229,900 - $262,400', 3),
                               ('$250K - $405K', 5), ('$240K - $300K', 4), ('$200K - $400K', 5)]:
            self.assertEqual(points(job('AI Engineer', pay=text), 'Pay'), expected, text)
        self.assertEqual(score.pay(job('AI Engineer', pay='$168.4K - $252.6K'))[1], 'Base $168.4K-$252.6K')
        self.assertEqual(score.pay(job('AI Engineer', pay='$187K - $236.5K'))[1], 'Base $187K-$236.5K')

    def test_no_range_topping_out_under_250k_earns_full_pay(self):
        for low in range(100, 250, 10):
            for high in range(low, 250, 10):
                self.assertLess(points(job('AI Engineer', pay=f'${low}K - ${high}K'), 'Pay'), score.config['pay']['max'])
        self.assertLess(score.score(dict(AGENT_PLATFORM, pay='$244,700 - $249,900'), TODAY)[0], 100)

    def test_pay_reads_the_range_listed_for_the_users_market(self):
        listed = ('Salaries for this role are listed below, by location.\nMcLean, VA: $229,900 - $262,400 for AI Engineer 5\n'
                  'New York, NY: $250,800 - $286,200 for AI Engineer 5\nCambridge, MA: $209,000 - $238,500 for AI Engineer 5\n'
                  'Remote (Regardless of Location): $214,000 - $244,200 for AI Engineer 5\n'
                  'Toronto: $150,000 - $170,000 CAD\nBenefits start on day one.')
        role = job('AI Engineer 5', pay='$229,900 - $262,400', description=listed)
        for cities, expected in [(['NYC'], (4, 'Base $250.8K-$286.2K, NYC range')),
                                 (['Boston', 'NYC'], (4, 'Base $250.8K-$286.2K, NYC range')),
                                 (['Seattle', 'Boston'], (2, 'Base $209K-$238.5K, Boston range')),
                                 (['Remote', 'NYC'], (2, 'Base $214K-$244.2K, Remote range')),
                                 (['Seattle'], (3, 'Base $229.9K-$262.4K')), ([], (3, 'Base $229.9K-$262.4K'))]:
            self.assertEqual(score.pay(dict(role, cities=cities)), expected, cities)
        self.assertEqual(score.pay(dict(role, cities=['NYC'], description=listed.replace('\n', ' '))), (3, 'Base $229.9K-$262.4K'))

    def test_canonical_matches_client(self):
        for url, expected in {
            'https://job-boards.greenhouse.io/anthropic/jobs/5437172008': 'job-boards.greenhouse.io:5437172008',
            'https://about.nextdoor.com/careers-list/?gh_jid=8399912&utm_source=x': 'about.nextdoor.com:8399912',
            'https://jobs.ashbyhq.com/acme/ab-12/?utm_source=x&team=ai': 'jobs.ashbyhq.com/acme/ab-12?team=ai',
            'mailto:jobs@example.com': '',
        }.items():
            self.assertEqual(score.canonical(url), expected)


class Today(unittest.TestCase):
    def setUp(self):
        self.jobs = [job(f'Senior Software Engineer, Agents {n}', id=f'a{n}', company='Anthropic', sponsor=STRONG,
                         url=f'https://example.com/jobs/1000{n}') for n in range(4)]
        self.jobs += [job(f'Applied AI Engineer {n}', id=f'c{n}', company=f'Company {n}',
                          url=f'https://example.com/c/{n}') for n in range(12)]

    def today(self, extra=(), decisions=(), leads=()):
        return score.today(self.jobs + list(extra), dict.fromkeys(decisions, {}), list(leads), NOW)

    def test_size_cap_and_order(self):
        result = self.today()
        scores = [item['score'] for item in result['jobs']]
        self.assertEqual(len(result['jobs']), 10)
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(sum(item['company'] == 'Anthropic' for item in result['jobs']), 2)
        self.assertEqual(result['scanned'], 16)
        self.assertEqual(result['generated'], NOW.isoformat())
        for item in result['jobs']:
            self.assertEqual(sum(f['points'] for f in item['factors']), item['score'])
            self.assertTrue(2 <= len(item['reasons']) <= 4)

    def test_fresh_counts_live_roles_first_seen_in_the_last_day(self):
        seen = lambda hours, **fields: job('Applied AI Engineer', firstSeen=(NOW - timedelta(hours=hours)).isoformat(), **fields)
        result = score.pick([], [seen(2, id='new'), seen(23, id='today'), seen(30, id='old'), seen(1, id='gone', stale=True), job('x')], NOW)
        self.assertEqual((result['fresh'], result['scanned']), (2, 4))

    def test_reasons_are_plain(self):
        top = score.today([AGENT_PLATFORM], {}, [], NOW)['jobs'][0]
        self.assertEqual(top['reasons'], ['Agents role; posting covers agents, Kubernetes or sandboxing, retrieval',
                                          '432 H-1B filings in 2025-26, 330 for AI or ML roles', 'Posted 1 day ago'])

    def test_reasons_end_with_one_caveat(self):
        def last(item):
            return score.today([item], {}, [], NOW)['jobs'][0]['reasons'][-1]
        self.assertEqual(last(dict(AGENT_PLATFORM, caution='Export-control eligibility may apply · Clearance preferred')),
                         'Export-control eligibility may apply')
        self.assertEqual(last(dict(AGENT_PLATFORM, sponsor=None)), 'Not in the H-1B filing data, sponsorship unknown')
        self.assertEqual(last(dict(AGENT_PLATFORM, title='Principal Engineer, Agent Platform')),
                         'Principal level, a stretch')
        self.assertIn('role', score.today([job('Member of Technical Staff, Search')], {}, [], NOW)['jobs'][0]['reasons'][0])

    def test_saved_alternate_url_excludes_the_role(self):
        merged = dict(self.jobs[0], alternates=[dict(id='alt', url='https://example.com/jobs/99999', location='NYC')])
        result = score.today([merged], {}, [dict(id='x', url='https://example.com/jobs/99999')], NOW)
        self.assertEqual(result['jobs'], [])

    def test_passed_role_stays_out_under_its_alternate_url(self):
        role = dict(self.jobs[0], id='b', url='https://example.com/jobs/20002')
        passed = {'example.com:20001': dict(reason='', date='', keys=['example.com:20002'])}
        self.assertEqual(score.today([role], passed, [], NOW)['jobs'], [])
        self.assertEqual(score.today([role], {'example.com:20002': {}}, [], NOW)['jobs'], [])
        merged = dict(role, alternates=[dict(id='a', url='https://example.com/jobs/20001', location='NYC')])
        self.assertEqual(score.today([merged], {'example.com:20001': {}}, [], NOW)['jobs'], [])
        self.assertEqual(len(score.today([role], {'example.com:20001': {}}, [], NOW)['jobs']), 1)

    def test_saved_role_stays_out_under_its_alternate_url(self):
        role = dict(self.jobs[0], id='b', url='https://example.com/jobs/20002')
        alternates = [dict(id='b', url='https://example.com/jobs/20002', location='NYC')]
        lead = dict(id='a', url='https://example.com/jobs/20001', company='Other', title='Other')
        self.assertEqual(score.today([role], {}, [dict(lead, alternates=alternates)], NOW)['jobs'], [])
        self.assertEqual(len(score.today([role], {}, [lead], NOW)['jobs']), 1)

    def test_open_lead_takes_its_company_and_title(self):
        role = dict(self.jobs[0], id='b', url='https://example.com/jobs/20002')
        lead = dict(id='a', url='https://example.com/jobs/20001', company='Anthropic, Inc.', title=role['title'].upper())
        self.assertEqual(score.today([role], {}, [dict(lead, stage='Applied')], NOW)['jobs'], [])
        self.assertEqual(len(score.today([role], {}, [dict(lead, stage='Closed')], NOW)['jobs']), 1)

    def test_excludes_passed_saved_and_duplicates(self):
        first, second = [item['id'] for item in self.today()['jobs'][:2]]
        result = self.today(extra=[dict(self.jobs[1], id='dup', url='https://example.com/jobs/10001?utm_source=x')],
                            decisions=['example.com:10000'], leads=[dict(id='x', url='https://example.com/jobs/10001/')])
        ids = [item['id'] for item in result['jobs']]
        self.assertEqual({first, second}, {'a0', 'a1'})
        self.assertFalse({'a0', 'a1', 'dup'} & set(ids))
        self.assertEqual(ids[:2], ['a2', 'a3'])

    def test_excludes_managers_old_stale_and_non_sponsors(self):
        none = dict(name='GitLab', tier='none', filings=None, note='Policy: does not support H-1B transfers')
        extra = [
            job('Engineering Manager, AI Agents', id='manager', company='Scale AI', sponsor=STRONG),
            job('Director, Applied AI Engineering', id='director', company='OpenAI', sponsor=STRONG),
            job('Applied AI Delivery Lead', id='lead', company='Sierra', sponsor=STRONG),
            job('Senior Software Engineer, Agents', id='old', company='Databricks', sponsor=STRONG, posted='2026-09-01'),
            job('Senior Software Engineer, Agents', id='stale', company='Cohere', sponsor=STRONG, stale=True),
            job('Senior Software Engineer, Agents', id='gitlab', company='GitLab', sponsor=none),
            job('Senior Software Engineer, Agents', id='undated', company='Harvey', sponsor=STRONG, posted=''),
        ]
        ids = {item['id'] for item in self.today(extra)['jobs']}
        self.assertFalse({'manager', 'director', 'lead', 'old', 'stale', 'gitlab'} & ids)
        self.assertIn('undated', ids)

    def test_the_queue_keeps_to_the_role_families(self):
        extra = [job('Research Engineer, Agents', id='agents'), job('Senior Software Engineer', id='generic', company='Contoso'),
                 job('Research Scientist, Pretraining', id='research', company='Fabrikam'),
                 job('Software Engineer, Perception', id='perception', company='Litware'),
                 job('Robotics Technician', id='unnamed', company='Tailspin')]
        self.assertEqual({item['id'] for item in score.today(extra, {}, [], NOW)['jobs']}, {'agents', 'generic'})

    def test_a_profile_with_no_weight_elsewhere_keeps_the_queue_to_its_markets(self):
        extra = [job('Software Engineer, Agents', id='nyc', location='New York, NY', cities=['NYC']),
                 job('Software Engineer, Agents', id='austin', company='Contoso', location='Austin, TX', cities=[]),
                 job('Software Engineer, Agents', id='remote', company='Fabrikam', location='Remote - US', cities=['Remote']),
                 job('Software Engineer, Agents', id='moved', company='Litware', location='Seattle, WA', cities=['Chicago'])]
        self.assertEqual(len(score.today(extra, {}, [], NOW)['jobs']), 4)
        with fixtures.profile(elsewhere=0):
            self.assertEqual({item['id'] for item in score.today(extra, {}, [], NOW)['jobs']}, {'nyc', 'remote', 'moved'})
        with fixtures.profile(elsewhere=0, remote=None):
            self.assertEqual({item['id'] for item in score.today(extra, {}, [], NOW)['jobs']}, {'nyc', 'moved'})

    def test_rows_carry_the_decision_key_and_caveat(self):
        stretch = job('Staff Software Engineer, AI Agents', id='stretch', company='Stretch', sponsor=STRONG,
                      url='https://example.com/jobs/20000?utm_source=x', description=EVIDENCE + ' 10+ years of experience.')
        plain = job('Senior Software Engineer, AI Agents', id='plain', company='Plain', sponsor=STRONG, url='',
                    description=EVIDENCE)
        rows = {item['id']: item for item in self.today([stretch, plain])['jobs']}
        self.assertEqual(rows['stretch']['key'], 'example.com:20000')
        self.assertEqual(rows['plain']['key'], 'plain')
        self.assertEqual(rows['stretch']['caveat'], rows['stretch']['reasons'][-1])
        self.assertIn('10+ years', rows['stretch']['caveat'])
        self.assertIsNone(rows['plain']['caveat'])
        self.assertNotIn('stretch', {item['id'] for item in self.today([stretch], decisions=[rows['stretch']['key']])['jobs']})


class Rows(unittest.TestCase):
    def test_rows_carry_first_seen_and_the_pass_reason(self):
        jobs = [job('Senior AI Engineer', id='passed', url='https://example.com/jobs/a', firstSeen='2026-12-14T08:00:00+00:00',
                    alternates=[dict(url='https://example.com/jobs/b')]),
                job('Staff AI Engineer', id='copy', url='https://example.com/jobs/b', firstSeen='2026-12-15'),
                job('Founding Engineer', id='quiet', url='https://example.com/jobs/c'),
                job('Lead AI Engineer', id='open', firstSeen='2026-12-01')]
        decisions = {'example.com/jobs/a': dict(reason='Seniority', keys=['example.com/jobs/b']),
                     'example.com/jobs/c': dict(reason='')}
        rows = {row['id']: row for row in score.rows(jobs, decisions, [])}
        self.assertEqual({id: (row['firstSeen'], row['status'], row['reason']) for id, row in rows.items()},
                         {'passed': ('2026-12-14T08:00:00+00:00', 'Passed', 'Seniority'),
                          'copy': ('2026-12-15', 'Passed', 'Seniority'),
                          'quiet': (None, 'Passed', None),
                          'open': ('2026-12-01', None, None)})

    def test_rows_carry_the_read_with_its_first_two_gaps_only(self):
        read = dict(fit='stretch', score=48, reason='You have built agents but not at this scale.', gaps=['Rust', 'Kubernetes', 'Go'],
                    seniority='senior', handsOn=True, flags=[], evidence={}, model='fake', at='2026-12-15', delta=-12, disagrees=True, stale=False)
        judged, unread = score.rows([job('Senior AI Engineer', judge=read), job('Staff AI Engineer')], {}, [])
        self.assertEqual(judged['judge'], dict(fit='stretch', model='fake', score=48, reason='You have built agents but not at this scale.',
                                               disagrees=True, stale=False, gaps=['Rust', 'Kubernetes']))
        self.assertIsNone(unread['judge'])


class Collapse(unittest.TestCase):
    def role(self, title, id, company='Capital One', **fields):
        return job(title, id=id, company=company, url=f'https://example.com/r/{id}', **fields)

    def setUp(self):
        self.jobs = [self.role('AI Engineer 5 (Gen AI Platform Services: Agentic AI)', 'c1', description=EVIDENCE),
                     self.role('AI Engineer 5 (AI Foundations)', 'c2', description=EVIDENCE),
                     self.role('AI Engineer 5 (FM Hosting, LLM inference)', 'c3', posted='2026-12-01', description=EVIDENCE),
                     self.role('AI Engineer 4 (Gen AI Platform Services)', 'c4'),
                     self.role('Staff AI Engineer (Remote Eligible)', 'c5'),
                     self.role('AI Engineer 5 (Gen AI Platform Services)', 'o1', company='Other Bank')]

    def test_group_is_company_families_and_level(self):
        groups = [score.group(item) for item in self.jobs]
        self.assertEqual(len(set(groups[:3])), 1)
        self.assertEqual(len(set(groups)), 4)
        same = lambda first, second: score.group(job(first)) == score.group(job(second))
        self.assertTrue(same('Sr. Software Engineer, Agentic AI', 'Senior Software Engineer, Agentic AI'))
        self.assertFalse(same('Member of Technical Staff (Software Engineer, Agent Engine)',
                              'Member of Technical Staff (Software Engineer, GPU Cluster Infrastructure)'))
        self.assertFalse(same('Software Engineer, Agents', 'Software Engineer, Billing'))
        self.assertFalse(same('Software Engineer II, Agents', 'Software Engineer III, Agents'))
        self.assertFalse(same('Security Engineer, AI Native Development', 'AI Engineer'))
        self.assertFalse(same('Staff Forward Deployed Engineer, Frontier Engineering - Applied AI',
                              'Staff Frontend AI Engineer - Cortex Code'))
        self.assertFalse(same('Staff Software Engineer - Backend (Consumer - Agentic Trading)',
                              'Staff Software Engineer, Frontend/Mobile (Consumer - Agentic Trading)'))
        self.assertTrue(same('Staff Frontend AI Engineer - Cortex Code', 'Staff Front-End AI Engineer, Notebooks'))

    def test_titles_without_a_specific_family_are_never_grouped(self):
        for first, second in [('Software Development Engineer, Specialist AI Tooling', 'Software Dev Engineer, Amazon AI at Work'),
                              ('Senior Cloud Engineer, AI Enablement', 'Senior Engineer, AI Security'),
                              ('Program Manager', 'Recruiter')]:
            self.assertNotEqual(score.group(job(first, id='a')), score.group(job(second, id='b')), first)

    def test_ranked_puts_one_representative_per_group_first(self):
        rows = score.ranked(score.attach(self.jobs, TODAY))
        self.assertEqual([(row['id'], row['similar'], row['similarTo']) for row in rows],
                         [('c1', 2, None), ('c5', 0, None), ('c4', 0, None), ('o1', 0, None), ('c2', 0, 'c1'), ('c3', 0, 'c1')])
        again = score.ranked([row for row in rows if row['id'] != 'c1'])
        self.assertEqual([(row['id'], row['similar'], row['similarTo']) for row in again if row['id'] in ('c2', 'c3')], [('c2', 1, None), ('c3', 0, 'c2')])

    def test_today_takes_one_per_group_and_the_next_when_it_is_passed(self):
        picked = score.today(self.jobs, {}, [], NOW)['jobs']
        self.assertEqual([(row['id'], row['similar']) for row in picked], [('c1', 2), ('c5', 0), ('o1', 0)])
        passed = score.today(self.jobs, {score.key(self.jobs[0]): {}}, [], NOW)['jobs']
        self.assertEqual([(row['id'], row['similar']) for row in passed], [('c2', 1), ('c5', 0), ('o1', 0)])

    def test_same_title_with_different_work_stays_apart(self):
        rl = ('Staff AI Engineer (Reinforcement Learning for High-Stakes Financial Decisions). You will design reward models '
              'and offline policy evaluation for credit decisions, and train agents with reinforcement learning against '
              'simulated customer outcomes.')
        personalization = ('You will architect a unified, low-latency personalization engine capable of modeling user intent, '
                           'preferences, and constraints across disparate product verticals without leaking context.')
        jobs = [self.role('Staff AI Engineer (Remote Eligible)', 'wd-capitalone-R1006134-1', description=rl),
                self.role('Staff AI Engineer (Remote Eligible)', 'wd-capitalone-R1006142-1', description=personalization)]
        self.assertEqual([row['similarTo'] for row in score.ranked(score.attach(jobs, TODAY))], [None, None])
        picked = score.today([dict(row, postingId=row['id'][14:]) for row in jobs], {}, [], NOW)['jobs']
        self.assertEqual({row['requisition'] for row in picked}, {'R1006134-1', 'R1006142-1'})

    def test_only_workday_ids_share_a_requisition(self):
        self.assertEqual(score.requisition(dict(company='Acme', id='wd-acme-R1006134-2', postingId='R1006134-2')), 'acme|R1006134')
        for row in [dict(company='Acme', id='jobicy-160994', postingId='160994'), dict(company='Acme', id='hn-50889573')]:
            self.assertEqual(score.requisition(row), 'acme|' + row['id'])
        rows = score.ranked(score.attach([self.role('Machine Learning Engineer, TTS', 'jobicy-1', description=EVIDENCE),
                                          self.role('Machine Learning Engineer, Ops', 'jobicy-2', description='Run the GPU fleet.')],
                                         TODAY))
        self.assertEqual([row['similarTo'] for row in rows], [None, None])

    def test_one_requisition_in_two_locations_collapses(self):
        rows = score.ranked(score.attach([
            self.role('Staff AI Engineer', 'a', postingId='R1006134-1', description=EVIDENCE),
            self.role('Staff AI Engineer', 'b', postingId='R1006134-2', description='Build agents in New York.')], TODAY))
        self.assertEqual([(row['id'], row['similarTo']) for row in rows], [('a', None), ('b', 'a')])

    def test_feed_keeps_every_row_with_open_representatives_first(self):
        stale = self.role('AI Engineer 5 (Archived)', 's1', stale=True, description=EVIDENCE)
        rows = score.feed(self.jobs + [stale], {score.key(self.jobs[0]): {}}, [], NOW)
        self.assertEqual([row['id'] for row in rows], ['c2', 'c5', 'c4', 'o1', 'c3', 'c1', 's1'])
        self.assertEqual([row.get('similarTo') for row in rows], [None, None, None, None, 'c2', None, None])
        self.assertTrue(all('score' in row for row in rows))


class Leads(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder)
        self.httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(self.httpd.server_close)

    def post(self, path, body):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        try:
            return urlopen(Request(f'http://127.0.0.1:{self.httpd.server_port}{path}', method='POST', data=json.dumps(body).encode(),
                                   headers={'Host': 'localhost:8741', 'Origin': 'http://localhost:8741',
                                            'Content-Type': 'application/json'})).status
        except HTTPError as error:
            return error.code

    def leads(self):
        return pipeline.load()

    def test_post_drops_derived_fields(self):
        self.post('/leads', dict(score.ranked(score.attach([job('AI Engineer', sponsor=STRONG)], TODAY))[0], id='lead-1'))
        saved = self.leads()[0]
        self.assertEqual(saved['title'], 'AI Engineer')
        self.assertFalse({'score', 'factors', 'sponsor', 'similar', 'similarTo'} & set(saved))

    def test_pass_stores_the_alternate_keys_and_restoring_a_copy_clears_the_pass(self):
        role = job('AI Engineer', url='https://example.com/jobs/20001',
                   alternates=[dict(id='b', url='https://example.com/jobs/20002?utm_source=x', location='NYC')])
        discover.save(dict(jobs=[role]))
        db.fill('decisions', [])
        self.assertEqual(self.post('/decision', dict(key='example.com:20001', action='pass')), 200)
        self.assertEqual(self.post('/decision', dict(key='elsewhere', action='pass')), 200)
        decisions = db.keyed('decisions')
        self.assertEqual((decisions['example.com:20001']['keys'], decisions['elsewhere']['keys']), (['example.com:20002'], []))
        survivor = dict(role, id='b', url='https://example.com/jobs/20002', alternates=[])
        self.assertEqual(score.today([survivor], decisions, [], NOW)['jobs'], [])
        self.assertEqual(self.post('/decision', dict(key='example.com:20002', action='restore')), 200)
        self.assertEqual(list(db.keyed('decisions')), ['elsewhere'])

    def test_deleted_removes_only_the_matching_version(self):
        for name in ('keep', 'gone'):
            self.post('/leads', dict(id=name, company='Acme', title='AI Engineer', stage='Saved'))
        self.assertEqual(self.post('/leads', dict(id='gone', deleted=True)), 409)
        self.assertEqual(self.post('/leads', dict(id='missing', version=1, deleted=True)), 204)
        self.assertEqual([lead['id'] for lead in self.leads()], ['gone', 'keep'])
        self.assertEqual(self.post('/leads', dict(id='gone', version=1, deleted=True)), 204)
        self.assertEqual([lead['id'] for lead in self.leads()], ['keep'])

    def test_deleting_an_applied_lead_clears_its_reminder(self):
        self.post('/leads', dict(id='applied', company='Acme', title='AI Engineer', stage='Saved'))
        self.assertEqual(self.post('/leads/applied/event', dict(type='applied')), 200)
        lead, = self.leads()
        self.assertEqual((lead['stage'], lead['version']), ('Applied', 2))
        self.assertEqual(len(pipeline.get('/followups')[0]['upcoming']), 1)
        self.assertEqual(self.post('/leads', dict(id='applied', version=2, deleted=True)), 204)
        followups, summary = pipeline.get('/followups')[0], pipeline.get('/pipeline/summary')[0]
        self.assertEqual((followups['due'], followups['upcoming'], summary['applied'], summary['total']), ([], [], 0, 0))


class Routes(Leads):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch('setup.needed', return_value=False))
        Path('sponsors.json').write_text(json.dumps([dict(STRONG, name='Acme', aliases=[], slugs=[])]))
        Path('opportunity-decisions.json').write_text(json.dumps({'example.com:20002': dict(reason='', date='', keys=[])}))
        Path('openings.json').write_text(json.dumps(dict(checked='2026-12-15T12:00:00+00:00', nextScan='2026-12-15T13:00:00+00:00', sources=[
            dict(name='Greenhouse · Acme', key='gh-acme-', ok=True, total=40, result='3 potential matches', ids=['20001', '20002']),
            dict(name='Lever · Initech', key='lv-initech-', ok=False, result='HTTP 503')], jobs=[
            job('AI Engineer', id='gh-acme-20001', url='https://example.com/jobs/20001', description=EVIDENCE, posted=str(date.today())),
            job('Agent Engineer', id='gh-acme-20002', url='https://example.com/jobs/20002', posted=str(date.today())),
            job('LLM Engineer', id='gh-acme-20003', url='https://example.com/jobs/20003', posted=str(date.today())),
            job('ML Engineer', id='gh-acme-20004', url='https://example.com/jobs/20004', stale=True)])))

    def get(self, path, accept='*/*'):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port)
        self.addCleanup(connection.close)
        connection.request('GET', path, headers={'Host': 'localhost:8741', 'Accept': accept})
        response = connection.getresponse()
        return response.status, json.load(response) if response.status == 200 else response.getheader('Location')

    def test_feed_lists_live_roles_with_their_state(self):
        self.post('/leads', dict(id='gh-acme-20003', company='Acme', title='LLM Engineer', stage='Saved'))
        status, feed = self.get('/feed')
        self.assertEqual((status, feed['checked'], feed['nextScan'], feed['running']), (200, '2026-12-15T12:00:00+00:00', '2026-12-15T13:00:00+00:00', False))
        self.assertEqual([source.get('ids') for source in feed['sources']], [None, None])
        self.assertEqual({row['id']: row['status'] for row in feed['jobs']},
                         {'gh-acme-20001': None, 'gh-acme-20002': 'Passed', 'gh-acme-20003': 'Saved'})
        first = feed['jobs'][0]
        self.assertEqual((first['key'], first['sponsor'], first['judge']), ('example.com:20001', dict(name='Acme', tier='strong', filings=432, aiFilings=330, period='CY2025-2026', approvals=None), None))
        self.assertNotIn('description', first)

    def test_a_role_has_its_posting_breakdown_and_state(self):
        self.post('/leads', dict(id='gh-acme-20003', company='Acme', title='LLM Engineer', stage='Saved'))
        status, role = self.get('/role/gh-acme-20003')
        self.assertEqual((status, role['status'], role['key'], role['title']), (200, 'Saved', 'example.com:20003', 'LLM Engineer'))
        self.assertEqual(sum(factor['points'] for factor in role['factors']), role['score'])
        self.assertTrue(role['reasons'] and 'referral' in role and 'description' in role)
        self.assertEqual(self.get('/role/gh-acme-20002')[1]['status'], 'Passed')
        self.assertEqual(self.get('/role/nope')[0], 404)

    def test_a_new_lead_copies_its_posting(self):
        self.assertEqual(self.post('/leads', dict(id='gh-acme-20001', company='Acme', title='AI Engineer', score=90, stage='Saved')), 204)
        lead, = self.leads()
        self.assertEqual((lead['description'], lead['stage'], lead['url']), (EVIDENCE, 'Saved', 'https://example.com/jobs/20001'))
        self.assertFalse({'score', 'sponsor'} & set(lead))

    def test_preferences_keep_only_the_fields_the_app_reads(self):
        db.put_document('preferences', dict(version=2, locations=['Remote'], work=['Search'], avoid=['On-site'], keywords='x'))
        for bad in (dict(goal=0), dict(schools=['a'] * 6)):
            self.assertEqual(self.post('/preferences', dict(bad, version=2)), 422, bad)
        self.assertEqual(self.post('/preferences', dict(version=1, goal=6)), 409)
        self.assertEqual(self.post('/preferences', dict(version=2, locations=['Remote', 'Boston'], floor='$220k', schools=[' State U '], other='x')), 204)
        self.assertEqual(db.document('preferences'), dict(version=3, schools=['State U']))

    def test_retired_pages_send_a_browser_home(self):
        self.assertEqual(self.get('/legacy', 'text/html,application/xhtml+xml'), (302, '/'))
        self.assertEqual(self.get('/legacy')[0], 404)
        for path in ('/command.js', '/feedback', '/skills-cv', '/excluded', '/sponsors', '/skills.json'):
            self.assertEqual(self.get(path)[0], 404, path)
        self.assertEqual(self.post('/feedback', dict(message='x')), 403)


if __name__ == '__main__':
    unittest.main()
