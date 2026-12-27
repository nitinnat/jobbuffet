import json
import os
import tempfile
import unittest

import companies
import fixtures
import sponsors


class Normalize(unittest.TestCase):
    def test_variants(self):
        for raw, expected in {
            'harvey': 'harvey',
            'Perplexity AI': 'perplexity',
            'COHERE US INC': 'cohere',
            'Anthropic, PBC': 'anthropic',
            'Notion Labs, Inc.': 'notion',
            'DoorDash USA': 'doordash',
            'Mistral AI (US)': 'mistral',
            'Noïa Labs': 'noia',
            'AT&T Services Inc': 'atandtservices',
            'Goldman Sachs & Co LLC': 'goldmansachs',
            'Uber Technologies Inc': 'uber',
            'Physical Intelligence': 'physicalintelligence',
            'AI': 'ai',
            'xAI': 'xai',
        }.items():
            self.assertEqual(sponsors.normalize(raw), expected, raw)


class Match(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())

    def match(self, company):
        return sponsors.attach([dict(company=company)])[0]['sponsor']

    def test_aliases_and_slugs(self):
        for raw, name in {
            'harvey': 'Harvey', 'Counsel AI Corporation': 'Harvey', 'perplexity': 'Perplexity', 'cohere': 'Cohere',
            'Anysphere Inc': 'Cursor', 'scaleai': 'Scale AI', 'togetherai': 'Together AI', 'gleanwork': 'Glean',
            'DoorDash USA': 'DoorDash', 'Amazon Web Services': 'AWS', 'AWS': 'AWS', 'Amazon.com Services LLC': 'Amazon',
            'Amazon Development Center U.S., Inc.': 'Amazon', 'Meta Platforms, Inc.': 'Meta',
            'JPMorgan Chase & Co': 'JPMorgan Chase', 'AT&T': 'AT&T', 'FMR LLC': 'Fidelity', 'GitLab': 'GitLab',
        }.items():
            self.assertEqual(self.match(raw)['name'], name, raw)

    def test_an_employer_outside_the_table_takes_its_tier_from_its_own_lcas(self):
        job = sponsors.attach([dict(company='Cohere Health')])[0]
        self.assertEqual((job['sponsor']['name'], job['sponsor']['tier'], job['sponsor']['period']),
                         ('Cohere Health', sponsors.tier(job['dol']['h1b'], 0), job['dol']['year']))
        self.assertIsNone(sponsors.attach([dict(company='Not A Real Employer Name')])[0]['sponsor'])

    def test_a_company_gives_the_same_sponsor_answer_as_its_roles(self):
        job = sponsors.attach([dict(id='c1', company='Cohere Health', title='Engineer', url='https://example.com/c1')])[0]
        rows = json.loads(sponsors.output().read_text())
        row = next(row for row in companies.build(rows, [job], {}, [], {}, queue=[job]) if row['name'] == 'Cohere Health')
        self.assertEqual((row['tier'], row['dol']), (job['sponsor']['tier'], job['dol']))
        self.assertIn(row['tier'], ('some', 'thin'))

    def test_similar_names_do_not_match(self):
        for raw in ['Cohere Health', 'Harvey Nash', 'Uber Freight', 'Scale Computing', 'Metabase', 'Rampart',
                    'Applied Intuition', 'Modal Health', 'X', 'Waymo', '', None]:
            found = self.match(raw)
            self.assertTrue(found is None or found['name'] == raw and found['filings'] is None, raw)

    def test_shape(self):
        self.assertEqual(self.match('Anthropic').keys(), {'name', 'tier', 'filings', 'aiFilings', 'medianWage', 'period', 'approvals'})
        self.assertEqual(self.match('gitlab')['tier'], 'none')

    def test_keys_are_unique(self):
        rows = json.loads(sponsors.output().read_text())
        owners = {}
        for row in rows:
            for key in [row['name'], *row['aliases'], *row['slugs']]:
                self.assertEqual(owners.setdefault(sponsors.normalize(key), row['name']), row['name'], key)

    def test_missing_data_is_null_not_zero(self):
        rows = {row['name']: row for row in json.loads(sponsors.output().read_text())}
        self.assertEqual([rows['GitLab'][key] for key in ['filings', 'aiFilings', 'medianWage', 'regions']], [None]*4)
        self.assertFalse([row['name'] for row in rows.values() if row['filings'] == 0])
        self.assertIsNone(self.match('GitLab')['filings'])

    def test_amazon_does_not_inherit_the_aws_filing_counts(self):
        rows = {row['name']: row for row in json.loads(sponsors.output().read_text())}
        amazon, aws = rows['Amazon'], rows['AWS']
        self.assertEqual((aws['tier'], aws['filings'] > 1000, aws['aiFilings'] >= 20), ('strong', True, True))
        self.assertEqual((amazon['tier'], amazon['filings'] > aws['filings']), ('strong', True))
        self.assertEqual(amazon['approvals']['period'], 'FY2023')
        self.assertEqual(sum(amazon['approvals']['entities'].values()), amazon['approvals']['total'])
        self.assertNotIn('AMAZON WEB SERVICES INC', amazon['approvals']['entities'])
        self.assertEqual(self.match('Amazon')['tier'], 'strong')
        self.assertEqual(self.match('Amazon Web Services, Inc.')['filings'], aws['filings'])

    def test_aws_teams_listed_under_amazon_go_to_aws(self):
        for title, description in [('Software Engineer-AI/ML, Inference Team - AWS Neuron', ''),
                                   ('Senior Machine Learning Engineer, SageMaker Inference', ''),
                                   ('Software Dev Engineer, AWS Agentic AI Dev Ops', ''),
                                   ('Software Development Engineer, Agentic Workspaces',
                                    'AWS Applied AI Solutions (AAIS) is building toward a future. We use Bedrock.')]:
            self.assertEqual(sponsors.attach([dict(company='Amazon', title=title, description=description)])[0]['sponsor']['name'],
                             'AWS', title)
        for title, description in [('Sr. Machine Learning Engineer - RL, AGI', 'The FAI team builds frontier models. We serve on Amazon Bedrock.'),
                                   ('Software Development Engineer, Ads AI Core Infra', 'Amazon Ads builds ad systems. Our services run on AWS.')]:
            self.assertEqual(sponsors.attach([dict(company='Amazon', title=title, description=description)])[0]['sponsor']['name'],
                             'Amazon', title)

    def test_sorted_by_ai_filings(self):
        counts = [row['aiFilings'] or 0 for row in json.loads(sponsors.output().read_text())]
        self.assertEqual(counts, sorted(counts, reverse=True))


