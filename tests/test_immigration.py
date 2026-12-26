import json
import os
import re
import tempfile
import unittest
from datetime import datetime, timezone

import application
import db
import eligibility
import fixtures
import immigration
import judge
import quality
import score
import triage

NOW = datetime(2027, 1, 10, 18, 0, tzinfo=timezone.utc)
DENIAL = 'Build agent runtimes in Python. We do not offer visa sponsorship for this role.'
POSTINGS = [DENIAL, 'Build agent runtimes in Python. US citizens only.', 'Build agent runtimes in Python. We will sponsor visas.',
            'Build agent runtimes in Python. Active TS/SCI clearance required.']
# per status, for each posting above: what the scan excludes it for, its caution note, and the sponsor factor's points on an
# employer with no filing record (None: there is no sponsor factor)
FREE = [([], '', None)] * 4
VISA = [(['No visa sponsorship'], '', 0), (['Citizenship required'], '', 6), ([], '', 9), (['Security clearance required'], '', 6)]
LETTER = [([], 'Says it does not sponsor visas', 1), *VISA[1:]]
TABLE = dict(
    authorized=FREE, citizen=FREE,
    permanent_resident=[([], '', None), (['Citizenship required'], '', None), ([], '', None), (['Security clearance required'], '', None)],
    h1b_transfer=VISA, h1b_cap=VISA, opt=VISA, tn=LETTER, l1=VISA, o1=VISA, e3=VISA, h4_ead=LETTER, other=VISA,
    unset=FREE,
)
VISA_WORDS = re.compile(r'visa|sponsor|H-1B|immigration', re.I)


def status(key, **fields):
    return immigration.resolve(dict(immigration=dict(status=key, **fields)))


class Rules(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())

    def test_every_status_against_every_posting(self):
        self.assertEqual(set(TABLE), set(immigration.statuses))
        for key, rows in TABLE.items():
            found = status(key)
            for text, (reasons, note, points) in zip(POSTINGS, rows):
                job = dict(title='Senior AI Engineer', company='Acme', location='Remote, US', description=text)
                self.assertEqual(eligibility.check('Acme', job['title'], job['location'], text, found), (not reasons, reasons), (key, text))
                self.assertEqual(eligibility.caution(job['title'], job['location'], text, found), note, (key, text))
                total, factors = score.score(job, NOW.date(), found)
                self.assertEqual(next((f['points'] for f in factors if f['name'] == 'Sponsor evidence'), None), points, (key, text))
                self.assertEqual(total, round(100 * sum(f['points'] for f in factors) / sum(f['max'] for f in factors)), (key, text))
            self.assertEqual(immigration.matters('no_sponsorship', found), rows[0][0] != [], key)
            self.assertEqual(found['sponsored'], rows is not FREE and key != 'permanent_resident', key)

    def test_a_posting_that_only_takes_transfers(self):
        text = 'We are unable to sponsor new H-1B petitions but can support H-1B transfers.'
        self.assertEqual(eligibility.check('Acme', 'AI Engineer', 'New York, NY', text, status('h1b_transfer')), (True, []))
        for key in ('h1b_cap', 'opt', 'l1', 'o1'):
            self.assertEqual(eligibility.check('Acme', 'AI Engineer', 'New York, NY', text, status(key))[1], ['No visa sponsorship'], key)
        transfer = 'We support H-1B transfers for engineers already in the US.'
        self.assertIn('supports H-1B transfers', score.sponsor(dict(description=transfer), status('h1b_transfer'))[1])
        self.assertIn('sponsors visas', score.sponsor(dict(description=transfer), status('h1b_cap'))[1])

    def test_citizenship_and_us_person_requirements(self):
        cases = [('Must be a U.S. citizen.', 'Citizenship required'), ('This role is subject to ITAR.', 'ITAR or U.S. persons only'),
                 ('Active TS/SCI clearance required.', 'Security clearance required')]
        for text, reason in cases:
            check = lambda key: eligibility.check('Acme', 'AI Engineer', 'Austin, TX', text, status(key))[1]
            self.assertEqual(check('citizen'), [], text)
            self.assertEqual(check('permanent_resident'), [] if reason.startswith('ITAR') else [reason], text)
            self.assertEqual(check('h1b_transfer'), [reason], text)
        self.assertFalse(immigration.matters('citizenship', status('citizen')))
        self.assertTrue(immigration.matters('citizenship', status('permanent_resident')))
        self.assertTrue(immigration.matters('onsite_only', status('citizen')))

    def test_lca_history_counts_only_when_an_h1b_petition_is_filed(self):
        job = dict(dol=dict(year='FY2026', h1b=240, perm=12))
        for key in immigration.statuses:
            found = status(key)
            if found['sponsorship'] == 'ignore':
                continue
            points, reason = score.sponsor(job, found)
            self.assertEqual(('LCAs' in reason, points), (True, 9) if found['h1b'] else (False, 6), key)

    def test_cap_exempt_employers_help_cap_subject_statuses(self):
        job = dict(company='State University', description='Build retrieval systems for research groups.')
        self.assertEqual(score.sponsor(job, status('h1b_cap')), (11, 'Not in the H-1B filing data, sponsorship unknown; cap-exempt employer, no lottery'))
        self.assertEqual(score.sponsor(job, status('h1b_transfer'))[0], 6)


