import csv
import io
import unittest
from datetime import datetime, timezone

import fixtures
import metrics

NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)


def lead(id, events, source='jobs.example.com', company='Acme'):
    return dict(id=id, company=company, title='Software Engineer', url=f'https://example.com/jobs/{id}', source=source,
                events=[dict(at=at, type=kind, note='') for at, kind in events])


def setUpModule():
    unittest.enterModuleContext(fixtures.workdir())


class Summary(unittest.TestCase):
    def test_stage_counts_and_weekly_applications(self):
        leads = [
            lead('a', [('2026-12-15', 'applied')]),
            lead('b', [('2026-11-17', 'applied')]),
            lead('c', [('2026-12-02', 'saved')]),
        ]
        found = metrics.summary(leads, NOW)
        self.assertEqual(found['stages']['Applied'], 2)
        self.assertEqual(found['stages']['Saved'], 1)
        self.assertEqual([week['applied'] for week in found['weekly']], [0, 0, 0, 1, 0, 0, 0, 1])

    def test_reached_counts_every_stage_a_role_passed_through(self):
        leads = [
            lead('a', [('2026-11-03', 'saved'), ('2026-11-05', 'applied'), ('2026-11-10', 'interview')]),
            lead('b', [('2026-11-03', 'saved'), ('2026-11-05', 'applied'), ('2026-11-12', 'rejected')]),
            lead('c', [('2026-12-01', 'inbound')]),
            lead('d', [('2026-12-01', 'saved')]),
        ]
        found = metrics.summary(leads, NOW)
        self.assertEqual(found['stages']['Applied'], 0)
        self.assertEqual(found['reached'], dict(Saved=3, Recruiter=1, Applied=2, Interview=1, Offer=0, Closed=1))

    def test_an_inbound_message_on_the_day_you_apply_is_not_a_reply(self):
        found = metrics.summary([lead('a', [('2026-12-01', 'inbound'), ('2026-12-01', 'applied')])], NOW)
        self.assertEqual((found['applied'], found['responses']), (1, 0))

    def test_response_rate_and_median_days_to_first_reply(self):
        leads = [
            lead('a', [('2026-11-30', 'applied'), ('2026-12-03', 'recruiter_reply')]),
            lead('b', [('2026-12-01', 'applied'), ('2026-12-09', 'interview')]),
            lead('c', [('2026-12-02', 'applied')]),
            lead('d', [('2026-11-30', 'recruiter_reply'), ('2026-12-03', 'applied')]),
            lead('e', [('2026-12-03', 'saved')]),
        ]
        found = metrics.summary(leads, NOW)
        self.assertEqual((found['applied'], found['responses'], found['rate']), (4, 2, 0.5))
        self.assertEqual(found['medianDaysToReply'], 5.5)

    def test_sources_split_counts_and_rates(self):
        leads = [
            lead('a', [('2026-12-01', 'applied'), ('2026-12-03', 'recruiter_reply')], source='capture'),
            lead('b', [('2026-12-01', 'applied')], source='capture'),
            lead('c', [('2026-12-01', 'applied')], source='recruiter message'),
            lead('d', [('2026-12-01', 'applied')], source=''),
        ]
        by_source = {row['source']: row for row in metrics.summary(leads, NOW)['sources']}
        self.assertEqual(by_source['capture'], dict(source='capture', applied=2, responses=1, rate=0.5))
        self.assertEqual(by_source['recruiter message'], dict(source='recruiter message', applied=1, responses=0, rate=0.0))
        self.assertEqual(by_source['Unknown']['applied'], 1)

    def test_ghosted_after_twenty_one_quiet_days(self):
        leads = [
            lead('silent', [('2026-11-20', 'applied')]),
            lead('followed', [('2026-11-20', 'applied'), ('2026-12-12', 'follow_up_sent')]),
            lead('recent', [('2026-12-01', 'applied')]),
            lead('rejected', [('2026-11-20', 'applied'), ('2026-11-25', 'rejected')]),
            lead('old follow-up', [('2026-11-20', 'applied'), ('2026-12-08', 'follow_up_sent')]),
            lead('boundary', [('2026-11-25', 'applied')]),
        ]
        found = metrics.summary(leads, NOW)
        self.assertEqual([(row['id'], row['days']) for row in found['ghosted']], [('silent', 26), ('old follow-up', 26)])

    def test_interview_reached_and_marked_ghosted(self):
        round = dict(id='r', at='2026-12-20T10:00', kind='technical', interviewers=[], notes='', outcome='pending')
        leads = [
            lead('screened', [('2026-12-01', 'applied'), ('2026-12-05', 'interview'), ('2026-12-09', 'rejected')]),
            dict(lead('scheduled', [('2026-12-02', 'applied')]), interviews=[round, dict(round, id='s')]),
            lead('inbound', [('2026-12-02', 'recruiter_reply'), ('2026-12-03', 'interview')]),
            lead('quiet', [('2026-11-01', 'applied'), ('2026-12-01', 'ghosted')]),
            lead('waiting', [('2026-12-03', 'applied')]),
        ]
        found = metrics.summary(leads, NOW)
        self.assertEqual(found['interviews'], dict(reached=3, rounds=2, applied=2, rate=0.5))
        self.assertEqual((found['markedGhosted'], found['stages']['Closed'], found['ghosted']), (1, 2, []))

    def test_an_offer_without_an_interview_is_not_an_interview(self):
        found = metrics.summary([lead('a', [('2026-12-01', 'applied'), ('2026-12-05', 'offer')]), lead('b', [('2026-12-01', 'saved'), ('2026-12-02', 'offer')])], NOW)
        self.assertEqual((found['interviews']['reached'], found['reached']['Interview'], found['reached']['Offer']), (0, 0, 2))
        self.assertEqual((found['applied'], found['responses']), (1, 1))

    def test_every_view_counts_the_same_applications_and_replies(self):
        leads = [
            lead('undated', [(None, 'applied'), ('2026-12-03', 'interview')]),
            lead('first', [('2026-12-02', 'recruiter_reply'), ('2026-12-05', 'applied')]),
            lead('offer', [('2026-12-01', 'applied'), ('2026-12-09', 'offer')]),
            lead('withdrawn', [('2026-12-01', 'applied'), ('2026-12-02', 'saved')]),
        ]
        found = metrics.summary(leads, NOW)
        recent = found['recent']
        self.assertEqual((found['applied'], found['reached']['Applied'], recent['applied'], sum(row['applied'] for row in found['sources'])), (3, 3, 3, 3))
        self.assertEqual((found['responses'], recent['interview'] + recent['replied']), (2, 2))

    def test_recent_follows_roles_added_in_the_last_thirty_days(self):
        leads = [
            lead('old', [('2026-10-01', 'saved'), ('2026-12-01', 'applied')]),
            lead('saved', [('2026-12-01', 'saved')]),
            lead('silent', [('2026-11-20', 'saved'), ('2026-11-21', 'applied')]),
            lead('answered', [('2026-12-03', 'applied'), ('2026-12-06', 'recruiter_reply')]),
            lead('interview', [('2026-12-02', 'applied'), ('2026-12-08', 'interview')]),
        ]
        found = metrics.summary(leads, NOW)['recent']
        self.assertEqual(found, dict(days=30, added=4, applied=3, interview=1, replied=1, silent=1))

    def test_empty_leads(self):
        found = metrics.summary([], NOW)
        self.assertEqual((found['applied'], found['rate'], found['medianDaysToReply'], found['ghosted']), (0, None, None, []))


