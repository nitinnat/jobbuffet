import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep
from unittest import mock

FAKES = Path(__file__).resolve().parent / 'fakes'
sys.path.insert(0, str(FAKES))

import anthropic_api
import db
import fixtures
import importer
import judge
import llm
import server
import test_pipeline

KEY = 'sk-ant-fake-0123456789abcdefWXYZ'
SHAPE = dict(type='object', properties=dict(ok=dict(type='boolean')), required=['ok'], additionalProperties=False)


class Providers(test_pipeline.Store):
    """Both providers are reached for real: the Claude SDK over HTTP to a local fake, the Codex CLI as a fake executable."""

    def setUp(self):
        super().setUp()
        self.fake = anthropic_api.serve()
        self.fake.hang = 1
        Thread(target=self.fake.serve_forever, daemon=True).start()
        self.home = Path(self.folder.name, 'codex-home')
        self.home.mkdir()
        self.mode('ok')
        self.env = mock.patch.dict(os.environ, dict(
            ANTHROPIC_BASE_URL=f'http://127.0.0.1:{self.fake.server_port}', CODEX_HOME=str(self.home),
            PATH=f"{FAKES}{os.pathsep}{os.environ['PATH']}"))
        self.env.start()
        os.environ.pop('ANTHROPIC_API_KEY', None)
        self.config = mock.patch.dict(llm.config, retries=0)
        self.config.start()
        llm.checked.clear()
        llm.waits.clear()
        llm.update(dict(enabled=True, keys=dict(anthropic=KEY), order=['anthropic', 'codex'], allowed=dict(anthropic=True, codex=True)))

    def tearDown(self):
        self.config.stop()
        self.env.stop()
        self.fake.shutdown()
        self.fake.server_close()
        super().tearDown()

    def fill(self, table, rows):
        with db.transaction() as connection:
            connection.execute(f'DELETE FROM {table}')
            importer.keep(table, rows)

    def restart(self, **stored):
        """A new process on this folder. Each store named is put back as its JSON file, not imported yet."""
        for name, value in stored.items():
            found = importer.stores[name]
            Path(found.files[0]).write_text(json.dumps(value))
            with db.transaction() as connection:
                connection.execute(f'DELETE FROM {found.tables[0]}')
                connection.execute('DELETE FROM imports WHERE store = ?', (name,))
        db.here.path = None
        db.ready.clear()

    def mode(self, name):
        (self.home / 'fake-mode').write_text(name)

    def ask(self, **options):
        return llm.ask('Connection test.', 'Reply with ok set to true.', SHAPE, 'test', **options)

    def codex_ran(self):
        return (self.home / 'fake-last.json').exists()

    def codex_run(self):
        return json.loads((self.home / 'fake-last.json').read_text())


