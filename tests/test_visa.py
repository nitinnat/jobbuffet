import json
import unittest
from datetime import date, datetime, timedelta, timezone
from http.server import HTTPServer
from threading import Thread

import db
import fixtures
import server
import test_pipeline
import visa


def setUpModule():
    unittest.enterModuleContext(fixtures.workdir())
    unittest.enterModuleContext(fixtures.profile())


NOW = datetime(2027, 1, 10, 18, 0, tzinfo=timezone.utc)


def approved(days_ago, **more):
    return visa.facts(dict(i140ApprovedOn=(date(2027, 1, 10) - timedelta(days=days_ago)).isoformat(), **more), NOW)


class Protection(unittest.TestCase):
    def test_counts_from_the_approval_date(self):
        for days, remaining, protected in [(0, 180, False), (7, 173, False), (179, 1, False), (180, 0, True), (400, 0, True)]:
            found = approved(days)['protection']
            self.assertEqual((found['day'], found['of'], found['remaining'], found['protected']), (days, 180, remaining, protected))

    def test_day_180_date_across_a_year_boundary(self):
        found = approved(7)
        self.assertEqual((found['approvedOn'], found['protection']['date']), ('2027-01-03', '2027-07-02'))
        self.assertEqual(approved(179)['protection']['date'], '2027-01-11')
        self.assertEqual(visa.facts(dict(i140ApprovedOn='2026-12-31'), NOW)['protection']['day'], 10)

    def test_today_is_the_local_calendar_day(self):
        late = datetime(2027, 1, 11, 3, 0, tzinfo=timezone.utc)
        self.assertEqual(visa.facts(dict(i140ApprovedOn='2027-01-03'), late)['protection']['day'], 7)

    def test_nothing_configured(self):
        found = visa.facts({}, NOW)
        self.assertEqual((found['today'], found['approvedOn'], found['protection'], found['grace']), ('2027-01-10', None, None, None))
        self.assertIsNone(visa.facts(dict(i140ApprovedOn='soon', lastDayEmployed=7), NOW)['protection'])


class Grace(unittest.TestCase):
    def test_absent_without_a_last_day(self):
        self.assertIsNone(approved(7)['grace'])

    def test_counts_from_the_last_day_employed(self):
        cases = [('2027-01-20', 0, 60, 'upcoming'), ('2027-01-10', 0, 60, 'upcoming'), ('2026-12-29', 12, 48, 'running'),
                 ('2026-11-11', 60, 0, 'running'), ('2026-11-10', 60, 0, 'over')]
        for last, day, remaining, state in cases:
            found = approved(7, lastDayEmployed=last)['grace']
            self.assertEqual((found['day'], found['remaining'], found['state'], found['of']), (day, remaining, state, 60), last)
        self.assertEqual(approved(7, lastDayEmployed='2026-12-29')['grace']['ends'], '2027-02-27')


class Validation(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(visa.clean(dict(i140ApprovedOn='2027-01-10', lastDayEmployed='', other='kept'), NOW),
                         dict(i140ApprovedOn='2027-01-10', lastDayEmployed=None, other='kept'))
        self.assertEqual(visa.clean(dict(lastDayEmployed='2027-03-01'), NOW), dict(lastDayEmployed='2027-03-01'))
        for bad in [dict(i140ApprovedOn='2027-01-11'), dict(i140ApprovedOn='01/03/2027'), dict(i140ApprovedOn=20270103),
                    dict(lastDayEmployed='2027-02-30'), dict(lastDayEmployed='0001-01-01')]:
            with self.assertRaises(ValueError, msg=bad):
                visa.clean(bad, NOW)


class Routes(test_pipeline.Store):
    call = test_pipeline.Http.call

    def setUp(self):
        super().setUp()
        self.server = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def test_dates_round_trip_through_preferences(self):
        self.assertEqual(self.call('GET', '/visa'), (200, visa.get() | dict(version=0)))
        self.assertIsNone(self.call('GET', '/visa')[1]['protection'])
        day = (datetime.now(timezone.utc) - timedelta(days=30)).date().isoformat()
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, i140ApprovedOn=day, goal=4))[0], 204)
        status, found = self.call('GET', '/visa')
        self.assertEqual((status, found['approvedOn'], found['version'], found['grace']), (200, day, 1, None))
        self.assertIn(found['protection']['day'], (29, 30))
        self.assertEqual(self.call('POST', '/preferences', dict(version=0, i140ApprovedOn=None))[0], 409)
        self.assertEqual(self.call('POST', '/preferences', dict(version=1, i140ApprovedOn='tomorrow'))[0], 422)
        self.assertEqual(self.call('POST', '/preferences', dict(version=1, lastDayEmployed=day))[0], 204)
        self.assertEqual(self.call('GET', '/visa')[1]['grace']['ends'], (date.fromisoformat(day) + timedelta(days=60)).isoformat())
        self.assertEqual(self.call('POST', '/preferences', dict(version=2, i140ApprovedOn='', lastDayEmployed=''))[0], 204)
        found = self.call('GET', '/visa')[1]
        self.assertEqual((found['protection'], found['grace']), (None, None))
        self.assertEqual(db.document('preferences'), dict(version=3, i140ApprovedOn=None, lastDayEmployed=None, goal=4))


if __name__ == '__main__':
    unittest.main()