class Wording(unittest.TestCase):
    def test_owner_neutral_text_per_status(self):
        for key in immigration.statuses:
            found = status(key)
            stated = [found[name] for name in ('standing', 'point', 'answer')]
            self.assertEqual([bool(text) for text in stated], [key != 'unset'] * 3, key)
            self.assertEqual(bool(found['said']), found['sponsorship'] != 'ignore', key)
        self.assertEqual(status('h1b_transfer')['standing'], 'Needs an H-1B transfer.')
        self.assertEqual(status('h1b_transfer', i140Approved=True)['standing'], 'Needs an H-1B transfer; has an approved I-140.')
        self.assertEqual(status('citizen')['answer'], 'No.')

    def test_nothing_is_said_for_someone_who_has_not_chosen_a_status(self):
        found = status('unset')
        self.assertFalse([name for name in ('standing', 'point', 'authorization', 'answer', 'said', 'holder', 'need', 'mention') if found[name]])
        with fixtures.workdir():
            fixtures.install('.', preferences={})
            self.assertEqual([(item['text'], item['suggested']) for item in application.form()], [('', '')] * len(application.questions))
            asked = 'Thanks for applying. Are you authorized to work in the US, and will you need visa sponsorship?'
            drafts = triage.read(asked, kind='reply', lead='', ask=False)['drafts']
            pitch = triage.propose(dict(kind='pitch', text='Hi, we have a Senior AI Engineer role at Contoso. ' + asked))[0]['drafts']
        self.assertTrue(drafts and pitch)
        for name, draft in (drafts | pitch).items():
            self.assertNotRegex(draft['text'], r"(?i)authorized|sponsor|visa|citizen", name)

    def test_a_plain_no_claims_no_citizenship_or_green_card(self):
        found = status('authorized')
        self.assertEqual((found['authorization'], found['answer']), ("I am authorized to work in the US and don't need sponsorship.", 'No.'))
        for name in ('standing', 'point', 'authorization', 'answer', 'label'):
            self.assertNotRegex(found[name], r'(?i)citizen|green card|resident')

    def test_a_reply_states_what_the_status_needs(self):
        plain = 'The role sounds close to my work. Which team is it on?'
        self.assertEqual(quality.message(plain, 'reply', status=status('citizen')), [])
        self.assertEqual(quality.message(plain, 'reply', status=status('tn')), ['Message does not state that you need a TN support letter'])
        self.assertEqual(quality.message(plain + " I'm on TN status.", 'reply', status=status('tn')), [])


class Stored(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.folder = tempfile.TemporaryDirectory()
        os.chdir(self.folder.name)

    def tearDown(self):
        os.chdir(self.cwd)
        self.folder.cleanup()

    def test_clean_keeps_only_the_fields_of_the_status(self):
        self.assertEqual(immigration.clean(dict(status='h1b_transfer', i140Approved=True, priorityDate='2020-03-01', optEndDate='2027-06-01'), NOW),
                         dict(status='h1b_transfer', i140Approved=True, priorityDate='2020-03-01'))
        self.assertEqual(immigration.clean(dict(status='opt', i140Approved=True, optEndDate=''), NOW), dict(status='opt', optEndDate=None))
        self.assertEqual(immigration.clean(dict(status='citizen'), NOW), dict(status='citizen'))
        for bad in ['citizen', dict(status='alien'), dict(status='citizen', note='x'), dict(status='h1b_transfer', i140Approved='yes'),
                    dict(status='h1b_transfer', priorityDate='03/01/2020')]:
            with self.assertRaises(ValueError, msg=bad):
                immigration.clean(bad, NOW)

    def test_unset_needs_no_sponsorship_and_is_not_a_choice(self):
        found = immigration.current()
        self.assertEqual((found['key'], found['sponsored'], found['sponsorship']), ('unset', False, 'ignore'))
        body = immigration.get('/immigration')[0]
        self.assertEqual((body['set'], body['sponsored']), (False, False))
        self.assertEqual({row['key'] for row in body['statuses'] if not row['needed']}, {'authorized', 'citizen', 'permanent_resident', 'h4_ead'})
        self.assertEqual([row['key'] for row in body['statuses']], [key for key in TABLE if key != 'unset'])
        with self.assertRaises(ValueError):
            immigration.clean(dict(status='unset'), NOW)

    def test_answers_profile_and_flags_follow_the_setting(self):
        db.put_document('preferences', dict(immigration=dict(status='permanent_resident')))
        answers = {item['key']: item['suggested'] for item in application.form()}
        self.assertEqual(answers, dict(answers, sponsorship='No.',
                                       authorization='I am a US permanent resident, authorized to work in the US; no sponsorship needed.'))

    def test_the_model_hears_about_visas_only_when_sponsorship_is_needed(self):
        for key in TABLE:
            db.put_document('preferences', dict(immigration=dict(status=key)) if key != 'unset' else {})
            sponsored = immigration.current()['sponsored']
            rules = judge.rules()
            told = [judge.system(), json.dumps(rules['schema']), json.dumps(rules['questions']), json.dumps(judge.candidate_state())]
            self.assertEqual([bool(VISA_WORDS.search(text)) for text in told], [sponsored, sponsored, sponsored, sponsored], key)
        self.assertEqual(judge.rules()['questions'].keys(), judge.questions().keys() - {'open'})


if __name__ == '__main__':
    unittest.main()