class Claude(Providers):
    def test_success_returns_parsed_json_usage_and_cost(self):
        found = self.ask()
        self.assertEqual((found['data'], found['provider'], found['model']), (dict(ok=True), 'anthropic', 'claude-haiku-5-5'))
        sent = self.fake.seen[0]
        self.assertEqual((sent['path'], sent['key'], sent['version']), ('/v1/messages', KEY, '2026-10-21'))
        self.assertEqual(sent['body']['output_config'], dict(format=dict(type='json_schema', schema=SHAPE)))
        self.assertEqual(sent['body']['system'][0]['cache_control'], dict(type='ephemeral'))
        self.assertNotIn('temperature', sent['body'])
        usage = found['usage']
        self.assertGreater(usage['cacheWrite'], 0)
        self.assertAlmostEqual(found['cost'], (usage['input'] * 0.10 + usage['cacheWrite'] * 0.125 + usage['output'] * 0.50) / 1e6)
        again = self.ask()
        self.assertEqual((again['usage']['cacheWrite'], again['usage']['cacheRead']), (0, usage['cacheWrite']))
        self.assertLess(again['cost'], found['cost'])

    def test_bad_output_is_rejected_billed_and_not_passed_to_the_fallback(self):
        for steps, reason in [(['invalid'], 'invalid output'), (['not json'], 'invalid output'), (['refusal'], 'refusal'),
                              (['cut', 'cut'], 'cut off')]:
            self.fake.script += steps
            with self.assertRaisesRegex(llm.Rejected, reason):
                self.ask()
        self.assertEqual(llm.spent()['calls'], dict(anthropic=4))
        self.assertGreater(llm.spent()['usd'], 0)
        self.assertFalse(self.codex_ran())

    def test_provider_errors_fall_back_to_codex(self):
        for step in ['401', '403', '429', '500', '529']:
            self.fake.script.append(step)
            found = self.ask()
            self.assertEqual((found['provider'], found['data'], found['cost']), ('codex', dict(ok=True), 0.0), step)
        self.assertEqual(llm.spent()['calls'], dict(codex=5))

    def test_a_cut_off_reply_is_retried_once_with_a_higher_limit(self):
        self.fake.script.append('cut')
        found = self.ask()
        self.assertEqual((found['data'], found['provider']), (dict(ok=True), 'anthropic'))
        self.assertEqual([sent['body']['max_tokens'] for sent in self.fake.seen], [4000, 12000])
        self.assertEqual(llm.spent()['calls'], dict(anthropic=1))
        single = self.ask()
        self.assertGreater(found['usage']['output'], single['usage']['output'])

    def test_timeout_falls_back(self):
        self.fake.script.append('hang')
        with mock.patch.dict(llm.config, timeout=0.3):
            self.assertEqual(self.ask()['provider'], 'codex')

    def test_transient_errors_are_retried_before_falling_back(self):
        self.fake.script += ['429', '500']
        with mock.patch.dict(llm.config, retries=2):
            self.assertEqual(self.ask()['provider'], 'anthropic')
        self.assertEqual(len(self.fake.seen), 3)

    def test_order_decides_who_is_asked_first(self):
        llm.update(dict(order=['codex', 'anthropic']))
        self.assertEqual(self.ask()['provider'], 'codex')
        self.assertEqual(self.fake.seen, [])
        self.mode('fail')
        self.assertEqual(self.ask()['provider'], 'anthropic')
        llm.update(dict(order=['anthropic']))
        self.fake.script.append('500')
        with self.assertRaisesRegex(llm.Unavailable, '^Claude API: The provider is overloaded or down.$'):
            self.ask()

    def test_errors_become_short_reasons_without_the_key_or_the_prompt(self):
        llm.update(dict(order=['anthropic']))
        for step, reason in [('credit', llm.no_credit), ('401', 'The key was rejected.'),
                             ('403', 'The key does not have access to this model.'), ('404', 'This model isn’t available. Choose another in Settings.'),
                             ('429', 'Rate limited. Try again shortly.'), ('spend', llm.spend_limit), ('500', 'The provider is overloaded or down.'),
                             ('529', 'The provider is overloaded or down.'), ('409', 'Request refused (conflict_error).')]:
            self.fake.script.append(step)
            self.assertEqual(llm.test('anthropic'), dict(ok=False, error=reason), step)
        self.fake.script.append('hang')
        with mock.patch.dict(llm.config, timeout=0.3):
            self.assertEqual(llm.test('anthropic'), dict(ok=False, error='Timed out.'))
        self.fake.script.append('401')
        with self.assertRaises(llm.Unavailable) as caught:
            llm.ask('SECRET-SYSTEM-TEXT', 'SECRET-USER-TEXT', SHAPE, 'test')
        self.assertEqual(str(caught.exception), 'Claude API: The key was rejected.')
        for secret in [KEY, KEY[-8:], 'SECRET', 'x-api-key']:
            self.assertNotIn(secret, str(caught.exception))

    def test_a_limit_of_the_account_is_not_asked_again_until_it_ends(self):
        for step, reason in [('429', 'Rate limited. Try again shortly.'), ('spend', llm.spend_limit), ('credit', llm.no_credit), ('404', llm.statuses[404]),
                             ('regain', 'The API account is at its spending limit until Dec 31 at 7:00 PM. Raise it in the Console to go on sooner.')]:
            llm.waits.clear()
            self.fake.seen.clear()
            self.fake.script.append(step)
            with fixtures.profile(timezone='America/New_York'):
                self.assertEqual([self.ask()['provider'] for _ in range(3)], ['codex'] * 3, step)
                self.assertEqual((len(self.fake.seen), llm.waiting(llm.load(), 'anthropic')), (1, reason), step)
        llm.waits.clear()
        self.fake.script += ['500', 'ok']
        self.assertEqual([self.ask()['provider'] for _ in range(2)], ['codex', 'anthropic'])

    def test_unlisted_model_is_costed_at_the_high_rate(self):
        llm.update(dict(models=dict(anthropic='claude-next')))
        found = self.ask()
        usage = found['usage']
        self.assertAlmostEqual(found['cost'], (usage['input'] * 10 + usage['cacheWrite'] * 12.5 + usage['output'] * 50) / 1e6)


    def test_a_search_call_offers_the_web_search_tool_and_pays_for_each_search(self):
        found = self.ask(search=True)
        self.assertEqual(self.fake.seen[0]['body']['tools'], [dict(type='web_search_20250305', name='web_search', max_uses=5)])
        usage = found['usage']
        self.assertAlmostEqual(found['cost'], (usage['input'] * 0.10 + usage['cacheWrite'] * 0.125 + usage['output'] * 0.50) / 1e6 + 2 * 0.01)
        self.ask()
        self.assertNotIn('tools', self.fake.seen[-1]['body'])

    def test_a_paused_search_continues_and_every_search_is_paid_for(self):
        self.fake.script += ['pause', 'pause']
        found = self.ask(search=True)
        self.assertEqual(found['data'], dict(ok=True))
        sent = [call['body']['messages'] for call in self.fake.seen]
        self.assertEqual([len(messages) for messages in sent], [1, 2, 2])
        self.assertEqual((sent[2][1]['role'], sent[2][1]['content'][0]['text']), ('assistant', 'Searching further.'))
        self.assertGreater(found['cost'], 6 * 0.01)
        self.fake.script += ['pause'] * 4
        with self.assertRaises(llm.Rejected):
            self.ask(search=True)


