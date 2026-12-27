import json
import os
import re
import socket
import tempfile
import unittest
from datetime import datetime, timezone
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import companies
import db
import fixtures
import immigration
import quality
import referrals
import score
import server

NOW = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)
REGIONS = dict(Bay=40, Sea=5, NYC=3, Oth=12)
SPONSORS = [
    dict(name='Initech', aliases=['Initech Holdings'], slugs=['initechai'], filings=60, aiFilings=25, medianWage=210000,
         regions=REGIONS, period='CY2025-2026', tier='strong',
         approvals=dict(period='FY2023', total=90, entities={'INITECH INC': 90})),
    dict(name='Globex', aliases=[], slugs=[], filings=None, aiFilings=None, medianWage=None, regions=None,
         period='CY2025-2026', tier='unknown'),
    dict(name='Hooli', aliases=[], slugs=[], filings=900, aiFilings=80, medianWage=190000, regions=REGIONS,
         period='CY2025-2026', tier='strong'),
]
CAREERS = [dict(name='Hooli', url='https://careers.example.com/hooli?q=agents')]
SOURCES = [dict(platform='Greenhouse', slug='initechai', name='Initech'),
           dict(platform='Workday', slug='globex.wd12/Globex_Careers', name='Globex'),
           dict(platform='Amazon', slug='USA', name='Vandelay AI')]
CONTACT = dict(id='c1', name='Dana Whitfield', relationship='colleague', via='Globex', url='https://www.linkedin.com/in/example',
               status='to_ask', contactedOn='', notes='Sat two desks over')
RESUME = dict(name='Riley Quinn', headline='Senior <b>Agent</b> Engineer', contact=[], sections=[],
              summary='Builds agent platforms on Python and Kubernetes. Ran evals for 40 tools. Based in Boston.')


def job(id, company, title='Senior Software Engineer, Agents', **fields):
    return dict(id=id, company=company, title=title, url=f'https://example.com/jobs/{id}', location='Boston, MA',
                posted='2026-12-01', description='Build agent systems with retrieval and evals.') | fields


JOBS = [
    job('i1', 'Initech'),
    job('i2', 'Initech Holdings, Inc.', 'Applied AI Engineer'),
    job('i3', 'initechai', 'Staff Engineer, Agent Platform'),
    job('i4', 'INITECH', 'Engineering Manager, Agents'),
    job('i5', 'Initech', 'Agent Engineer, Evals', posted='2026-08-01'),
    job('i6', 'Initech', 'Agent Engineer, Retrieval'),
    job('i7', 'Initech', 'Agent Engineer, Tools', stale=True),
    job('i8', 'Initech', 'Agent Engineer, Memory'),
    job('g1', 'Globex Labs'),
    job('v1', 'Vandelay AI'),
]
DECISIONS = {score.key(JOBS[5]): dict(reason='', keys=[])}
LEADS = [
    dict(id='lead-1', company='Initech Holdings', title='Agent Engineer, Memory', stage='Applied', appliedAt='2026-12-10',
         url='https://example.com/jobs/i8', events=[dict(at='2026-12-10T15:00:00+00:00', type='applied', note='')]),
    dict(id='lead-2', company='Umbrella', title='ML Engineer', stage='Saved', url='https://example.com/u/1', events=[]),
]


def build(**options):
    return {row['name']: row for row in companies.build(SPONSORS, JOBS, DECISIONS, LEADS, options.pop('saved', {}), CAREERS,
                                                        SOURCES, now=NOW, **options)}


def setUpModule():
    unittest.enterModuleContext(fixtures.workdir())


