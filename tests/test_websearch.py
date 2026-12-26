import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import db
import discover
import fixtures
import llm
import outbound
import test_server_cache
import websearch

TODAY = date(2026, 3, 20)
NEW = datetime.now(timezone.utc).date().isoformat()


def claim(n=1, **fields):
    return dict(dict(company='Initech', title='Senior AI Engineer, Agents', location='Austin', url=f'https://careers.initech.example/{n}', posted='', pay='', why='Fits.'), **fields)


def page(title='Senior AI Engineer, Agents', text='Build LLM agents in Python.', **item):
    linked = dict({'@type': 'JobPosting', 'title': title, 'description': f'<p>{text}</p>', 'hiringOrganization': dict(name='Initech Inc'), 'datePosted': '2026-03-18'}, **item)
    return f'<html><script type="application/ld+json">{json.dumps({"@graph": [linked]})}</script><body>Apply</body></html>'


class WebSearch(test_server_cache.Cache):
    def setUp(self):
        super().setUp()
        self.pages = {}
        self.enterContext(mock.patch.object(outbound, 'get', self.answer))

    def answer(self, url, **options):
        found = self.pages.get(url, (404, ''))
        if isinstance(found, Exception):
            raise found
        return outbound.Response(found[0], url, {}, found[1].encode())

    def one(self, body, status=200, **fields):
        asked = claim(**fields)
        self.pages[asked['url']] = (status, body)
        return websearch.verified(asked, TODAY)

    def search(self, *answers):
        with mock.patch.object(llm, 'ask', side_effect=[dict(data=dict(jobs=list(found))) if isinstance(found, (list, tuple)) else found for found in answers]) as ask:
            websearch.run()
        return ask

    def listed(self):
        return json.loads(Path('websearch.json').read_text())['jobs']

    def test_the_page_says_what_the_job_is(self):
        found = self.one(page(jobLocationType='TELECOMMUTE', applicantLocationRequirements=dict(name='Canada'),
                              jobLocation=dict(address=dict(addressLocality='Austin', addressRegion='TX'))), title='AI Engineer, Agents', location='Anywhere')
        self.assertEqual((found['company'], found['title'], found['location'], found['posted'], found['description']),
                         ('Initech Inc', 'Senior AI Engineer, Agents', 'Remote (Canada) · Austin, TX', '2026-03-18', 'Build LLM agents in Python.'))

    def test_closed_wrong_or_foreign_pages_are_dropped(self):
        self.assertIsNone(self.one(page(validThrough='2026-03-19')))
        self.assertIsNone(self.one(page(title='Pastry Chef')))
        self.assertIsNone(self.one('<h1>Senior AI Engineer, Agents at Initech</h1> This job is no longer available.'))
        self.assertIsNone(self.one('<h1>Careers at Initech</h1>'))
        self.assertIsNone(self.one('', 404))
        self.assertIsNone(self.one(page(datePosted='2025-04-20')))
        self.assertIsNone(self.one('<h1>Senior AI Engineer, Agents</h1><p>Initech builds agents.</p>', posted='2025-04-20'))
        for url in ('https://www.linkedin.com/jobs/view/1', 'javascript:alert(1)', 'https://user@initech.example/1'):
            self.assertIsNone(websearch.verified(claim(url=url), TODAY))
        with self.assertRaises(OSError):
            self.one('', 403)
        self.assertEqual(self.one('<h1>Senior AI Engineer, Agents</h1><p>Initech builds agents.</p>')['location'], 'Austin')

    def test_a_run_lists_checked_jobs_in_find_and_drops_them_once_closed(self):
        self.pages = {claim(n)['url']: (200, page(title=f'Senior AI Engineer, Agents {n}', datePosted=NEW)) for n in (1, 2)}
        ask = self.search([claim(1, title='Senior AI Engineer, Agents 1'), claim(3)], [claim(1, title='Senior AI Engineer, Agents 1')], [claim(2, title='Senior AI Engineer, Agents 2')])
        self.assertTrue(all(call.kwargs['search'] for call in ask.call_args_list))
        self.assertEqual({job['url'] for job in self.listed()}, {claim(1)['url'], claim(2)['url']})
        self.assertEqual((db.document('websearch')['named'], db.document('websearch')['new'], db.document('websearch')['listed']), (4, 2, 2))
        self.assertEqual({row['url'] for row in self.get('/feed')['jobs'] if row.get('research')}, {claim(1)['url'], claim(2)['url']})
        self.pages = {claim(1)['url']: (410, ''), claim(2)['url']: ConnectionError('down')}
        self.search([], [], [])
        self.assertEqual([job['url'] for job in self.listed()], [claim(2)['url']])
        old = self.listed()
        old[0]['seen'] = (datetime.now(timezone.utc).date() - timedelta(days=30)).isoformat()
        self.write('websearch.json', dict(sources=[], jobs=old))
        self.search([], [], [])
        self.assertEqual(self.listed(), [])

    def test_a_job_a_board_lists_or_a_rule_leaves_out_is_not_new(self):
        now = datetime.now(timezone.utc).isoformat()
        board = dict(id='gh-initech-1', company='Initech Inc', title='Senior AI Engineer, Agents 1', url=claim(1)['url'], location='Austin', cities=[], tags=[],
                     description='Agents.', posted=NEW, updated=NEW, visa='Unknown', visaText='', pay='', source='Greenhouse')
        discover.save(dict(jobs=[board], excluded=[], checked=now, sources=[]))
        self.pages = {claim(n)['url']: (200, page(title=f'Senior AI Engineer, Agents {n}', datePosted=NEW, text=text))
                      for n, text in ((1, 'Agents.'), (2, 'Agents.'), (3, 'Applicants must be a U.S. citizen with an active security clearance.'))}
        db.put_document('preferences', dict(immigration=dict(status='h1b_transfer')))
        self.search([claim(n, title=f'Senior AI Engineer, Agents {n}') for n in (1, 2, 3)], [], [])
        self.assertEqual({name: db.document('websearch')[name] for name in ('named', 'new', 'known', 'leftOut', 'listed')},
                         dict(named=3, new=1, known=1, leftOut=1, listed=3))

    def test_an_unavailable_provider_keeps_what_was_found_and_says_why(self):
        self.pages = {claim(1)['url']: (200, page(datePosted=NEW))}
        self.search([claim(1)], llm.Unavailable('Claude API: Daily limit reached.'))
        self.assertEqual((len(self.listed()), db.document('websearch')['error']), (1, 'Claude API: Daily limit reached.'))

    def test_the_prompt_names_no_one(self):
        with fixtures.profile(name='Ada Example'):
            self.assertNotIn('Ada', websearch.wanted())

    def test_it_runs_only_when_on_allowed_and_due(self):
        with mock.patch.object(websearch, 'run') as run, mock.patch.object(websearch, 'Thread', lambda target, **_: mock.Mock(start=target)):
            self.assertFalse(websearch.start())
            llm.update(dict(webSearch=True))
            self.assertFalse(websearch.start())
            llm.update(dict(allowed=dict(anthropic=True), keys=dict(anthropic='sk-ant-fake-0123456789abcdef')))
            self.assertTrue(websearch.start(due=True))
            db.put_document('websearch', dict(at=datetime.now(timezone.utc).isoformat()))
            self.assertFalse(websearch.start(due=True))
            self.assertTrue(websearch.start())
        self.assertEqual(run.call_count, 2)
        self.assertFalse(websearch.running.locked())
        with self.assertRaises(ValueError):
            llm.update(dict(webSearch='yes'))


if __name__ == '__main__':
    unittest.main()