class Codex(Providers):
    def setUp(self):
        super().setUp()
        llm.update(dict(order=['codex']))

    def test_answers_with_nothing_but_the_prompt(self):
        found = self.ask()
        self.assertEqual((found['data'], found['model'], found['cost']), (dict(ok=True), 'codex', 0.0))
        self.assertGreater(found['usage']['input'], 0)
        ran = self.codex_run()
        args = ran['args']
        self.assertEqual((args[0], args[-1]), ('exec', '-'))
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
        for flag in ['--ephemeral', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check', 'web_search="disabled"',
                     'shell_tool', 'unified_exec', '--output-schema']:
            self.assertIn(flag, args)
        self.assertNotIn('-m', args)
        self.assertFalse(any('Reply with ok' in arg for arg in args))
        self.assertEqual((ran['files'], args[args.index('-C') + 1]), ([], ran['cwd']))
        self.assertLessEqual(set(ran['env']), {'PATH', 'HOME', 'CODEX_HOME', 'LC_CTYPE'})
        self.assertFalse(Path(ran['cwd']).exists())

    def test_a_search_call_gets_live_web_search_and_nothing_else(self):
        self.assertEqual(self.ask(search=True)['data'], dict(ok=True))
        args = self.codex_run()['args']
        self.assertEqual(args[:2], ['--search', 'exec'])
        self.assertIn('web_search="live"', args)
        self.assertNotIn('web_search="disabled"', args)
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
        self.assertIn('shell_tool', args)

    def test_model_is_passed_when_set(self):
        llm.update(dict(models=dict(codex='gpt-6.1-terra')))
        self.assertEqual(self.ask()['model'], 'gpt-6.1-terra')
        args = self.codex_run()['args']
        self.assertEqual(args[args.index('-m') + 1], 'gpt-6.1-terra')

    def test_failure_modes(self):
        for mode, error, text in [('signed-out', llm.Unavailable, '^Codex CLI: Not signed in. Sign in to Codex in Settings.$'),
                                  ('fail', llm.Unavailable, '^Codex CLI: The CLI failed with exit code 2.$'),
                                  ('garbage', llm.Rejected, 'invalid output')]:
            self.mode(mode)
            llm.waits.clear()
            with self.assertRaisesRegex(error, text):
                self.ask()

    limits = [('You’ve hit your usage limit. Visit https://chatgpt.com/settings/usage to purchase more credits or try again at {}.', None),
              ('You’ve hit your usage limit. Try again later.', 'Your ChatGPT plan is used up. Try again later.'),
              ("You've hit your usage limit. Upgrade to Plus to continue using Codex (https://chatgpt.com/explore/plus), or try again at {}.", None),
              ('Your workspace is out of credits. Ask your workspace owner to refill in order to continue.', llm.no_quota),
              ('To use Codex with your ChatGPT plan, upgrade to Plus: https://chatgpt.com/explore/plus.', llm.not_included),
              ('unexpected status 401 Unauthorized: Missing bearer', llm.signed_out),
              ('Your access token could not be refreshed. Please log out and sign in again.', llm.signed_out),
              ("The 'gpt-0' model is not supported when using Codex with a ChatGPT account.", llm.statuses[404]),
              ('Selected model is at capacity. Please try a different model.', llm.down)]

    def test_a_failure_says_what_is_wrong_and_when_to_try_again(self):
        with fixtures.profile(timezone='America/Chicago'):
            for clock, day in (('Jan 2nd, 2031 9:05 AM', 'Jan 2 at 3:05 AM'), ('Aug 11th, 2031 11:52 PM', 'Aug 11 at 6:52 PM')):
                for said, reason in self.limits:
                    llm.waits.clear()
                    self.mode('say ' + said.format(clock))
                    with self.assertRaises(llm.Unavailable) as caught:
                        self.ask()
                    self.assertEqual(str(caught.exception), f'Codex CLI: {reason or f"Your ChatGPT plan is used up until {day}."}')
                    self.assertEqual(llm.test('codex')['error'], caught.exception.failures[0][1])

    def test_a_time_without_a_day_is_the_next_one(self):
        now = datetime.now().astimezone()
        error = llm.codex_failure('', f'ERROR: You’ve hit your usage limit. Try again at {now + timedelta(minutes=2):%I:%M %p}.', 1)
        self.assertLess(abs(error.until - now), timedelta(minutes=4))
        error = llm.codex_failure('', f'ERROR: You’ve hit your usage limit. Try again at {now - timedelta(hours=1):%I:%M %p}.', 1)
        self.assertGreater(error.until, now + timedelta(hours=22))

    def test_a_used_up_plan_is_not_asked_again_until_then_and_the_backup_answers(self):
        self.mode('say You’ve hit your usage limit. Try again at Jan 2nd, 2031 9:05 AM.')
        with self.assertRaises(llm.Unavailable) as first:
            self.ask()
        (self.home / 'fake-last.json').unlink()
        with self.assertRaises(llm.Unavailable) as second:
            self.ask()
        self.assertEqual((str(second.exception), self.codex_ran()), (str(first.exception), False))
        shown = next(item for item in llm.public()['providers'] if item['name'] == 'codex')
        self.assertEqual(f"Codex CLI: {shown['waiting']}", str(first.exception))
        llm.update(dict(order=['codex', 'anthropic']))
        self.assertEqual((self.ask()['provider'], self.codex_ran()), ('anthropic', False))
        llm.update(dict(order=['codex']))
        self.mode('ok')
        until, *rest = llm.waits['codex']
        llm.waits['codex'] = (datetime.now(timezone.utc), *rest)
        self.assertEqual(self.ask()['provider'], 'codex')
        # a new sign-in, another model and a test that works each end the wait
        for end in (lambda: (self.home / 'auth.json').write_text('{}'), lambda: llm.update(dict(models=dict(codex='gpt-6.1-terra'))), lambda: llm.test('codex')):
            llm.waits['codex'] = until, 'x', llm.refused(llm.load(), 'codex')
            self.assertEqual(llm.waiting(llm.load(), 'codex'), 'x')
            end()
            self.assertIsNone(llm.waiting(llm.load(), 'codex'))

    def test_a_timeout_ends_the_cli_and_the_processes_it_started(self):
        def alive(pid):
            try:
                return Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[0] != 'Z'
            except FileNotFoundError:
                return False

        self.mode('hang')
        with mock.patch.dict(llm.config, codex_timeout=1.5), self.assertRaisesRegex(llm.Unavailable, '^Codex CLI: Timed out.$'):
            self.ask()
        pids = (self.home / 'fake-pids').read_text().split()
        self.assertEqual(len(pids), 2)
        for _ in range(20):
            if not any(map(alive, pids)):
                break
            sleep(0.1)
        self.assertEqual([pid for pid in pids if alive(pid)], [])

    def test_stopping_ends_the_cli_and_starts_no_other(self):
        self.addCleanup(llm.stopping.clear)
        self.mode('hang')
        asked = Thread(target=lambda: self.assertRaises(llm.Unavailable, self.ask))
        asked.start()
        for _ in range(200):
            if (self.home / 'fake-pids').exists():
                break
            sleep(0.05)
        llm.stop()
        asked.join(5)
        self.assertFalse(asked.is_alive())
        started = monotonic()
        self.assertRaises(llm.Unavailable, self.ask)
        self.assertLess(monotonic() - started, 5)
        self.assertEqual(llm.processes, set())

    def test_status(self):
        self.assertEqual(llm.codex_status(), 'signed-in')
        self.mode('signed-out')
        self.assertEqual(llm.codex_status(), 'signed-out')
        with mock.patch.dict(os.environ, PATH=self.folder.name):
            self.assertEqual(llm.codex_status(), 'missing')
            with self.assertRaisesRegex(llm.Unavailable, '^Codex CLI: The Codex CLI is not installed.$'):
                self.ask()
            self.assertEqual(llm.test('codex'), dict(ok=False, error='The Codex CLI is not installed.'))
        self.mode('signed-out')
        self.assertEqual(llm.test('codex'), dict(ok=False, error='Not signed in. Sign in to Codex in Settings.'))

    def wait_login(self, *states):
        for _ in range(200):
            if llm.login['state'] in states:
                return llm.login
            sleep(0.05)
        self.fail(llm.login)

    def test_a_device_sign_in_shows_its_link_and_code_and_ends_signed_in(self):
        self.mode('signed-out')
        llm.start_login()
        self.addCleanup(llm.cancel_login)
        found = self.wait_login('waiting')
        self.assertEqual((found['url'], found['code']), ('https://auth.openai.com/codex/device', 'ABCD-12345'))
        codex = next(item for item in llm.public()['providers'] if item['name'] == 'codex')
        self.assertEqual((codex['status'], codex['login']), ('signed-out', dict(state='waiting', url=found['url'], code='ABCD-12345')))
        (self.home / 'fake-approve').write_text('')
        self.assertEqual(self.wait_login('done', 'failed')['state'], 'done')
        self.assertEqual(llm.codex_status(fresh=False), 'signed-in')

    def test_a_sign_in_can_be_cancelled_or_expire(self):
        self.mode('signed-out')
        llm.start_login()
        process = self.wait_login('waiting')['process']
        llm.cancel_login()
        self.assertEqual(llm.login, dict(state='idle'))
        self.assertIsNotNone(process.wait(timeout=5))
        llm.start_login()
        self.addCleanup(llm.login.update, state='idle', error=None)
        self.assertEqual(self.wait_login('failed')['error'], 'The code expired or the sign-in was cancelled. Start again.')

    def test_parallel_calls_cannot_both_take_the_last_slot(self):
        inside, release, answer = Event(), Event(), ('{"ok": true}', None, dict(input=1, output=1), 0.0)

        def call(*args):
            if not inside.is_set():
                inside.set()
                release.wait(5)
            return answer

        llm.update(dict(calls=1))
        with mock.patch.dict(llm.providers['codex'], call=call):
            first = Thread(target=self.ask)
            first.start()
            inside.wait(5)
            try:
                with self.assertRaisesRegex(llm.Unavailable, '^Codex CLI: Daily limit reached.$'):
                    self.ask()
            finally:
                release.set()
                first.join()
        self.assertEqual((llm.spent()['calls'], llm.flying['codex']), (dict(codex=1), 0))

    def test_many_callers_at_once_stop_exactly_at_the_cap(self):
        def call(*args):
            sleep(0.01)
            return '{"ok": true}', None, dict(input=1, output=1), 0.0

        def ask():
            try:
                found.append(self.ask()['provider'])
            except llm.Unavailable as error:
                found.append(str(error))

        llm.update(dict(calls=7))
        found, callers = [], [Thread(target=ask) for _ in range(20)]
        with mock.patch.dict(llm.providers['codex'], call=call):
            for caller in callers:
                caller.start()
            for caller in callers:
                caller.join()
        self.assertEqual((found.count('codex'), found.count('Codex CLI: Daily limit reached.')), (7, 13))
        self.assertEqual((llm.spent()['calls'], llm.spent()['features'], llm.flying['codex']), (dict(codex=7), dict(test=7), 0))

    def test_daily_call_cap(self):
        llm.update(dict(calls=2))
        self.ask()
        self.ask()
        with self.assertRaisesRegex(llm.Unavailable, '^Codex CLI: Daily limit reached.$'):
            self.ask()
        self.assertEqual(llm.spent()['calls'], dict(codex=2))
        self.assertTrue(llm.test('codex')['ok'])