class Build(unittest.TestCase):
    def test_one_row_per_employer_across_name_variants(self):
        rows = build()
        self.assertEqual(sorted(rows), ['Globex', 'Hooli', 'Initech', 'Umbrella', 'Vandelay AI'])
        self.assertEqual(len({row['key'] for row in rows.values()}), 5)

    def test_open_roles_follow_the_today_rules(self):
        roles = build()['Initech']['openRoles']
        self.assertEqual(sorted(role['id'] for role in roles['roles']), ['i1', 'i2', 'i3'])
        self.assertEqual((roles['count'], roles['best']), (3, roles['roles'][:3]))
        self.assertEqual([role['score'] for role in roles['roles']], sorted((role['score'] for role in roles['roles']), reverse=True))
        self.assertEqual(roles['roles'][0].keys(), {'id', 'title', 'score', 'posted', 'url', 'location', 'similar', 'similarTo'})

    def test_similar_requisitions_follow_their_representative(self):
        extra = [job('s1', 'Initech', 'AI Engineer 5 (Platform)'), job('s2', 'Initech', 'AI Engineer 5 (Foundations)', posted='2026-11-20')]
        roles = {row['name']: row for row in companies.build(SPONSORS, JOBS + extra, DECISIONS, LEADS, {}, now=NOW)}['Initech']['openRoles']
        self.assertEqual(roles['count'], 5)
        self.assertEqual([(role['id'], role['similar'], role['similarTo']) for role in roles['roles'] if role['id'][0] == 's'],
                         [('s1', 1, None), ('s2', 0, 's1')])
        self.assertEqual(roles['roles'][-1]['id'], 's2')
        self.assertNotIn('s2', [role['id'] for role in roles['best']])
        leading = [role['score'] for role in roles['roles'] if not role['similarTo']]
        self.assertEqual(leading, sorted(leading, reverse=True))
        self.assertEqual(sum(role['similar'] for role in roles['roles']), sum(1 for role in roles['roles'] if role['similarTo']))

    def test_sponsor_facts(self):
        rows = build()
        self.assertEqual([rows['Initech'][fact] for fact in ('tier', 'filings', 'aiFilings', 'medianWage', 'regions')],
                         ['strong', 60, 25, 210000, REGIONS])
        self.assertEqual((rows['Initech']['approvals']['total'], rows['Hooli']['approvals']), (90, None))
        for name, tier in dict(Globex='unknown', Umbrella=None, **{'Vandelay AI': None}).items():
            self.assertEqual((rows[name]['tier'], rows[name]['filings'], rows[name]['regions']), (tier, None, None), name)

    def test_a_company_known_only_from_its_labor_department_filings_has_their_tier(self):
        for filed, tier in [(dict(h1b=167, perm=42), 'some'), (dict(h1b=3, perm=0), 'thin'), (dict(h1b=0, perm=42), None)]:
            with mock.patch('dol.evidence', lambda name, lookup: dict(year='FY2026', **filed) if name == 'Umbrella' else None):
                self.assertEqual((build()['Umbrella']['tier'], build()['Initech']['tier']), (tier, 'strong'), filed)

    def test_leads_and_last_activity(self):
        rows = build()
        self.assertEqual(rows['Initech']['leads'], [dict(id='lead-1', title='Agent Engineer, Memory', stage='Applied',
                                                         appliedAt='2026-12-10', url='https://example.com/jobs/i8')])
        self.assertEqual(rows['Initech']['lastActivity'], '2026-12-10')
        self.assertEqual((rows['Umbrella']['leads'][0]['stage'], rows['Umbrella']['lastActivity']), ('Saved', None))

    def test_links(self):
        rows = build()
        self.assertEqual((rows['Hooli']['careersUrl'], rows['Hooli']['boardUrl'], rows['Hooli']['openRoles']['count']),
                         ('https://careers.example.com/hooli?q=agents', None, 0))
        self.assertEqual((rows['Initech']['careersUrl'], rows['Initech']['boardUrl']),
                         (None, 'https://job-boards.greenhouse.io/initechai'))
        self.assertEqual((rows['Globex']['boardUrl'], rows['Vandelay AI']['boardUrl']),
                         ('https://globex.wd12.myworkdayjobs.com/Globex_Careers', 'https://www.amazon.jobs/en/search?country=USA'))

    def test_contacts_and_referral_summary(self):
        rows = build(saved=dict(initech=dict(contacts=[CONTACT, dict(CONTACT, id='c2', name='Sam Okafor', status='agreed')])),
                     schools=['Springfield Tech'])
        self.assertEqual(rows['Initech']['contacts'][0], CONTACT)
        self.assertEqual({field: rows['Initech']['referral'][field] for field in ('count', 'status', 'name')},
                         dict(count=2, status='agreed', name='Sam Okafor'))
        self.assertEqual((rows['Hooli']['contacts'], rows['Hooli']['referral']['count'], rows['Hooli']['referral']['status']), ([], 0, None))
        self.assertEqual(rows['Hooli']['referral']['search'],
                         'https://www.linkedin.com/search/results/people/?keywords=%22Hooli%22&network=%5B%22F%22%2C%22S%22%5D')
        self.assertEqual(rows['Hooli']['referral']['alumni'], [dict(
            school='Springfield Tech', url='https://www.linkedin.com/search/results/people/?keywords=%22Hooli%22+%22Springfield+Tech%22')])
        self.assertEqual(build()['Hooli']['referral']['alumni'], [])
        self.assertEqual(referrals.links('O\'Reilly "Media"', ['"State" U']), dict(
            search='https://www.linkedin.com/search/results/people/?keywords=%22O%27Reilly+Media%22&network=%5B%22F%22%2C%22S%22%5D',
            alumni=[dict(school='State U', url='https://www.linkedin.com/search/results/people/?keywords=%22O%27Reilly+Media%22+%22State+U%22')]))

    def test_saved_state(self):
        rows = build(saved=dict(initech=dict(target=True, note='Reapply after March', version=2, updated='2026-12-14T09:00:00+00:00'),
                                gone=dict(target=True, note='', version=1)))
        self.assertEqual([rows['Initech'][field] for field in ('target', 'note', 'version', 'lastActivity')],
                         [True, 'Reapply after March', 2, '2026-12-14'])
        self.assertEqual([rows['Hooli'][field] for field in ('target', 'note', 'version')], [False, '', 0])
        self.assertEqual(len(rows), 5)

    def test_no_network(self):
        with mock.patch('socket.socket.connect', side_effect=AssertionError('network')):
            self.assertEqual(build()['Hooli']['careersUrl'], CAREERS[0]['url'])
            self.assertEqual(build(saved=dict(hooli=dict(contacts=[CONTACT])))['Hooli']['referral']['count'], 1)
            self.assertEqual(len(referrals.drafts(CONTACT, dict(title='Agent Engineer', url='https://example.com/1'), 'Hooli', RESUME)['drafts']), 1)


