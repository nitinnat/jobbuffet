import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from time import monotonic, sleep
from unittest import mock

import backup
import db
import gmail
import llm
import pipeline
import test_integrity
from fakes.google import CLIENT, Google, message

REJECTION = 'Hi Ada,\n\nThank you for applying to Contoso. After careful consideration, we have decided to move forward with other candidates for the Data Engineer role.\n\nBest,\nContoso Recruiting'
PITCH = 'Hi Ada,\n\nI am a recruiter at Fabrikam and came across your profile. We are hiring a Senior Machine Learning Engineer in Austin, paying $200K - $240K. Would you be open to a quick call this week?\n\nBest,\nGrace Hopper'
CONFIRMED = 'Hi Ada,\n\nThank you for applying to Contoso. We have received your application for the Data Engineer role and will review it soon.\n\nContoso Recruiting'
RECEIPT = 'Your order from Contoso has shipped. It arrives on Friday. Track your parcel with the number below at any time you like, and thank you for shopping.'
UNCLEAR = 'Hi Ada,\n\nQuick note on the Data Engineer role: the hiring process here is on hold for now while the team works out its budget. I will write again.\n\nGrace'


class Gmail(test_integrity.Http):
    def setUp(self):
        super().setUp()
        self.google = Google()
        self.addCleanup(self.google.close)
        self.enterContext(mock.patch.dict(gmail.urls, self.google.urls))
        self.enterContext(mock.patch.dict(gmail.config, pace=0))
        gmail.pending.clear()
        gmail.access.clear()
        self.addCleanup(self.idle)

    def idle(self):
        until = monotonic() + 20
        while gmail.checking.locked() and monotonic() < until:
            sleep(0.01)

    def lead(self, stage='Applied', **fields):
        at = (datetime.now(timezone.utc) - timedelta(days=12)).isoformat()
        lead = dict(dict(id='contoso', company='Contoso', title='Data Engineer', stage=stage, version=1, interviews=[],
                         events=[dict(at=at, type='applied' if stage == 'Applied' else 'saved', note='')]), **fields)
        pipeline.save([*pipeline.load(), lead])

    def contoso(self):
        return pipeline.find(pipeline.load(), 'contoso')

    def connect(self):
        self.assertEqual(self.call('POST', '/gmail/client', dict(file=CLIENT))[0], 200)
        there = gmail.begin('http://127.0.0.1:8741')
        query = {name: values[0] for name, values in gmail.parse_qs(gmail.urlsplit(there).query).items()}
        found = self.call('GET', self.google.agree(query).removeprefix('http://127.0.0.1:8741'))
        self.idle()
        return found

    def check(self):
        gmail.start()
        self.idle()

    def mail(self):
        return self.call('GET', '/gmail/mail')[1]['mail']

    def state(self):
        return self.call('GET', '/gmail')[1]

    def test_connecting_checks_and_keeps_the_job_mail(self):
        self.lead()
        self.google.mail = [message('m1', REJECTION, 'Contoso <no-reply@greenhouse.io>', 'Your application to Contoso'),
                            message('m2', PITCH, 'Grace Hopper <grace@fabrikam.example>', 'Role at Fabrikam', found='phrases'),
                            message('m3', RECEIPT, 'Contoso <orders@contoso.example>', 'Your order', found='companies')]
        status, body = self.connect()
        self.assertEqual((status, b'Gmail is connected' in body), (200, True))
        rows = {row['id']: row for row in self.mail()}
        self.assertEqual({key: (row['kind'], row['lead'], row['company']) for key, row in rows.items()},
                         {'m1': ('rejection', 'contoso', 'Contoso'), 'm2': ('pitch', None, 'Fabrikam')})
        state = self.state()
        self.assertEqual((state['connected'], state['address'], state['waiting'], state['error']), (True, 'ada@example.com', 2, None))
        self.assertEqual(self.contoso()['stage'], 'Applied')
        self.assertFalse({'test', 'refresh', 'access'} & set(map(str, state.values())))
        self.assertNotIn(RECEIPT, json.dumps(db.rows('mail')))

    def test_only_job_mail_is_searched_for_and_each_message_is_read_once(self):
        self.lead()
        self.lead(id='saved', company='Northwind', stage='Saved')
        self.google.mail = [message('m1', REJECTION, 'Contoso <no-reply@greenhouse.io>', found='senders companies phrases')]
        self.connect()
        self.assertTrue(all('-from:me' in query and 'after:' in query for query in self.google.queries if not query.startswith('label:')))
        self.assertTrue(any('"Contoso"' in query for query in self.google.queries))
        self.assertFalse(any('Northwind' in query for query in self.google.queries))
        self.check()
        self.assertEqual(self.google.read, ['m1'])

    def test_saving_a_message_takes_it_off_the_list_and_undo_brings_it_back(self):
        self.lead()
        self.google.mail = [message('m1', REJECTION, 'Contoso <no-reply@greenhouse.io>')]
        self.connect()
        row = self.mail()[0]
        lead = self.contoso()
        self.assertEqual(self.call('POST', '/triage/act', dict(kind='rejection', text=row['text'], leadId='contoso', version=lead['version'], requestId='r1'))[0], 200)
        self.assertEqual((self.contoso()['stage'], self.mail()), ('Closed', []))
        self.call('POST', '/leads/contoso/undo', dict(requestId='r1', version=self.contoso()['version']))
        self.assertEqual([row['id'] for row in self.mail()], ['m1'])

    def test_what_the_application_already_holds_is_not_asked_again(self):
        self.lead()
        self.google.mail = [message('m1', CONFIRMED, 'Contoso <no-reply@greenhouse.io>', 'Application received')]
        self.connect()
        self.assertEqual((self.google.read, self.mail()), (['m1'], []))

    def test_dismissing_deletes_the_text_for_good(self):
        self.google.mail = [message('m1', PITCH, 'Grace Hopper <grace@fabrikam.example>', found='phrases')]
        self.connect()
        self.assertEqual(self.call('POST', '/gmail/dismiss', dict(id='m1'))[0], 200)
        self.check()
        self.assertEqual((self.mail(), db.rows('mail'), self.google.read), ([], [], ['m1']))

    def test_a_dismissal_can_be_undone_once(self):
        self.google.mail = [message('m1', PITCH, 'Grace Hopper <grace@fabrikam.example>', found='phrases')]
        self.connect()
        before = self.mail()
        self.call('POST', '/gmail/dismiss', dict(id='m1'))
        self.assertEqual([self.call('POST', '/gmail/restore', dict(id='m1'))[0] for _ in range(2)], [200, 409])
        self.assertEqual(self.mail(), before)

    def test_a_confirmation_that_asks_for_something_is_shown(self):
        self.lead()
        self.google.mail = [message('m1', 'Hi Ada,\n\nThank you for applying to Contoso. The next step is a coding challenge, complete it by Monday.', 'Contoso <no-reply@greenhouse.io>', 'Application received'),
                            message('m2', 'Thank you for applying to Contoso. Please send us two references by Friday.', 'Contoso <no-reply@greenhouse.io>', 'Application received'),
                            message('m3', 'Hola Ada,\n\nGracias por postularte a Contoso. El siguiente paso es una prueba de programación. Complétala antes del lunes.', 'Contoso <no-reply@greenhouse.io>', 'Gracias por tu solicitud')]
        self.connect()
        self.assertEqual({row['id']: row.get('kind') for row in self.mail()}, {'m1': 'assessment', 'm2': None, 'm3': None})
        # one an earlier version kept as a confirmation, and hid, is shown too
        with db.transaction():
            db.put('mail', dict(next(row for row in db.rows('mail') if row['id'] == 'm2'), kind='confirmation'))
        self.assertIn('m2', [row['id'] for row in self.mail()])

    def test_the_label_keeps_a_message_the_rules_would_drop(self):
        self.google.mail = [message('m1', RECEIPT, 'Someone <a@b.example>', found='label')]
        self.connect()
        self.assertEqual([row['id'] for row in self.mail()], ['m1'])

    def test_newsletters_are_dropped(self):
        self.google.mail = [message('m1', PITCH, 'News <hi@news.example>', found='phrases', List_Unsubscribe='<mailto:x@news.example>')]
        self.connect()
        self.assertEqual(self.mail(), [])

    def test_a_provider_is_asked_only_about_unsure_job_mail(self):
        self.lead()
        self.google.mail = [message('m1', RECEIPT, 'Contoso <orders@contoso.example>', found='companies'), message('m2', UNCLEAR, 'Grace <grace@contoso.example>', found='companies'),
                            message('m3', REJECTION, 'Contoso <no-reply@greenhouse.io>')]
        with mock.patch.object(llm, 'automatic', return_value=True), mock.patch.object(llm, 'ask', return_value=dict(data=dict(kind='reply'))) as ask:
            self.connect()
        self.assertEqual(ask.call_count, 1)
        self.assertEqual({row['id']: (row['kind'], row['by']) for row in self.mail()}, {'m2': ('reply', 'ai'), 'm3': ('rejection', 'rules')})

    def test_unsure_mail_waits_for_the_user_without_a_provider(self):
        self.lead()
        self.google.mail = [message('m2', UNCLEAR, 'Grace <grace@contoso.example>', found='companies')]
        self.connect()
        self.assertEqual([(row['id'], row.get('kind')) for row in self.mail()], [('m2', None)])

    def test_an_older_sign_in_page_or_a_forged_answer_is_refused(self):
        self.call('POST', '/gmail/client', dict(file=CLIENT))
        gmail.begin('http://127.0.0.1:8741')
        self.assertIn(b'expired', self.call('GET', '/?state=forged&code=x')[1])
        self.assertIn(b'isn', self.call('GET', f"/?state={gmail.pending['state']}&error=access_denied")[1])
        self.assertIn(b'expired', self.call('GET', '/?state=forged&code=x')[1])
        self.assertFalse(self.state()['connected'])

    def test_access_left_unticked_is_not_a_connection(self):
        self.google.scope = 'openid'
        self.assertIn(b'unticked', self.connect()[1])
        self.assertFalse(self.state()['connected'])

    def test_a_wrong_client_file_says_what_is_wrong(self):
        for text, said in (('{}', 'Desktop app'), ('nope', 'the file Google'), (json.dumps(dict(web={})), 'web application'), (None, 'the file Google')):
            status, body = self.call('POST', '/gmail/client', dict(file=text))
            self.assertEqual((status, said in json.loads(body)['reason']), (422, True), text)
        self.assertFalse(self.state()['client'])

    def test_the_sign_in_page_opens_only_with_a_client(self):
        self.assertEqual(self.call('GET', '/gmail/connect', headers=dict(Host='localhost:8741', Accept='application/json'))[0], 404)
        self.call('POST', '/gmail/client', dict(file=CLIENT))
        self.assertEqual(self.call('GET', '/gmail/connect')[0], 302)
        self.assertEqual(self.call('GET', '/gmail/connect', headers=dict(Host='evil.example'))[0], 404)

    def test_a_sign_in_google_ended_is_said_and_keeps_what_was_found(self):
        self.google.mail = [message('m1', PITCH, 'Grace Hopper <grace@fabrikam.example>', found='phrases')]
        self.connect()
        self.google.refused = True
        gmail.access.clear()
        self.check()
        found = self.call('GET', '/gmail/mail')[1]
        self.assertEqual((found['ended'], len(found['mail']), self.state()['connected']), (True, 1, False))
        self.google.refused = False
        self.connect()
        self.assertEqual((self.state()['connected'], self.state()['error'], self.google.read), (True, None, ['m1']))

    def test_busy_google_is_asked_again_and_a_failure_is_said(self):
        self.connect()
        self.google.mail = [message('m1', PITCH, found='phrases')]
        self.google.failures = [(429, 'rateLimitExceeded'), (403, 'userRateLimitExceeded'), (503, 'backendError')]
        self.check()
        self.assertEqual((len(self.mail()), self.state()['error']), (1, None))
        self.google.failures = [(403, 'accessNotConfigured')]
        before = self.state()['checked']
        self.check()
        self.assertEqual((self.state()['error'], self.state()['checked']), ('Google said: accessNotConfigured', before))

    def test_disconnecting_forgets_everything_but_the_client(self):
        self.google.mail = [message('m1', PITCH, found='phrases')]
        self.connect()
        self.assertEqual(self.call('POST', '/gmail/client', dict(file=CLIENT))[0], 409)
        self.call('POST', '/gmail/disconnect', {})
        self.assertEqual((self.google.revoked, db.rows('mail'), db.document('gmail')), (['refresh'], [], None))
        state = self.state()
        self.assertEqual((state['client'], state['connected'], state['address']), (True, False, None))

    def test_disconnecting_during_a_check_keeps_nothing(self):
        self.connect()
        self.google.mail = [message('m1', PITCH, found='phrases')]
        real = gmail.opened
        with mock.patch.object(gmail, 'opened', side_effect=lambda item: (gmail.disconnect(), real(item))[1]):
            self.check()
        self.assertEqual((db.rows('mail'), db.document('gmail')), ([], None))

    def test_the_secret_is_private_and_never_backed_up(self):
        self.connect()
        if os.name != 'nt':
            self.assertEqual(gmail.file.stat().st_mode & 0o777, 0o600)
        backup.daily()
        self.assertFalse(list(backup.folder.rglob('*.key')))

    def test_html_charsets_and_encoded_names_are_read(self):
        found = gmail.opened(message('m1', 'View in browser', '=?utf-8?q?Zo=C3=AB?= <zoe@x.example>', '=?iso-8859-1?q?R=E9sum=E9?=', html='<p>' + 'One résumé line. ' * 10 + '</p>', charset='iso-8859-1'))
        self.assertEqual((found['sender'], found['subject']), ('Zoë <zoe@x.example>', 'Résumé'))
        self.assertTrue(found['text'].startswith('One résumé line.'))


if __name__ == '__main__':
    unittest.main()
