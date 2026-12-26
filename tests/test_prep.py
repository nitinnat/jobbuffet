import json
import os
import tempfile
import unittest
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from unittest import mock
from urllib.request import Request, urlopen

import db
import fixtures
import kit
import paths
import prep
import server


def bullet(text):
    return dict(kind='paragraph', text=text, date='', bullet=True)


def master(*extra):
    return dict(name='Sam Example', headline='Engineer', contact='', summary='Builds agent systems.', sections=[
        dict(title='EXPERIENCE', blocks=[
            dict(kind='line', text='Initech', date='', bullet=False),
            dict(kind='role', text='Senior Software Engineer', date='Jan 2020 – Present', bullet=False),
            bullet('<b>Owned RAG from ingestion to answers</b>: hybrid search over 40,000 documents with a reranker'),
            bullet('Built agent evals on a public benchmark and a 300-case internal suite'),
            dict(kind='role', text='Globex  /  Research Assistant', date='2018 – 2019', bullet=False),
            bullet('Studied cursor tracking in tutorial videos'), *extra]),
        dict(title='TECHNICAL SKILLS', blocks=[dict(kind='paragraph', text='<b>Languages:</b> Python, SQL', date='', bullet=False)]),
    ])


POSTING = ('Requirements\n- Experience building retrieval systems with hybrid search\n- Proficiency in Rust\n'
           '- 3+ years of software engineering experience\n')
JOBS = [dict(id='i1', company='Initech', title='Senior Software Engineer, Agents', url='https://example.com/jobs/i1',
             location='Boston, MA', posted='2026-12-01', description=POSTING, stage='Saved')]
LEADS = [dict(id='lead-1', company='Initech Holdings', title='Staff Engineer, Retrieval', stage='Interview', url='https://example.com/l/1'),
         dict(id='lead-2', company='Umbrella', title='ML Engineer', stage='Saved', url='https://example.com/l/2'),
         dict(id='lead-3', company='Hooli', title='Agent Engineer', stage='Closed', url='https://example.com/l/3')]
SPONSORS = [dict(name='Initech', aliases=['Initech Holdings'], slugs=[], filings=60, aiFilings=25, medianWage=210000,
                 regions=None, period='CY2025-2026', tier='strong')]