class Routes(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        for name, value in {'sponsors.json': SPONSORS, 'openings.json': dict(jobs=JOBS), 'leads.json': LEADS,
                            'opportunity-decisions.json': DECISIONS, 'careers.json': CAREERS, 'sources.json': SOURCES}.items():
            Path(name).write_text(json.dumps(value))
        fixtures.master(1, dict(document=RESUME))
        self.httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(self.httpd.server_close)

    def request(self, path, body=None):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        headers = {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'}
        try:
            with urlopen(Request(f'http://127.0.0.1:{self.httpd.server_port}{path}', headers=headers,
                                 data=body and json.dumps(body).encode())) as response:
                return response.status, json.loads(response.read() or 'null')
        except HTTPError as error:
            return error.code, None

    def row(self, name):
        return next(row for row in self.request('/companies')[1] if row['name'] == name)

    def test_get(self):
        status, rows = self.request('/companies')
        self.assertEqual((status, len(rows), self.row('Initech')['openRoles']['count']), (200, 5, 3))

    def test_roles_are_scored_on_the_current_sponsor_record(self):
        stored = [dict(item, sponsor=dict(name='Initech', tier='unknown', filings=None, period='CY2025-2026')) for item in JOBS]
        Path('openings.json').write_text(json.dumps(dict(jobs=stored)))
        fresh = score.score(dict(JOBS[0], sponsor=dict(SPONSORS[0])))[0]
        self.assertEqual(self.row('Initech')['openRoles']['roles'][0]['score'], fresh)

    def test_note_and_target_persist_under_the_canonical_key(self):
        self.assertEqual(self.request('/companies/Initech%20Holdings', dict(target=True, note='  Reapply after March '))[0], 200)
        self.assertEqual([self.row('Initech')[field] for field in ('target', 'note', 'version')], [True, 'Reapply after March', 1])
        self.assertEqual(self.request('/companies/initech', dict(target=False, version=1))[1]['note'], 'Reapply after March')
        self.assertEqual(list(companies.load()), ['initech'])

    def test_companies_json_comes_back_equal_and_an_update_survives_a_restart(self):
        fixtures.imported('companies', dict(hooli=dict(note='y', contacts=[]), initech=dict(target=True, version=2, contacts=[CONTACT])))
        self.assertEqual(companies.load(), json.loads(Path('companies.json').read_text()))
        self.assertEqual(self.request('/companies/hooli', dict(note='kept', version=0))[0], 200)
        self.assertEqual(self.request('/companies/initech/contacts', dict((key, value) for key, value in CONTACT.items() if key != 'id')
                                      | dict(name='Sam Okafor', version=2))[0], 200)
        before = companies.load()
        db.here.path = None
        db.ready.clear()
        self.assertEqual(companies.load(), before)
        self.assertEqual((before['hooli']['note'], [row['name'] for row in before['initech']['contacts']]), ('kept', ['Dana Whitfield', 'Sam Okafor']))

    def test_stale_version_is_refused(self):
        self.request('/companies/hooli', dict(note='first'))
        self.assertEqual(self.request('/companies/hooli', dict(note='second'))[0], 409)
        self.assertEqual(self.row('Hooli')['note'], 'first')

    def test_invalid_bodies(self):
        for body in [dict(target='yes'), dict(note=5), dict(note='x' * 4001), ['note']]:
            self.assertEqual(self.request('/companies/hooli', body)[0], 422, body)
        self.assertFalse(Path('companies.json').exists())

    def contact(self, **fields):
        fields = {key: value for key, value in (CONTACT | fields).items() if key != 'id' or 'id' in fields}
        return self.request('/companies/initech/contacts', fields)

    def test_contacts_are_added_edited_and_removed(self):
        status, saved = self.contact(name='  Dana Whitfield ')
        added = saved['contacts'][0]
        self.assertEqual((status, saved['version'], added | dict(id='c1')), (200, 1, CONTACT))
        self.assertEqual(self.contact(name='Sam Okafor', relationship='alumni', version=1)[1]['version'], 2)
        status, saved = self.contact(id=added['id'], status='agreed', contactedOn='2026-12-08', version=2)
        self.assertEqual((status, [row['name'] for row in saved['contacts']], saved['contacts'][0]['status']),
                         (200, ['Dana Whitfield', 'Sam Okafor'], 'agreed'))
        self.assertEqual(self.row('Initech')['referral'] | dict(search='', alumni=[]),
                         dict(count=2, status='agreed', name='Dana Whitfield', search='', alumni=[]))
        status, saved = self.request('/companies/initech/contacts', dict(id=added['id'], deleted=True, version=3))
        self.assertEqual((status, [row['name'] for row in saved['contacts']]), (200, ['Sam Okafor']))
        self.assertEqual(self.request('/companies/initech', dict(note='kept', version=4))[1]['contacts'], saved['contacts'])
        self.assertFalse(Path('companies.tmp').exists())

    def test_contact_writes_are_checked(self):
        self.contact()
        self.assertEqual(self.contact(name='Second')[0], 409)
        self.assertEqual(self.contact(id='nope', version=1)[0], 404)
        for fields in [dict(name=' '), dict(name='x' * 121), dict(relationship='friend'), dict(status='maybe'), dict(notes=5),
                       dict(url='javascript:alert(1)'), dict(url='https://a b'), dict(url='http://example.com/p'),
                       dict(url='https://ok.example/\u202e'), dict(url='https://exämple.com/in/x'), dict(name='Dana\u202e Whitfield'),
                       dict(contactedOn='2026-13-01'),
                       dict(contactedOn='2999-01-01'), dict(contactedOn='yesterday')]:
            self.assertEqual(self.contact(version=1, **fields)[0], 422, fields)
        self.assertEqual(len(self.row('Initech')['contacts']), 1)

    def test_referral_summary_on_today_and_leads(self):
        self.contact(status='referred')
        today = self.request('/today')[1]['jobs']
        self.assertEqual({job['referral']['status'] for job in today if job['company'].lower().startswith('initech')}, {'referred'})
        self.assertFalse(any('name' in job['referral'] for job in today))
        initech = next(job['referral'] for job in today if job['company'].lower().startswith('initech'))
        row = self.row('Initech')
        self.assertEqual((initech['key'], initech['search']), (row['key'], row['referral']['search']))
        leads = {lead['company']: lead['referral'] for lead in self.request('/leads')[1]}
        self.assertEqual((leads['Initech Holdings']['name'], leads['Umbrella']['count']), ('Dana Whitfield', 0))
        self.assertIn('%22Umbrella%22', leads['Umbrella']['search'])

    def test_drafts_name_the_role_and_quote_only_the_resume(self):
        contact = self.contact()[1]['contacts'][0]['id']
        status, found = self.request(f'/companies/initech/drafts?contact={contact}&role=i1')
        self.assertEqual((status, found['suggested'], [draft['kind'] for draft in found['drafts']]), (200, 'colleague', ['colleague']))
        self.assertEqual(found['blurb'], 'Senior Agent Engineer\nBuilds agent platforms on Python and Kubernetes.')
        for draft in found['drafts']:
            self.assertTrue(draft['gate']['passed'], draft)
            for part in ('Hi Dana,', 'the Senior Software Engineer, Agents role at Initech:\nhttps://example.com/jobs/i1\n', found['blurb'], '\n\nRiley'):
                self.assertIn(part, draft['text'])
            self.assertFalse(set(re.findall(r'\d+', draft['text'].replace('https://example.com/jobs/i1', ''))), draft['text'])
        self.assertEqual(found['drafts'][0]['text'], """Hi Dana,

I'm applying for the Senior Software Engineer, Agents role at Initech:
https://example.com/jobs/i1

We worked together at Globex. Would you refer me for it?

If the referral form asks about me, you can paste this:
Senior Agent Engineer
Builds agent platforms on Python and Kubernetes.

If you'd rather not, that's fine. Just let me know.

Riley""")
        self.assertEqual(self.request(f'/companies/initech/drafts?contact={contact}&role=lead-1')[1]['drafts'][0]['text'].count('Agent Engineer, Memory'), 1)
        for query in (f'contact={contact}&role=g1', 'contact=nope&role=i1', ''):
            self.assertEqual(self.request(f'/companies/initech/drafts?{query}')[0], 404, query)
        db.connect().execute('DELETE FROM resume_versions')
        self.assertEqual(self.request(f'/companies/initech/drafts?contact={contact}&role=i1')[0], 404)

    def test_drafts_follow_the_relationship(self):
        role = dict(title='Agent Engineer', url='https://example.com/jobs/i1')
        for fields, kinds, suggested, lines in [
                (dict(), ['colleague'], 'colleague', ['We worked together at Globex. Would you refer me for it?']),
                (dict(via=''), ['colleague'], 'colleague', ["We've worked together, so I wanted to ask you. Would you refer me for it?"]),
                (dict(relationship='alumni', via='Springfield Tech'), ['weak'], 'weak',
                 ["We both went to Springfield Tech. I'm applying", "We haven't worked together"]),
                (dict(relationship='second', via='Sam Okafor'), ['weak'], 'weak', ["We are both connected to Sam Okafor. I'm applying"]),
                (dict(relationship='second', via=''), ['weak'], 'weak', ["Hi Dana,\n\nI'm applying"]),
                (dict(relationship='recruiter', via='Met at a meetup'), ['recruiter'], 'recruiter',
                 ['Are you recruiting for it? If not, could you tell me who is?\n\nTwo lines on me:\n']),
                (dict(relationship='none', via=''), ['weak'], 'weak', ['Would you be open to referring me? Here is what I do:', "If you'd rather not, I understand."]),
                (dict(relationship='none', via='', kind='recruiter'), ['recruiter'], 'recruiter', ['Are you recruiting for it?']),
                (dict(status='asked'), ['colleague', 'followup'], 'followup', []),
                (dict(status='no_reply'), ['colleague', 'followup'], 'followup', [])]:
            found = referrals.drafts(CONTACT | fields, role, 'Initech', RESUME)
            texts = {draft['kind']: draft['text'] for draft in found['drafts']}
            self.assertEqual((list(texts), found['suggested']), (kinds, suggested), fields)
            for line in lines:
                self.assertIn(line, texts[kinds[0]])
            for text in texts.values():
                self.assertEqual(referrals.gate(text), dict(passed=True, violations=[]), text)
                if fields.get('relationship') == 'none':
                    self.assertNotIn('worked', text)
                if fields.get('relationship'):
                    for wrong in ('worked together at', 'Met at a meetup', 'so you know how I work', "ask someone else", 'this week'):
                        self.assertNotIn(wrong, text.replace("haven't worked together", ''))
        recruiter = referrals.drafts(CONTACT | dict(relationship='recruiter', status='asked'), role, 'Initech', RESUME)['drafts']
        self.assertNotIn('refer', recruiter[0]['text'] + recruiter[1]['text'])

    def test_follow_up_names_the_last_contact(self):
        role = dict(title='Agent Engineer', url='https://example.com/jobs/i1')
        text = lambda **fields: referrals.drafts(CONTACT | dict(status='asked') | fields, role, 'Initech', RESUME)['drafts'][1]['text']
        self.assertIn('Following up on my note from Nov 20 about the Agent Engineer role at Initech:\nhttps://example.com/jobs/i1\n',
                      text(contactedOn='2026-11-20'))
        self.assertIn('Following up on my earlier note about', text())
        self.assertIn("Are you able to refer me? A no is fine; I'd just like to know either way.", text())
        self.assertNotIn('last week', text() + text(contactedOn='2026-12-08'))

    def test_message_gate(self):
        self.assertEqual(self.request('/companies/initech/drafts', dict(text='Hi Dana, would you refer me? We worked on billing together.'))[1],
                         dict(gate=dict(passed=True, violations=[])))
        gate = self.request('/companies/initech/drafts', dict(text='I hope this note finds you well. I am a huge fan, and passionate. '
                                                                   'See https://example.com/amazing-various'))[1]['gate']
        self.assertEqual(gate, dict(passed=False, violations=['Phrase "hope this note finds you well"', 'Phrase "huge fan"',
                                                              'Phrase "passionate"']))
        for body in [dict(note='x'), dict(text=5), dict(text='x' * 4001)]:
            self.assertEqual(self.request('/companies/initech/drafts', body)[0], 422, body)
        self.assertIn('Banned phrase "Worked on"', quality.wording('Worked on billing')[0])

    def test_schools_in_preferences(self):
        self.assertEqual(self.request('/preferences', dict(schools=[' Springfield Tech ']))[0], 204)
        self.assertEqual(db.document('preferences')['schools'], ['Springfield Tech'])
        self.assertEqual(self.row('Hooli')['referral']['alumni'][0]['school'], 'Springfield Tech')
        for schools in ['Springfield Tech', [''], [5], ['a'] * 6]:
            self.assertEqual(self.request('/preferences', dict(schools=schools, version=1))[0], 422, schools)


class MessageGate(unittest.TestCase):
    """quality.message is shared by referral requests and recruiter replies; these pin both kinds against a second definition."""

    def test_kind_is_required(self):
        with self.assertRaises(TypeError):
            quality.message('Hi Dana')
        with self.assertRaises(KeyError):
            quality.message('Hi Dana', 'other')

    def test_links_and_the_visa_clause_depend_on_the_kind(self):
        linked = 'I am applying for the Agent Engineer role: https://example.com/jobs/1 and need an H-1B transfer.'
        self.assertEqual(quality.message(linked, 'referral'), [])
        self.assertEqual(quality.message(linked, 'reply'), ['Message includes a link or contact details'])
        plain = 'I am applying for the Agent Engineer role. Would you refer me?'
        self.assertEqual(quality.message(plain, 'referral'), [])
        self.assertEqual(quality.message(plain, 'reply'), [])
        transfer, citizen = (immigration.resolve(dict(immigration=dict(status=key))) for key in ('h1b_transfer', 'citizen'))
        self.assertEqual(quality.message(plain, 'reply', status=transfer), ['Message does not state that you need an H-1B transfer'])
        self.assertEqual(quality.message(linked, 'reply', status=transfer), ['Message includes a link or contact details'])
        self.assertEqual(quality.message(plain, 'reply', status=citizen), [])

    def test_limits_and_punctuation_depend_on_the_kind(self):
        visa = 'I need an H-1B transfer. '
        self.assertEqual(quality.message(visa + 'word ' * 86, 'reply'), ['Message is 91 words, over the limit of 90'])
        self.assertEqual(quality.message(visa + 'word ' * 86, 'referral'), [])
        self.assertEqual(quality.message('word ' * 151, 'referral'), ['Message is 151 words, over the limit of 150'])
        self.assertEqual(quality.message(visa + 'Thanks!', 'reply'), ['Phrase "!"'])
        self.assertEqual(quality.message('Thanks!', 'referral'), [])
        self.assertEqual(quality.message('Thanks!!', 'referral'), ['Phrase "!!"'])

    def test_one_phrase_list_for_both_kinds(self):
        for phrase in ['pick your brain', 'quick favour', 'sorry to bother', 'thanks in advance', 'fantastic', 'kindly', 'honoured',
                       'humbled', 'truly', 'deeply', "don't hesitate", 'thank you so much', 'look forward to hearing',
                       'great opportunity', 'perfect candidate', 'fast learner', 'impressed', 'admire', 'inspired by', 'seamless']:
            for kind in quality.kinds:
                self.assertIn(f'Phrase "{phrase}"', quality.message(f'I need an H-1B transfer and {phrase} here', kind), (phrase, kind))
        for fine in ['the ad impressions pipeline', 'the admiralty charts team', 'we worked on billing', 'I helped ship it']:
            self.assertEqual(quality.message(fine, 'referral'), [], fine)

    def test_numbers_must_come_from_the_sources(self):
        text = 'I need an H-1B transfer and ran evals for 40 tools across 12 teams.'
        self.assertEqual(quality.message(text, 'reply', ['Ran evals for 40 tools.']), ['"12" is not in the message or your local data'])
        self.assertEqual(quality.message(text + ' https://example.com/jobs/8350696', 'referral', ['40 tools, 12 teams']), [])


if __name__ == '__main__':
    unittest.main()