class Limits(Providers):
    def test_budget_stops_paid_calls_and_leaves_the_fallback(self):
        first = self.ask()
        llm.update(dict(budget=first['cost'] / 2))
        self.assertEqual(self.ask()['provider'], 'codex')
        self.assertEqual(len(self.fake.seen), 1)
        llm.update(dict(order=['anthropic']))
        with self.assertRaisesRegex(llm.Unavailable, '^Claude API: Daily limit reached.$'):
            self.ask()
        self.assertEqual(len(self.fake.seen), 1)
        llm.update(dict(budget=1))
        self.assertEqual(self.ask()['provider'], 'anthropic')

    def test_spend_is_counted_per_local_day(self):
        self.ask()
        with mock.patch.object(llm, 'today', return_value='2099-01-01'):
            self.assertEqual(llm.spent()['usd'], 0)
            self.ask()
        self.assertEqual(len(db.keyed('usage')), 2)

    def test_usage_moves_from_its_file_survives_a_restart_and_keeps_the_last_days(self):
        days = {f'2026-11-{n:02}': dict(usd=0.5, calls=dict(anthropic=n), input=10, output=2) for n in range(1, 31)}
        today = dict(usd=0.25, costs=dict(anthropic=0.25), calls=dict(codex=1), features=dict(vet=1), input=1, output=1)
        self.restart(usage=days | {llm.today(): today})
        self.assertEqual((db.keyed('usage'), llm.spent()), (days | {llm.today(): today}, today))
        cost = self.ask()['cost']
        self.restart()
        self.assertEqual(llm.spent()['costs'], dict(anthropic=0.25 + cost))
        self.assertEqual(sorted(db.keyed('usage')), sorted([*days, llm.today()])[-llm.config['usage_days']:])

    def test_calls_are_counted_by_feature_and_days_recorded_before_features_still_read(self):
        self.fill('usage', {llm.today(): dict(usd=0.0, calls=dict(codex=7), input=10, output=2)})
        self.assertEqual(llm.public()['featuresToday'], {})
        for purpose in ('judge-new', 'judge-new', 'judge-refresh', 'vet'):
            llm.ask('system', 'user', SHAPE, purpose)
        day = llm.spent()
        self.assertEqual((day['features'], sum(day['calls'].values())), ({'judge-new': 2, 'judge-refresh': 1, 'vet': 1}, 11))
        self.assertEqual(llm.public()['featuresToday'], day['features'])

    def test_no_provider_means_no_call(self):
        llm.update(dict(keys=dict(anthropic=None), order=['anthropic']))
        with self.assertRaisesRegex(llm.Unavailable, '^Claude API: No API key is set.$'):
            self.ask()
        self.assertEqual(self.fake.seen, [])
        self.assertEqual(llm.test('anthropic'), dict(ok=False, error='No API key is set.'))


