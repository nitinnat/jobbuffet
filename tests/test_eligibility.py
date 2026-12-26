import unittest
from unittest import mock

import discover
import eligibility
import fixtures
import immigration
import judge
import kit

# these tests read the rules as an H-1B holder needing a transfer; test_immigration covers the other statuses
transfer = mock.patch('immigration.current', lambda: immigration.resolve(dict(immigration=dict(status='h1b_transfer'))))


def setUpModule():
    unittest.enterModuleContext(fixtures.profile())
    unittest.enterModuleContext(transfer)


def job(**fields):
    return dict(dict(id='1', company='Acme', title='Senior Software Engineer, AI Platform',
                     location='San Francisco, CA', url='https://example.com/1', description=''), **fields)


class Long(unittest.TestCase):
    clearance = 'An active TS/SCI clearance is required for this role.'

    def test_a_requirement_at_the_end_of_a_long_posting_is_stored_and_read(self):
        for tail in (self.clearance, 'Acme is an equal opportunity employer. ' + self.clearance):
            body = 'Build data services with the team.\n' * 9000 + tail
            text, cut = discover.trimmed(body)
            self.assertIn(self.clearance, text)
            self.assertTrue(cut)
            self.assertIn('Security clearance required', eligibility.check('Acme', 'Engineer', 'Austin, TX', text)[1])

    def test_a_model_gets_the_requirements_wherever_they_stand(self):
        rows = ['We care about our customers and their long and winding road to us.'] * 400
        rows[200:200] = ['Requirements', '- 7+ years of experience with Kafka in production', '- Experience running Snowflake']
        for text in ('\n'.join([*rows, self.clearance]), ' '.join([*rows, self.clearance])):
            sent = judge.prompt(dict(company='Acme', title='Engineer', location='Austin, TX', description=text))
            self.assertLess(len(sent), 12_300)
            for part in ('7+ years of experience with Kafka', 'Snowflake', self.clearance, 'parts that state no requirement were left out'):
                self.assertIn(part, sent)
            self.assertIn(self.clearance, judge.screen_state(dict(company='Acme', title='Engineer', location='', description=text))['posting'])
        self.assertEqual(kit.condensed('Short.\n\nText', 12000), 'Short.\n\nText')