class Exports(unittest.TestCase):
    def test_applications_csv_one_row_per_lead(self):
        leads = [
            lead('a', [('2026-11-20', 'saved'), ('2026-12-01', 'applied'), ('2026-12-03', 'recruiter_reply')]),
            lead('b', [('2026-12-03', 'saved')]),
        ]
        rows = list(csv.reader(io.StringIO(metrics.applications_csv(leads, NOW))))
        self.assertEqual(rows[0], ['company', 'title', 'url', 'stage', 'source', 'saved', 'applied', 'last event', 'last event date',
                                   'days since applied'])
        self.assertEqual(rows[1], ['Acme', 'Software Engineer', 'https://example.com/jobs/a', 'Applied', 'jobs.example.com',
                                   '2026-11-20', '2026-12-01', 'recruiter_reply', '2026-12-03', '15'])
        self.assertEqual(rows[2][5:], ['2026-12-03', '', 'saved', '2026-12-03', ''])
        self.assertEqual(len(rows), 3)

    def test_contacts_csv(self):
        companies = [dict(name='Acme', contacts=[dict(name='Ada Lovelace', relationship='colleague', status='asked', contactedOn='2026-12-02')])]
        rows = list(csv.reader(io.StringIO(metrics.contacts_csv(companies))))
        self.assertEqual(rows, [['company', 'name', 'relationship', 'status', 'last contacted'],
                                ['Acme', 'Ada Lovelace', 'colleague', 'asked', '2026-12-02']])


if __name__ == '__main__':
    unittest.main()
