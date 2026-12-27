import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlsplit

import companies
import db
import discover
import fixtures
import judge
import people
import referrals
import score
import test_drafts
import test_prep

# every company, person and profile below is invented
NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)
POSTING = ('You will join the Agent Platform team, part of the Applied AI org. This role reports to the Head of Applied AI.\n'
           'Requirements\n- Experience building retrieval systems with hybrid search\n- Python and Kubernetes\n')
JOB = dict(id='i1', company='Initech', title='Senior Software Engineer, Agent Platform', url='https://example.com/jobs/i1',
           location='Boston, MA', posted='2026-12-01', description=POSTING, stage='Saved')
READ = dict(team='Agent Platform', product='Agent Platform', keywords=['Agent Platform', 'retrieval'])
BACKGROUND = (['Globex', 'Initech'], ['State University'])


def contact(id, name, headline='', relationship='none', **fields):
    return dict(id=id, name=name, relationship=relationship, via='', url=f'https://www.linkedin.com/in/{id}', status='to_ask',
                contactedOn='', notes='', headline=headline, degree='', source='capture', roles={}) | fields


CONTACTS = [
    contact('rec', 'Morgan Vale', 'Technical Recruiter at Initech', degree='1st'),
    contact('adj', 'Sasha Ortiz', 'Software Engineer, Payments at Initech'),
    contact('mgr', 'Priya Lund', 'Engineering Manager, Agent Platform at Initech', degree='2nd'),
    contact('eng', 'Theo Marsh', 'Staff Engineer, Agent Platform at Initech'),
    contact('col', 'Jun Abe', 'Senior Engineer, Agent Platform · ex-Globex'),
    contact('old', 'Ines Roy', 'Software Engineer, Agent Platform', roles=dict(i1=dict(status='no_reply', on='2026-11-01', followed=[]))),
]
NETWORK = dict(connections=[dict(name='Theo Marsh', url='https://www.linkedin.com/in/eng', company='', position='', on='2024-03-01')],
               messages=[dict(name='Theo Marsh', url='https://www.linkedin.com/in/eng', count=3, last='2026-06-02')])


def ranked(contacts=CONTACTS, network=NETWORK):
    return people.rank(contacts, READ, BACKGROUND, network, JOB, NOW.date())


