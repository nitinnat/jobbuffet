import base64
import json
import os
import tempfile
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

import pypdfium2 as pdfium

import answers
import application
import db
import fixtures
import kit
import pipeline
import resume
import server
import user
from test_resume import bullet, fixture, fixture_summary, plainer, sound

HEADERS = {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'}
JOB = dict(id='gh-initech-1', company='Initech AI', title='Senior Agent Engineer (Remote)', url='https://example.com/initech/1',
           location='Remote', description='Build agent platforms in Python and SQL.')


def kept():
    """The sent copies in resumes/, each with its row."""
    files = sorted(path.name for path in resume.folder.iterdir())
    assert files == [row['file'] for row in db.connect().execute('SELECT file FROM pdfs ORDER BY file')]
    return [name for name in files if not name.startswith('master-')]


def text(pdf):
    with pdfium.PdfDocument(pdf) as file:
        return ' '.join(' '.join(page.get_textpage().get_text_range() for page in file).split())


class FileName(unittest.TestCase):
    def test_name_company_and_role_in_plain_ascii(self):
        self.assertEqual(kit.file_name('Ada Example', 'Initech AI, Inc.', 'Senior Agent Engineer (Remote - US)'),
                         'Ada-Example-Initech-AI-Inc-Senior-Agent-Engineer.pdf')
        self.assertEqual(kit.file_name('José Müller', None, 'Staff Engineer / ML'), 'Jose-Muller-Staff-Engineer-ML.pdf')
        self.assertLessEqual(len(kit.file_name('Ada Example', 'Initech', 'Engineer ' * 40)), 124)


class Http(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf').absolute()))
        self.enterContext(fixtures.targets())
        fixture_summary(self)
        Path('leads.json').write_text('[]')
        Path('opportunity-decisions.json').write_text('{}')
        Path('openings.json').write_text(json.dumps(dict(checked=None, sources=[], jobs=[JOB])))
        self.publish(1, fixture([bullet(sound), bullet(plainer)]))
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def publish(self, number, doc):
        resume.record(number, doc, 'Fixture', resume.render(doc))

    def call(self, method, url, body=None, headers=HEADERS):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=30)
        connection.request(method, url, None if body is None else json.dumps(body).encode(), headers)
        response = connection.getresponse()
        content = response.read()
        connection.close()
        kind = response.getheader('Content-Type') or ''
        return response.status, json.loads(content) if response.status == 200 and 'json' in kind else content, response

    def apply(self, request, **body):
        return self.call('POST', f'/leads/{JOB["id"]}/apply', dict(requestId=request, job=JOB, **body))


class Answers(Http):
    def test_defaults_then_saved_answers(self):
        status, form, _ = self.call('GET', '/form-answers')
        self.assertEqual(status, 200)
        self.assertEqual([item['key'] for item in form], [key for key, *_ in application.questions])
        self.assertEqual({item['key']: item['text'] for item in form if item['text']},
                         dict(authorization='I am authorized to work in the US; no sponsorship needed.', sponsorship='No.'))
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, immigration=dict(status='h1b_transfer')))[0], 204)
        self.assertEqual({item['key']: item['text'] for item in self.call('GET', '/form-answers')[1] if item['text']}, dict(
            authorization='I am authorized to work in the US on an H-1B and will need an H-1B transfer.',
            sponsorship='Yes, an H-1B transfer.'))
        self.assertEqual(self.call('POST', '/preferences', dict(version=1, immigration=dict(status='h1b_transfer', i140Approved=True),
                                                                answers=dict(start=' Two weeks ', salary='')))[0], 204)
        form = {item['key']: item['text'] for item in self.call('GET', '/form-answers')[1]}
        self.assertEqual((form['start'], form['salary'], form['sponsorship']),
                         ('Two weeks', '', 'Yes, an H-1B transfer; I have an approved I-140.'))
        self.assertEqual(db.document('preferences')['answers'], dict(start='Two weeks'))

    def test_bad_answers_are_refused(self):
        for answers in [dict(start='x' * 501), dict(favourite='blue'), ['Two weeks'], dict(start=5)]:
            self.assertEqual(self.call('POST', '/preferences', dict(version=0, answers=answers))[0], 422, answers)
        self.assertIsNone(db.document('preferences'))

    def test_daily_goal_is_a_whole_number_from_1_to_30(self):
        for goal in [0, 31, 2.5, '5', True]:
            self.assertEqual(self.call('POST', '/preferences', dict(version=0, goal=goal))[0], 422, goal)
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, goal=8))[0], 204)
        self.assertEqual(db.document('preferences')['goal'], 8)

    def test_follow_up_days_set_the_reminder_schedule(self):
        for days in [0, 31, 2.5, '7', True]:
            self.assertEqual(self.call('POST', '/preferences', dict(version=0, followUpDays=days))[0], 422, days)
        for names in ('goal', ['goal', 'other'], [1]):
            self.assertEqual(self.call('POST', '/preferences', dict(version=0, extras=names))[0], 422, names)
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, followUpDays=4, extras=['goal']))[0], 204)
        self.assertEqual(db.document('preferences')['followUpDays'], 4)
        self.assertEqual(db.document('preferences')['extras'], ['goal'])
        self.assertEqual(pipeline.spacing(), (4, 8))


