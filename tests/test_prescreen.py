import contextlib
import io
import json
import os
from pathlib import Path
from threading import Event, Thread
from unittest import mock

import db
import discover
import judge
import llm
import score
import server
from test_judge import BACKEND, CREATIVE, DELIVERY, FEED, NOW, RUNTIME, SECRETS, Stored, copies, posting
from test_score import SOME, STRONG

import jev_api  # on the path test_llm adds

JEV_KEY = 'ts-fake-0123456789abcdefJEV9'


def poor(state, name, question):
    """The fake's answers that skip a role: a surely poor fit for a Creative title, unlikely hands-on work for a Backend one."""
    if name == 'fit' and 'Creative' in state['title']:
        return jev_api.level(0, 0.95)
    if name == 'hands_on' and 'Backend' in state['title']:
        return dict(type='noul', noul=0.1)


class Jev(Stored):
    def setUp(self):
        super().setUp()
        self.jev = jev_api.serve()
        Thread(target=self.jev.serve_forever, daemon=True).start()
        self.jev.answer = poor
        os.environ['TYPESAFE_BASE_URL'] = f'http://127.0.0.1:{self.jev.server_port}'
        os.environ.pop('TYPESAFE_API_KEY', None)
        llm.update(dict(keys=dict(jev=JEV_KEY), allowed=dict(jev=True)))
        judge.state.update(feed=None, screened=None, skipped=None, screenError=None)

    def tearDown(self):
        self.jev.shutdown()
        self.jev.server_close()
        super().tearDown()

    def decide(self, **options):
        return llm.decide(dict(note='a'), dict(ok=dict(type='noul', instructions='Is `note` a letter?')), 'prescreen', **options)

    def screen(self, rows=FEED):
        return judge.judge(lambda: copies(*rows), NOW, feed=lambda: copies(*rows))


class Provider(Jev):
    def test_a_decision_is_sent_with_the_key_and_model_and_counted_apart_from_claude(self):
        found = self.decide()
        sent = self.jev.seen[0]
        self.assertEqual((sent['path'], sent['key'], sent['body']['model']), ('/v1/systemone', JEV_KEY, 'jev-latest'))
        self.assertEqual((found['answers']['ok']['noul'], found['model'], found['provider']), (0.9, 'jev-1.14.0', 'jev'))
        day = llm.spent()
        self.assertEqual((day['calls'], day['features']), (dict(jev=1), dict(prescreen=1)))
        self.assertAlmostEqual(day['costs']['jev'], found['usage']['input'] * 0.042 / 1e6)
        self.assertEqual(llm.public()['costsToday'].get('anthropic', 0), 0)

    def test_jev_has_its_own_daily_call_and_dollar_caps(self):
        llm.update(dict(budget=0))
        self.decide()
        llm.update(dict(jevCalls=1))
        with self.assertRaisesRegex(llm.Unavailable, '^TypeSafe Jev: Daily limit reached.$'):
            self.decide()
        llm.update(dict(jevCalls=10, jevBudget=llm.spent()['costs']['jev']))
        with self.assertRaisesRegex(llm.Unavailable, 'Daily limit reached'):
            self.decide()
        self.assertEqual(len(self.jev.seen), 1)
        self.assertEqual(self.ask()['provider'], 'codex')

    def test_nothing_is_sent_until_allowed_and_test_sends_one_fixed_sentence(self):
        llm.update(dict(allowed=dict(jev=False)))
        with self.assertRaisesRegex(llm.Unavailable, 'Not allowed'):
            self.decide()
        self.assertEqual(self.jev.seen, [])
        self.assertEqual(llm.test('jev')['ok'], True)
        self.assertEqual(self.jev.seen[0]['body']['state'], dict(note='This is a connection test.'))

    def test_the_environment_key_is_honoured_and_no_key_reaches_the_page_or_the_log(self):
        llm.update(dict(keys=dict(jev=None)))
        self.assertEqual(llm.test('jev'), dict(ok=False, error='No API key is set.'))
        log = io.StringIO()
        with mock.patch.dict(os.environ, TYPESAFE_API_KEY='ts-environment-key-0123456789-ENV7'), contextlib.redirect_stdout(log):  # gitleaks:allow
            entry = llm.public()['providers'][2]
            self.assertEqual((entry['label'], entry['source'], entry['last4'], entry['decides']), ('TypeSafe Jev', 'environment', 'ENV7', True))
            self.decide()
            self.jev.script.append(401)
            self.assertEqual(llm.test('jev'), dict(ok=False, error='The key was rejected.'))
        self.assertEqual(self.jev.seen[0]['key'], 'ts-environment-key-0123456789-ENV7')
        self.assertIn('[llm] prescreen jev jev-1.14.0 questions 1', log.getvalue())
        for secret in ('ts-environment-key-0123456789-ENV7', JEV_KEY):
            self.assertNotIn(secret, log.getvalue() + json.dumps(llm.public()))

    def test_a_refused_request_is_rejected_and_an_account_error_stops(self):
        self.jev.script.extend([422, 403])
        with self.assertRaises(llm.Rejected):
            self.decide()
        with self.assertRaisesRegex(llm.Unavailable, 'does not have access'):
            self.decide()
        self.assertEqual(llm.spent()['calls'], {})

    def test_generative_features_never_route_to_jev(self):
        for order in (['jev'], ['anthropic', 'jev']):
            with self.assertRaises(ValueError):
                llm.update(dict(order=order))
        self.assertEqual(llm.load()['order'], ['anthropic', 'codex'])

    def test_days_recorded_before_per_provider_costs_still_hold_claude_to_its_budget(self):
        self.fill('usage', {llm.today(): dict(usd=0.5, calls=dict(anthropic=3), input=10, output=2)})
        llm.update(dict(budget=0.5, order=['anthropic']))
        with self.assertRaisesRegex(llm.Unavailable, 'Daily limit reached'):
            self.ask()
        self.decide()
        self.assertEqual(llm.spent()['costs']['anthropic'], 0.5)