class Keys(Providers):
    def mode_of(self, path):
        return stat.S_IMODE(path.stat().st_mode)

    def test_key_file_is_private_and_the_key_is_never_shown(self):
        self.assertEqual(self.mode_of(llm.settings_path), 0o600)
        self.assertFalse(llm.settings_path.with_suffix('.tmp').exists())
        llm.codex_status()
        shown = llm.public()
        self.assertNotIn(KEY, json.dumps(shown))
        claude, codex, _ = shown['providers']
        self.assertEqual((claude['set'], claude['last4'], claude['source']), (True, 'WXYZ', 'file'))
        self.assertEqual((codex['status'], 'set' in codex), ('signed-in', False))
        self.ask()
        self.assertEqual(self.mode_of(db.file), 0o600)

    def test_environment_key_is_used_and_labelled(self):
        llm.update(dict(keys=dict(anthropic=None)))
        self.assertEqual(llm.public()['providers'][0]['set'], False)
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY='sk-ant-fake-environment-key-7777'):
            claude = llm.public()['providers'][0]
            self.assertEqual((claude['set'], claude['last4'], claude['source']), (True, '7777', 'environment'))
            self.ask()
            self.assertEqual(self.fake.seen[-1]['key'], 'sk-ant-fake-environment-key-7777')
            llm.update(dict(keys=dict(anthropic=KEY)))
            self.assertEqual(llm.public()['providers'][0]['source'], 'file')
        self.assertNotIn('environment-key', llm.settings_path.read_text())

    def test_settings_say_when_removing_the_stored_key_falls_back_to_the_environment(self):
        self.assertFalse(llm.public()['providers'][0]['envSet'])
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY='sk-ant-fake-environment-key-7777'):
            claude = llm.public()['providers'][0]
            self.assertEqual((claude['source'], claude['last4'], claude['envSet']), ('file', 'WXYZ', True))
            llm.update(dict(keys=dict(anthropic=None)))
            claude = llm.public()['providers'][0]
            self.assertEqual((claude['source'], claude['last4'], claude['envSet']), ('environment', '7777', True))

    def test_a_failed_write_keeps_the_stored_key(self):
        before = llm.settings_path.read_bytes()
        with mock.patch.object(Path, 'replace', side_effect=OSError), self.assertRaises(OSError):
            llm.update(dict(keys=dict(anthropic='sk-ant-fake-replacement-key-0000')))
        self.assertEqual(llm.settings_path.read_bytes(), before)

    def test_bad_settings_are_refused(self):
        for bad in [dict(keys=dict(anthropic='short')), dict(keys=dict(anthropic='has a space in the middle of it')),
                    dict(keys=dict(codex=KEY)), dict(keys=dict(other=KEY)), dict(order=[]), dict(order=['openai']),
                    dict(order=['codex', 'codex']), dict(budget=-1), dict(budget='5'), dict(budget=True), dict(calls=1e9),
                    dict(models=dict(anthropic='bad model')), dict(models=dict(codex='-c')),
                    dict(models=dict(codex='--dangerously-bypass-approvals-and-sandbox')), dict(enabled='yes'),
                    dict(allowed=dict(anthropic='yes')), dict(allowed=dict(openai=True)), dict(profile='everything')]:
            with self.assertRaises(ValueError, msg=bad):
                llm.update(bad)
        self.assertEqual(llm.load()['keys'], dict(anthropic=KEY))

    def test_off_by_default_and_defaults_are_not_shared(self):
        llm.settings_path.unlink()
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY=KEY):
            self.assertEqual((llm.load()['enabled'], llm.public()['enabled']), (False, False))
        llm.update(dict(keys=dict(anthropic=KEY)))
        llm.settings_path.unlink()
        self.assertEqual((llm.load()['keys'], llm.defaults['keys']), ({}, {}))

    def test_limit_state_is_published(self):
        self.assertEqual([entry['limited'] for entry in llm.public()['providers']], [False, False, False])
        self.ask()
        llm.update(dict(budget=0, calls=0))
        self.assertEqual([entry['limited'] for entry in llm.public()['providers']], [True, True, False])

    def test_key_and_prompt_stay_out_of_the_log(self):
        log = io.StringIO()
        self.fake.script.append('401')
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            llm.ask('SECRET-SYSTEM-TEXT', 'SECRET-USER-TEXT', SHAPE, 'test')
            llm.ask('SECRET-SYSTEM-TEXT', 'SECRET-USER-TEXT', SHAPE, 'test', only=['anthropic'])
            llm.test('anthropic')
        self.assertIn('[llm] test anthropic claude-haiku-5-5 failed: The key was rejected.', log.getvalue())
        for secret in [KEY, KEY[-8:], 'SECRET']:
            self.assertNotIn(secret, log.getvalue())