class Form(Http):
    """What the desktop app fills an application form with."""

    def read(self, job, path=''):
        Path('openings.json').write_text(json.dumps(dict(checked=None, sources=[], jobs=[job])))
        return self.call('GET', f'/application-form/{job["id"]}{path}')[:2]

    def test_the_address_of_each_systems_form(self):
        for url, wanted in [
            ('https://jobs.lever.co/initech/1f-2a', 'https://jobs.lever.co/initech/1f-2a/apply'),
            ('https://jobs.lever.co/initech/1f-2a/apply?x=1', 'https://jobs.lever.co/initech/1f-2a/apply'),
            ('https://jobs.ashbyhq.com/initech/1f-2a', 'https://jobs.ashbyhq.com/initech/1f-2a/application'),
            ('https://job-boards.greenhouse.io/initech/jobs/1', 'https://job-boards.greenhouse.io/initech/jobs/1'),
            ('https://jobs.lever.co.evil.example/initech/1', None), ('https://example.com/?u=https://jobs.lever.co/a/b', None), ('javascript:alert(1)', None), ('', None),
        ]:
            self.assertEqual(application.address(dict(id='x-1', url=url)), wanted, url)
        self.assertEqual(application.address(dict(id='gh-initech-ai-12', url='https://initech.example/jobs?gh_jid=12')),
                         'https://job-boards.greenhouse.io/embed/job_app?for=initech-ai&token=12')

    def test_only_saved_answers_and_the_contact_line_are_given(self):
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, immigration=dict(status='h1b_transfer'), answers=dict(salary='$190,000')))[0], 204)
        status, form = self.read(JOB)
        self.assertEqual((status, form['company'], form['facts']['salary']), (200, 'Initech AI', dict(text='$190,000', check=False)))
        self.assertFalse({'sponsorship', 'authorization'} & set(form['facts']))

    def test_the_contact_line_is_told_apart(self):
        doc = fixture([bullet(sound), bullet(plainer)])
        doc.update(name='Mary Ann Example', contact=[['Springfield, IL', ''], ['+1 555-010-0142', 'tel:+15550100142'], ['ada@example.com', 'mailto:ada@example.com'],
                                                     ['LinkedIn', 'https://www.linkedin.com/in/ada'], ['GitHub', 'https://github.com/ada'], ['Site', 'https://ada.example.com']])
        self.publish(2, doc)
        facts = application.facts(JOB)
        self.assertEqual({key: fact['text'] for key, fact in facts.items()}, dict(
            name='Mary Ann Example', first='Mary', last='Ann Example', location='Springfield, IL', phone='+1 555-010-0142', email='ada@example.com',
            linkedin='https://www.linkedin.com/in/ada', github='https://github.com/ada', website='https://ada.example.com'))
        self.assertEqual([key for key, fact in facts.items() if fact['check']], ['first', 'last'])

    def test_a_draft_is_to_be_checked_and_your_own_words_are_not(self):
        number = resume.latest()
        with db.transaction():
            db.put('answer_drafts', dict(drafts=dict(why_role='A draft.', project='Another.'), key=answers.key(JOB, number), at='2026-01-01'), _id=JOB['id'])
            db.put('answer_edits', dict(kind='project', text='My own words.'), _id=JOB['id'])
        facts = application.facts(JOB)
        self.assertEqual((facts['why_role'], facts['project']), (dict(text='A draft.', check=True), dict(text='My own words.', check=False)))

    def test_a_suggested_answer_is_told_from_a_saved_one(self):
        saved = lambda: {item['key']: item['saved'] for item in self.call('GET', '/form-answers')[1] if item['text']}
        self.assertEqual(saved(), dict(authorization=False, sponsorship=False))
        self.call('POST', '/preferences', dict(version=0, answers=dict(sponsorship='No.')))
        self.assertEqual(saved(), dict(authorization=False, sponsorship=True))

    def test_the_details_to_copy_where_nothing_is_filled_in(self):
        doc = fixture([bullet(sound), bullet(plainer)])
        doc.update(contact=[['Springfield, IL', ''], ['ada@example.com', 'mailto:ada@example.com'], ['Blog', 'https://ada.example.com'], ['Talks', 'https://talks.example.com']])
        self.publish(2, doc)
        self.assertEqual([tuple(item.values()) for item in self.call('GET', '/form-answers/person')[1]], [
            ('Full name', 'Ada Example'), ('Email', 'ada@example.com'), ('Website', 'https://ada.example.com'), ('Website', 'https://talks.example.com')])

    def test_no_form_for_another_system_an_unknown_role_or_the_demo(self):
        self.assertEqual(self.read(dict(JOB, id='wd-initech-1'))[0], 404)
        self.assertEqual(self.call('GET', '/application-form/nothing')[0], 404)
        with mock.patch.object(application.demo, 'active', return_value=True):
            self.assertEqual(self.read(JOB)[0], 404)