class Screen(Jev):
    def test_every_role_is_screened_once_with_typed_questions_and_only_candidate_facts(self):
        self.screen()
        self.assertEqual(len(self.jev.seen), len(FEED))
        body = self.jev.seen[0]['body']
        self.assertEqual({name: question['type'] for name, question in body['questions'].items()},
                         dict(family='choice', seniority='choice', hands_on='noul', open='noul', fit='score'))
        self.assertIn('other', body['questions']['family']['criteria'])
        self.assertEqual(set(body['state']), {'candidate_wants', 'candidate_roles', 'candidate_skills', 'candidate_immigration',
                                              'company', 'title', 'location', 'posting'})
        self.assertEqual(body['state']['candidate_immigration'], 'Needs an H-1B transfer; has an approved I-140.')
        for secret in SECRETS:
            self.assertNotIn(secret, json.dumps([seen['body']['state'] for seen in self.jev.seen]))
        rows = judge.load('screens')
        self.assertEqual(oct(db.file.stat().st_mode)[-3:], '600')
        self.assertEqual((rows[CREATIVE['id']]['fit'], rows[CREATIVE['id']]['poor'], rows[RUNTIME['id']]['fit']), ('poor', 0.95, 'good'))
        self.screen()
        self.assertEqual(len(self.jev.seen), len(FEED))

    def test_screens_move_from_their_file_and_none_is_asked_again(self):
        self.screen()
        rows = judge.load('screens')
        self.restart(screens=rows)
        self.screen()
        self.assertEqual((judge.load('screens'), len(self.jev.seen)), (rows, len(FEED)))
        self.screen([dict(RUNTIME, id='another')])
        self.restart()
        self.assertEqual(set(judge.load('screens')), {*rows, 'another'})

    def test_a_finished_screen_is_stored_while_a_slower_one_is_still_asked(self):
        slow, stored, decide = Event(), Event(), llm.decide

        def answer(state, *args):
            if state['title'] == FEED[0]['title']:
                slow.wait(10)
            return decide(state, *args)

        def save(*args):
            keep(*args)
            stored.set()

        keep = judge.save
        with mock.patch.object(llm, 'decide', side_effect=answer), mock.patch.object(judge, 'save', side_effect=save):
            screening = Thread(target=judge.screen, args=(copies(*FEED[:2]), NOW))
            screening.start()
            self.assertTrue(stored.wait(10))
            self.assertEqual(list(judge.load('screens')), [FEED[1]['id']])
            slow.set()
            screening.join()
        self.assertEqual(set(judge.load('screens')), {item['id'] for item in FEED[:2]})

    def test_a_posting_change_screens_that_role_again_and_a_candidate_fact_change_screens_all(self):
        self.screen()
        edited = dict(RUNTIME, description=RUNTIME['description'] + ' Also on call.')
        self.screen([CREATIVE, DELIVERY, edited, BACKEND, FEED[4]])
        self.assertEqual(len(self.jev.seen), len(FEED) + 1)
        llm.update(dict(models=dict(jev='jev-1.13.0')))
        self.screen()
        self.assertEqual(len(self.jev.seen), 2 * len(FEED) + 1)

    def test_a_confident_poor_screen_spares_the_generative_read_and_the_rest_are_read(self):
        self.store_feed(FEED)
        server.judge.judge(server.judge_pool, NOW, feed=server.judge_feed)
        read = {seen['body']['messages'][-1]['content'].split('Title: ')[1].split('\n')[0] for seen in self.fake.seen}
        self.assertEqual(read, {item['title'] for item in FEED} - {CREATIVE['title'], BACKEND['title']})
        self.assertEqual(judge.status()['screen'], dict(version=judge.SCREEN, feed=len(FEED), screened=len(FEED), skipped=2, error=None))

    def test_with_the_feed_screened_only_roles_rated_good_or_better_are_read_and_without_jev_the_rule_pool_returns(self):
        self.jev.answer = lambda state, name, question: (jev_api.level(1, 0.9) if name == 'fit' and 'Delivery' in state['title']
                                                         else poor(state, name, question))
        self.store_feed(FEED)
        server.judge.judge(server.judge_pool, NOW, feed=server.judge_feed)
        read = {seen['body']['messages'][-1]['content'].split('Title: ')[1].split('\n')[0] for seen in self.fake.seen}
        self.assertEqual(read, {RUNTIME['title'], FEED[4]['title']})
        self.assertEqual(judge.load('screens')[DELIVERY['id']]['good'], 0.1)
        llm.update(dict(allowed=dict(jev=False)))
        judge.state.update(screened=None)
        self.assertEqual({item['id'] for item in server.judge_pool()}, {DELIVERY['id'], RUNTIME['id'], FEED[4]['id']})

    def test_a_stopped_screen_falls_back_to_the_rule_pool(self):
        self.jev.answer = lambda state, name, question: jev_api.level(1, 0.9) if name == 'fit' else None
        self.store_feed(FEED)
        judge.screen(server.judge_feed(), NOW)
        self.assertEqual(server.judge_pool(), [])
        judge.state.update(screenError='TypeSafe Jev: Daily limit reached.')
        self.assertEqual(len(server.judge_pool()), len(FEED))

    def test_unread_roles_rank_on_the_screen_and_a_generative_read_always_wins(self):
        rows = [posting('good', SOME, '2026-12-14'), dict(posting('creative', STRONG, '2026-12-14'), title='Creative AI Engineer')]
        judge.screen(copies(*rows), NOW)
        ranked = {item['id']: item for item in score.attach(copies(*rows), NOW.date())}
        good, creative = ranked['good'], ranked['creative']
        self.assertEqual(good['score'], round(good['ruleScore'] + 0.5 * 1.0 * (70 - good['ruleScore'])))
        self.assertEqual((good['screen']['fit'], good['screen']['skip'], creative['screen']['skip']), ('good', False, True))
        self.assertLess(creative['rank'], 1000)
        self.assertNotIn('judge', good)
        self.store((creative, dict(fit='strong', score=85)))
        ranked = {item['id']: item for item in score.attach(copies(*rows), NOW.date())}
        self.assertEqual((ranked['creative']['judge']['fit'], 'screen' in ranked['creative']), ('strong', False))
        self.assertGreater(ranked['creative']['rank'], 1000)

    def test_a_rejected_key_stops_screening_and_the_generative_read_carries_on(self):
        self.jev.script.extend([401] * 10)
        with mock.patch.dict(judge.config['screen'], workers=1):
            self.assertEqual(self.screen(), len(FEED))
        self.assertEqual(len(self.jev.seen), 1)
        self.assertIn('The key was rejected.', judge.status()['screen']['error'])

    def test_switched_off_nothing_is_screened(self):
        llm.update(dict(enabled=False))
        self.screen()
        llm.update(dict(enabled=True, allowed=dict(jev=False)))
        self.screen()
        self.assertEqual((self.jev.seen, judge.load('screens')), ([], {}))

    def store_feed(self, rows):
        discover.save(dict(jobs=rows, excluded=[], checked=NOW.isoformat()))
        patcher = mock.patch.object(server.sponsors, 'attach', side_effect=lambda jobs: jobs)
        patcher.start()
        self.addCleanup(patcher.stop)
