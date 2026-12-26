import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

import db
import fixtures
import importer
import metrics
import pipeline
import server

APPLIED = datetime(2026, 11, 2, 18, 0, tzinfo=timezone.utc)
REAL = Path('leads.json').resolve()
SHIPPED = dict(pipeline.config)
# the schedule tests below count from 5 and 10 days with a 2-day snooze; Defaults checks the shipped 7, 14 and 3
pinned = [mock.patch.dict(pipeline.config, intervals=(5, 10), snooze_days=2),
          fixtures.profile()]


def setUpModule():
    unittest.enterModuleContext(fixtures.workdir())
    for patch in pinned:
        patch.start()


def tearDownModule():
    for patch in pinned:
        patch.stop()

# the two shapes found in the tracker before event history: a plain saved lead and an edited one
LEGACY = [
    dict(id='gh-northwind-101', company='Northwind Robotics', title='Senior Agent Engineer', location='Boston, MA',
         pay='$200k - $240k', visa='Unknown', url='https://example.com/northwind/101', next='Tailor the résumé',
         notes='Strong retrieval overlap', stage='Saved', source='Greenhouse'),
    dict(id='1-2-3-4', company='Globex Labs', title='Staff Platform Engineer', location='Remote', pay='', visa='Conditional',
         url='https://example.com/globex/7', next='Reply to the recruiter', notes='', draft='Hello', stage='Recruiter',
         source='Recruiter', due='2026-11-20', version=3),
]


def after(days, hour=18):
    return APPLIED.replace(hour=hour) + timedelta(days=days)


def lead(**fields):
    return dict(id='a', company='Initech AI', title='Agent Engineer', stage='Saved', events=[]) | fields


def applied():
    return pipeline.record(lead(), 'applied', APPLIED)


def kinds(item):
    return [event['type'] for event in item['events']]


def due(item, days):
    return [(row['reminder'], row['due'], row['daysOverdue']) for row in pipeline.followups([item], after(days))['due']]


class Events(unittest.TestCase):
    def test_applied_sets_date_stage_and_history(self):
        item = applied()
        self.assertEqual((item['stage'], item['appliedAt']), ('Applied', '2026-11-02'))
        self.assertEqual(item['events'], [dict(at=APPLIED.isoformat(), type='applied', note='')])

    def test_applied_date_is_the_local_calendar_day(self):
        item = pipeline.record(lead(), 'applied', datetime(2026, 11, 3, 2, 0, tzinfo=timezone.utc))
        self.assertEqual(item['appliedAt'], '2026-11-02')

    def test_applied_date_is_the_earliest_application(self):
        item = applied()
        pipeline.record(item, 'applied', after(3), at='2026-10-20')
        self.assertEqual((item['stage'], item['appliedAt']), ('Applied', '2026-10-20'))
        self.assertEqual(due(item, 0), [(1, '2026-10-25', 8)])
        pipeline.record(item, 'closed', after(20))
        pipeline.record(item, 'applied', after(40))
        self.assertEqual((item['stage'], item['appliedAt']), ('Applied', '2026-10-20'))

    def test_history_without_events_is_seeded_from_the_stage(self):
        item = dict(id='old', stage='Recruiter')
        pipeline.record(item, 'note', APPLIED, note='Called')
        self.assertEqual(item['events'][0], dict(at=None, type='saved', note='Saved before event history existed', stage='Recruiter'))
        self.assertEqual((item['stage'], kinds(item)), ('Recruiter', ['saved', 'note']))

    def test_stage_follows_events(self):
        item = lead()
        for kind, stage in [('recruiter_reply', 'Recruiter'), ('applied', 'Applied'), ('follow_up_sent', 'Applied'),
                            ('note', 'Applied'), ('recruiter_reply', 'Applied'), ('interview', 'Interview'),
                            ('recruiter_reply', 'Interview'), ('applied', 'Interview'), ('offer', 'Offer'),
                            ('interview', 'Offer'), ('rejected', 'Closed'), ('applied', 'Applied'), ('saved', 'Saved')]:
            pipeline.record(item, kind, after(1))
            self.assertEqual(item['stage'], stage, kind)
        self.assertEqual(len(item['events']), 13)
        self.assertNotIn('appliedAt', item)

    def test_backdated_applied_after_a_reply_or_interview(self):
        for kind, stage in [('recruiter_reply', 'Applied'), ('interview', 'Interview'), ('offer', 'Offer'), ('closed', 'Closed')]:
            item = pipeline.edited(None, dict(id='b', company='Hooli', title='Engineer'), after(8))
            pipeline.record(item, kind, after(8))
            pipeline.record(item, 'applied', after(9), at='2026-11-02')
            self.assertEqual((item['stage'], item['appliedAt']), (stage, '2026-11-02'), kind)
            self.assertEqual([due(item, days) for days in (9, 10, 30)], [[], [], []], kind)
            self.assertIsNone(pipeline.reminder(item), kind)

    def test_an_application_after_an_interview_or_offer_keeps_the_stage(self):
        for kind, stage in [('interview', 'Interview'), ('offer', 'Offer')]:
            item = pipeline.record(lead(), kind, APPLIED)
            pipeline.record(item, 'applied', after(1))
            self.assertEqual((item['stage'], item['appliedAt'], pipeline.reminder(item)), (stage, '2026-11-03', None), kind)

    def test_backfilled_application_survives_the_day_it_was_saved(self):
        item = pipeline.edited(None, dict(id='b', company='Hooli', title='Engineer'), after(8))
        pipeline.record(item, 'applied', after(8), at='2026-11-02')
        self.assertEqual((item['stage'], item['appliedAt'], kinds(item)), ('Applied', '2026-11-02', ['saved', 'applied']))
        self.assertEqual(due(item, 8), [(1, '2026-11-07', 3)])
        pipeline.record(item, 'note', after(9), at='2026-11-01')
        item.update(pipeline.edited(item, dict(item, stage='Saved'), after(9)))
        pipeline.record(item, 'note', after(9), at='2026-11-05')
        self.assertEqual((item['stage'], 'appliedAt' in item, due(item, 9)), ('Saved', False, []))

    def test_reply_keeps_an_application_in_applied(self):
        item = applied()
        pipeline.record(item, 'recruiter_reply', after(2))
        self.assertEqual(item['stage'], 'Applied')
        self.assertTrue(pipeline.replay(item)['replied'])

    def test_saved_after_applied_withdraws_the_application(self):
        item = pipeline.edited(None, dict(id='b', company='Hooli', title='Engineer', stage='Saved'), APPLIED)
        item.update(pipeline.edited(item, dict(item, stage='Applied'), after(0, 19)))
        self.assertEqual((item['stage'], item['appliedAt']), ('Applied', '2026-11-02'))
        item.update(pipeline.edited(item, dict(item, stage='Saved'), after(0, 20)))
        self.assertEqual((item['stage'], kinds(item)), ('Saved', ['saved', 'applied', 'saved']))
        self.assertNotIn('appliedAt', item)
        self.assertIsNone(pipeline.reminder(item))
        self.assertEqual(due(item, 5), [])
        result = pipeline.summary([item], after(1))
        self.assertEqual((result['applied'], result['week']['applied'], result['stages']['Saved']), (0, 0, 1))
        self.assertEqual(sum(row['applied'] for row in result['weekly']), 0)

    def test_field_edit_keeps_history(self):
        item = applied()
        stale = dict(item, notes='Spoke to the team', events=[], appliedAt=None, followUp=dict(dismissed=[1, 2]))
        item.update(pipeline.edited(item, stale, after(1)))
        self.assertEqual((item['notes'], item['stage'], item['appliedAt']), ('Spoke to the team', 'Applied', '2026-11-02'))
        self.assertEqual(kinds(item), ['applied'])
        self.assertNotIn('followUp', item)

    def test_stage_edit_becomes_an_event(self):
        item = lead(events=[dict(at=None, type='saved', note='')])
        item.update(pipeline.edited(item, dict(item, stage='Applied'), APPLIED))
        self.assertEqual((item['stage'], item['appliedAt']), ('Applied', '2026-11-02'))
        item.update(pipeline.edited(item, dict(item, stage='Nonsense'), after(1)))
        self.assertEqual((item['stage'], kinds(item)), ('Applied', ['saved', 'applied']))
        item.update(pipeline.edited(item, dict(item, stage='Recruiter'), after(2)))
        self.assertEqual((item['stage'], kinds(item)), ('Recruiter', ['saved', 'applied', 'recruiter_reply']))

    def test_new_lead_starts_with_a_saved_event(self):
        item = pipeline.edited(None, dict(id='b', company='Hooli', title='Engineer', stage='Interview', events=[1]), APPLIED)
        self.assertEqual((item['stage'], kinds(item)), ('Interview', ['saved', 'interview']))
        self.assertNotIn('appliedAt', item)

    def test_at_is_validated_and_normalised(self):
        for at in ['0001-01-01T00:00:00+14:00', '0001-01-01', '1999-12-31', '20261101', '2026-W01-1', '2026-13-01',
                   'yesterday', '2026-11-01 10:00', '2027-01-01', '9999-12-31T23:59:59-14:00', 5, '']:
            with self.assertRaises(ValueError, msg=at):
                pipeline.record(lead(), 'applied', after(5), at=at)
        for at, stored in [('2026-11-01', '2026-11-01'), ('2026-11-01T09:30', '2026-11-01T09:30:00-05:00'),
                           ('2026-11-01T15:30:00Z', '2026-11-01T15:30:00+00:00')]:
            self.assertEqual(pipeline.record(lead(), 'applied', after(5), at=at)['events'][-1]['at'], stored)