class Consent(Providers):
    def test_nothing_is_allowed_and_there_is_no_fallback_until_the_owner_says_so(self):
        llm.settings_path.unlink()
        current = llm.load()
        self.assertEqual((current['order'], current['allowed'], current['profile']), (['anthropic'], {}, 'short'))
        self.assertEqual([entry['allowed'] for entry in llm.public()['providers']], [False, False, False])
        self.assertEqual(llm.defaults['allowed'], {})

    def test_a_provider_not_allowed_is_never_sent_private_data(self):
        llm.update(dict(allowed=dict(anthropic=False)))
        self.assertEqual(self.ask()['provider'], 'codex')
        self.assertEqual(self.fake.seen, [])
        llm.update(dict(allowed=dict(codex=False)))
        with self.assertRaisesRegex(llm.Unavailable, '^Claude API: Not allowed to receive your data. Codex CLI: Not allowed'):
            self.ask()
        self.assertEqual(self.fake.seen, [])
        self.assertTrue(llm.test('anthropic')['ok'])
        self.assertEqual(self.fake.seen[0]['body']['messages'][0]['content'], 'Reply with ok set to true.')

    def test_codex_keeps_its_own_home_instead_of_the_hosts(self):
        compose = (Path(__file__).resolve().parents[1] / 'compose.yaml').read_text()
        self.assertIn('"codex-home:/codex-home"', compose)
        self.assertIn(llm.sign_in, compose)
        self.assertNotIn('CODEX_HOST_HOME', compose)
        self.assertNotIn('.codex', compose)