def lca(employer, title='Software Engineer', city='Seattle', wage='150000', status='Certified', received='45700', visa='H-1B'):
    return dict(EMPLOYER_NAME=employer, JOB_TITLE=title, WORKSITE_CITY=city, WAGE_RATE_OF_PAY_FROM=wage, WAGE_UNIT_OF_PAY='Year',
                CASE_STATUS=status, RECEIVED_DATE=received, VISA_CLASS=visa)


ROWS = [*[lca('Amazon Web Services, Inc.', 'Machine Learning Engineer', wage='180000')] * 30,
        *[lca('AMAZON WEB SERVICES INC', city='Brooklyn')] * 10,
        lca('Amazon Web Services Inc', status='Denied'), lca('Amazon Web Services Inc', received='45600'),
        lca('Amazon Web Services Inc', visa='E-3 Australian'), lca('Amazon Studios LLC')]


class Build(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        sponsors.uscis.parent.mkdir(parents=True)
        sponsors.uscis.write_text('"Fiscal Year",Employer,"Initial Approval","Initial Denial","Continuing Approval","Continuing Denial"\n'
                                  '2023,"AMAZON.COM SERVICES LLC",2,1,5,0\n2023,"AMAZON COM SERVICES LLC",0,0,1,0\n'
                                  '2023,"AMAZON WEB SERVICES INC",1,0,3,9\n2023,"AMAZON STUDIOS LLC",4,0,4,0\n')

    def test_certified_h1b_lcas_from_2025_by_hiring_entity_and_approvals_stand_in_for_missing_filings(self):
        rows = {row['name']: row for row in sponsors.build(ROWS)}
        amazon, aws = rows['Amazon'], rows['AWS']
        self.assertEqual([aws[key] for key in ['filings', 'aiFilings', 'medianWage', 'tier']], [40, 30, 180000, 'strong'])
        self.assertEqual((aws['regions']['Sea'], aws['regions']['NYC'], sum(aws['regions'].values())), (30, 10, 40))
        self.assertEqual([amazon[key] for key in ['filings', 'aiFilings', 'tier']], [None, None, 'thin'])
        self.assertEqual(amazon['approvals'], dict(period='FY2023', total=8, entities={'AMAZON COM SERVICES LLC': 8}))
        self.assertEqual(sponsors.build(ROWS), sponsors.build(ROWS))

    def test_thousands_of_approvals_earn_strong(self):
        self.addCleanup(setattr, sponsors, 'strong_approvals', sponsors.strong_approvals)
        sponsors.strong_approvals = 8
        self.assertEqual(next(row for row in sponsors.build(ROWS) if row['name'] == 'Amazon')['tier'], 'strong')


class Tier(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual([sponsors.tier(*pair) for pair in [(25, 20), (60, 6), (13, 8), (6, 5), (33, 0), (0, 0)]],
                         ['strong', 'some', 'some', 'thin', 'thin', 'unknown'])


class VisaText(unittest.TestCase):
    def test_extracts_sentence(self):
        self.assertEqual(sponsors.visa_text('Great team. We do sponsor visas for this role! Apply now.'),
                         'We do sponsor visas for this role!')
        self.assertEqual(sponsors.visa_text('We sponsor the local softball team.'), '')

    def test_abbreviations_do_not_end_the_sentence(self):
        roblox = ('For US based roles only, please note the Company may not be able to employ candidates for this role '
                  'who have United States work authorization related to certain U.S. visa categories, or support '
                  'future H-1B sponsorship at this time.')
        self.assertEqual(sponsors.visa_text('We provide reasonable accommodations. '+roblox+' Apply today.'), roblox)
        for sentence in ['We are unable to sponsor U.S. work visas for this role.',
                         'Note that we do not currently sponsor employment visas, e.g. H-1B, for this 401(k). eligible role.']:
            self.assertEqual(sponsors.visa_text('Join us. '+sentence+' Thanks.'), sentence)

    def test_will_consider_sponsoring_is_a_statement(self):
        sentence = 'Capital One will consider sponsoring a new qualified applicant for employment authorization for this position.'
        body = 'Experience with context length, token inputs, token outputs\n'+sentence+' The minimum and maximum salaries follow.'
        self.assertEqual(sponsors.visa_text(body), sentence)
        self.assertEqual(sponsors.visa_text('Join us. We will consider sponsoring qualified applicants. Thanks.'),
                         'We will consider sponsoring qualified applicants.')
        refusal = 'Capital One will not consider sponsoring a new applicant for this position.'
        self.assertEqual(sponsors.visa_text(refusal), refusal)