class Offered(Http):
    """The résumé the desktop app uploads is the one last shown or picked for the role."""
    url = f'/application-form/{JOB["id"]}/resume'

    def setUp(self):
        super().setUp()
        # every target passes the checks on this short master
        plain = {key: {name: value for name, value in target.items() if name not in ('headline', 'title', 'summary')} for key, target in kit.profiles.items()}
        self.enterContext(mock.patch.object(kit, 'profiles', plain))

    def shown(self, **choice):
        return self.call('POST', '/kit', dict(id=JOB['id'], preview=True, **choice))[1]

    def offer(self):
        return self.call('GET', self.url)[1]

    def images(self, offered):
        return resume.page_images(base64.b64decode(offered['content']))

    def used(self, offered=None):
        body = dict(resume={**{key: value for key, value in offered.items() if key not in ('name', 'held', 'changed')}, 'fileName': offered['name']}) if offered else {}
        return self.call('POST', f'/leads/{JOB["id"]}/form', body)

    def test_every_target_and_length_is_the_one_shown(self):
        self.assertGreater(len(kit.profiles), 1)
        for target in kit.profiles:
            for length in ('short', 'long'):
                with self.subTest(target=target, length=length):
                    shown, offered = self.shown(target=target, length=length), self.offer()
                    self.assertEqual((offered['target'], offered['length'], offered['changed'], offered['name']), (target, length, False, shown['fileName']))
                    self.assertEqual(self.images(offered), shown['pages'])

    def test_the_choice_is_there_after_coming_back(self):
        self.assertFalse(self.shown()['chosen'])
        self.shown(target='platform', length='long')
        db.ready.clear()
        again = self.shown()
        self.assertEqual((again['target'], again['length'], again['chosen']), ('platform', 'long', True))
        self.assertEqual(self.offer()['target'], 'platform')
        self.assertFalse(self.shown(target=None, length='short')['chosen'])
        self.assertEqual(self.offer()['target'], kit.target_for(JOB['title'].lower())[0])

    def test_without_a_look_it_is_the_suggested_one(self):
        offered = self.offer()
        self.assertEqual((offered['target'], offered['length'], offered['changed']), (kit.target_for(JOB['title'].lower())[0], 'short', False))

    def test_an_edit_after_the_look_asks_for_another_look(self):
        self.shown(target='platform')
        self.publish(2, fixture([bullet(sound.replace('40 minutes', '12 minutes')), bullet(plainer)]))
        self.assertTrue(self.offer()['changed'])
        status, look, _ = self.call('POST', self.url, {})
        self.assertEqual((status, look['target'], look['version']), (200, 'platform', 2))
        offered = self.offer()
        self.assertEqual((offered['changed'], self.images(offered)), (False, look['pages']))

    def test_a_slow_drawing_does_not_undo_a_later_pick(self):
        drawn = resume.page_images
        for slow in (lambda: self.call('POST', self.url, {}), self.shown):
            self.shown(target='genai')

            def meanwhile(content):
                application.choose(JOB['id'], 'platform', 'long')
                return drawn(content)
            built = application.built
            with mock.patch.object(application, 'built', lambda *args: (found := built(*args), application.choose(JOB['id'], 'platform', 'long'))[0]), \
                    mock.patch.object(resume, 'page_images', meanwhile):
                slow()
            self.assertEqual((application.last(JOB['id'])['target'], application.last(JOB['id'])['length']), ('platform', 'long'))

    def test_the_roles_own_copy_is_what_goes(self):
        found = self.call('GET', f'/document/copy?target=platform&posting={JOB["id"]}')[1]
        doc = dict(found['document'], summary='Builds billing systems.')
        self.shown(target='platform')
        self.assertEqual(self.call('POST', '/document/copy', dict(target='platform', posting=JOB['id'], base=0, label='Mine', document=doc))[0], 200)
        self.assertTrue(self.offer()['changed'])
        shown = self.shown(target='platform')
        self.assertEqual((self.images(self.offer()), shown['edits']['number']), (shown['pages'], 1))
        self.assertIn('Builds billing systems.', text(base64.b64decode(self.offer()['content'])))

    def test_one_that_cannot_be_built_says_so_and_another_can_be_picked(self):
        self.shown(target='platform')
        with mock.patch.dict(kit.profiles, platform=dict(kit.profiles['platform'], summary='Builds robust billing systems for 40 regional utilities.')):
            offered = self.offer()
            self.assertEqual((offered['target'], offered['problem'], 'content' in offered), ('platform', 'this résumé fails the checks', False))
            self.assertEqual(self.call('POST', self.url, {})[1]['problem'], offered['problem'])
            self.assertIn('pages', self.call('POST', self.url, dict(target='master'))[1])
            self.assertEqual(base64.b64decode(self.offer()['content']), resume.pdf(1))
        self.shown(target='platform')
        with mock.patch.object(kit, 'profiles', {key: value for key, value in kit.profiles.items() if key != 'platform'}):
            self.assertEqual(self.offer()['problem'], 'unknown résumé target')
            self.assertNotEqual(self.shown()['target'], 'platform')
        for bad in (dict(target=5), dict(target='platform', length='tiny')):
            self.assertEqual(self.call('POST', self.url, bad)[0], 422, bad)

    def test_using_the_form_saves_the_role_once(self):
        status, lead, _ = self.used()
        self.assertEqual((status, lead['stage'], lead['company'], lead['version']), (200, 'Saved', JOB['company'], 1))
        self.assertEqual(self.used()[1], lead)
        self.assertEqual(len(pipeline.load()), 1)
        self.assertEqual(self.call('POST', '/leads/unknown/event', dict(type='note'))[0], 404)

    def test_the_uploaded_file_is_the_one_recorded(self):
        self.shown(target='platform')
        offered = self.offer()
        self.used(offered)
        self.publish(2, fixture([bullet(plainer)]))
        self.shown(target='genai')
        for request, choice in (('r1', 'auto'), ('r2', dict(kind='uploaded'))):
            lead = self.call('POST', f'/leads/{JOB["id"]}/apply', dict(requestId=request, resume=choice))[1]
            record = lead['sent'][-1]
            self.assertEqual((record['target'], record['version'], record['fileName']), ('platform', 1, offered['name']))
            self.assertEqual(self.call('GET', f'/applications/{record["file"]}.pdf')[1], base64.b64decode(offered['content']))
            self.call('POST', f'/leads/{JOB["id"]}/undo', dict(requestId=request, version=lead['version']))
        [lead] = pipeline.load()
        self.assertEqual((lead['stage'], kept()), ('Saved', [f'{lead["uploaded"]["file"]}.pdf']))
        resume.discard(kept()[0])
        self.assertEqual(len(kept()), 1)

    def test_another_upload_replaces_the_file_and_deleting_the_role_deletes_it(self):
        self.used(self.offer())
        first = kept()
        lead = self.used(self.offer())[1]
        self.assertEqual((len(kept()), kept() == first), (1, False))
        self.call('POST', '/leads', dict(id=JOB['id'], version=lead['version'], uploaded=dict(file='x'), notes='x'))
        self.assertEqual(pipeline.load()[0]['uploaded'], lead['uploaded'])
        self.assertEqual(self.call('POST', '/leads', dict(id=JOB['id'], version=lead['version'] + 1, deleted=True))[0], 204)
        self.assertEqual(kept(), [])

    def test_a_bad_upload_saves_nothing(self):
        offered = self.offer()
        for wrong in (dict(content='bm90IGEgcGRm'), dict(content='%%'), dict(version='1'), dict(target=None)):
            self.assertEqual(self.used({**offered, **wrong})[0], 422, wrong)
        self.assertEqual((pipeline.load(), kept()), ([], []))
        self.assertEqual(self.call('POST', f'/leads/{JOB["id"]}/apply', dict(requestId='r', resume=dict(kind='uploaded')))[0], 422)