class Reminders(unittest.TestCase):
    def test_schedule(self):
        item = applied()
        self.assertEqual(due(item, 4), [])
        self.assertEqual(due(item, 5), [(1, '2026-11-07', 0)])
        self.assertEqual(due(item, 9), [(1, '2026-11-07', 4)])
        pipeline.record(item, 'follow_up_sent', after(5))
        self.assertEqual(due(item, 5), [])
        self.assertEqual(due(item, 9), [])
        self.assertEqual(due(item, 10), [(2, '2026-11-12', 0)])
        self.assertEqual(due(item, 11), [(2, '2026-11-12', 1)])
        pipeline.record(item, 'follow_up_sent', after(11))
        self.assertEqual(due(item, 30), [])

    def test_unanswered_first_reminder_stays_the_current_one(self):
        self.assertEqual(due(applied(), 11), [(1, '2026-11-07', 6)])

    def test_reply_clears_both(self):
        for kind in pipeline.clearing:
            item = applied()
            pipeline.record(item, kind, after(2))
            self.assertEqual([due(item, days) for days in (5, 10, 11)], [[], [], []], kind)
        item = applied()
        pipeline.record(item, 'follow_up_sent', after(5))
        pipeline.record(item, 'recruiter_reply', after(7))
        self.assertEqual(due(item, 10), [])

    def test_late_follow_up_delays_the_second(self):
        item = applied()
        pipeline.record(item, 'follow_up_sent', after(12))
        self.assertEqual(due(item, 16), [])
        self.assertEqual(due(item, 17), [(2, '2026-11-19', 0)])

    def test_follow_up_dated_before_the_application_does_not_count(self):
        item = applied()
        pipeline.record(item, 'follow_up_sent', after(6), at='2026-10-30')
        self.assertEqual(due(item, 6), [(1, '2026-11-07', 1)])

    def test_backdated_follow_up_counts_from_its_date(self):
        item = applied()
        pipeline.record(item, 'follow_up_sent', after(9), at='2026-11-07')
        self.assertEqual(due(item, 9), [])
        self.assertEqual(due(item, 10), [(2, '2026-11-12', 0)])

    def test_reapplying_restarts_the_schedule(self):
        item = applied()
        pipeline.record(item, 'rejected', after(3))
        pipeline.record(item, 'applied', after(30))
        self.assertEqual(due(item, 34), [])
        self.assertEqual(due(item, 35), [(1, '2026-12-07', 0)])

    def test_days_are_counted_in_the_configured_timezone(self):
        item = pipeline.record(lead(), 'applied', datetime(2026, 11, 3, 3, 0, tzinfo=timezone.utc))
        self.assertEqual(pipeline.reminder(item)['due'].isoformat(), '2026-11-07')
        self.assertEqual(due(item, 5), [(1, '2026-11-07', 0)])
        self.assertEqual(pipeline.followups([item], datetime(2026, 11, 7, 4, 30, tzinfo=timezone.utc))['due'], [])

    def test_backdated_applied_date(self):
        item = pipeline.record(lead(), 'applied', after(5), at='2026-11-02')
        self.assertEqual(due(item, 5), [(1, '2026-11-07', 0)])

    def test_intervals_are_config(self):
        item = applied()
        original = pipeline.config['intervals']
        pipeline.config['intervals'] = (3, 6, 9)
        try:
            self.assertEqual(due(item, 3), [(1, '2026-11-05', 0)])
            for days in (3, 6):
                pipeline.record(item, 'follow_up_sent', after(days))
            self.assertEqual(due(item, 9), [(3, '2026-11-11', 0)])
        finally:
            pipeline.config['intervals'] = original

    def test_snooze(self):
        item = applied()
        pipeline.defer(item, 'snooze', after(5))
        self.assertEqual(due(item, 6), [])
        upcoming = pipeline.followups([item], after(6))['upcoming']
        self.assertEqual([(row['reminder'], row['snoozedUntil']) for row in upcoming], [(1, '2026-11-09')])
        self.assertEqual(due(item, 7), [(1, '2026-11-07', 2)])
        pipeline.record(item, 'follow_up_sent', after(7))
        self.assertEqual(due(item, 12), [(2, '2026-11-14', 0)])

    def test_dismissing_the_first_keeps_the_second(self):
        item = applied()
        pipeline.defer(item, 'dismiss', after(5))
        self.assertEqual([due(item, days) for days in (5, 9)], [[], []])
        self.assertEqual(due(item, 10), [(2, '2026-11-12', 0)])
        self.assertEqual(due(item, 30), [(2, '2026-11-12', 20)])
        pipeline.defer(item, 'snooze', after(10))
        self.assertEqual(due(item, 11), [])
        self.assertEqual(due(item, 12), [(2, '2026-11-12', 2)])
        pipeline.defer(item, 'dismiss', after(12))
        self.assertEqual(due(item, 30), [])
        with self.assertRaises(LookupError):
            pipeline.defer(item, 'dismiss', after(30))

    def test_dismissal_belongs_to_one_application(self):
        item = applied()
        pipeline.defer(item, 'dismiss', after(5))
        pipeline.record(item, 'rejected', after(6))
        pipeline.record(item, 'applied', after(30))
        self.assertEqual(due(item, 35), [(1, '2026-12-07', 0)])

    def test_defer_needs_a_pending_reminder_and_valid_input(self):
        with self.assertRaises(LookupError):
            pipeline.defer(lead(), 'snooze', APPLIED)
        for action, days in [('later', 2), ('snooze', 0), ('snooze', 31), ('snooze', '2'), ('snooze', True)]:
            with self.assertRaises(ValueError):
                pipeline.defer(applied(), action, after(5), days)

    def test_undated_history_never_reminds(self):
        item = lead(stage='Applied', events=[dict(at=None, type='saved', note=''), dict(at=None, type='applied', note='')])
        self.assertEqual(due(item, 400), [])
        self.assertEqual(pipeline.derive(item)['stage'], 'Applied')
        self.assertNotIn('appliedAt', item)

    def test_most_overdue_first(self):
        first, second = applied(), pipeline.record(lead(id='b'), 'applied', after(-3))
        rows = pipeline.followups([first, second], after(6))['due']
        self.assertEqual([row['lead']['id'] for row in rows], ['b', 'a'])


