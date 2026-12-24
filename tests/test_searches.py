import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import demo
import discover
import fixtures
import score
import searches
import test_integrity
import test_server_cache

NOW = datetime.now(timezone.utc)
ago = lambda hours: (NOW - timedelta(hours=hours)).isoformat()


class Searches(test_integrity.Http):
    def send(self, item, key=None):
        return self.call('POST', '/searches' + (f'/{key}' if key else ''), item)

    def add(self, name='Remote data', **changes):
        status, rows = self.send(dict(dict(name=name, filters=dict(q='data', market='Remote', pay=180), seen=ago(5)), **changes))
        self.assertEqual(status, 200, rows)
        return rows[-1]

    def test_saved_renamed_looked_at_and_edited(self):
        self.assertEqual(self.call('GET', '/searches'), (200, []))
        one = self.add('  Remote   data ')
        self.assertEqual((one['name'], one['filters']), ('Remote data', dict(q='data', market='Remote', pay=180)))
        self.assertEqual(self.send(dict(name='Data'), one['id'])[1], [dict(one, name='Data')])
        self.assertEqual(self.send(dict(seen=ago(2)), one['id'])[1][0]['seen'], ago(2))
        self.assertEqual(self.send(dict(seen=ago(4)), one['id'])[1][0]['seen'], ago(2))
        self.assertEqual(self.send(dict(seen=None), one['id'])[1][0]['seen'], ago(2))
        edited = dict(filters=dict(family='Search'), seen=ago(1))
        self.assertEqual(self.send(edited, one['id'])[1], [dict(one, name='Data', **edited)])
        self.assertEqual(self.call('GET', '/searches')[1], [dict(one, name='Data', **edited)])

    def test_a_deleted_search_comes_back_whole_and_in_its_place(self):
        first, second = self.add('First'), self.add('Second', seen=None)
        self.assertEqual(self.send(dict(deleted=True), first['id']), (200, [second]))
        self.assertEqual(self.send(dict(seen=ago(1)), first['id'])[0], 404)
        self.assertEqual(self.send(first), (200, [first, second]))
        self.assertEqual(self.send(first)[0], 422)

    def test_names_are_unique_and_the_number_is_bounded(self):
        first = self.add('Search 0')
        for n in range(1, searches.config['most']):
            self.add(f'Search {n}')
        status, body = self.send(dict(name='One more', filters=dict(q='x'), seen=None))
        self.assertEqual((status, json.loads(body)['error']), (422, 'full'))
        self.assertEqual(json.loads(self.send(dict(name='SEARCH 1'), first['id'])[1])['error'], 'name')
        self.assertEqual(self.send(dict(name='SEARCH 0'), first['id'])[0], 200)

    def test_anything_else_is_refused(self):
        key, good = self.add()['id'], dict(name='Other', filters=dict(q='x'), seen=ago(1))
        for change in (dict(name=''), dict(name=' '), dict(name=5), dict(name='x' * 61), dict(filters={}), dict(filters=dict(sort='age')), dict(filters=[]),
                       dict(filters=dict(q='x' * 201)), dict(filters=dict(q='')), dict(filters=dict(pay=True)), dict(filters=dict(pay=0)), dict(filters=dict(pay='180')),
                       dict(filters=dict(tier='best')), dict(filters=dict(tier=[])), dict(filters=dict(view='passed')), dict(filters=dict(other='x')),
                       dict(filters=dict(research=True)), dict(seen='soon'), dict(seen='2026-12-01'), dict(seen=5), dict(seen=ago(-2)), dict(extra=1), dict(id='x'), dict(id=5), dict(deleted=True)):
            with self.subTest(change=change):
                self.assertEqual(self.send({**good, **change})[0], 422)
        for item in (dict(filters=dict(q='x')), dict(id='0' * 16), dict(seen=ago(-2)), dict(deleted=1)):
            with self.subTest(item=item):
                self.assertEqual(self.send(item, key)[0], 422)
        self.assertEqual(self.send(dict(name='x', filters=dict(q='x')))[0], 422)
        self.assertEqual(self.send(dict(name='x'), '0' * 16)[0], 404)
        self.assertEqual(len(searches.load()), 1)

    def test_the_demo_keeps_its_examples(self):
        with mock.patch.object(demo, 'mode', '1'):
            self.assertEqual(self.send(dict(name='x', filters=dict(q='x'), seen=None))[0], 403)
        for n, (name, _, filters) in enumerate(demo.saved):
            self.assertEqual((searches.named(name), searches.filtered(filters)), (name, filters))


class Pay(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())

    def test_the_top_of_a_posted_range_is_on_every_row(self):
        with mock.patch.object(score, 'score', return_value=(50, [])):
            rows = score.rate([dict(pay=pay) for pay in ('$180K - $210K', '$150,000 – $192,500', '£180K - £200K', '$120 / hour', 'See posting')])
        self.assertEqual([row['payTop'] for row in rows], [210_000, 192_500, None, None, None])