class Ranking(test_prep.Server):
    def test_team_and_tie_strength_order_the_plan_and_recruiters_go_last(self):
        order = ranked()
        self.assertEqual([row['id'] for row in order], ['eng', 'col', 'mgr', 'adj', 'old', 'rec'])
        theo = order[0]
        self.assertEqual((theo['kind'], theo['team'], theo['ties']), ('engineer', True, ['messaged', 'connected']))
        self.assertEqual(theo['reasons'], ['Headline names Agent Platform: likely on the team', 'Engineer',
                                           'Messaged before: 3 messages, last Jun 2, 2026', '1st-degree connection',
                                           'In touch within the last year, Jun 2, 2026'])
        self.assertIn('Former colleague at Globex', order[1]['reasons'])
        self.assertEqual(order[3]['reasons'][:3], ['Team not named in their headline', 'Engineer', 'No known tie yet'])
        self.assertEqual(order[-1]['reasons'][1], 'Recruiter, asked last')

    def test_people_matched_by_name_when_the_export_has_no_link_and_the_owner_is_not_his_own_tie(self):
        unlinked = [contact('eng', 'Theo Marsh', 'Staff Engineer, Agent Platform', url='')]
        self.assertEqual(ranked(unlinked)[0]['ties'], ['messaged', 'connected'])
        self.assertEqual(ranked(unlinked, network=None)[0]['ties'], [])

    def test_sequence_asks_two_engineers_then_the_manager_and_a_recruiter_last(self):
        plan = people.sequence(ranked())
        self.assertEqual([(step['when'], step['people']) for step in plan['steps']],
                         [('Now', ['eng', 'col']), ('If no referral in 7 days', ['mgr']), ('After 14 days', ['adj']), ('Last', ['rec'])])
        agreed = [dict(row, roles=dict(i1=dict(status='agreed', on='2026-12-10', followed=[]))) if row['id'] == 'mgr' else row for row in CONTACTS]
        self.assertEqual(people.sequence(ranked(agreed)), dict(done='mgr', steps=[]))

    def test_people_are_listed_in_the_order_the_plan_asks_them_and_described_as_known(self):
        rows = [contact('mgr', 'Priya Lund', 'Engineering Manager, Payments', degree='1st'), contact('adj', 'Sasha Ortiz', 'Software Engineer, Payments'),
                contact('who', 'Lee Park'), contact('rec', 'Morgan Vale', 'Technical Recruiter'), contact('no', 'Jo Hill', 'Engineer', status='declined')]
        listed, plan = people.placed(ranked(rows))
        self.assertEqual([row['id'] for row in listed], ['adj', 'mgr', 'who', 'rec', 'no'])
        self.assertEqual([row for step in plan['steps'] for row in step['people']], ['adj', 'mgr', 'who', 'rec'])
        self.assertEqual([step['why'] for step in plan['steps']], [
            'An engineer at the company. Team not known.', 'Manages at the company. Not known to be this role’s manager.', 'Job is not known. Check the profile first.',
            'Can pass your application to the hiring manager, but rarely refers.'])
        alone = people.placed(ranked(rows[3:4]))[1]['steps']
        self.assertEqual([step['when'] for step in alone], ['Now'])

    def test_a_company_wide_status_from_before_roles_carries_over(self):
        legacy = [contact('eng', 'Theo Marsh', status='asked', contactedOn='2026-12-01', roles={})]
        self.assertEqual(ranked(legacy)[0]['outcome'], dict(status='asked', on='2026-12-01', followed=[], inherited=True))
        self.assertEqual(people.followups(NOW + timedelta(days=30)), dict(due=[], upcoming=[]))

    def test_searches_are_plain_linkedin_links_from_the_team_employers_and_schools(self):
        links = people.searches('Initech', READ, BACKGROUND)
        self.assertTrue(all(link['url'].startswith('https://www.linkedin.com/search/results/people/?') for link in links))
        query = {link['label']: parse_qs(urlsplit(link['url']).query) for link in links}
        self.assertEqual(query['Engineers on the team'], dict(keywords=['"Initech" ("Agent Platform") (engineer OR developer)'], network=['["F","S"]']))
        self.assertNotIn('network', query['Everyone on the team'])
        self.assertEqual([link['label'] for link in links if link['group'] in ('colleague', 'alumni')],
                         ['Former colleagues from Globex', 'State University alumni'])
        self.assertEqual(links[-1]['label'], 'Recruiters')

    def test_background_comes_from_the_master_and_preferences(self):
        self.publish(2, test_prep.master() | dict(sections=test_prep.master()['sections'] + [dict(title='EDUCATION', blocks=[
            dict(kind='role', text='State University  /  MS, Computer Science', date='2018', bullet=False)])]))
        db.put_document('preferences', dict(schools=['Tech Institute']))
        self.assertEqual(people.background(), (['Initech', 'Globex'], ['Tech Institute', 'State University']))

    def test_keyword_fallback_reads_the_team_from_the_posting(self):
        read = people.fallback(JOB)
        self.assertEqual({key: read[key] for key in ('team', 'org', 'product', 'manager', 'source')},
                         dict(team='Agent Platform', org='Applied AI', product='Agent Platform', manager='Head of Applied AI', source='keywords'))
        self.assertEqual(read['evidence'], 'You will join the Agent Platform team, part of the Applied AI org.')
        self.assertEqual(people.fallback(dict(JOB, title='Software Engineer', description=''))['team'], '')