class Sent(Http):
    choice = dict(version=1, target='genai', length='short')

    def test_kit_names_the_file_from_the_master_header(self):
        status, found, _ = self.call('POST', '/kit', dict(id=JOB['id']))
        self.assertEqual(status, 200)
        self.assertEqual(found['fileName'], 'Ada-Example-Initech-AI-Senior-Agent-Engineer.pdf')
        self.assertNotIn(found['target'], found['fileName'].lower())

    def test_apply_keeps_the_resume_and_the_posting(self):
        status, lead, _ = self.apply('r1', resume=self.choice)
        self.assertEqual(status, 200)
        [record] = lead['sent']
        self.assertEqual({key: record[key] for key in ('fileName', 'version', 'target', 'length', 'request')},
                         dict(fileName='Ada-Example-Initech-AI-Senior-Agent-Engineer.pdf', version=1, target='genai',
                              length='short', request='r1'))
        self.assertEqual(record['posting']['description'], JOB['description'])
        self.assertEqual(lead['events'][-1]['note'], f'Résumé: {kit.profiles["genai"]["name"]}, one page, master v1')
        status, pdf, response = self.call('GET', f'/applications/{record["file"]}.pdf')
        self.assertEqual(status, 200)
        self.assertEqual(response.getheader('Content-Disposition'), f'inline; filename="{record["fileName"]}"')
        self.assertIn('Ada Example', text(pdf))
        self.assertEqual(self.apply('r1', resume=self.choice)[1], lead)
        self.assertEqual(kept(), [f'{lead["sent"][0]["file"]}.pdf'])

    def test_the_pinned_master_version_is_the_one_built(self):
        self.publish(2, fixture([bullet(sound.replace('40 minutes', '12 minutes')), bullet(plainer)]))
        lead = self.apply('r1', resume=self.choice)[1]
        pdf = self.call('GET', f'/applications/{lead["sent"][0]["file"]}.pdf')[1]
        self.assertIn('40 minutes', text(pdf))
        self.assertNotIn('12 minutes', text(pdf))

    def test_undo_removes_the_stored_copy(self):
        lead = self.apply('r1', resume=self.choice)[1]
        self.assertEqual(self.call('POST', f'/leads/{JOB["id"]}/undo', dict(requestId='r1', version=lead['version']))[0], 200)
        self.assertEqual(kept(), [])
        self.assertEqual(self.call('GET', f'/applications/{lead["sent"][0]["file"]}.pdf')[0], 404)

    def test_undo_keeps_the_stored_copy_when_the_save_fails(self):
        lead = self.apply('r1', resume=self.choice)[1]
        with mock.patch.object(pipeline, 'save', side_effect=OSError('disk full')), self.assertRaises(OSError):
            pipeline.post(f'/leads/{JOB["id"]}/undo', dict(requestId='r1', version=lead['version']), sent=application)
        self.assertEqual(kept(), [f'{lead["sent"][0]["file"]}.pdf'])

    def test_an_invalid_applied_date_stores_no_resume(self):
        self.assertEqual(self.apply('r1', resume=self.choice, at='2099-01-01')[0], 422)
        self.assertEqual(kept(), [])
        self.assertEqual(pipeline.load(), [])

    def test_a_failed_save_stores_no_resume(self):
        with mock.patch.object(pipeline, 'save', side_effect=OSError('disk full')), self.assertRaises(OSError):
            pipeline.post(f'/leads/{JOB["id"]}/apply', dict(requestId='r1', job=JOB, resume=self.choice), sent=application)
        self.assertEqual(kept(), [])

    def test_deleting_a_lead_deletes_its_stored_copies(self):
        lead = self.apply('r1', resume=self.choice)[1]
        self.assertEqual(self.call('POST', '/leads', dict(id=JOB['id'], version=lead['version'], deleted=True))[0], 204)
        self.assertEqual(pipeline.load(), [])
        self.assertEqual(kept(), [])

    def test_a_resume_that_cannot_be_rebuilt_records_nothing(self):
        for choice in [dict(self.choice, version=9), dict(self.choice, target='nope'), dict(self.choice, length='tiny'),
                       dict(self.choice, version='1'), 'genai']:
            self.assertEqual(self.apply('r1', resume=choice)[0], 422, choice)
        self.assertEqual(pipeline.load(), [])
        self.assertEqual(kept(), [])

    def test_apply_without_a_resume_still_works(self):
        status, lead, _ = self.apply('r1')
        self.assertEqual((status, lead['stage'], lead['events'][-1]['note'], 'sent' in lead), (200, 'Applied', '', False))

    def test_the_event_names_the_exact_pdf_through_a_restart(self):
        lead = self.apply('r1', resume=self.choice)[1]
        name = lead['events'][-1]['resumePdf']
        self.assertEqual((name, [event.get('resumePdf') for event in lead['events'][:-1]]), (lead['sent'][0]['file'] + '.pdf', [None]))
        content = self.call('GET', f'/applications/{name}')[1]
        self.publish(2, fixture([bullet(plainer)]))
        db.ready.clear()
        self.assertEqual(pipeline.load()[0]['events'], lead['events'])
        self.assertEqual(self.call('GET', f'/applications/{name}')[1], content)
        (resume.folder / name).write_bytes(content + b' ')
        self.assertEqual(self.call('GET', f'/applications/{name}')[0], 500)

    def test_the_master_or_a_target_is_kept_as_it_was_chosen(self):
        lead = self.apply('r1', resume=dict(kind='master'))[1]
        self.assertEqual(self.call('GET', f'/applications/{lead["events"][-1]["resumePdf"]}')[1], resume.pdf(1))
        self.assertEqual((lead['sent'][0]['fileName'], lead['events'][-1]['note']), ('latest.pdf', 'Résumé: Master résumé, master v1'))
        lead = self.call('POST', f'/leads/{JOB["id"]}/undo', dict(requestId='r1', version=lead['version'])) and self.apply('r2', resume=dict(kind='target', target='genai'))[1]
        self.assertEqual((lead['sent'][0]['target'], lead['sent'][0]['fileName']), ('genai', user.file_stem('genai', 'one-page') + '.pdf'))
        self.assertEqual((kept(), resume.versions(), bool(resume.pdf(1))), ([lead['events'][-1]['resumePdf']], [1], True))

    def test_auto_keeps_the_tailored_resume_and_never_blocks_an_application(self):
        lead = self.apply('r1', resume='auto')[1]
        self.assertEqual((lead['sent'][0]['fileName'], len(kept())), ('Ada-Example-Initech-AI-Senior-Agent-Engineer.pdf', 1))
        self.call('POST', f'/leads/{JOB["id"]}/undo', dict(requestId='r1', version=lead['version']))
        with mock.patch.object(kit, 'tailor', side_effect=ValueError('Content exceeds one page')):
            lead = self.apply('r2', resume='auto')[1]
        self.assertEqual((lead['stage'], 'sent' in lead, 'resumePdf' in lead['events'][-1], kept()), ('Applied', False, False, []))

    def test_a_pdf_something_else_refers_to_is_not_deleted(self):
        resume.discard('master-1.pdf')
        self.assertTrue(resume.pdf(1))

    def test_stored_copy_is_not_editable_or_served_elsewhere(self):
        lead = self.apply('r1', resume=self.choice)[1]
        self.assertEqual(self.call('POST', '/leads', dict(id=JOB['id'], version=lead['version'], sent=[], notes='x'))[0], 204)
        self.assertEqual(pipeline.load()[0]['sent'], lead['sent'])
        url = f'/applications/{lead["sent"][0]["file"]}.pdf'
        self.assertEqual(self.call('GET', url, headers={'Host': 'evil.example'})[0], 404)
        self.assertEqual(self.call('GET', '/applications/../leads.json.pdf')[0], 404)


if __name__ == '__main__':
    unittest.main()
