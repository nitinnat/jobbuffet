import json
import os
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest import mock

import llm
import test_llm  # noqa: F401 (puts fakes/ on the path)
import test_triage
import test_vet
import triage
import vet

import jev_api

KEY = 'ts-fake-0123456789abcdefJEV3'


def answering(**given):
    """Fake answers: the given ones by question name, otherwise unlikely yes/no and an unclear choice."""
    def answer(state, name, question):
        found = given.get(name)
        found = found(state) if callable(found) else found
        if isinstance(found, (int, float)):
            return dict(type='noul', noul=found)
        if isinstance(found, tuple):
            return dict(type='choice', choice=found[0], confidence=found[1], probabilities={found[0]: found[1]})
        if found is None and question['type'] == 'noul':
            return dict(type='noul', noul=0.05)
        if found is None and question['type'] == 'choice':
            rest = 'unclear' if 'unclear' in question['criteria'] else 'none'
            return dict(type='choice', choice=rest, confidence=0.9, probabilities={rest: 0.9})
        return found
    return answer


class Jev:
    def start_jev(self, **given):
        self.jev = jev_api.serve()
        Thread(target=self.jev.serve_forever, daemon=True).start()
        self.jev.answer = answering(**given)
        self.addCleanup(self.jev.server_close)
        self.addCleanup(self.jev.shutdown)
        self.enterContext(mock.patch.dict(os.environ, TYPESAFE_BASE_URL=f'http://127.0.0.1:{self.jev.server_port}'))
        os.environ.pop('TYPESAFE_API_KEY', None)
        llm.update(dict(enabled=True, keys=dict(jev=KEY), allowed=dict(jev=True)))


class Triage(Jev, test_triage.Store):
    def test_without_jev_nothing_is_sent_and_the_rules_read_alone(self):
        self.start_jev()
        llm.update(dict(allowed=dict(jev=False)))
        body = self.propose('mixed')
        self.assertEqual((body['jev'], self.jev.seen), (None, []))
        self.assertEqual(body['extracted']['employment']['confidence'], 0.5)

    def test_one_call_carries_only_the_message_and_the_targets_and_its_read_is_shown(self):
        self.start_jev(relevance=jev_api.level(3, 0.8), sender=('in_house', 0.97))
        body = self.propose('inhouse')
        sent, = self.jev.seen
        self.assertEqual(set(sent['body']['state']), {'message', 'wanted'})
        self.assertEqual(set(sent['body']['questions']), set(triage.questions))
        self.assertEqual((body['jev']['sender'], body['jev']['relevance']['value']), (dict(value='In-house', confidence=0.97), 'On target'))

    def test_a_sure_answer_fills_only_a_field_the_rules_were_unsure_of(self):
        self.start_jev(employment=('contract', 0.95))
        self.assertEqual(self.propose('inhouse')['extracted']['employment']['value'], 'Full-time')
        found = self.propose('mixed')
        self.assertEqual(found['extracted']['employment'], dict(value='Contract', confidence=0.95, source='Jev, 95% sure'))
        self.assertEqual(found['jev']['applied'], ['employment'])

    def test_an_unsure_answer_changes_nothing(self):
        self.start_jev(employment=('contract', 0.6))
        found = self.propose('mixed')
        self.assertEqual((found['extracted']['employment']['value'], found['extracted']['employment']['confidence']), ('Full-time', 0.5))
        self.assertEqual(found['jev']['applied'], [])

    def test_a_sure_flag_is_added_and_asked_about_but_never_doubles_a_rule_flag(self):
        self.start_jev(fee=0.95, off_platform=0.7, identifiers=0.99)
        body = self.propose('contract')
        flags = {flag['key']: flag for flag in body['flags']}
        self.assertEqual(flags['fee']['source'], 'Jev, 95% sure')
        self.assertNotIn('offplatform', flags)
        self.assertEqual([flag['key'] for flag in body['flags']].count('identifiers'), 1)
        self.assertNotEqual(flags['identifiers']['source'][:4], 'Jev,')
        self.assertIn('Asks for money to apply, train or start', [reason['text'] for reason in body['reasons']])

    def test_a_refused_key_leaves_the_rules_read(self):
        self.start_jev()
        self.jev.script = [403]
        body = self.propose('mixed')
        self.assertEqual((body['jev'], body['recognised']), (None, True))