class Routes(test_prep.Server):
    def setUp(self):
        super().setUp()
        people.drafts.work.clear()
        discover.save(dict(jobs=[JOB]))

    def send(self, path, body, **headers):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port)
        connection.request('POST', path, body, {'Host': 'localhost:8741', **headers})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, response.headers, content

    def bookmark(self, text, **headers):
        form = urlencode(dict(url='https://www.linkedin.com/search/results/people/?keywords=initech', page='Search | LinkedIn', text=text))
        return self.send('/capture/people', form, **{'Origin': 'https://www.linkedin.com', 'Content-Type': 'application/x-www-form-urlencoded',
                                                    'Sec-Fetch-Mode': 'navigate', 'Sec-Fetch-Dest': 'document', **headers})

    def page(self):
        return self.request('/people/role/i1')[1]

    def add(self, rows, source='capture'):
        return self.request('/people/people/i1', dict(people=rows, source=source, version=self.page()['version']))

    def test_a_capture_waits_for_confirmation_and_the_sender_reads_nothing_back(self):
        text = '\n'.join(['Theo Marsh\tStaff Engineer, Agent Platform\thttps://www.linkedin.com/in/theo-marsh-1a2b/?miniProfile=x\t2nd',
                          'Theo Marsh\tduplicate of the same profile\thttps://linkedin.com/in/Theo-Marsh-1a2b\t2nd',
                          'Evil\tScript\tjavascript:alert(1)\t1st',
                          'Off Site\tPhishing\thttps://evil.example/in/x\t1st',
                          '‮Reversed\tName\thttps://www.linkedin.com/in/rev\t9th',
                          'Ana Kim\t' + 'x' * 500 + '\thttps://www.linkedin.com/in/ana-kim\t1st'])
        status, headers, content = self.bookmark(text)
        self.assertEqual((status, content, headers.get('Access-Control-Allow-Origin')), (303, b'', None))
        self.assertTrue(headers['Location'].startswith('/#people?capture='))
        self.assertFalse(Path('companies.json').exists())
        sent = headers['Location'].rpartition('=')[2]
        self.assertEqual(self.send(f'/people/claim/{sent}', '{}', Origin='https://www.linkedin.com', **{'Content-Type': 'application/json'})[0], 403)
        status, found = self.request(f'/people/claim/{sent}', {})
        self.assertEqual(status, 200)
        self.assertEqual([(row['name'], row['url'], row['degree'], len(row['headline'])) for row in found['people']],
                         [('Theo Marsh', 'https://www.linkedin.com/in/theo-marsh-1a2b', '2nd', 30),
                          ('Ana Kim', 'https://www.linkedin.com/in/ana-kim', '1st', 200)])
        self.assertEqual(self.request(f'/people/claim/{sent}', {})[0], 404)
        self.assertFalse(Path('companies.json').exists())

    def test_the_people_inbox_is_as_narrow_as_the_posting_inbox(self):
        for headers, expected in [(dict(Host='evil.example:8741'), 403), ({'Content-Type': 'application/json'}, 403),
                                  ({'Sec-Fetch-Mode': 'cors'}, 403), ({'Sec-Fetch-Dest': 'iframe'}, 403)]:
            self.assertEqual(self.bookmark('A\tB\thttps://www.linkedin.com/in/a\t1st', **headers)[0], expected, headers)
        self.assertEqual(self.bookmark('x' * 300000)[0], 413)
        self.assertEqual(self.bookmark(' ')[0], 422)
        self.assertEqual((db.rows('captures', "WHERE _box = 'people'"), db.rows('captures', "WHERE _box = 'posting'")), ([], []))

    def test_a_capture_caps_its_people(self):
        lines = '\n'.join(f'Person {n}\tEngineer\thttps://www.linkedin.com/in/p{n}\t2nd' for n in range(80))
        sent = self.bookmark(lines)[1]['Location'].rpartition('=')[2]
        self.assertEqual(len(self.request(f'/people/claim/{sent}', {})[1]['people']), people.config['people'])

    def test_confirmed_people_are_deduplicated_by_profile_and_ranked(self):
        status, page = self.add([dict(name='Theo Marsh', headline='Staff Engineer, Agent Platform', url='https://www.linkedin.com/in/theo-marsh', degree='2nd'),
                                 dict(name='Morgan Vale', headline='Technical Recruiter', url='https://www.linkedin.com/in/morgan-vale', degree='1st'),
                                 dict(name='Jun Abe', headline='Engineer, ex-Globex', url='https://www.linkedin.com/in/jun-abe', degree='3rd')])
        self.assertEqual(status, 200)
        self.assertEqual([(row['name'], row['relationship'], row['via']) for row in page['people']],
                         [('Theo Marsh', 'second', ''), ('Jun Abe', 'colleague', 'Globex'), ('Morgan Vale', 'recruiter', '')])
        status, page = self.add([dict(name='T. Marsh', headline='Tech Lead, Agent Platform', url='https://linkedin.com/in/Theo-Marsh/', degree='1st')], 'paste')
        theo = page['people'][0]
        self.assertEqual((len(page['people']), theo['name'], theo['headline'], theo['degree']), (3, 'Theo Marsh', 'Tech Lead, Agent Platform', '1st'))
        self.assertEqual(self.request('/people/people/i1', dict(people=[dict(name='X')], source='capture', version=0))[0], 409)
        for rows in ([], [dict(name='')], [dict(name='X', url='https://evil.example/in/x')], [dict(name='X', degree='9th')]):
            self.assertEqual(self.request('/people/people/i1', dict(people=rows, source='paste', version=page['version']))[0], 422, rows)
        self.assertEqual(self.request('/people/people/i1', dict(people=[dict(name='X')], source='robot', version=page['version']))[0], 422)

    def test_pasted_profiles_and_lists(self):
        status, found = self.request('/people/parse', dict(text='Theo Marsh, Staff Engineer at Initech, https://www.linkedin.com/in/theo-marsh-9f3e2a\n'
                                                                 'https://linkedin.com/in/ana-kim-77ab12cd\nRo Chen\tRecruiter\thttps://www.linkedin.com/in/rochen\t2nd\n\nJust A Name'))
        self.assertEqual(status, 200)
        self.assertEqual([(row['name'], row['headline'], row['degree']) for row in found['people']],
                         [('Theo Marsh', 'Staff Engineer at Initech', ''), ('Ana Kim', '', ''), ('Ro Chen', 'Recruiter', '2nd'), ('Just A Name', '', '')])

    def test_a_person_is_corrected_or_taken_off_the_list(self):
        page = self.add([dict(name='No Name Given', url='https://www.linkedin.com/in/theo-marsh'), dict(name='Ana Kim', headline='Engineer')])[1]
        theo = next(row for row in page['people'] if row['name'] == 'No Name Given')
        send = lambda **item: self.request('/people/person/i1', dict(contact=theo['id'], version=page['version']) | item)
        fixed = dict(action='edit', name='Theo Marsh', headline='Technical Recruiter', url=theo['url'])
        self.assertEqual([send(**fixed | wrong)[0] for wrong in (dict(name=''), dict(url='https://evil.example/in/x'), dict(action='rename'), dict(version=0))], [422, 422, 422, 409])
        status, page = send(**fixed)
        self.assertEqual((status, [(row['name'], row['kind'], row['relationship']) for row in page['people']]), (200, [('Ana Kim', 'engineer', 'none'), ('Theo Marsh', 'recruiter', 'recruiter')]))
        self.assertEqual([row['name'] for row in send(action='remove')[1]['people']], ['Ana Kim'])
        self.assertEqual(send(action='remove')[0], 409)
        page = self.request('/people/role/i1')[1]
        self.assertEqual(send(action='remove')[0], 404)

    def test_outcomes_per_person_and_role_feed_todays_follow_ups(self):
        page = self.add([dict(name='Theo Marsh', headline='Staff Engineer, Agent Platform', url='https://www.linkedin.com/in/theo-marsh')])[1]
        theo = page['people'][0]['id']
        status, page = self.request('/people/outcome/i1', dict(contact=theo, action='status', status='asked', version=page['version']))
        self.assertEqual((status, page['people'][0]['outcome']['status'], page['state']['status']), (200, 'asked', 'asked'))
        saved = companies.load()['initech']['contacts'][0]
        asked = saved['roles']['i1']['on']
        self.assertEqual((saved['status'], saved['contactedOn'], saved['roles']['i1']['title']), ('asked', asked, JOB['title']))
        today = datetime.fromisoformat(asked + 'T18:00:00+00:00')
        self.assertEqual(people.followups(today + timedelta(days=6))['due'], [])
        row = people.followups(today + timedelta(days=7))['due'][0]
        self.assertEqual((row['kind'], row['lead'], row['person'], row['reminder']),
                         ('referral', dict(id='i1', company='Initech', title=JOB['title']), dict(id=theo, name='Theo Marsh'), 1))
        with mock.patch.object(people.pipeline, 'local', lambda now: (today + timedelta(days=8)).date()):
            for action in ('followed', 'snooze'):
                self.request('/people/outcome/i1', dict(contact=theo, action=action, version=page['version']))
                undone = self.request('/people/outcome/i1', dict(contact=theo, action='undo', version=page['version'] + 1))[1]
                self.assertEqual({name: undone['people'][0]['outcome'].get(name) for name in ('followed', 'on', 'status')},
                                 {name: page['people'][0]['outcome'].get(name) for name in ('followed', 'on', 'status')})
                self.assertEqual(self.request('/people/outcome/i1', dict(contact=theo, action='undo', version=undone['version']))[0], 422)
                page = undone
            page = self.request('/people/outcome/i1', dict(contact=theo, action='followed', version=page['version']))[1]
            self.assertEqual(page['people'][0]['outcome']['followed'], [(today + timedelta(days=8)).date().isoformat()])
        self.assertEqual(people.followups(today + timedelta(days=14))['due'], [])
        self.assertEqual(people.followups(today + timedelta(days=15))['due'][0]['reminder'], 2)
        page = self.request('/people/outcome/i1', dict(contact=theo, action='status', status='agreed', version=page['version']))[1]
        self.assertEqual((page['plan'], people.followups(today + timedelta(days=40))), (dict(done=theo, steps=[]), dict(due=[], upcoming=[])))
        self.assertEqual(self.request('/people/outcome/i1', dict(contact='nobody', action='status', status='asked', version=page['version']))[0], 404)
        self.assertEqual(self.request('/people/outcome/i1', dict(contact=theo, action='status', status='ghosted', version=page['version']))[0], 422)
        self.assertEqual(self.request('/people/outcome/nope', dict(contact=theo, action='status', status='asked'))[0], 404)

    def test_referral_follow_ups_join_the_followups_route(self):
        page = self.add([dict(name='Theo Marsh', headline='Engineer')])[1]
        self.request('/people/outcome/i1', dict(contact=page['people'][0]['id'], action='status', status='asked', version=page['version']))
        found = self.request('/followups')[1]
        self.assertEqual(([row['kind'] for row in found['upcoming']], found['due']), (['referral'], []))

    def test_companies_drawer_edits_keep_capture_fields_and_roles(self):
        page = self.add([dict(name='Theo Marsh', headline='Engineer, Agent Platform', url='https://www.linkedin.com/in/theo-marsh', degree='2nd')])[1]
        theo = page['people'][0]
        page = self.request('/people/outcome/i1', dict(contact=theo['id'], action='status', status='asked', version=page['version']))[1]
        status, saved = self.request('/companies/initech/contacts', dict(id=theo['id'], name='Theo Marsh', relationship='colleague', via='Globex',
                                                                         url=theo['url'], status='asked', contactedOn='', notes='Met at a meetup', version=page['version']))
        self.assertEqual(status, 200)
        kept = saved['contacts'][0]
        self.assertEqual((kept['headline'], kept['degree'], kept['roles']['i1']['status'], kept['relationship']), ('Engineer, Agent Platform', '2nd', 'asked', 'colleague'))

    def test_existing_contacts_migrate(self):
        legacy = dict(id='c1', name='Dana Whitfield', relationship='colleague', via='Globex', url='https://www.linkedin.com/in/example',
                      status='agreed', contactedOn='2026-11-02', notes='Sat two desks over')
        fixtures.imported('companies', dict(initech=dict(contacts=[legacy], version=3)))
        self.assertEqual(people.migrate(), 1)
        self.assertEqual(companies.load()['initech']['contacts'][0], legacy | dict(headline='', degree='', source='manual', roles={}))
        self.assertEqual(people.migrate(), 0)
        page = self.page()
        self.assertEqual((page['people'][0]['outcome']['status'], page['people'][0]['outcome']['inherited'], page['plan']['done']), ('agreed', True, 'c1'))
        role = next(row for row in self.request('/people')[1]['roles'] if row['id'] == 'i1')
        self.assertEqual((role['people'], role['status']), (1, 'agreed'))

    def test_drafts_name_the_team_for_someone_on_it(self):
        page = self.add([dict(name='Theo Marsh', headline='Staff Engineer, Agent Platform')])[1]
        status, found = self.request(f"/people/drafts/i1?contact={page['people'][0]['id']}")
        self.assertEqual(status, 200)
        first = found['drafts'][0]
        self.assertIn('I saw you work on Agent Platform, the team this role is on.', first['text'])
        self.assertTrue(first['gate']['passed'], first['gate'])

    def test_the_team_read_falls_back_to_keywords_when_no_provider_is_allowed(self):
        page = self.page()
        self.assertEqual((page['llm'], page['read']['source'], page['read']['team']), (False, 'keywords', 'Agent Platform'))
        self.assertEqual(self.request('/people/read/i1', {})[0], 503)
        self.assertEqual(self.request('/people/read/i1')[1], dict(state='idle'))