class Planned(unittest.TestCase):
    def rows(self, leads, days):
        result = pipeline.followups(leads, after(days))
        return [[(row.get('kind'), row['lead']['id'], row['due'], row['daysOverdue']) for row in result[key]] for key in ('due', 'upcoming')]

    def test_follow_up_date_at_any_open_stage(self):
        saved, closed = lead(due='2026-11-05'), pipeline.record(lead(id='c', due='2026-11-05'), 'closed', APPLIED)
        self.assertEqual(self.rows([saved, closed], 2), [[], [('planned', 'a', '2026-11-05', 0)]])
        self.assertEqual(self.rows([saved, closed], 3), [[('planned', 'a', '2026-11-05', 0)], []])
        self.assertEqual(self.rows([saved, closed], 5), [[('planned', 'a', '2026-11-05', 2)], []])
        for value in ('', None, 'soon', '2026-13-01'):
            self.assertEqual(self.rows([lead(due=value)], 5), [[], []], value)

    def test_recruiter_conversation_waits_on_a_reply(self):
        inbound = pipeline.record(lead(), 'recruiter_reply', APPLIED)
        self.assertEqual(self.rows([inbound], 1), [[('planned', 'a', '2026-11-02', 1)], []])
        self.assertTrue(pipeline.followups([inbound], after(1))['due'][0]['reply'])
        legacy = lead(stage='Recruiter', events=None)
        self.assertEqual(self.rows([legacy], 1), [[('planned', 'a', '2026-11-03', 0)], []])
        pipeline.record(inbound, 'follow_up_sent', after(1))
        self.assertEqual(self.rows([inbound], 2), [[], []])
        pipeline.record(inbound, 'recruiter_reply', after(3))
        self.assertEqual(self.rows([inbound], 4), [[('planned', 'a', '2026-11-05', 1)], []])
        inbound['due'] = '2026-11-20'
        self.assertEqual(self.rows([inbound], 4), [[], [('planned', 'a', '2026-11-20', 0)]])

    def test_mixed_with_application_reminders(self):
        sent, planned = applied(), lead(id='b', due='2026-11-06')
        sent['due'] = '2026-11-10'
        self.assertEqual(self.rows([sent, planned], 5), [
            [('planned', 'b', '2026-11-06', 1), (None, 'a', '2026-11-07', 0)], [('planned', 'a', '2026-11-10', 0)]])
        self.assertEqual(due(sent, 5), [(1, '2026-11-07', 0)])
        self.assertEqual(pipeline.followups([sent], after(5))['due'], [dict(pipeline.followups([applied()], after(5))['due'][0], lead=sent)])
        self.assertEqual(pipeline.summary([sent, planned], after(10))['followUpsDue'], 2)
        pipeline.defer(sent, 'dismiss', after(5))
        self.assertEqual(self.rows([sent], 8), [[('planned', 'a', '2026-11-10', 0)], [(None, 'a', '2026-11-12', 0)]])
        self.assertEqual(self.rows([sent], 10), [[('planned', 'a', '2026-11-10', 2), (None, 'a', '2026-11-12', 0)], []])

    def test_done_and_snooze(self):
        item = lead(due='2026-11-01')
        pipeline.replan(item, 'snooze', APPLIED)
        self.assertEqual(item['due'], '2026-11-05')
        pipeline.replan(item, 'done', after(5))
        self.assertNotIn('due', item)
        self.assertEqual(kinds(item), [])
        with self.assertRaises(LookupError):
            pipeline.replan(item, 'done', after(5))
        inbound = pipeline.record(lead(due='2026-11-02'), 'recruiter_reply', APPLIED)
        for action, days in [('dismiss', None), ('snooze', 0), ('snooze', 31), ('snooze', '3')]:
            with self.assertRaises(ValueError):
                pipeline.replan(inbound, action, APPLIED, days)
        pipeline.replan(inbound, 'done', after(1))
        self.assertEqual((kinds(inbound), inbound['stage'], 'due' in inbound), (['recruiter_reply', 'follow_up_sent'], 'Recruiter', False))
        self.assertEqual(self.rows([inbound], 2), [[], []])

    def test_edit_sets_and_clears_the_date(self):
        item = lead(due='2026-11-01', notes='Keep')
        item.update(pipeline.edited(item, dict(id='a', due='2026-11-09'), APPLIED))
        self.assertEqual((item['due'], item['notes']), ('2026-11-09', 'Keep'))
        for value in ('', 'next week'):
            item['due'] = '2026-11-09'
            item.update(pipeline.edited(item, dict(id='a', due=value, next='Call'), APPLIED))
            self.assertEqual(('due' in item, item['next'], item['notes']), (False, 'Call', 'Keep'))


