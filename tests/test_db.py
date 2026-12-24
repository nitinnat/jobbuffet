import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier, Thread
from unittest import mock

import backup
import db
import discover
import fixtures
import importer
import pipeline
import resume
import server

LEAD = dict(id='gh-1', company='Initech', title='Engineer', stage='Applied', version=3, descriptionCut=False, tags=['ai'], custom=7,
            events=[dict(at='2026-11-02', type='applied', note='', request='r1')], interviews=[],
            sent=[dict(file='abc', fileName='R.pdf', version=2, target='genai', targetName='AI', length='short', request='r1', posting={})])


class Folder(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, name, value):
        Path(name).parent.mkdir(parents=True, exist_ok=True)
        Path(name).write_text(json.dumps(value))

    def count(self, table):
        return db.connect().execute(f'SELECT count(*) FROM {table}').fetchone()[0]


class Transactions(Folder):
    def test_a_caught_nested_error_undoes_only_its_own_writes(self):
        with db.transaction():
            db.put_document('outer', 1)
            with self.assertRaises(ValueError), db.transaction():
                db.put_document('inner', 1)
                raise ValueError
            with db.transaction():
                db.put_document('second', 1)
        self.assertEqual([db.document(name) for name in ('outer', 'inner', 'second')], [1, None, 1])

    def test_an_outer_error_undoes_the_nested_writes(self):
        with self.assertRaises(ValueError), db.transaction():
            with db.transaction():
                db.put_document('inner', 1)
            raise ValueError
        self.assertIsNone(db.document('inner'))
        self.assertFalse(db.connect().in_transaction)

    def test_parallel_read_and_write_transactions_lose_nothing(self):
        db.put_document('n', 0)
        together = Barrier(8)

        def add():
            together.wait()
            for _ in range(25):
                with db.transaction():
                    db.put_document('n', db.document('n') + 1)
        threads = [Thread(target=add) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(db.document('n'), 200)

    def test_a_read_sees_one_moment_and_refuses_to_write(self):
        pipeline.save([LEAD])
        with db.reading():
            with self.assertRaises(RuntimeError), db.transaction():
                pass
        self.assertEqual(pipeline.load(), [LEAD])

    def test_foreign_keys_hold_and_the_file_is_private(self):
        with self.assertRaises(sqlite3.IntegrityError), db.transaction():
            db.put('lead_events', dict(type='note'), _lead='missing', _order=0)
        self.assertEqual(os.stat('jobbasaur.db').st_mode & 0o777, 0o600)

    def test_each_directory_has_its_own_database(self):
        pipeline.save([LEAD])
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertEqual(pipeline.load(), [])
        os.chdir('/')


class Rows(Folder):
    def test_every_value_comes_back_as_it_was(self):
        for value in (dict(at='x', level=0.0), dict(at=None), dict(at=5, level=1), dict(level='high', stance=None), dict(stance=dict(a=[1.0, 'é'])),
                      dict(_order=4, _extra=1, At='x', rowid=9), dict(level=2 ** 70), {}):
            with db.transaction():
                db.put('cascade_reads', value, _id='k')
            found = db.keyed('cascade_reads')['k']
            self.assertEqual(json.dumps(found, sort_keys=True), json.dumps(value, sort_keys=True))

    def test_saving_leads_writes_only_what_changed(self):
        other = dict(id='gh-2', events=[], interviews=[])
        pipeline.save([LEAD])
        before = importer.stamp('leads')
        pipeline.save([LEAD])
        self.assertEqual(importer.stamp('leads'), before)
        pipeline.save([other, LEAD])
        self.assertEqual(pipeline.load(), [other, LEAD])
        self.assertEqual(dict(importer.stamp('leads')) | dict(leads=0), dict(before) | dict(leads=0))
        pipeline.save([other])
        self.assertEqual((pipeline.load(), self.count('lead_events'), self.count('lead_resumes')), ([other], 0, 0))

    def test_an_event_can_name_the_resume_pdf_it_sent(self):
        with db.transaction() as connection:
            connection.execute("INSERT INTO pdfs VALUES ('abc.pdf', 'f00')")
            lead = dict(LEAD, events=[dict(LEAD['events'][0], resumePdf='abc.pdf')])
            pipeline.save([lead])
        self.assertEqual(pipeline.load(), [lead])


class Migrations(Folder):
    def test_an_existing_database_is_copied_before_a_migration(self):
        pipeline.save([LEAD])
        added = Path('002_more.sql').absolute()
        added.write_text('CREATE TABLE more (_id TEXT PRIMARY KEY);\nALTER TABLE leads ADD COLUMN mood TEXT;\n')
        db.ready.clear()
        self.addCleanup(db.fields.clear)
        with mock.patch.object(db, 'migrations', [*db.migrations, added]):
            self.assertEqual((pipeline.load(), self.count('more')), ([LEAD], 0))
            copied, = Path('backups').glob(f'before-migration-{len(db.migrations)}-*.db')
            old = sqlite3.connect(copied)
            self.addCleanup(old.close)
            self.assertEqual((old.execute('PRAGMA user_version').fetchone(), old.execute('SELECT id FROM leads').fetchall()), ((len(db.migrations) - 1,), [('gh-1',)]))
        db.ready.clear()
        with self.assertRaisesRegex(RuntimeError, 'newer version'):
            pipeline.load()

    def test_a_failed_migration_leaves_the_database_as_it_was(self):
        pipeline.save([LEAD])
        added = Path('002_bad.sql').absolute()
        added.write_text('CREATE TABLE more (_id TEXT PRIMARY KEY);\nALTER TABLE missing ADD COLUMN mood TEXT;\n')
        db.ready.clear()
        with mock.patch.object(db, 'migrations', [*db.migrations, added]), self.assertRaises(sqlite3.OperationalError):
            pipeline.load()
        self.assertEqual(pipeline.load(), [LEAD])
        with self.assertRaises(sqlite3.OperationalError):
            self.count('more')

    def test_half_an_emoji_comes_back_as_it_was(self):
        row = dict(reason='broken \ud83d here', gaps=['fine', 'half \ud83e'], at='2026-12-01', model='é')
        with db.transaction():
            db.put('judgments', row, _id='a')
            db.put_document('profile', dict(name='x\ud83d'))
        self.assertEqual((db.keyed('judgments')['a'], db.document('profile')), (row, dict(name='x\ud83d')))


class Import(Folder):
    def test_leads_are_imported_once_and_the_file_is_left_alone(self):
        self.write('leads.json', [LEAD])
        content = Path('leads.json').read_bytes()
        self.assertEqual(pipeline.load(), [LEAD])
        pipeline.save([])
        db.ready.clear()
        self.assertEqual((pipeline.load(), Path('leads.json').read_bytes()), ([], content))

    def test_a_file_that_cannot_be_read_leaves_nothing_behind(self):
        self.write('leads.json', [LEAD])
        Path('judgments.json').write_text('{"a": ')
        with self.assertRaisesRegex(importer.Refused, 'judgments.json'):
            pipeline.load()
        opened = sqlite3.connect(db.file)
        self.addCleanup(opened.close)
        self.assertEqual([opened.execute(f'SELECT count(*) FROM {table}').fetchone() for table in ('imports', 'leads')], [(0,), (0,)])
        Path('judgments.json').unlink()
        self.write('leads.json', [LEAD, LEAD])
        Path('jobbasaur.db').unlink()
        db.here.path = None
        db.ready.clear()
        with self.assertRaisesRegex(importer.Refused, 'one id'):
            pipeline.load()

    def test_every_store_comes_back_from_its_tables(self):
        fixtures.install(Path.cwd())
        resume.record(2, dict(name='Ada'), 'Second', b'%PDF second')
        for number in (1, 2):
            self.write(f'resume-history/{number}.json', resume.read(number))
            shutil.copy(f'resumes/master-{number}.pdf', f'resume-history/{number}.pdf')
        Path('resume-history/3.pdf').write_bytes(b'%PDF never published')
        lead = dict(id='gh-9', events=[dict(at=None, type='saved', note=''), dict(at='2026-12-01', type='applied', note='', request='r1')], interviews=[],
                    sent=[dict(file='abc', fileName='R.pdf', version=1, request='r1')])
        self.write('leads.json', [lead])
        Path('applications').mkdir()
        Path('applications/abc.pdf').write_bytes(b'%PDF sent')
        shutil.rmtree('resumes')
        Path('jobbasaur.db').unlink()
        db.here.path = None
        db.ready.clear()
        keyed = {'judgments.json': ('judgments', dict(j=dict(fit='good', score=71, handsOn=True, flags=[], evidence={}, at='2026-12-01'))),
                 'screens.json': ('screens', dict(j=dict(fit='good', level=2.0, poor=0.0, handsOn=0.9, open=1.0))),
                 'cascade.json': ('cascade_reads', dict(k=dict(at='2026-12-01', model='m', level=0.5))),
                 'llm-usage.json': ('usage', {'2026-12-01': dict(usd=0.0, calls=dict(jev=1), input=3, output=4)}),
                 'opportunity-decisions.json': ('decisions', dict(k=dict(reason='', date='2026-12-01', keys=['b']))),
                 'details.json': ('posting_details', dict(wd=dict(checked=None, postings=dict(a={}), retry=5))),
                 'people-reads.json': ('team_reads', dict(j=dict(hash='h', read=dict(team='X')))),
                 'prep-likely.json': ('prep_questions', dict(j=dict(hash='h', questions=[])))}
        for name, (_, value) in keyed.items():
            self.write(name, value)
        contact = dict(id='c1', name='Sam', roles=dict(j=dict(status='asked')), headline='')
        self.write('companies.json', dict(initech=dict(target=True, contacts=[contact], version=2), hooli=dict(note='x', contacts=[])))
        self.write('captures.json', [dict(id='a', text='t')])
        self.write('people-captures.json', [dict(id='b', text='t')])
        self.write('answers.json', dict(drafts=dict(j=dict(key='k', drafts=dict(why='a'))), edits=dict(j=dict(why='b'))))
        self.write('prep.json', dict(stories=dict(s=dict(bullet='b', version=1)), practice=dict(p=dict(rating='ok', count=1))))
        self.write('vetted/acme.json', dict(key='acme', status='done', finished=None, read=None, sections={}))
        self.write('resume-history/targets/genai/1.json', dict(number=1, layer={}, target='genai', posting=None))
        self.write('studio-history.json', [dict(base=1, status=200, changes=[])])
        importer.run(importer.stores)
        for name, (table, value) in keyed.items():
            self.assertEqual(db.keyed(table), value, name)
        feed, network = (json.loads(Path(name).read_text()) for name in ('openings.json', 'network.json'))
        self.assertEqual((db.rows('openings', 'ORDER BY _order'), db.rows('openings_sources', 'ORDER BY _order')), (feed.pop('jobs'), feed.pop('sources')))
        self.assertEqual(db.document('feed') | dict(excluded=[]), feed | dict(excluded=[]))
        self.assertEqual((db.rows('connections', 'ORDER BY _order'), db.rows('conversations', 'ORDER BY _order')), (network['connections'], network['messages']))
        self.assertEqual((db.keyed('companies'), db.lists('contacts', '_company')),
                         (dict(initech=dict(target=True, version=2), hooli=dict(note='x', contacts=[])), dict(initech=[contact])))
        self.assertEqual(db.rows('reports'), [json.loads(Path('vetted/acme.json').read_text())])
        self.assertEqual(db.rows('resume_versions'), [json.loads(Path(f'resume-history/{number}.json').read_text()) for number in (1, 2)])
        self.assertEqual(db.connect().execute('SELECT _copy, number FROM resume_layers').fetchone()[:], ('targets/genai', 1))
        self.assertEqual([resume.pdf(1), resume.pdf(2), resume.stored('abc.pdf')],
                         [Path(name).read_bytes() for name in ('resume-history/1.pdf', 'resume-history/2.pdf', 'applications/abc.pdf')])
        self.assertEqual(sorted(path.name for path in Path('resumes').iterdir()), ['abc.pdf', 'master-1.pdf', 'master-2.pdf'])
        self.assertEqual(pipeline.load(), [dict(lead, events=[lead['events'][0], dict(lead['events'][1], resumePdf='abc.pdf')])])
        self.assertEqual([self.count(table) for table in ('captures', 'answer_drafts', 'answer_edits', 'prep_stories', 'prep_practice', 'studio_edits', 'pdfs')],
                         [2, 1, 1, 1, 1, 1, 3])
        self.assertEqual(db.document('preferences'), json.loads(Path('preferences.json').read_text()))
        self.write('notes-of-mine.json', {})
        self.assertEqual(importer.unknown(), ['Jordan-Sample-Resume.pdf', 'notes-of-mine.json'])


class Feed(Folder):
    def restart(self):
        db.here.path = None
        db.ready.clear()

    def feed(self, scan, *ids, **fields):
        return dict(checked=scan, nextScan=scan, excluded=[dict(id='x', reasons=[scan])], sources=[dict(name='Board', checked=scan, ok=True, ids=list(ids))],
                    jobs=[dict(dict(id=name, title=name, firstSeen='2026-12-01', sponsor=None, alternates=[], notes=scan), **fields) for name in ids])

    def test_the_files_come_back_equal_and_an_update_survives_a_restart(self):
        old, new = self.feed('one', 'a', 'b', stale=True, archiveReason='No longer listed'), self.feed('two', 'b', 'c')
        passes = {'example.com:1': dict(reason='Pay', date='2026-12-01', keys=['example.com:2']), 'example.com:3': {}}
        self.write('openings.json', old)
        self.write('opportunity-decisions.json', passes)
        self.write('answers.json', dict(drafts=dict(a=dict(key='k', at='x', model='m', provider='p', drafts=dict(project='D'))), edits=dict(a=dict(project='E'), b={})))
        self.assertEqual((discover.load(), db.keyed('decisions')), (old, passes))
        self.assertEqual(db.keyed('answer_drafts'), dict(a=dict(key='k', at='x', model='m', provider='p', drafts=dict(project='D'))))
        self.assertEqual(db.rows('answer_edits'), [dict(kind='project', text='E')])
        discover.save(new)
        server.decide('example.com:4', 'pass', 'Level')
        server.decide('example.com:2', 'restore', '')
        self.restart()
        self.assertEqual((discover.load(), list(db.keyed('decisions'))), (new, ['example.com:3', 'example.com:4']))
        self.assertEqual(json.loads(Path('openings.json').read_text()), old)

    def test_a_scan_writes_only_the_rows_that_changed(self):
        feed = self.feed('one', *map(str, range(50)))
        discover.save(feed)
        before = dict(importer.stamp('openings'))
        discover.save(feed)
        self.assertEqual(dict(importer.stamp('openings')), before)
        feed['jobs'][7]['stale'] = True
        feed['jobs'].append(dict(feed['jobs'][0], id='new'))
        discover.save(feed)
        self.assertEqual(dict(importer.stamp('openings')), before | dict(openings=before['openings'] + 2))
        self.assertEqual(discover.load(), feed)

    def test_the_first_of_two_postings_with_one_id_stays(self):
        self.write('openings.json', dict(jobs=[dict(id='a', title='live'), dict(id='a', title='closed'), dict(id='b')]))
        self.assertEqual(discover.load()['jobs'], [dict(id='a', title='live'), dict(id='b')])

    def test_a_reader_never_sees_two_scans_mixed(self):
        feeds = [self.feed(scan, *ids) for scan, ids in (('one', 'abcdef'), ('two', 'defghijk'))]
        discover.save(feeds[0])
        writer = Thread(target=lambda: [discover.save(feeds[n % 2]) for n in range(1, 40)])
        writer.start()
        seen = []
        while writer.is_alive() or not seen:
            seen.append(discover.load())
        writer.join()
        self.assertTrue(all(feed in feeds for feed in seen))


class Research(Folder):
    def test_a_rewritten_file_updates_and_adds_rows_and_drops_none(self):
        source = dict(name='Board', url='https://example.com', result='one')
        self.write('boardsearch.json', dict(jobs=[dict(id='a', title='A'), dict(id='b', title='B')], sources=[source, dict(source, result='two')]))
        self.write('updates.json', [dict(date='2026-12-01', summary='first'), dict(date='2026-12-01', summary='second')])
        self.write('opportunity-evidence.json', {'https://example.com/1': dict(fit='good')})
        importer.refresh()
        tables = ('research_jobs', 'research_sources', 'research_updates', 'opportunity_evidence')
        self.assertEqual([self.count(table) for table in tables], [2, 2, 2, 1])
        importer.refresh()
        self.write('boardsearch.json', dict(jobs=[dict(id='c', title='C'), dict(id='b', title='B2')], sources=[dict(source, result='two'), dict(source, result='three')]))
        self.write('updates.json', [dict(date='2026-12-02', summary='third'), dict(date='2026-12-01', summary='second')])
        importer.refresh()
        self.assertEqual({row['id']: row['title'] for row in db.rows('research_jobs')}, dict(a='A', b='B2', c='C'))
        self.assertEqual(sorted(row['result'] for row in db.rows('research_sources')), ['three', 'two'])
        self.assertEqual([row['summary'] for row in db.rows('research_updates', 'ORDER BY _row')], ['first', 'second', 'third'])
        self.assertEqual([row['id'] for row in importer.listing('boardsearch.json', 'research_jobs')], ['c', 'b'])
        self.write('boardsearch.json', dict(jobs=[], sources=[]))
        importer.refresh()
        self.assertEqual((importer.listing('boardsearch.json', 'research_jobs'), self.count('research_jobs')), ([], 3))

    def test_a_half_written_file_is_skipped_until_it_is_whole(self):
        self.write('community.json', [dict(url='https://example.com', title='A')])
        importer.refresh()
        Path('community.json').write_text('[{"url"')
        importer.refresh()
        self.assertEqual(self.count('community_notes'), 1)
        self.write('community.json', [dict(url='https://example.com', title='B')])
        importer.refresh()
        self.assertEqual(self.count('community_notes'), 2)


class Settings(Folder):
    def test_json_files_are_imported_and_read_back_equal(self):
        documents = dict(preferences=dict(version=2, goal=4, locations=['Remote']), profile=fixtures.load('profile.json'),
                         **{'resume-targets': dict(genai=dict(name='GenAI')), 'portfolio': {}, 'insights-inputs': dict(offers=[], move={}),
                            'voice-settings': dict(idleMinutes=3)})
        for name, value in documents.items():
            self.write(f'{name}.json', value)
        self.assertEqual({name: importer.document(name) for name in documents}, documents)

    def test_an_update_survives_a_restart_and_the_file_is_left_alone(self):
        self.write('preferences.json', dict(version=1, goal=4))
        self.assertEqual(importer.document('preferences'), dict(version=1, goal=4))
        db.put_document('preferences', dict(version=2, goal=6))
        db.here.path = None
        db.ready.clear()
        self.assertEqual(importer.document('preferences'), dict(version=2, goal=6))
        self.assertEqual(json.loads(Path('preferences.json').read_text()), dict(version=1, goal=4))


class Backups(Folder):
    def test_one_a_day_the_last_fourteen_and_never_a_key(self):
        pipeline.save([LEAD])
        for name in ('llm-settings.json', 'models/m/model.json', 'research/note.json', 'vetted/acme.json', 'resumes/a.pdf', 'backups/mine.json'):
            self.write(name, {})
        day = datetime(2026, 12, 1, 9)
        self.assertEqual([backup.daily(day), backup.daily(day + timedelta(hours=5))], [True, False])
        saved = backup.folder / '2026-12-01'
        self.assertEqual(sorted(path.relative_to(saved).as_posix() for path in saved.rglob('*') if path.is_file()),
                         ['jobbasaur.db', 'resumes/a.pdf'])
        for n in range(1, 16):
            backup.daily(day + timedelta(days=n))
        self.assertEqual([path.name for path in sorted(backup.folder.iterdir())], [f'2026-12-{n:02}' for n in range(3, 17)])
        self.assertTrue(Path('backups/mine.json').exists())
        os.chdir(backup.folder / '2026-12-16')
        self.assertEqual(pipeline.load(), [LEAD])


if __name__ == '__main__':
    unittest.main()