class Server(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        self.enterContext(fixtures.targets())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        for name, value in {'sponsors.json': SPONSORS, 'openings.json': dict(jobs=JOBS), 'leads.json': LEADS,
                            'opportunity-decisions.json': {}}.items():
            Path(name).write_text(json.dumps(value))
        self.publish(1, master())
        self.httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(self.httpd.server_close)

    def publish(self, number, document):
        fixtures.master(number, dict(document=document))

    def request(self, path, body=None):
        Thread(target=self.httpd.handle_request, daemon=True).start()
        headers = {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'}
        try:
            with urlopen(Request(f'http://127.0.0.1:{self.httpd.server_port}{path}', headers=headers,
                                 data=None if body is None else json.dumps(body).encode())) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, None

    def overview(self):
        return self.request('/prep')[1]

    def story(self, start):
        return next(story for story in self.overview()['stories'] if story['bullet'].startswith(start))

    def prompt(self, key):
        return next(prompt for prompt in self.overview()['prompts'] if prompt['id'] == key)


class Routes(Server):
    def test_a_role_opens_before_there_are_resume_targets(self):
        with mock.patch.object(kit, 'profiles', {}):
            found, status = prep.get('/prep/roles/i1')
        self.assertEqual((status, found['target'], found['opener']), (200, None, None))

    def test_every_bullet_is_a_card_with_its_role_and_suggested_tags(self):
        found = self.overview()
        self.assertEqual((found['master'], found['llm'], len(found['stories'])), (1, False, 3))
        rag = self.story('Owned RAG')
        self.assertEqual((rag['where'], rag['figures'], rag['tags'], rag['ready'], rag['situation']),
                         ('Initech, Senior Software Engineer · Jan 2020 – Present', ['40,000'], [], False, ''))
        self.assertLessEqual({'rag', 'ownership'}, set(rag['suggestions']))
        self.assertEqual(self.story('Studied')['where'], 'Globex, Research Assistant · 2018 – 2019')

    def test_prompts_report_coverage(self):
        rag = self.prompt('d-rag-acl')
        self.assertEqual((rag['status'], rag['stories'], rag['suggested']), ('suggested', [], [self.story('Owned RAG')['id']]))
        self.assertEqual((self.prompt('b-conflict')['status'], self.prompt('b-conflict')['suggested']), ('uncovered', []))
        self.assertIsNone(self.prompt('q-evals')['status'])

    def test_saving_an_outline_does_not_confirm_guessed_themes(self):
        story = self.story('Owned RAG')
        status, saved = self.request(f"/prep/stories/{story['id']}", dict(situation=' Search missed exact part codes ', action='Added a lexical path',
                                                                         result='Recall rose'))
        self.assertEqual((status, saved['version'], saved['situation']), (200, 1, 'Search missed exact part codes'))
        story = self.story('Owned RAG')
        self.assertEqual((story['ready'], story['tags'], story['version']), (True, [], 1))
        self.assertEqual((self.prompt('d-rag-acl')['status'], self.prompt('b-ownership')['status']), ('suggested', 'suggested'))
        self.assertFalse(Path('prep.tmp').exists())

    def test_only_chosen_themes_cover_a_prompt(self):
        key = self.story('Owned RAG')['id']
        self.request(f'/prep/stories/{key}', dict(tags=['rag', 'conflict'], dismissed=['ownership']))
        story = self.story('Owned RAG')
        self.assertEqual((story['tags'], story['dismissed'], 'ownership' in story['suggestions'], 'rag' in story['suggestions']),
                         (['rag', 'conflict'], ['ownership'], False, False))
        self.assertEqual([self.prompt(prompt)['status'] for prompt in ('d-rag-acl', 'b-conflict', 'b-ownership')], ['linked', 'linked', 'uncovered'])
        self.request(f'/prep/stories/{key}', dict(version=1, situation='s', action='a', result='r'))
        self.assertEqual([self.prompt(prompt)['status'] for prompt in ('d-rag-acl', 'b-conflict', 'b-ownership')], ['ready', 'ready', 'uncovered'])

    def test_stale_version_is_refused(self):
        key = self.story('Owned RAG')['id']
        self.request(f'/prep/stories/{key}', dict(result='first'))
        self.assertEqual(self.request(f'/prep/stories/{key}', dict(result='second'))[0], 409)
        self.assertEqual(self.story('Owned RAG')['result'], 'first')

    def test_an_outline_survives_a_master_that_drops_or_keeps_its_bullet(self):
        kept, dropped = self.story('Owned RAG')['id'], self.story('Studied')['id']
        self.request(f'/prep/stories/{kept}', dict(result='kept'))
        self.request(f'/prep/stories/{dropped}', dict(result='dropped'))
        document = master(bullet('Shipped a scheduler'))
        document['sections'][0]['blocks'] = [block for block in document['sections'][0]['blocks'] if not block['text'].startswith('Studied')]
        self.publish(2, document)
        found = self.overview()
        self.assertEqual((found['master'], [(story['source'], story['result']) for story in found['stories']]),
                         (2, [('resume', 'kept'), ('resume', ''), ('resume', ''), ('retired', 'dropped')]))
        self.assertEqual(self.request(f'/prep/stories/{dropped}', dict(version=1, deleted=True))[0], 200)
        self.assertEqual(len(self.overview()['stories']), 3)

    def test_an_outline_moves_from_a_retired_card_to_its_reworded_bullet(self):
        old = self.story('Studied')['id']
        self.request(f'/prep/stories/{old}', dict(result='kept', tags=['ml']))
        document = master()
        document['sections'][0]['blocks'][-1]['text'] = 'Studied cursor tracking in software tutorial videos'
        self.publish(2, document)
        new = self.story('Studied cursor tracking in software')
        self.assertEqual((new['reworded'], new['result'], self.story('Owned RAG')['reworded']), (old, '', None))
        self.assertEqual(self.request(f"/prep/stories/{self.story('Owned RAG')['id']}", dict(moveFrom=new['id']))[0], 422)
        self.assertEqual(self.request(f"/prep/stories/{new['id']}", dict(moveFrom=old))[0], 200)
        found = self.overview()['stories']
        moved = self.story('Studied cursor tracking in software')
        self.assertEqual((len(found), moved['result'], moved['tags'], moved['version'], moved['reworded']), (3, 'kept', ['ml'], 1, None))

    def test_own_stories(self):
        status, saved = self.request('/prep/stories/new', dict(bullet='Disagreed about the queue design', tags=['conflict']))
        self.assertEqual((status, saved['id'][:4]), (200, 'own-'))
        self.assertEqual((self.story('Disagreed')['source'], self.prompt('b-conflict')['status']), ('own', 'linked'))
        self.assertEqual(self.request(f"/prep/stories/{self.story('Owned RAG')['id']}", dict(deleted=True))[0], 422)

    def test_invalid_story_bodies(self):
        key = self.story('Owned RAG')['id']
        for body in [dict(result=5), dict(result='x' * 4001), dict(tags=['nonsense']), dict(tags='rag'), dict(dismissed=['nonsense']), ['result']]:
            self.assertEqual(self.request(f'/prep/stories/{key}', body)[0], 422, body)
        self.assertEqual(self.request('/prep/stories/new', dict(bullet=' '))[0], 422)
        for body in [dict(tags=[[1]]), dict(dismissed=[{}]), dict(tags=[None]), dict(moveFrom=[1]), dict(moveFrom={})]:
            self.assertEqual(self.request(f'/prep/stories/{key}', body)[0], 422, body)
            self.assertEqual(self.request('/prep/stories/new', dict(body, bullet='A story'))[0], 422, body)
        self.assertEqual(self.request('/prep/stories/missing', dict(result='x'))[0], 404)
        self.assertFalse(Path('prep.json').exists())

    def test_roles_list_the_active_pipeline_then_today(self):
        self.assertEqual([(role['id'], role['stage']) for role in self.overview()['roles']],
                         [('lead-1', 'Interview'), ('lead-2', 'Saved'), ('i1', 'Today')])

    def test_role_prep_assembles_coverage_stories_sponsor_and_level(self):
        status, role = self.request('/prep/roles/i1')
        self.assertEqual((status, role['company'], role['stage'], role['sponsor']['tier'], role['level']),
                         (200, 'Initech', 'Today', 'strong', 'Senior IC level'))
        items = {item['text']: item for item in role['coverage']['items']}
        covered = items['Experience building retrieval systems with hybrid search']
        self.assertEqual((covered['status'], covered['story']), ('covered', self.story('Owned RAG')['id']))
        self.assertEqual((items['Proficiency in Rust']['status'], items['Proficiency in Rust']['missing']), ('gap', ['Rust']))
        self.assertEqual((role['notes'], role['checklist'], role['version']), ('', {}, 0))
        self.assertTrue(role['opener'])
        self.assertEqual(role['expect'][0], 'd-rag-acl')
        self.assertLessEqual(len(role['expect']), 3)

    def test_a_lead_without_posting_text_has_no_coverage(self):
        role = self.request('/prep/roles/lead-1')[1]
        self.assertEqual((role['stage'], role['coverage'], role['sponsor']['name']), ('Interview', dict(source='absent', cut=False, items=[]), 'Initech'))
        self.assertEqual(role['expect'], ['d-rag-acl'])
        self.assertEqual(self.request('/prep/roles/nobody')[0], 404)

    def test_the_visa_line_follows_the_immigration_status(self):
        asked = lambda: 'q-sponsorship' in {prompt['id'] for prompt in self.overview()['prompts']}
        self.assertEqual((self.overview()['visa'], asked()), ('', False))
        db.put_document('preferences', dict(immigration=dict(status='h1b_transfer')))
        self.assertEqual(self.overview()['visa'], 'I’m on an H-1B, so this would be a transfer to a new employer; it does not go through the lottery.')
        self.assertTrue(asked())
        db.put_document('preferences', dict(immigration=dict(status='h1b_transfer', i140Approved=True)))
        self.assertIn('H-1B with an approved I-140, so', self.overview()['visa'])
        db.put_document('preferences', dict(immigration=dict(status='citizen')))
        self.assertEqual(self.overview()['visa'], 'I’m a US citizen, so no sponsorship is needed.')

    def test_notes_and_checklist_are_kept_per_company(self):
        self.assertEqual(self.request('/prep/roles/i1', dict(notes=' Two rounds, practical coding ', checklist=dict(product=True)))[0], 200)
        self.assertEqual(self.request('/prep/roles/lead-1', dict(version=1, checklist=dict(visa=True)))[0], 200)
        role = self.request('/prep/roles/i1')[1]
        self.assertEqual((role['notes'], role['checklist'], role['version']), ('Two rounds, practical coding', dict(product=True, visa=True), 2))
        self.assertEqual(self.request('/prep/roles/i1', dict(notes='stale'))[0], 409)
        for body in [dict(version=2, notes=3), dict(version=2, checklist=dict(other=True)), dict(version=2, checklist=dict(visa='yes'))]:
            self.assertEqual(self.request('/prep/roles/i1', body)[0], 422, body)
        self.assertEqual(self.request('/prep/roles/nobody', dict(notes='x'))[0], 404)

    def test_the_prep_file_comes_back_equal_and_an_update_survives_a_restart(self):
        fixtures.imported('prep', dict(stories=dict(s=dict(bullet='b', version=1)), practice=dict(p=dict(rating='ok', count=1))))
        self.assertEqual(prep.load(), dict(stories=dict(s=dict(bullet='b', version=1)), companies={}, practice=dict(p=dict(rating='ok', count=1))))
        self.request('/prep/practice/b-conflict', dict(rating='work'))
        before = prep.load()
        db.here.path = None
        db.ready.clear()
        self.assertEqual(prep.load(), before)

    def test_practice_ratings_persist(self):
        self.request('/prep/practice/b-conflict', dict(rating='work'))
        self.assertEqual(self.request('/prep/practice/b-conflict', dict(rating='confident'))[0], 200)
        self.assertEqual({key: self.prompt('b-conflict')['practice'][key] for key in ('rating', 'count')}, dict(rating='confident', count=2))
        self.assertIsNone(self.prompt('b-failure')['practice'])
        self.assertEqual((self.request('/prep/practice/b-conflict', dict(rating='great'))[0], self.request('/prep/practice/nope', dict(rating='work'))[0]), (422, 404))


class Bank(unittest.TestCase):
    def test_every_prompt_is_complete_and_maps_to_known_themes(self):
        keys = [prompt['id'] for prompt in prep.bank['prompts']]
        self.assertEqual(len(keys), len(set(keys)))
        for prompt in prep.bank['prompts']:
            self.assertIn(prompt['kind'], ('guide', 'behavioural', 'design', 'fundamentals', 'coding', 'ask'), prompt['id'])
            self.assertLessEqual(set(prompt['tags']), set(prep.themes), prompt['id'])
            self.assertGreaterEqual(len(prompt['covers']), 3, prompt['id'])
            self.assertTrue(prompt['kind'] == 'ask' or len(prompt['mistakes']) >= 2, prompt['id'])
            self.assertTrue(prompt['tags'] if prompt['kind'] == 'design' else prompt['kind'] == 'behavioural' or not prompt['tags'], prompt['id'])

    def test_no_personal_fact_is_committed(self):
        self.assertNotRegex(paths.config('prep-prompts.json').read_text(), r'I-140|approved')

    def test_every_theme_is_asked_about(self):
        asked = {tag for prompt in prep.bank['prompts'] for tag in prompt['tags']}
        self.assertEqual(asked, set(prep.themes))
        for theme in prep.bank['themes']:
            self.assertEqual((len(theme['followUps']), theme['kind'] in ('behavioural', 'design'), bool(theme['keywords'])), (2, True, True), theme['key'])


if __name__ == '__main__':
    unittest.main()