class Undo(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())

    def act(self, route, body, now):
        found, status = pipeline.post(f'/leads/a/{route}', dict(body, requestId='r'), now)
        self.assertEqual(status, 200, found)
        return found

    def seen(self, now):
        saved = pipeline.load()[0]
        rows = pipeline.followups([saved], now)
        return ({name: value for name, value in saved.items() if name != 'version'},
                [[{name: value for name, value in row.items() if name != 'lead'} for row in rows[part]] for part in ('due', 'upcoming')])

    def test_every_action_of_the_list_is_taken_back_whole(self):
        snoozed = pipeline.record(applied(), 'note', after(1))
        pipeline.defer(snoozed, 'snooze', after(6))
        replied = pipeline.record(lead(due='2026-11-05', next='Send the take-home'), 'recruiter_reply', APPLIED)
        held = pipeline.record(lead(interviews=[ROUND]), 'interview', APPLIED)
        for item, route, body in [(applied(), 'event', dict(type='follow_up_sent')), (applied(), 'event', dict(type='ghosted', note='No reply')),
                                  (applied(), 'followup', dict(action='snooze')), (applied(), 'followup', dict(action='dismiss')),
                                  (snoozed, 'followup', dict(action='dismiss')), (snoozed, 'event', dict(type='ghosted')),
                                  (replied, 'followup', dict(action='done', kind='planned')), (replied, 'followup', dict(action='snooze', kind='planned')),
                                  (held, 'followup', dict(action='done', kind='planned')), (held, 'followup', dict(action='snooze', kind='planned'))]:
            with self.subTest(body=body, next=item.get('next')):
                pipeline.save([json.loads(json.dumps(item))])
                now = after(9)
                before = self.seen(now)
                changed = self.act(route, body, now)
                self.assertNotEqual(self.seen(now)[1], before[1])
                self.assertEqual(self.act(route, body, now), changed, 'a resend changes nothing')
                body, status = pipeline.post('/leads/a/undo', dict(requestId='r', version=changed['version']), now)
                self.assertEqual((status, self.seen(now)), (200, before))
                self.assertEqual(pipeline.post('/leads/a/undo', dict(requestId='r', version=body['version']), now)[1], 409)

    def test_only_the_last_change_is_taken_back_and_never_the_role(self):
        pipeline.save([pipeline.record(lead(events=[dict(at='2026-11-01', type='note', note='')]), 'applied', APPLIED)])
        changed = self.act('followup', dict(action='snooze'), after(6))
        pipeline.post('/leads/a/event', dict(type='note', note='Called'), after(6))
        self.assertEqual(pipeline.post('/leads/a/undo', dict(requestId='r', version=changed['version'] + 1), after(6))[1], 409)
        moved = self.act('event', dict(type='saved'), after(7))
        found, status = pipeline.post('/leads/a/undo', dict(requestId='r', version=moved['version']), after(7))
        self.assertEqual((status, found['stage'], len(pipeline.load())), (200, 'Applied', 1))


class Withdraw(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())

    def drop(self, at, **more):
        saved = pipeline.load()[0]
        sent = mock.Mock()
        found, status = pipeline.post('/leads/a/withdraw', dict(entry=at, type=saved['events'][at]['type'], version=saved.get('version', 0)) | more, after(9), sent=sent)
        return found, status, sent

    def test_a_wrong_stage_leaves_no_trace(self):
        right = pipeline.record(pipeline.record(lead(), 'saved', APPLIED), 'applied', APPLIED)
        want, rates = pipeline.followups([right], after(9))['due'], metrics.tally([metrics.facts(right, date(2026, 11, 11))])
        wrong = pipeline.record(json.loads(json.dumps(right)), 'interview', after(1))
        pipeline.edited(wrong, dict(stage='Applied'), after(1))
        self.assertEqual((wrong['stage'], pipeline.reminder(wrong)), ('Applied', None))
        pipeline.save([wrong])
        found, status, _ = self.drop(2)
        self.assertEqual((status, found['stage'], found['appliedAt']), (200, 'Applied', '2026-11-02'))
        self.assertEqual([(row['reminder'], row['due']) for row in pipeline.followups([found], after(9))['due']], [(row['reminder'], row['due']) for row in want])
        self.assertEqual(metrics.tally([metrics.facts(found, date(2026, 11, 11))]), rates)

    def test_a_round_goes_with_its_entry(self):
        item = pipeline.record(lead(), 'applied', APPLIED)
        pipeline.interview(item, dict(action='add', at='2026-11-20T10:00', kind='technical'), APPLIED)
        pipeline.save([item])
        found, status, _ = self.drop(1)
        self.assertEqual((status, found['stage'], found['interviews']), (200, 'Applied', []))

    def test_an_entry_with_a_sent_resume_must_say_so(self):
        item = pipeline.record(pipeline.record(lead(), 'saved', APPLIED), 'applied', APPLIED, request='x')
        item['sent'] = [dict(request='x', file='f')]
        pipeline.save([item])
        found, status, _ = self.drop(1)
        self.assertEqual((status, 'résumé' in found['error'], pipeline.load()), (422, True, [item]))
        found, status, sent = self.drop(1, resume=True)
        self.assertEqual((status, found['stage'], found['sent']), (200, 'Saved', []))
        sent.drop.assert_called_once_with(item['sent'][0])

    def test_the_first_entry_stays_and_a_stale_or_unknown_one_is_refused(self):
        pipeline.save([pipeline.record(pipeline.record(lead(), 'saved', APPLIED), 'applied', APPLIED)])
        self.assertEqual(self.drop(0)[1], 422)
        for more in (dict(entry=9), dict(entry=-1), dict(entry='1'), dict(type='offer'), dict(version=7)):
            self.assertEqual(self.drop(1, **more)[1], 409, more)


ROUND = dict(id='r1', at='2026-11-04T10:00', kind='technical', interviewers=[], notes='', outcome='passed')


class Quiet(unittest.TestCase):
    def rows(self, item, days):
        found = pipeline.followups([item], after(days))
        return [[(row['due'], row.get('held')) for row in found[part]] for part in ('due', 'upcoming')]

    def held(self, **more):
        return pipeline.record(lead(interviews=[dict(ROUND, **more)]), 'interview', APPLIED)

    def test_a_round_with_nothing_after_it_is_followed_up_in_five_days(self):
        self.assertEqual(self.rows(self.held(), 3), [[], [('2026-11-09', '2026-11-04')]])
        self.assertEqual(self.rows(self.held(), 7), [[('2026-11-09', '2026-11-04')], []])
        self.assertEqual(self.rows(self.held(), 1), [[], []], 'not before it is held')
        self.assertEqual(self.rows(self.held(outcome='cancelled'), 9), [[], []])

    def test_a_next_round_a_date_or_an_end_replaces_it(self):
        item = self.held()
        item['interviews'].append(dict(ROUND, id='r2', at='2026-11-30T10:00', outcome='pending'))
        self.assertEqual(self.rows(item, 9), [[], []])
        self.assertEqual(self.rows(self.held() | dict(due='2026-11-20'), 9), [[], [('2026-11-20', None)]])
        for kind in ('offer', 'rejected', 'ghosted'):
            self.assertEqual(self.rows(pipeline.record(self.held(), kind, after(3)), 9), [[], []], kind)

    def test_done_ends_it_and_a_snooze_keeps_its_name(self):
        item = self.held()
        pipeline.replan(item, 'snooze', after(9))
        self.assertEqual((item['due'], item['next']), ('2026-11-14', pipeline.after_interview))
        pipeline.replan(item, 'done', after(12))
        self.assertEqual((self.rows(item, 30), item['next'], item['events'][-1]['note']), ([[], []], '', 'Followed up on the interview'))

    def test_done_names_what_was_done(self):
        for next_, kind, note in (('Send the take-home', 'note', 'Done: Send the take-home'), ('Reply to Sam', 'follow_up_sent', 'Replied to the recruiter'),
                                  ('', 'follow_up_sent', 'Replied to the recruiter')):
            for due in ({}, dict(due='2026-11-03')):
                item = pipeline.record(lead(next=next_, **due), 'recruiter_reply', APPLIED)
                pipeline.replan(item, 'done', after(2))
                self.assertEqual((item['events'][-1]['type'], item['events'][-1]['note'], self.rows(item, 20)), (kind, note, [[], []]))