class Routes(Providers):
    call = test_pipeline.Http.call

    def setUp(self):
        super().setUp()
        Path('opportunity-decisions.json').write_text('{}')
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.judging = mock.patch.object(judge, 'start')
        self.judging.start()
        server.tests.clear()

    def tearDown(self):
        self.judging.stop()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def test_settings_round_trip_never_returns_the_key(self):
        status, shown = self.call('GET', '/settings')
        self.assertEqual((status, shown['order'], shown['judge']['version']), (200, ['anthropic', 'codex'], 'fit-v4'))
        status, shown = self.call('POST', '/settings', dict(budget=2.5, keys=dict(anthropic='sk-ant-fake-another-key-of-mine-9999')))
        self.assertEqual((status, shown['budget'], shown['providers'][0]['last4']), (200, 2.5, '9999'))
        self.assertNotIn('another-key', json.dumps(shown))
        self.assertEqual(self.call('POST', '/settings', dict(keys=dict(anthropic=5)))[0], 422)
        self.assertEqual(self.call('POST', '/settings/test', dict(provider='openai'))[0], 422)
        self.assertEqual(self.call('GET', '/health')[1]['llm']['enabled'], True)

    def wait(self, name):
        for _ in range(100):
            found = self.call('GET', '/settings')[1]['tests'].get(name)
            if not (found or {}).get('running'):
                return found
            sleep(0.05)

    def test_a_test_runs_once_ends_on_any_error_and_is_cleared_with_its_key(self):
        self.fake.script += ['hang', '401']
        with mock.patch.dict(llm.config, timeout=0.5):
            self.assertEqual(self.call('POST', '/settings/test', dict(provider='anthropic'))[0], 202)
            self.assertEqual(self.call('POST', '/settings/test', dict(provider='anthropic'))[0], 202)
            self.assertEqual(self.wait('anthropic'), dict(ok=False, error='Timed out.'))
        self.assertEqual((len(self.fake.seen), self.fake.script), (1, ['401']))
        self.call('POST', '/settings/test', dict(provider='anthropic'))
        self.assertEqual(self.wait('anthropic'), dict(ok=False, error='The key was rejected.'))
        self.call('POST', '/settings', dict(keys=dict(anthropic='sk-ant-fake-a-replacement-key-1234')))
        self.assertIsNone(self.call('GET', '/settings')[1]['tests'].get('anthropic'))
        with mock.patch.object(llm, 'ask', side_effect=RuntimeError('boom')):
            self.call('POST', '/settings/test', dict(provider='codex'))
            self.assertEqual(self.wait('codex'), dict(ok=False, error='unexpected error, see the server log'))

    def test_settings_show_the_exact_profile_a_provider_receives(self):
        shown = self.call('GET', '/settings')[1]
        self.assertEqual((shown['profile'], shown['outbound']), ('short', judge.profile()))
        self.assertIn(f"<profile>\n{shown['outbound']}\n</profile>", judge.setup(llm.load())[0])
        shown = self.call('POST', '/settings', dict(profile='full'))[1]
        self.assertEqual((shown['profile'], shown['outbound']), ('full', judge.profile(full=True)))
        self.assertIn(f"<profile>\n{shown['outbound']}\n</profile>", judge.setup(llm.load())[0])

    def test_settings_does_not_rank_the_feed(self):
        with mock.patch.object(server, 'judge_pool', side_effect=AssertionError('no ranking on a settings read')):
            status, shown = self.call('GET', '/settings')
        self.assertEqual((status, shown['judge']['pool'], shown['judge']['pending']), (200, judge.state['pool'], judge.state['pending']))

    def test_settings_posts_need_the_page_origin(self):
        import http.client
        for headers in [{'Host': 'localhost:8741', 'Content-Type': 'application/json'},
                        {'Host': 'localhost:8741', 'Origin': 'http://evil.example', 'Content-Type': 'application/json'},
                        {'Host': 'evil.example', 'Origin': 'http://evil.example', 'Content-Type': 'application/json'}]:
            for url in ['/settings', '/settings/test']:
                connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
                connection.request('POST', url, json.dumps(dict(enabled=False, provider='codex')), headers)
                self.assertEqual(connection.getresponse().status, 403)
                connection.close()
        self.assertTrue(llm.load()['enabled'])


if __name__ == '__main__':
    unittest.main()