class Check(unittest.TestCase):
    def reasons(self, **fields):
        row = job(**fields)
        return eligibility.check(row['company'], row['title'], row['location'], row['description'])[1]

    def test_plain_role_is_eligible(self):
        self.assertEqual(eligibility.check('Acme', 'Senior Software Engineer, AI Platform', 'Remote - US', 'Build agents.'),
                         (True, []))

    def test_hard_clearance(self):
        for text in ['Must have: At least an active secret clearance. This is a requirement.',
                     "You'll thrive in this role if you: - Hold an active TS/SCI clearance - Bring 7+ years (U.S. federal preferred)",
                     'A current full-scope polygraph.']:
            self.assertEqual(self.reasons(description=text), ['Security clearance required'], text)

    def test_preferred_clearance_is_a_caution(self):
        for text in ['Active US Security clearance, or eligibility to obtain a US Security clearance, is beneficial but not required.',
                     'Requirements Python. Preferred qualifications Experience with evals. Active secret security clearance or higher']:
            self.assertEqual(self.reasons(description=text), [], text)
            self.assertEqual(eligibility.caution('Engineer', 'NYC', text), 'Clearance preferred', text)

    def test_citizenship_in_location(self):
        self.assertEqual(self.reasons(location='Hybrid Remote/SF (US Citizenship Required)'), ['Citizenship required'])

    def test_citizenship_in_body(self):
        self.assertEqual(self.reasons(description='US Citizenship or Greencard (Permanent US Residency) is required due to contracts'),
                         ['Citizenship required'])

    def test_equal_opportunity_list_is_not_citizenship(self):
        self.assertEqual(self.reasons(description='regardless of race, national origin, age, citizenship, marital status'), [])
        self.assertEqual(self.reasons(description='U.S. citizenship is not required.'), [])

    def test_us_persons_and_itar(self):
        self.assertEqual(self.reasons(location='San Francisco (U.S. Person Required)'), ['ITAR or U.S. persons only'])
        self.assertEqual(self.reasons(description='Both roles touch ITAR-controlled data: US persons only, no visa sponsorship.'),
                         ['ITAR or U.S. persons only', 'No visa sponsorship'])

    def test_export_control_boilerplate_is_kept_with_caution(self):
        for text in ['To comply with U.S. export control laws and regulations, candidates for this role may need to meet '
                     'certain legal status requirements as provided in those laws and regulations.',
                     'to conform to US export control regulations (ITAR), some of these roles may require candidates to be '
                     'eligible for any required authorizations from the US government.',
                     'This position requires access to technology and/or source code subject to U.S. export control laws.',
                     'US Technical Jobs. Employment is contingent on verifying “U.S. Person” (e.g., U.S. citizen, U.S. national) '
                     'status or obtaining a license for export-controlled technology that may require authorization. '
                     'US Non-Technical Jobs. Due to applicable export control laws, candidates must be a U.S. citizen.']:
            kept, excluded = eligibility.screen([job(description=text)])
            self.assertEqual(excluded, [], text)
            self.assertEqual(kept[0]['caution'], 'Export-control eligibility may apply', text)

    def test_no_sponsorship(self):
        for text in ['We don’t sponsor visas.', 'We are unable to provide visa sponsorship.',
                     'No Visa Sponsorship or Transfer support at this time', 'authorized to work without sponsorship']:
            self.assertEqual(self.reasons(description=text), ['No visa sponsorship'], text)

    def test_sponsoring_employers_are_kept(self):
        for text in ["We do sponsor visas! However, we aren't able to successfully sponsor visas for every role.",
                     "We're happy to sponsor international candidates. While we cannot guarantee your visa, we try.",
                     'We are unable to sponsor or take over sponsorship of a visa for roles outside of engineering and product.',
                     'No sponsorship statement in the posting.']:
            self.assertEqual(self.reasons(description=text), [], text)

    def test_uncertain_sponsorship_is_a_caution(self):
        text = ('the Company may not be able to employ candidates who have work authorization related to certain U.S. '
                'visa categories, or support future H-1B sponsorship at this time.')
        self.assertEqual(self.reasons(description=text), [])
        self.assertEqual(eligibility.caution('Engineer', 'NYC', text), 'Sponsorship may be unavailable')

    @fixtures.profile(blockedCompanies=['Initech', 'Globex Corp', 'HCL'])
    def test_blocked_company(self):
        for company in ['Initech', 'initech', 'Globex Corp', 'GlobexCorp Industries', 'HCLTech']:
            self.assertEqual(self.reasons(company=company), ['Blocked company'], company)

    def test_manager_title(self):
        for title in ['Engineering Manager, Search', 'Director of Engineering, Agents', 'Head of AI', 'VP of Engineering']:
            self.assertEqual(self.reasons(title=title, description='Coach individual contributors and managers.'),
                             ['People-management title'], title)

    def test_ic_flagged_lead_title_is_kept(self):
        self.assertEqual(self.reasons(title='Technical Lead Manager, Agents',
                                      description='This is an individual contributor role with no direct reports.'), [])
        self.assertEqual(self.reasons(title='Staff Tech Lead, ML Platform'), [])
        self.assertEqual(self.reasons(title='Engineering Manager, Agents', description='This is not an individual contributor role.'),
                         ['People-management title'])

    def test_non_engineering_lead_title(self):
        for title in ['Product Cost Management Lead - AI Infrastructure', 'Senior AI Enablement Lead',
                      'Applied AI Delivery Lead', 'AI transformation lead (West)',
                      'Product Strategy Lead - AI Developer Platform']:
            self.assertIn('Non-engineering lead title',
                          self.reasons(title=title, description='This is an individual contributor role.'), title)
        for title in ['Tech Lead, Agents', 'Lead Software Engineer', 'Technical Lead, Applied AI', 'AI Engineer, Lead',
                      'Lead Data Scientist', 'Member of Technical Staff - Engineering Lead, Data Platform',
                      'Senior Software Engineer, Lead Generation Agents']:
            self.assertEqual(self.reasons(title=title), [], title)
        self.assertFalse(eligibility.non_engineering_lead('Lead Developer, Agents'))
        self.assertTrue(eligibility.non_engineering_lead('Developer Relations Lead'))

    def test_multi_role_title_with_an_engineer_role_is_kept(self):
        for title in ['VPE, Manager - AI Agents,Sr/Staff Software Engineers, Data Scientist, FDE, PM',
                      'AI Forward Deployed Engineer, Full Stack Engineer, Product Designer, Content Manager']:
            self.assertEqual(self.reasons(title=title), [], title)
        for title in ['Senior Manager, Research Scientist', 'Staff Product Manager, Agentic Experiences (Former Engineer)', 'Senior Manager, Software Engineering - AI Developer Productivity (Dev Agents)',
                      'Staff Tech Lead Manager, Machine Learning Engineering, Simulator Evaluation']:
            self.assertIn('People-management title', self.reasons(title=title), title)

    def test_off_family_titles(self):
        for title in ['Research Scientist, Interpretability', 'Hardware Design Engineer, AI for Chip Design',
                      'Quantum Algorithms Engineer', 'Software Engineer Intern', 'Solutions Engineer, AI', 'AI Solutions Engineer',
                      'Senior Sales Engineer - AI Accounts', 'Lead Client Partner, Large Customer Sales (Tech / AI)',
                      'ML Silicon Performance Lead', 'PCB Layout Engineer, Robotics', 'Electrical Engineering Lead',
                      'Mechanical Engineer', 'Engineering Technician', 'Firmware Engineer, Robotics',
                      'Software Engineer, Agents (Early Career)', 'Machine Learning Engineer, Intern']:
            self.assertEqual(self.reasons(title=title), ['Off-family title'], title)

    def test_function_and_hardware_words_in_the_team_name_are_kept(self):
        for title in ['Staff Software Engineer, Sales Data & Agents', 'AI Engineer, Customer Success',
                      'Software Engineer, AI for Chip Design', 'Research Engineer, AI for Chip Design',
                      'Software Engineer - Hardware Infrastructure', 'Senior Salesforce Engineer',
                      'Machine Learning Engineer, Marketing Science']:
            self.assertEqual(self.reasons(title=title), [], title)

    def test_engineering_research_titles_are_kept(self):
        for title in ['Member of Technical Staff', 'Research Engineer, Agents', 'Research Engineer / Research Scientist, Tokens',
                      'Software Engineer, Internal Tools']:
            self.assertEqual(self.reasons(title=title), [], title)

    def test_remote_needs_a_us_location(self):
        for location in ['Remote · Europe', 'London (United Kingdom) (Remote)', 'REMOTE (global)', 'REMOTE worldwide',
                         'Remote, London, UK', 'Toronto, ON (Remote)', 'Remote - Vancouver, BC', 'Remote - Bengaluru, IN',
                         'Remote (Europe; join us)']:
            self.assertEqual(self.reasons(location=location, description='All of our roles are U.S.-based.'),
                             ['Remote without a US location'], location)
        for location in ['Remote - US', 'San Francisco (Remote)', 'Toronto · New York (Canada) (Remote)', 'Remote · Canada,  USA',
                         'North America (United States) (Remote)', 'Austin, TX; Remote', 'Remote-US-CA', 'REMOTE (US/EU)', 'London, UK']:
            self.assertEqual(self.reasons(location=location), [], location)

    def test_a_state_a_major_metro_or_one_of_your_markets_is_a_us_location(self):
        for location in ['Remote - Ohio', 'Remote (Austin)', 'Denver · Remote', 'Remote, District of Columbia', 'Remote - Washington DC']:
            self.assertEqual(self.reasons(location=location), [], location)
        for location in ['Remote - Preston', 'Remote (Lakeview Heights)']:
            self.assertEqual(self.reasons(location=location), ['Remote without a US location'], location)
        with fixtures.profile(markets=[dict(name='Lakeview Heights', pattern='lakeview heights', weight=10, places=[])]):
            self.assertEqual(self.reasons(location='Remote (Lakeview Heights)'), [])

    def test_unnamed_remote_region_is_decided_from_the_body(self):
        for location in ['Remote', 'REMOTE', 'Remote-Friendly']:
            for text in ['All of our roles are U.S.-based.', 'Must overlap with US Eastern timezone',
                         'You must be authorized to work in the United States.']:
                self.assertEqual(self.reasons(location=location, description=text), [], (location, text))
            self.assertEqual(self.reasons(location=location, description='Join us in building agents.'),
                             ['Remote without a US location'], location)

    def test_canada_only_posting_labelled_north_america(self):
        text = ('We are hiring across North America. This role is remote within Canada: candidates must reside in Canada. '
                'You will work with our customers in the United States.')
        self.assertEqual(self.reasons(location='Remote North America', description=text), ['Remote without a US location'])
        for text in ['Open to candidates who reside in Canada or the United States.',
                     'Applicants must be located in Canada, or the US.', 'You can work from anywhere in North America.',
                     'This role is remote within North America (PST to EST time zones).']:
            for location in ['Remote North America', 'Remote - North America', 'North America (Remote)']:
                self.assertEqual(self.reasons(location=location, description=text), [], (location, text))

    def test_north_america_in_the_body_alone_is_not_us_evidence(self):
        self.assertEqual(self.reasons(location='REMOTE', description='Our platform is served from Europe, North America and Asia.'),
                         ['Remote without a US location'])