class Defaults(unittest.TestCase):
    def test_seven_and_fourteen_days_then_a_three_day_snooze(self):
        with mock.patch.dict(pipeline.config, SHIPPED):
            item = applied()
            self.assertEqual(due(item, 6), [])
            self.assertEqual(due(item, 7), [(1, '2026-11-09', 0)])
            pipeline.defer(item, 'snooze', after(7))
            self.assertEqual(pipeline.followups([item], after(7))['upcoming'][0]['snoozedUntil'], '2026-11-12')
            pipeline.record(item, 'follow_up_sent', after(10))
            self.assertEqual(due(item, 16), [])
            self.assertEqual(due(item, 17), [(2, '2026-11-19', 0)])

    def test_follow_up_days_from_preferences(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        db.put_document('preferences', dict(followUpDays=4))
        self.assertEqual(due(applied(), 4), [(1, '2026-11-06', 0)])
        db.put_document('preferences', {})
        self.assertEqual(pipeline.spacing(), (5, 10))

    def test_ghosted_closes_the_lead_and_ends_reminders(self):
        item = applied()
        pipeline.record(item, 'ghosted', after(12))
        self.assertEqual((item['stage'], due(item, 30), pipeline.followups([item], after(30))['upcoming']), ('Closed', [], []))
        pipeline.record(item, 'applied', after(40))
        self.assertEqual(item['stage'], 'Applied')


class Interviews(unittest.TestCase):
    round = dict(action='add', at='2026-11-10T14:30', kind='technical', interviewers=['A. Reviewer'], notes='Graphs', outcome='pending')

    def test_add_records_an_interview_event_and_delete_withdraws_it(self):
        item = applied()
        pipeline.interview(item, self.round, after(10))
        first, = item['interviews']
        self.assertEqual({key: value for key, value in first.items() if key != 'id'},
                         {key: value for key, value in self.round.items() if key != 'action'})
        self.assertEqual((item['stage'], item['events'][-1]['at'], item['events'][-1]['note']), ('Interview', '2026-11-10', 'Technical round'))
        pipeline.interview(item, dict(self.round, at='2026-11-20T09:00', kind='onsite'), after(10))
        self.assertEqual([row['kind'] for row in item['interviews']], ['technical', 'onsite'])
        self.assertEqual(kinds(item).count('interview'), 1)
        pipeline.interview(item, dict(action='delete', id=first['id']), after(10))
        self.assertEqual((item['stage'], kinds(item), len(item['interviews'])), ('Applied', ['applied'], 1))
        with self.assertRaises(LookupError):
            pipeline.interview(item, dict(action='delete', id=first['id']), after(10))

    def test_a_scheduled_round_counts_from_today(self):
        item = pipeline.interview(applied(), dict(self.round, at='2026-11-20T09:00', kind='hiring_manager'), after(3))
        self.assertEqual((item['events'][-1]['at'], item['events'][-1]['note']), (after(3).isoformat(), 'Hiring manager round scheduled'))
        self.assertEqual(due(item, 10), [])

    def test_no_event_once_past_applied(self):
        for kind in ('interview', 'offer', 'rejected'):
            item = pipeline.record(applied(), kind, after(1))
            pipeline.interview(item, self.round, after(10))
            self.assertEqual(kinds(item), ['applied', kind], kind)

    def test_edit_replaces_the_fields(self):
        item = pipeline.interview(applied(), self.round, after(10))
        events, id = list(item['events']), item['interviews'][0]['id']
        pipeline.interview(item, dict(action='edit', id=id, at='2026-11-11T10:00', kind='system_design', outcome='passed'), after(12))
        self.assertEqual(item['interviews'], [dict(id=id, at='2026-11-11T10:00', kind='system_design', interviewers=[], notes='', outcome='passed')])
        self.assertEqual(item['events'], events)

    def test_bad_rounds_are_refused(self):
        for bad in (dict(at='2026-11-10'), dict(at='2026-11-10T14:30Z'), dict(at='2026-13-01T10:00'), dict(at=None),
                    dict(kind='lunch'), dict(outcome='maybe'), dict(interviewers='A. Reviewer'), dict(interviewers=['']),
                    dict(notes='x' * 8001), dict(action='move')):
            with self.assertRaises(ValueError, msg=bad):
                pipeline.interview(applied(), dict(self.round, **bad), after(10))
        stored = {key: value for key, value in self.round.items() if key != 'action'} | dict(id='r')
        pipeline.validate(dict(id='a', interviews=[stored]))
        for rounds in ([dict(id='r')], [dict(stored, action='add')], 'none'):
            with self.assertRaises(ValueError):
                pipeline.validate(dict(id='a', interviews=rounds))


class Summary(unittest.TestCase):
    def test_counts(self):
        monday = datetime(2026, 11, 16, 18, 0, tzinfo=timezone.utc)
        leads = [lead(id=str(n)) for n in range(7)]
        pipeline.record(leads[0], 'saved', monday)
        pipeline.record(leads[0], 'applied', monday + timedelta(days=1))
        pipeline.record(leads[0], 'closed', monday + timedelta(days=1))
        pipeline.record(leads[0], 'applied', monday + timedelta(days=2))
        pipeline.record(leads[1], 'applied', monday - timedelta(days=1))
        pipeline.record(leads[1], 'interview', monday)
        pipeline.record(leads[2], 'applied', monday - timedelta(days=9))
        pipeline.record(leads[2], 'recruiter_reply', monday)
        pipeline.record(leads[3], 'applied', monday - timedelta(weeks=20))
        leads[4]['events'] = [dict(at=None, type='saved', note='')]
        pipeline.record(leads[5], 'recruiter_reply', monday)
        pipeline.record(leads[6], 'applied', monday)
        pipeline.record(leads[6], 'saved', monday + timedelta(days=1))
        result = pipeline.summary(leads, monday + timedelta(days=3))
        self.assertEqual((result['total'], result['applied'], result['replied']), (7, 4, 1))
        self.assertEqual(result['stages'], dict(Saved=2, Recruiter=1, Applied=3, Interview=1, Offer=0, Closed=0))
        self.assertEqual(result['week'], dict(start='2026-11-16', saved=2, applied=2, interview=1))
        self.assertEqual(len(result['weekly']), pipeline.config['weeks'])
        self.assertEqual(result['weekly'][-3:], [dict(week='2026-11-02', applied=1), dict(week='2026-11-09', applied=1),
                                                 dict(week='2026-11-16', applied=2)])
        self.assertEqual(result['followUpsDue'], 2)

    def test_funnel_from_the_review(self):
        leads = [pipeline.record(lead(id=f'applied-{n}'), 'applied', APPLIED) for n in range(11)]
        for item in leads[:4]:
            pipeline.record(item, 'recruiter_reply', after(2))
        pipeline.record(leads[4], 'interview', after(3))
        leads += [pipeline.record(lead(id=f'inbound-{n}'), 'recruiter_reply', APPLIED) for n in range(2)]
        leads += [lead(id=f'saved-{n}') for n in range(3)]
        result = pipeline.summary(leads, after(4))
        self.assertEqual(result['stages'], dict(Saved=3, Recruiter=2, Applied=10, Interview=1, Offer=0, Closed=0))
        self.assertEqual((result['applied'], result['replied']), (11, 4))


class Store(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.folder = tempfile.TemporaryDirectory()
        os.chdir(self.folder.name)
        Path('leads.json').write_text(json.dumps(LEGACY, indent=2, ensure_ascii=False))

    def tearDown(self):
        os.chdir(self.cwd)
        self.folder.cleanup()


class Migration(Store):
    def test_adds_history_without_losing_data(self):
        self.assertEqual(pipeline.migrate(), 2)
        leads = pipeline.load()
        for before, now in zip(LEGACY, leads):
            self.assertEqual({key: value for key, value in now.items() if key not in ('events', 'interviews')}, before)
            self.assertEqual(now['interviews'], [])
            self.assertEqual([(event['at'], event['type']) for event in now['events']], [(None, 'saved')])
        self.assertEqual([now['events'][0].get('stage') for now in leads], [None, 'Recruiter'])
        self.assertEqual([pipeline.derive(dict(now))['stage'] for now in leads], ['Saved', 'Recruiter'])
        self.assertEqual([(row['kind'], row['lead']['id']) for row in pipeline.followups(leads, after(400))['due']], [('planned', '1-2-3-4')])

    def test_an_offer_or_a_closed_role_drops_the_first_next_step(self):
        steps = ('Confirm location and salary band.', 'Confirm location, salary band and support for a visa transfer.', 'Call Casey back')
        for stage, kept in (('Applied', steps), ('Offer', ('', '', steps[2])), ('Closed', ('', '', steps[2]))):
            stored = [dict(id=str(n), company='Contoso', title='Engineer', next=step, version=1, stage=stage, interviews=[],
                           events=[dict(at='2026-12-01', type=pipeline.event_of[stage], note='')]) for n, step in enumerate(steps)]
            pipeline.save(stored)
            pipeline.migrate()
            self.assertEqual(tuple(lead['next'] for lead in pipeline.load()), kept, stage)
            self.assertEqual(tuple(pipeline.derive(dict(lead))['next'] for lead in stored), kept, stage)

    def test_twice_changes_nothing(self):
        pipeline.migrate()
        leads, stamp = pipeline.load(), importer.stamp('leads')
        self.assertEqual(pipeline.migrate(), 0)
        self.assertEqual((pipeline.load(), importer.stamp('leads')), (leads, stamp))

    def test_only_touches_leads_without_history(self):
        pipeline.migrate()
        pipeline.post('/leads/1-2-3-4/event', dict(type='applied'), APPLIED)
        pipeline.save(pipeline.load() + [dict(id='new', company='Hooli', stage='Saved')])
        self.assertEqual(pipeline.migrate(), 1)
        self.assertEqual([len(item['events']) for item in pipeline.load()], [1, 2, 1])

    def test_text_versions_become_numbers(self):
        Path('leads.json').write_text(json.dumps([dict(LEGACY[1], version='4', events=[])]))
        pipeline.migrate()
        before = pipeline.load()
        self.assertEqual(pipeline.load()[0]['version'], 4)
        self.assertEqual(pipeline.post('/leads/1-2-3-4/event', dict(type='note', note='x'), APPLIED)[0]['version'], 5)
        pipeline.save(before)
        self.assertEqual(pipeline.migrate(), 0)
        self.assertEqual(pipeline.load(), before)

    def test_the_json_file_is_never_written(self):
        original = Path('leads.json').read_bytes()
        pipeline.migrate()
        pipeline.post('/leads/1-2-3-4/event', dict(type='applied'), APPLIED)
        self.assertEqual((Path('leads.json').read_bytes(), list(Path().glob('leads*'))), (original, [Path('leads.json')]))

    @unittest.skipUnless(REAL.exists(), 'needs a local leads.json')
    def test_real_leads_only_gain_the_new_fields(self):
        original = REAL.read_bytes()
        Path('leads.json').write_bytes(original)
        pipeline.migrate()
        for before, now in zip(json.loads(original), pipeline.load(), strict=True):
            added = {key for key in now if key not in before}
            self.assertLessEqual(added, {'events', 'interviews'}, before['id'])
            self.assertEqual({key: now[key] for key in before}, before, before['id'])
            self.assertEqual(now['interviews'], before.get('interviews', []))

    def test_missing_file(self):
        Path('leads.json').unlink()
        self.assertEqual(pipeline.migrate(), 0)

    def test_unreadable_file_is_left_alone(self):
        for content in ['', '[{"id": "a"', 'null', '{}', '["a"]']:
            Path('leads.json').write_text(content)
            self.assertEqual(pipeline.migrate(), 0, content)
            for found in (pipeline.get('/followups'), pipeline.get('/pipeline/summary'), pipeline.get('/leads/a/events'),
                          pipeline.post('/leads/a/event', dict(type='applied')),
                          pipeline.post('/leads/a/followup', dict(action='dismiss'))):
                self.assertEqual((found[1], set(found[0])), (500, {'error'}), content)
            self.assertEqual(Path('leads.json').read_text(), content)


class Routes(Store):
    def test_event_then_followups(self):
        pipeline.migrate()
        body, status = pipeline.post('/leads/gh-northwind-101/event', dict(type='applied', note=' Referral '), APPLIED)
        self.assertEqual((status, body['stage'], body['appliedAt'], body['version']), (200, 'Applied', '2026-11-02', 1))
        self.assertEqual(body['events'][-1], dict(at=APPLIED.isoformat(), type='applied', note='Referral'))
        self.assertEqual(pipeline.get('/followups', after(4))[0]['due'], [])
        row, = pipeline.get('/followups', after(5))[0]['due']
        self.assertEqual((row['lead']['company'], row['reminder'], row['due']), ('Northwind Robotics', 1, '2026-11-07'))
        history, _ = pipeline.get('/leads/gh-northwind-101/events', after(5))
        self.assertEqual([event['type'] for event in history['events']], ['saved', 'applied'])
        self.assertEqual(history['reminder'], dict(reminder=1, due='2026-11-07', applied='2026-11-02', snoozedUntil=None))
        self.assertEqual((history['stage'], history['appliedAt']), ('Applied', '2026-11-02'))
        self.assertEqual(pipeline.post('/leads/gh-northwind-101/followup', dict(action='snooze'), after(5))[1], 200)
        self.assertEqual(pipeline.get('/followups', after(6))[0]['due'], [])
        pipeline.post('/leads/gh-northwind-101/event', dict(type='follow_up_sent'), after(7))
        self.assertEqual(pipeline.get('/followups', after(11))[0]['due'], [])
        self.assertEqual(pipeline.get('/followups', after(12))[0]['due'][0]['reminder'], 2)
        pipeline.post('/leads/gh-northwind-101/event', dict(type='recruiter_reply'), after(12))
        result = pipeline.get('/followups', after(30))[0]
        self.assertEqual(result['upcoming'], [])
        self.assertEqual([(row['kind'], row['lead']['id'], row['due']) for row in result['due']], [('planned', '1-2-3-4', '2026-11-20')])
        result = pipeline.get('/pipeline/summary', after(30))[0]
        self.assertEqual((result['stages']['Recruiter'], result['stages']['Applied'], result['applied'], result['replied']), (1, 1, 1, 1))

    def test_interview_rounds(self):
        pipeline.migrate()
        url = '/leads/gh-northwind-101/interview'
        round = dict(action='add', at='2026-11-09T11:00', kind='recruiter_screen', version=1)
        self.assertEqual(pipeline.post(url, round, after(7))[1], 409)
        body, status = pipeline.post(url, dict(round, version=0), after(7))
        self.assertEqual((status, body['version'], body['stage'], body['interviews'][0]['kind']), (200, 1, 'Interview', 'recruiter_screen'))
        before = pipeline.load()
        for item, code in [(dict(round, kind='lunch'), 422), (dict(action='edit', id='nope'), 409), ([], 422)]:
            self.assertEqual(pipeline.post(url, item, after(7))[1], code, item)
        self.assertEqual(pipeline.load(), before)
        self.assertEqual(pipeline.post('/leads/missing/interview', round, after(7))[1], 404)
        body, _ = pipeline.post(url, dict(action='delete', id=body['interviews'][0]['id']), after(7))
        self.assertEqual((body['interviews'], body['stage'], body['version']), ([], 'Saved', 2))

    def test_apply_keeps_a_multi_location_postings_alternates(self):
        job = dict(company='Initech', title='Agent Engineer', alternates=[dict(id='gh-2', url='https://example.com/2', location='Boston')])
        body, status = pipeline.post('/leads/gh-1/apply', dict(requestId='r1', job=job), APPLIED)
        self.assertEqual((status, body['stage'], body['alternates'][0]['id']), (200, 'Applied', 'gh-2'))
        self.assertRaises(ValueError, pipeline.validate, dict(id='x', alternates=[dict(url=['nested'])]))

    def test_undoing_an_apply_keeps_the_reminders_dismissed_before_it(self):
        job = dict(company='Initech', title='Agent Engineer')
        pipeline.post('/leads/gh-1/apply', dict(requestId='r1', job=job), APPLIED)
        body, _ = pipeline.post('/leads/gh-1/followup', dict(action='dismiss'), after(5))
        before = pipeline.history(body)['reminder']
        body, _ = pipeline.post('/leads/gh-1/apply', dict(requestId='r2'), after(6))
        body, status = pipeline.post('/leads/gh-1/undo', dict(requestId='r2', version=body['version']), after(6))
        self.assertEqual((status, before['reminder'], pipeline.history(body)['reminder']), (200, 2, before))

    def test_stale_version_is_refused(self):
        pipeline.migrate()
        before = pipeline.load()
        for url, body in [('/leads/1-2-3-4/event', dict(type='applied', version=2)),
                          ('/leads/gh-northwind-101/event', dict(type='note', version=1)),
                          ('/leads/1-2-3-4/followup', dict(action='dismiss', version=2))]:
            self.assertEqual(pipeline.post(url, body, APPLIED), (dict(error='changed elsewhere'), 409))
        self.assertEqual(pipeline.load(), before)
        body, status = pipeline.post('/leads/1-2-3-4/event', dict(type='applied', version=3), APPLIED)
        self.assertEqual((status, body['version']), (200, 4))
        self.assertEqual(pipeline.post('/leads/gh-northwind-101/event', dict(type='note', version=0), APPLIED)[1], 200)

    def test_planned_follow_up_routes(self):
        pipeline.migrate()
        today = datetime(2026, 11, 20, 18, tzinfo=timezone.utc)
        row, = pipeline.get('/followups', today)[0]['due']
        self.assertEqual((row['kind'], row['lead']['id'], row['daysOverdue']), ('planned', '1-2-3-4', 0))
        self.assertEqual(pipeline.post('/leads/1-2-3-4/followup', dict(action='snooze', kind='planned', version=2), today)[1], 409)
        body, status = pipeline.post('/leads/1-2-3-4/followup', dict(action='snooze', kind='planned', version=3), today)
        self.assertEqual((status, body['due'], body['version']), (200, '2026-11-23', 4))
        self.assertEqual(pipeline.get('/followups', today)[0]['due'], [])
        body, status = pipeline.post('/leads/1-2-3-4/followup', dict(action='done', kind='planned'), today + timedelta(days=3))
        self.assertEqual((status, 'due' in body, body['events'][-1]['type']), (200, False, 'follow_up_sent'))
        self.assertEqual(pipeline.get('/followups', today + timedelta(days=30))[0]['due'], [])
        self.assertEqual(pipeline.post('/leads/1-2-3-4/followup', dict(action='done', kind='planned'), today)[1], 409)
        self.assertEqual(pipeline.post('/leads/gh-northwind-101/followup', dict(action='snooze', kind='planned'), today)[1], 409)
        for body in (dict(action='dismiss', kind='planned'), dict(action='done'), dict(action='snooze', kind='later'),
                     dict(action='later', kind='planned', version=99)):
            self.assertEqual(pipeline.post('/leads/gh-northwind-101/followup', body, today)[1], 422, body)

    def test_rejects_bad_input(self):
        before = pipeline.load()
        for url, body, status in [
            ('/leads/missing/event', dict(type='applied'), 404),
            ('/leads/1-2-3-4/event', dict(type='hired'), 422),
            ('/leads/1-2-3-4/event', dict(type='applied', at='yesterday'), 422),
            ('/leads/1-2-3-4/event', dict(type='applied', at='2027-01-01'), 422),
            ('/leads/1-2-3-4/event', dict(type='note', note=5), 422),
            ('/leads/1-2-3-4/event', [], 422),
            ('/leads/1-2-3-4/followup', dict(action='snooze'), 409),
        ]:
            self.assertEqual(pipeline.post(url, body, APPLIED)[1], status, (url, body))
        self.assertEqual(pipeline.load(), before)
        self.assertIn('note', pipeline.post('/leads/1-2-3-4/event', dict(type='note', note='x' * (pipeline.config['note_limit'] + 1)), APPLIED)[0]['error'])
        self.assertIn('type', pipeline.post('/leads/1-2-3-4/event', dict(note='x'), APPLIED)[0]['error'])
        self.assertIn('at ', pipeline.post('/leads/1-2-3-4/event', dict(type='note', at='0001-01-01T00:00:00+14:00'), APPLIED)[0]['error'])
        self.assertEqual(pipeline.get('/leads/missing/events')[1], 404)
        self.assertIsNone(pipeline.get('/leads'))
        self.assertFalse(pipeline.posts('/leads/1-2-3-4/events'))
        self.assertFalse(pipeline.posts('/leads'))


class Http(Store):
    def setUp(self):
        super().setUp()
        pipeline.migrate()
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, url, body=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port)
        connection.request(method, url, None if body is None else json.dumps(body), {
            'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'})
        response = connection.getresponse()
        content = response.read()
        connection.close()
        return response.status, json.loads(content) if response.status == 200 else None

    def test_legacy_edit_and_event_routes(self):
        status, applied = self.call('POST', '/leads/1-2-3-4/event', dict(type='applied', at='2026-11-02'))
        self.assertEqual((status, applied['appliedAt'], applied['version']), (200, '2026-11-02', 4))
        stale = dict(LEGACY[1], notes='Stale tab', score=91, factors=[], sponsor=None)
        self.assertEqual(self.call('POST', '/leads', stale)[0], 409)
        edit = dict(applied, notes='Sent the application', events=[], appliedAt=None, score=91, factors=[], sponsor=None)
        self.assertEqual(self.call('POST', '/leads', edit)[0], 204)
        saved = pipeline.load()[1]
        self.assertEqual((saved['notes'], saved['stage'], saved['appliedAt'], saved['version']),
                         ('Sent the application', 'Applied', '2026-11-02', 5))
        self.assertEqual([event['type'] for event in saved['events']], ['saved', 'applied'])
        self.assertFalse({'score', 'factors', 'sponsor'} & set(saved))
        self.assertEqual(self.call('POST', '/leads', dict(saved, stage='Interview'))[0], 204)
        self.assertEqual(self.call('GET', '/leads/1-2-3-4/events')[1]['events'][-1]['type'], 'interview')
        self.assertEqual(self.call('POST', '/leads', dict(id='9-9', company='Hooli', title='Engineer', stage='Saved'))[0], 204)
        self.assertEqual([event['type'] for event in pipeline.load()[0]['events']], ['saved'])
        status, summary = self.call('GET', '/pipeline/summary')
        self.assertEqual((status, summary['stages']['Interview'], summary['total']), (200, 1, 3))
        self.assertEqual(self.call('GET', '/followups')[0], 200)
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/event', dict(type='hired'))[0], 422)
        self.assertEqual(self.call('POST', '/leads/missing/followup', dict(action='dismiss'))[0], 404)

    def test_lead_edits_keep_the_interview_log(self):
        status, lead = self.call('POST', '/leads/1-2-3-4/interview', dict(action='add', at='2026-11-09T11:00', kind='onsite'))
        self.assertEqual(status, 200)
        self.assertEqual(self.call('POST', '/leads', dict(lead, notes='After the onsite', interviews=[]))[0], 204)
        saved = pipeline.load()[1]
        self.assertEqual((saved['notes'], saved['interviews']), ('After the onsite', lead['interviews']))

    def test_drawer_edit_keeps_every_other_field(self):
        before = pipeline.load()[1]
        edit = dict(id='1-2-3-4', version=before['version'], title='Staff Agent Engineer', url='https://example.com/globex/8',
                    location='Boston, MA', pay='$250k', visa='Transfers H-1B', source='Referral', next='Send the deck',
                    draft='Hello again', due='')
        self.assertEqual(self.call('POST', '/leads', edit)[0], 204)
        saved = pipeline.load()[1]
        expected = {key: value for key, value in edit.items() if key != 'due'} | dict(version=before['version'] + 1)
        self.assertEqual({key: saved[key] for key in expected}, expected)
        self.assertNotIn('due', saved)
        self.assertEqual({key: saved[key] for key in before if key not in edit}, {key: before[key] for key in before if key not in edit})
        self.assertEqual(self.call('POST', '/leads', dict(edit, due='2026-12-01'))[0], 409)
        self.assertEqual(self.call('POST', '/leads', dict(id='1-2-3-4', version=saved['version'], due='2026-12-01'))[0], 204)
        self.assertEqual(pipeline.load()[1]['due'], '2026-12-01')
        self.assertEqual(self.call('POST', '/leads', dict(id='1-2-3-4', version=saved['version'] + 1, due='next week'))[0], 422)
        self.assertEqual(pipeline.load()[1]['due'], '2026-12-01')

    def test_reverting_a_mistaken_applied_in_the_legacy_dialog(self):
        self.assertEqual(self.call('POST', '/leads', dict(LEGACY[0], stage='Applied'))[0], 204)
        mistaken = pipeline.load()[0]
        self.assertEqual((mistaken['stage'], 'appliedAt' in mistaken), ('Applied', True))
        self.assertEqual(self.call('POST', '/leads', dict(mistaken, stage='Saved'))[0], 204)
        history = self.call('GET', '/leads/gh-northwind-101/events')[1]
        self.assertEqual((history['stage'], history['appliedAt'], history['reminder']), ('Saved', None, None))
        self.assertNotIn('appliedAt', pipeline.load()[0])
        summary = self.call('GET', '/pipeline/summary')[1]
        self.assertEqual((summary['applied'], summary['week']['applied'], summary['stages']['Applied']), (0, 0, 0))

    def test_unreadable_leads_file_keeps_the_server_up(self):
        Path('jobbasaur.db').unlink()
        db.ready.clear()
        Path('leads.json').write_text('')
        self.assertEqual(self.call('GET', '/followups')[0], 500)
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/event', dict(type='applied'))[0], 500)
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/event', dict(type='applied', at='0001-01-01T00:00:00+14:00'))[0], 500)
        Path('leads.json').write_text(json.dumps(LEGACY))
        self.assertEqual(self.call('POST', '/leads/1-2-3-4/event', dict(type='applied', at='0001-01-01T00:00:00+14:00'))[0], 422)
        self.assertEqual(self.call('GET', '/followups')[0], 200)


if __name__ == '__main__':
    unittest.main()