class Import(test_prep.Server):
    PREAMBLE = ('Notes:\n"When exporting your connection data, you may notice that some of the email addresses are missing. You will only '
                'see email addresses for connections who have allowed it https://www.linkedin.com/psettings/privacy/email."\n\n')

    def connections(self, columns=True):
        header = 'First Name,Last Name,URL,Email Address,Company,Position,Connected On' if columns else 'First Name,Last Name,URL,Email Address,Connected On'
        rows = [('Theo', 'Marsh', 'https://www.linkedin.com/in/theo-marsh', '', 'Initech', 'Staff Engineer', '01 Mar 2024'),
                ('Ana', 'Kim', 'https://www.linkedin.com/in/ana-kim', 'ana@example.com', '"Globex, Inc."', 'Manager', '15 Dec 2025')]
        return (self.PREAMBLE + header + '\n' + '\n'.join(','.join(row if columns else row[:4] + row[6:]) for row in rows) + '\n').encode()

    def messages(self, extra=0):
        me, theo, ana = ('https://www.linkedin.com/in/riley-quinn', 'https://www.linkedin.com/in/theo-marsh', 'https://www.linkedin.com/in/ana-kim')
        rows = ['CONVERSATION ID,CONVERSATION TITLE,FROM,SENDER PROFILE URL,TO,RECIPIENT PROFILE URLS,DATE,SUBJECT,CONTENT,FOLDER,ATTACHMENTS',
                f'c1,,Riley Quinn,{me},Theo Marsh,{theo},2025-02-01 10:00:00 UTC,,"Hi Theo,\nlong time, with a comma",INBOX,',
                f'c1,,Theo Marsh,{theo},Riley Quinn,{me},2025-02-03 09:00:00 UTC,,Hey!,INBOX,',
                f'c2,,Ana Kim,{ana},Riley Quinn,{me},2024-07-09 12:00:00 UTC,,"PRIVATE words",INBOX,',
                f'c3,,Riley Quinn,{me},Ana Kim,{ana},2024-07-10 12:00:00 UTC,,ok,INBOX,']
        rows += [f'c{n + 9},,Riley Quinn,{me},Theo Marsh,{theo},2025-01-01 10:00:00 UTC,,"{"x" * 400}",INBOX,' for n in range(extra)]
        return ('\n'.join(rows) + '\n').encode()

    def upload(self, name, data, kind='application/octet-stream', origin='http://localhost:8741'):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port)
        connection.request('POST', f'/people/import?name={name}', data, {'Host': 'localhost:8741', 'Origin': origin, 'Content-Type': kind})
        response = connection.getresponse()
        status, content = response.status, response.read()
        connection.close()
        return status, json.loads(content) if status in (200, 422) else None

    def test_connections_with_the_preamble_and_with_or_without_company_columns(self):
        found = people.parse([('Connections.csv', self.connections())])
        self.assertEqual(found['connections'][1], dict(name='Ana Kim', url='https://www.linkedin.com/in/ana-kim', company='Globex, Inc.',
                                                       position='Manager', on='2025-12-15'))
        self.assertIsNone(found['messages'])
        bare = people.parse([('Connections.csv', self.connections(columns=False))])['connections']
        self.assertEqual(bare[0], dict(name='Theo Marsh', url='https://www.linkedin.com/in/theo-marsh', company='', position='', on='2024-03-01'))

    def test_messages_keep_counts_and_dates_per_person_never_the_text(self):
        found = people.parse([('messages.csv', self.messages())])['messages']
        self.assertEqual(found, [dict(url='https://www.linkedin.com/in/theo-marsh', name='Theo Marsh', count=2, last='2025-02-03'),
                                 dict(url='https://www.linkedin.com/in/ana-kim', name='Ana Kim', count=2, last='2024-07-10')])
        self.assertNotIn('PRIVATE', json.dumps(found))

    def test_a_zip_of_the_export_imports_both_and_stays_private(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as archive:
            archive.writestr('Basic_LinkedInDataExport_12-15-2026/Connections.csv', self.connections())
            archive.writestr('Basic_LinkedInDataExport_12-15-2026/messages.csv', self.messages())
            archive.writestr('Basic_LinkedInDataExport_12-15-2026/Profile.csv', 'First Name\nRiley\n')
        status, found = self.upload('export.zip', data.getvalue(), 'application/zip')
        self.assertEqual((status, found['connections'], found['messages'], found['companies']), (200, 2, 2, True))
        self.assertEqual(os.stat('jobbasaur.db').st_mode & 0o777, 0o600)
        self.assertEqual(self.request('/people')[1]['network']['connections'], 2)
        status, found = self.upload('messages.csv', self.messages(), 'text/csv')
        self.assertEqual((status, found['connections']), (200, 2))

    def test_an_export_without_companies_keeps_the_ones_already_imported(self):
        self.upload('Connections.csv', self.connections())
        before = people.network()['connections']
        lines = ['First Name,Last Name,URL,Connected On', *(f"{row['name'].split()[0]},{row['name'].split()[-1]},{row['url']},01 Dec 2026" for row in before),
                 'New,Person,https://www.linkedin.com/in/new-person,21 Dec 2026']
        status, found = self.upload('Connections.csv', '\n'.join(lines).encode())
        after = people.network()['connections']
        self.assertEqual((status, found['companies'], len(after)), (200, True, len(before) + 1))
        self.assertEqual([(row['company'], row['position']) for row in after[:-1]], [(row['company'], row['position']) for row in before])
        self.assertEqual(after[-1]['company'], '')

    def test_a_numbered_download_imports_and_an_unusable_file_changes_nothing(self):
        self.assertEqual(self.upload('Connections%20(1).csv', self.connections())[0], 200)
        before = people.network()['connections']
        status, found = self.upload('Connections.csv', b'First Name,Last Name,URL,Connected On')
        self.assertEqual((status, 'no connections' in found['error']), (422, True))
        locked = io.BytesIO()
        with zipfile.ZipFile(locked, 'w') as archive:
            archive.writestr('Connections.csv', self.connections())
        data = bytearray(locked.getvalue())
        data[6] |= 1
        data[data.index(b'PK\x01\x02') + 8] |= 1
        status, found = self.upload('export.zip', bytes(data), 'application/zip')
        self.assertEqual((status, 'password' in found['error']), (422, True))
        self.assertEqual(people.network()['connections'], before)

    def test_large_message_files(self):
        data = self.messages(extra=20000)
        self.assertGreater(len(data), 8 << 20)
        status, found = self.upload('messages.csv', data)
        self.assertEqual((status, found['messages']), (200, 2))
        self.assertEqual(people.network()['messages'][0]['count'], 20002)

    def test_the_network_loads_once_per_import_and_survives_a_restart(self):
        self.upload('Connections.csv', self.connections())
        first = people.network()
        self.assertIs(people.network(), first)
        db.here.path = None
        db.ready.clear()
        self.assertEqual(people.network(), first)
        self.upload('messages.csv', self.messages())
        self.assertEqual(len(people.network()['connections']), 2)
        self.assertIsNot(people.network(), first)

    def test_a_bad_export_keeps_the_network(self):
        self.upload('Connections.csv', self.connections())
        before = people.network()
        self.assertEqual(self.upload('bad.zip', b'PK\x03\x04broken', 'application/zip')[0], 422)
        self.assertEqual(people.network(), before)

    def test_anything_else_is_refused(self):
        self.assertEqual(self.upload('notes.csv', b'Name,Date\nA,B\n')[0], 422)
        self.assertEqual(self.upload('bad.zip', b'PK\x03\x04broken', 'application/zip')[0], 422)
        self.assertEqual(self.upload('Connections.csv', self.connections(), origin='https://evil.example')[0], 403)
        self.assertEqual(self.upload('Connections.csv', self.connections(), kind='text/plain')[0], 403)
        self.assertFalse(Path('network.json').exists())

    def test_a_zip_that_unpacks_past_the_cap_is_refused_unread(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('Connections.csv', self.connections() + b'\n' * (8 << 20))
        self.assertLess(len(data.getvalue()), 64 << 10)
        with mock.patch.dict(people.config, unpacked=4 << 20):
            self.assertEqual(self.upload('export.zip', data.getvalue(), 'application/zip')[0], 422)
        self.assertFalse(Path('network.json').exists())

    def test_imported_connections_at_the_company_are_offered_and_marked(self):
        discover.save(dict(jobs=[JOB]))
        self.upload('Connections.csv', self.connections())
        page = self.request('/people/role/i1')[1]
        self.assertEqual([row['name'] for row in page['nearby']], ['Theo Marsh'])
        page = self.request('/people/people/i1', dict(people=[dict(name='Theo Marsh', headline='Staff Engineer', url='https://www.linkedin.com/in/theo-marsh')],
                                                      source='network', version=0))[1]
        self.assertEqual(([(row['name'], row['added']) for row in page['nearby']], page['people'][0]['ties']), ([('Theo Marsh', True)], ['connected']))


class FakeTeamRead(test_drafts.FakeProvider):
    def test_the_team_read_survives_a_restart(self):
        discover.save(dict(jobs=[JOB]))
        self.request('/people/read/i1', {})
        self.assertEqual(self.wait('/people/read/i1')['state'], 'done')
        db.here.path = None
        db.ready.clear()
        self.assertEqual(self.request('/people/role/i1')[1]['read']['source'], 'ai')

    def test_team_read_through_the_fake_provider_is_cached_per_posting(self):
        discover.save(dict(jobs=[JOB]))
        self.assertEqual(self.request('/people/read/i1', {})[0], 202)
        found = self.wait('/people/read/i1')
        self.assertEqual(found['state'], 'done', found)
        read = self.request('/people/role/i1')[1]['read']
        self.assertEqual((read['source'], read['team'], read['model']), ('ai', 'Agent Platform', 'claude-haiku-5-5'))
        self.assertEqual(len(self.fake.seen), 1)
        self.assertEqual(os.stat('jobbasaur.db').st_mode & 0o777, 0o600)
        discover.save(dict(jobs=[dict(JOB, description=POSTING + 'More.')]))
        self.assertEqual(self.request('/people/role/i1')[1]['read']['source'], 'keywords')


if __name__ == '__main__':
    import unittest
    unittest.main()


class Connections(test_prep.Server):
    NETWORK = dict(imported='2026-12-01T00:00:00+00:00', companies=True, connections=[
        dict(name='Theo Marsh', url='https://www.linkedin.com/in/eng', company='Initech Financial', position='Staff Engineer', on='2024-03-01'),
        dict(name='Ana Kim', url='https://www.linkedin.com/in/ana', company='Initech | Agent Platform', position='Technical Recruiter', on=''),
        dict(name='Lee Park', url='https://www.linkedin.com/in/lee', company='Initech', position='Engineering Manager', on=''),
        dict(name='Ola Berg', url='https://www.linkedin.com/in/ola', company='Initech Health', position='Engineer', on=''),
        dict(name='Kai Moss', url='https://www.linkedin.com/in/kai', company='', position='Engineer', on='')],
        messages=[dict(name='Lee Park', url='https://www.linkedin.com/in/lee', count=4, last='2026-05-02')])

    def setUp(self):
        super().setUp()
        discover.save(dict(checked=None, sources=[], jobs=test_prep.JOBS))
        fixtures.imported('network', self.NETWORK)

    def test_profiles_match_the_employer_through_its_name_variants_and_parent(self):
        key = people.employer_key()
        self.assertEqual([key(name) for name in ('Initech Financial', 'Initech Holdings', 'Initech | Agent Platform', 'Initech Health')],
                         ['initech', 'initech', 'initech', 'initechhealth'])
        self.assertEqual(key('Amazon Web Services'), key('Amazon'))

    def test_the_best_to_ask_lead_and_recruiters_go_last(self):
        key, found = people.colleagues(people.network())
        self.assertEqual([(person['name'], person['kind'], bool(person['messaged'])) for person in found[key('Initech')]],
                         [('Lee Park', 'manager', True), ('Theo Marsh', 'engineer', False), ('Ana Kim', 'recruiter', False)])

    def test_feed_sends_only_the_count_and_the_role_fetches_people_with_a_drafted_intro(self):
        row = next(row for row in self.request('/feed')[1]['jobs'] if row['id'] == 'i1')
        self.assertEqual(row['connections'], 3)
        status, found = self.request('/people/network/i1')
        self.assertEqual((status, found['count'], found['messaged'], len(found['people'])), (200, 3, 1, 3))
        lee = found['people'][0]
        self.assertEqual(lee['messaged'], dict(count=4, last='2026-05-02'))
        self.assertTrue(lee['intro'].startswith('Hi Lee,'))
        for part in (test_prep.JOBS[0]['title'], 'Initech', 'https://example.com/jobs/i1', 'Builds agent systems.', 'Sam'):
            self.assertIn(part, lee['intro'])
        self.assertEqual(referrals.gate(lee['intro'])['violations'], [])
        self.assertIn('Are you recruiting for it?', found['people'][-1]['intro'])

    def test_the_boost_is_explained_and_moves_the_order_with_the_number(self):
        connected = people.colleagues(people.network())
        jobs = [dict(id='a', company='Initech', score=69, rank=69, factors=[]), dict(id='b', company='Globex', score=70, rank=70),
                dict(id='c', company='Initech', score=99)]
        score.boost(jobs, connected)
        self.assertEqual([(job['score'], job.get('rank')) for job in jobs], [(72, 72), (70, 70), (100, None)])
        self.assertEqual(jobs[0]['boost']['points'], score.config['connections']['boost'])
        self.assertTrue(jobs[0]['boost']['reason'].startswith('3 connections at Initech, 1 messaged before'))
        self.assertNotIn('connections', jobs[1])
        self.assertEqual(sorted(jobs[:2], key=score.best, reverse=True)[0]['id'], 'a')

    def test_today_people_and_companies_give_one_count(self):
        self.assertEqual(self.request('/people/network/i1')[1]['count'], 3)
        self.assertEqual(next(role['known'] for role in self.request('/people')[1]['roles'] if role['id'] == 'i1'), 3)
        self.assertEqual(len(self.request('/people/role/i1')[1]['nearby']), 3)
        self.assertEqual(next(row['known']['count'] for row in self.request('/companies')[1] if row['key'] == 'initech'), 3)

    def test_the_network_file_is_imported_and_comes_back_equal(self):
        self.assertEqual(people.network(), self.NETWORK)

    def test_no_network_changes_nothing(self):
        with db.transaction() as connection:
            connection.execute("DELETE FROM documents WHERE name = 'network'")
        self.assertEqual(self.request('/feed')[1]['jobs'][0]['connections'], 0)
        self.assertEqual(self.request('/people/network/i1')[1], dict(company='Initech', count=0, messaged=0, people=[]))