class Sponsorship(unittest.TestCase):
    def test_explicit_denials_are_excluded(self):
        for text in ['Visa sponsorship is not available for this role.', 'H-1B sponsorship is unavailable for this position.',
                     'Note that we do not currently sponsor employment visas, e.g. H-1B, for this role.',
                     'We can sponsor O-1 only.', 'We only sponsor O-1 visas.', 'We do not support H-1B transfers.',
                     'No H-1B transfers.', 'H-1B transfers are not supported for this role.',
                     'We are not sponsoring visas at this time.', 'We will not be sponsoring visas for this role.',
                     'We never sponsor visas.', 'We are not in a position to sponsor visas.',
                     'We are no longer able to sponsor visas.', 'Visa sponsorship: Not available', 'Visa sponsorship: No',
                     'This role does not qualify for visa sponsorship.', "We don't offer H-1B transfers.",
                     'H-1B transfer: not supported', 'Candidates are not eligible for visa sponsorship.']:
            self.assertEqual(eligibility.check('Acme', 'AI Engineer', 'New York, NY', text), (False, ['No visa sponsorship']), text)
            self.assertEqual(eligibility.sponsorship(text), ('denied', text), text)

    def test_stances_and_the_sentence_that_states_them(self):
        for text, stance, sentence in [
            ('4+ years of experience\nCapital One will consider sponsoring a new qualified applicant for employment authorization '
             'for this position.\nThe minimum and maximum salaries follow.', 'conditional',
             'Capital One will consider sponsoring a new qualified applicant for employment authorization for this position.'),
            ("Visa sponsorship: We do sponsor visas! However, we aren't able to successfully sponsor visas for every role and every "
             "candidate.", 'offered', 'Visa sponsorship: We do sponsor visas!'),
            ("Visa sponsorship is dependent on many factors, including the role you are applying for, and so we can't always "
             "guarantee success.", 'conditional', "Visa sponsorship is dependent on many factors, including the role you are "
             "applying for, and so we can't always guarantee success."),
            ('Visa sponsorship: Docker considers visa sponsorship on a case-by-case basis based on business needs.', 'conditional',
             'Visa sponsorship: Docker considers visa sponsorship on a case-by-case basis based on business needs.'),
            ('Current legal authorization to work in the US required; continuing work visa sponsorship available for full-time '
             'employees.', 'transfer', 'Current legal authorization to work in the US required; continuing work visa sponsorship '
             'available for full-time employees.'),
            ('Benefits. - Visa sponsorship: We sponsor visas. - 401(k)', 'offered', 'Visa sponsorship: We sponsor visas.'),
            ('We sponsor the local softball team.', None, ''),
            ('Our employee-led and company-sponsored affinity groups promote inclusion.', None, ''),
        ]:
            self.assertEqual(eligibility.sponsorship(text), (stance, sentence), text)

    def test_transfers_accepted_after_a_denial_are_kept(self):
        for text in ['We are unable to sponsor new H-1B petitions but can support H-1B transfers.',
                     'We cannot sponsor new visas at this time; however, we are able to transfer existing H-1B visas.',
                     'We do not sponsor visas for this role, except for H-1B transfers.']:
            self.assertEqual(eligibility.sponsorship(text), ('transfer', text), text)
            self.assertEqual(eligibility.check('Acme', 'AI Engineer', 'New York, NY', text), (True, []), text)

    def test_visa_transfers_and_named_h1b(self):
        self.assertEqual(eligibility.sponsorship('We support visa transfers.')[0], 'transfer')
        self.assertEqual(eligibility.sponsorship('We can sponsor O-1 and H-1B.')[0], 'offered')
        self.assertEqual(eligibility.sponsorship('Visa sponsorship: Yes')[0], 'offered')
        self.assertEqual(eligibility.sponsorship('We hire regardless of whether or not you need sponsorship.')[0], None)

    def test_conditional_sponsorship_is_a_caution(self):
        text = 'Capital One will consider sponsoring a new qualified applicant for employment authorization for this position.'
        self.assertEqual(eligibility.check('Capital One', 'Staff AI Engineer', 'Cambridge, MA', text), (True, []))
        self.assertEqual(eligibility.caution('Staff AI Engineer', 'Cambridge, MA', text), 'Sponsorship is conditional')


class Screen(unittest.TestCase):
    def test_excluded_rows_carry_reasons_and_prefer_the_full_body(self):
        kept, excluded = eligibility.screen([
            job(id='a'), job(id='b', company='Vandelay Industries', title='Engineering Manager'),
            job(id='c', body='U.S. citizenship required.', description='Build agents.'),
            job(id='d', title='Product Cost Management Lead')])
        self.assertEqual([row['id'] for row in kept], ['a'])
        self.assertNotIn('body', kept[0])
        self.assertEqual(excluded, [
            dict(id='b', company='Vandelay Industries', title='Engineering Manager', url='https://example.com/1',
                 reasons=['Blocked company', 'People-management title']),
            dict(id='c', company='Acme', title='Senior Software Engineer, AI Platform', url='https://example.com/1',
                 reasons=['Citizenship required']),
            dict(id='d', company='Acme', title='Product Cost Management Lead', url='https://example.com/1',
                 reasons=['Non-engineering lead title'])])


if __name__ == '__main__':
    unittest.main()