class Vet(Jev, unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        Path('sponsors.json').write_text('[]')
        self.started = []
        self.enterContext(mock.patch.object(vet, 'start', lambda key, text, pick=None: self.started.append((key, pick))))

    def resolved(self, text, **given):
        self.start_jev(**given)
        answers = json.loads((test_vet.fixtures / 'resolver.json').read_text())['resolver']
        ask = lambda system, user, schema, purpose, **options: dict(data=answers['<input>\nTimely\n</input>'], provider='codex')
        with mock.patch.object(vet, 'http', test_vet.player('resolver')), mock.patch.object(vet.llm, 'ask', ask):
            return vet.post('/vet', dict(text=text))

    def test_jev_picks_the_company_a_message_describes_when_it_is_sure(self):
        text = "Hi Sam,\nI'm Jo, a recruiter at Timely. We make booking software for salons and spas in New Zealand.\nBest, Jo"
        found, status = self.resolved(text, company=('c2', 0.95))
        self.assertEqual((found, status), (dict(key='gettimely-com'), 202))
        self.assertEqual(self.started[0][1]['origin'], 'AI web search (Codex CLI), picked by Jev')
        sent = self.jev.seen[0]['body']
        self.assertEqual(set(sent['state']), {'message'})
        self.assertEqual(list(sent['questions']['company']['criteria'])[-1], 'none')

    def test_an_unsure_pick_or_none_offers_the_picker(self):
        text = "Hi Sam,\nI'm Jo, a recruiter at Timely. We are hiring a senior engineer.\nBest, Jo"
        for answer in (('c1', 0.7), ('none', 0.95)):
            found, status = self.resolved(text, company=answer)
            self.assertEqual((status, len(found['candidates']) > 1, self.started), (200, True, []))

    def test_a_bare_name_never_asks_jev(self):
        found, status = self.resolved('Timely', company=('c1', 0.99))
        self.assertEqual((status, self.jev.seen), (200, []))

    def test_jev_overrides_the_headline_rule_only_when_sure(self):
        self.start_jev(**{f'h{index}': chance for index, chance in enumerate((0.05, 0.9, 0.5, 0.5), 1)})
        rows = [dict(title=title) for title in ('Podium is now a podcast network', 'How the startup arms SMBs with agents',
                                                'Podium raises $201 million', 'Robot takes podium')]
        rule = lambda row: row['title'].startswith('Podium')
        case = dict(name='Podium', domain='podium.com', description='Customer messaging software')
        kept = [row['title'] for row in vet.relevant(case, rows, rule)]
        self.assertEqual(kept, ['How the startup arms SMBs with agents', 'Podium raises $201 million'])
        llm.update(dict(allowed=dict(jev=False)))
        self.assertEqual([row['title'] for row in vet.relevant(case, rows, rule)], ['Podium is now a podcast network', 'Podium raises $201 million'])

    def test_stories_from_the_company_site_are_kept_without_asking(self):
        self.start_jev(h1=0.0)
        hits = lambda url, **_: dict(hits=[dict(objectID='1', title='Our new agent console', url='https://www.podium.com/blog/console')]
                                     if 'restrictSearchableAttributes' in url else [dict(objectID='2', title='Podium raises $201 million', url='https://example.com/a')])
        with mock.patch.object(vet, 'json_at', hits):
            found = vet.hacker_news(dict(name='Podium', domain='podium.com', ambiguous=True), vet.Ledger())
        self.assertEqual([row['title'] for row in found['stories']], ['Our new agent console'])
        self.assertEqual(self.jev.seen[0]['body']['state']['headline_1'], 'Podium raises $201 million')

    def test_jev_adds_scam_signs_the_patterns_missed_as_warnings_only(self):
        message = 'Congratulations, the job is yours. Please message our HR desk on Telegram to collect your starter laptop.'
        self.start_jev(**{f's{index}': 0.95 if 'without an interview' in text else 0.8
                          for index, text in enumerate(text for level, text, pattern in vet.signs if 'Telegram' not in text)})
        checks = vet.message_checks(message, vet.Ledger())
        self.assertEqual([(check['level'], check['text']) for check in checks],
                         [('critical', 'Moves the conversation to Telegram, WhatsApp or Signal'),
                          ('warning', 'Offers the job without an interview (Jev, 95% sure)')])
        asked = self.jev.seen[0]['body']['questions']
        self.assertEqual(len(asked), len(vet.signs) - 1)


if __name__ == '__main__':
    unittest.main()
