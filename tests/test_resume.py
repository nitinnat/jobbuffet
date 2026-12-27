import copy
import json
import os
import socket
import sqlite3
import tempfile
import unittest
from itertools import zip_longest
from datetime import date
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image
from reportlab.lib.utils import simpleSplit

import db
import fixtures
import kit
import quality
import resume
import scored
import server

filler = ['seamlessly', 'without manual intervention', 'in a timely manner', 'day-to-day', 'as needed', 'a variety of',
          'various', 'and more', 'etc', 'responsible for', 'duties included', 'tasked with', 'worked on', 'helped',
          'assisted with', 'participated in', 'involved in', 'passionate', 'cutting-edge', 'state-of-the-art',
          'world-class', 'best-in-class', 'innovative', 'revolutionary', 'game-changing', 'results-driven',
          'proven track record', 'highly scalable', 'expert in', 'leveraged', 'utilized', 'spearheaded', 'synergy',
          'robust', 'three-person team', 'team of 3']

persona = fixtures.targets()
tearDownModule = persona.stop


def bullet(text, **extra):
    return dict(kind='paragraph', text=text, date='', bullet=True, **extra)


def role(text):
    return dict(kind='role', text=text, date='2020 – 2024', bullet=False)


def fixture(bullets):
    return dict(name='Ada Example', headline='Staff Engineer  /  Billing Systems', contact=[['Springfield', '']],
                summary='Builds billing systems for 40 regional utilities.',
                sections=[dict(title='EXPERIENCE', blocks=[role('Example Utility  /  Engineer')]+bullets),
                          dict(title='TECHNICAL SKILLS', blocks=[
                              dict(kind='paragraph', text='<b>Languages:</b> Python, SQL', date='', bullet=False)])])


def advised(doc):
    return [found['text'] for found in quality.advice(doc)]


def page_text(page):
    return page.get_textpage().get_text_range()


def fixture_summary(test):
    test.enterContext(mock.patch.dict(kit.profiles, genai={k: v for k, v in kit.profiles['genai'].items() if k != 'summary'}))


sound = ('<b>Cut invoice run time from 9 hours to 40 minutes</b> by partitioning the ledger by region and '
         'batching writes.')
plainer = 'Moved meter ingestion to an event queue so late readings are billed in the next cycle instead of dropped.'


def setUpModule():
    persona.start()
    unittest.enterModuleContext(fixtures.workdir())


class SkillLogos(unittest.TestCase):
    def test_opt_in_keeps_names_searchable(self):
        doc = fixture([])
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        Image.new('RGB', (8, 8)).save(folder / 'Python.png')
        for found, enabled, images in (({}, True, 0), ({'Python': folder / 'Python.png'}, False, 0), ({'Python': folder / 'Python.png'}, True, 1)):
            doc['sections'][-1]['logos'] = enabled
            with mock.patch.dict(resume.logos, found, clear=True), pdfium.PdfDocument(resume.render(doc)) as pdf:
                self.assertEqual(len(list(pdf[0].get_objects([pdfium_c.FPDF_PAGEOBJ_IMAGE]))), images)
                self.assertIn('Python, SQL', page_text(pdf[0]))


class Spans(unittest.TestCase):
    def test_runs_in_drawing_order_split_by_font(self):
        with pdfium.PdfDocument(resume.render(fixture([bullet('Cut invoice runs from 3 hours to 40 minutes.')]))) as pdf:
            spans = resume.spans(pdf[0])
        self.assertEqual([(s['text'], s['font']) for s in spans][4:], [
            ('EXPERIENCE', 'Helvetica-Bold'), ('2020 – 2024', 'Helvetica'), ('Example Utility / Engineer', 'Helvetica-Bold'),
            ('•', 'Helvetica'), ('Cut invoice runs from 3 hours to 40 minutes.', 'Helvetica'),
            ('TECHNICAL SKILLS', 'Helvetica-Bold'), ('Languages:', 'Helvetica-Bold'), (' Python, SQL', 'Helvetica')])
        name = spans[0]
        self.assertEqual((name['text'], name['size']), ('Ada Example', 26))
        self.assertLess(name['box'][1], name['box'][3])


class Gate(unittest.TestCase):
    def test_one_fixture_per_banned_pattern(self):
        self.assertEqual(len(filler), len(quality.banned))
        for phrase in filler:
            found = advised(fixture([bullet(f'Built a ledger export that was {phrase} for finance users nightly.')]))
            self.assertTrue(any('Banned phrase' in v for v in found), phrase)

    def test_owner_rejected_wording(self):
        for text in ['Indexed uploads so answers refresh without manual intervention across the tenant.',
                     'Developed a forecasting system on a three-person team for retail planners.',
                     'Integrated Slack and Google Meet']:
            self.assertTrue(advised(fixture([bullet(text)])), text)

    def test_verb_and_tool_and_length(self):
        for text in ['Integrated Slack and Google Meet.',
                     'Integrated Slack and Google Meet and built a sandbox for agents to work with files in isolation.',
                     'Integrated Slack and Google Meet connectors into the assistant for users.',
                     'Used LangGraph, Redis, RabbitMQ, Solr, Kubernetes and Rust to build the agent platform.']:
            self.assertIn('verb and a tool', advised(fixture([bullet(text)]))[0], text)
        self.assertIn('under 8 words', advised(fixture([bullet('Rewrote the nightly ledger export.')]))[0])
        self.assertIn('over the limit', advised(fixture([bullet(plainer+' '+plainer+' '+plainer)]))[0])
        self.assertEqual(advised(fixture([bullet(sound), bullet(plainer)])), [])

    def test_reasonable_bullets_pass(self):
        for text in ['Raised GPU utilization from 40% to 70% by batching small-model requests behind one queue.',
                     'Tuned compaction and prompt caching and more than halved tokens per run on the internal golden set.',
                     'Built robustness evals that replay tool failures against every release of the agent loop.',
                     'Reduced reranker cost per query 3x.',
                     'Migrated Solr to OpenSearch behind the same query interface with no change for callers.',
                     'Built RAG and agent evals that replay recorded sessions against each release of the loop.']:
            self.assertEqual(advised(fixture([bullet(text)])), [], text)

    def test_invented_number_and_bold_claim(self):
        master = fixture([bullet(sound)])
        variant = fixture([bullet(sound.replace('40 minutes', '12 minutes'))])
        self.assertEqual(len(quality.check(variant, quality.strings(master))), 2)
        variant = fixture([bullet(sound), bullet('<b>Led the platform rewrite</b> across the billing and metering services.')])
        self.assertEqual(quality.check(variant, quality.strings(master)), [
            '"Led the platform rewrite" is not in the master résumé (Experience, bullet 2 under Example Utility  /  Engineer: '
            '"Led the platform rewrite across …")'])
        self.assertEqual(quality.check(master, quality.strings(master)), [])

    def test_figures_are_compared_by_value(self):
        master = fixture([bullet('Served 10,000 stores, 7+ years of ledgers, 5K invoices a day, accuracy from 55% to 60%.')])
        master['sections'][0]['blocks'][0]['date'] = 'Mar 2023 – Present'
        sources = quality.strings(master)
        for summary in ['Since 2023, served 10K stores.', 'Seven years in, 7 years of ledgers and 10 thousand stores.',
                        'About 5,000 invoices a day and 55–60% accuracy.', 'Raised accuracy to ~55 to 60 percent.',
                        'Builds <b>billing systems</b> for utilities.']:
            self.assertEqual(quality.check(dict(master, summary=summary), sources), [], summary)

    def test_a_missing_figure_names_its_line_and_quotes_it(self):
        master = fixture([bullet(sound)])
        variant = fixture([bullet(sound.replace('40 minutes', '12 minutes'))])
        variant['summary'] = 'Builds billing systems for 6 years.'
        self.assertEqual(quality.check(variant, quality.strings(master)), [
            '"6" is not in the master résumé (Summary: "Builds billing systems for 6 years.")',
            '"12" is not in the master résumé (Experience, bullet 1 under Example Utility  /  Engineer: '
            '"… from 9 hours to 12 minutes by partitioning the …")',
            '"Cut invoice run time from 9 hours to 12 minutes" is not in the master résumé (Experience, bullet 1 under '
            'Example Utility  /  Engineer: "Cut invoice run time from …")'])
        self.assertEqual([fact['at'] for fact in quality.facts(variant, quality.strings(master))], ['summary', '0.1', '0.1'])


class Empty(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))


class Tailoring(Empty):
    def tailor(self, doc, **profile):
        profile = dict(name='Billing', focus='ledger invoice', projects=['query-eval'], question='', **profile)
        with (mock.patch.object(resume, 'read', return_value=dict(document=copy.deepcopy(doc))),
              mock.patch.dict(kit.profiles, billing=profile)):
            pdf, info = kit.tailor(dict(title='Engineer', target='billing'), version=0)
        with pdfium.PdfDocument(pdf) as file:
            return len(file), ' '.join(' '.join(page_text(page) for page in file).split()), info

    def test_core_bullets_survive_a_full_page(self):
        padding = [bullet(f'Rebuilt reconciliation job {i} so finance closes the month from one ledger instead of '
                          'three spreadsheets, then moved its alerts into the on-call rotation.') for i in range(30)]
        flagged = bullet('Wrote the runbook that the on-call rotation follows for failed invoice runs.', core=True)
        unflagged = bullet('<b>Kept the old exporter alive</b> while the two finance teams finished their migration, then moved its '
                           'alerts into the on-call rotation.', core=False)
        pages, text, info = self.tailor(fixture(padding[:15]+[bullet(sound), flagged]+padding[15:]+[unflagged]))
        self.assertEqual(pages, 1)
        self.assertTrue(info['gate']['passed'])
        self.assertIn('Cut invoice run time from 9 hours to 40 minutes', text)
        self.assertIn('Wrote the runbook', text)
        self.assertNotIn('Kept the old exporter alive', text)
        self.assertEqual(text.count('•'), kit.most)
        self.assertEqual(info['project'], 'Query Eval Kit')

    def test_a_target_title_replaces_the_headline_prefix(self):
        self.assertEqual(self.tailor(fixture([bullet(sound)]), headline='Ledgers')[2]['headline'], 'Staff Engineer  /  Ledgers')
        info = self.tailor(fixture([bullet(sound)]), headline='Ledgers', title='Senior Billing Engineer')[2]
        self.assertEqual(info['headline'], 'Senior Billing Engineer  /  Ledgers')

    def test_gate_reports_claims_missing_from_master(self):
        _, _, info = self.tailor(fixture([bullet(sound)]), summary='Cut cloud spend by 37% for <b>90 tenants</b>.')
        self.assertEqual(info['gate']['violations'], [
            '"37%" is not in the master résumé (Summary: "Cut cloud spend by 37% for 90 tenants.")',
            '"90" is not in the master résumé (Summary: "… spend by 37% for 90 tenants.")',
            '"90 tenants" is not in the master résumé (Summary: "… spend by 37% for 90 tenants.")'])

    def test_the_masters_wording_is_a_suggestion_and_the_apps_own_is_a_gate(self):
        doc = fixture([bullet(sound), bullet('Integrated Slack and Google Meet')])
        gate = self.tailor(doc)[2]['gate']
        self.assertEqual((gate['passed'], [found['text'] for found in gate['suggestions']][0]),
                         (True, 'Bullet leads with a verb and a tool: "Integrated Slack and Google Meet"'))
        gate = self.tailor(doc, summary='Builds robust billing systems for 40 regional utilities.')[2]['gate']
        self.assertEqual((gate['passed'], gate['violations']), (False, [
            'Banned phrase "robust" in "Builds robust billing systems for 40 regional utilities."']))

    def test_project_is_reported_only_when_it_is_in_the_pdf(self):
        _, text, info = self.tailor(fixture([bullet(sound)]))
        self.assertIn('SELECTED PROJECT', text)
        self.assertEqual(info['project'], 'Query Eval Kit')
        padding = [bullet(f'<b>Rebuilt reconciliation job {i}</b> so finance closes the month from one ledger instead of '
                          'three spreadsheets, then moved its alerts into the on-call rotation.') for i in range(17)]
        _, text, info = self.tailor(fixture(padding))
        self.assertNotIn('SELECTED PROJECT', text)
        self.assertIsNone(info['project'])

    def rows(self, *texts, description='We use Kafka, Redis, AWS and Terraform daily.', kinds=()):
        doc = fixture([bullet(sound)])
        doc['sections'][1]['blocks'] = [dict(kind=kind, text=text, date='', bullet=False) for text, kind in zip_longest(texts, kinds, fillvalue='paragraph')]
        with mock.patch.object(resume, 'read', side_effect=lambda number: dict(document=copy.deepcopy(doc))):
            doc, made = kit.compose(dict(title='Engineer', target='platform', description=description), version=0)
            self.assertEqual(kit.mislabelled(doc, made), [])
        return [block['text'] for section in doc['sections'] if section['title'] == 'TECHNICAL SKILLS' for block in section['blocks']]

    def test_a_skill_stays_under_its_label(self):
        for row, expected in [
                ('<b>Data:</b> Spark, Kafka, Redis', '<b>Data:</b> Kafka, Redis, Spark'), ('Data: Spark, Kafka, Redis', 'Data: Kafka, Redis, Spark'),
                ('<b>Data</b>: Spark, Kafka', '<b>Data</b>: Kafka, Spark'), ('<b>Data: </b>Spark, Kafka', '<b>Data: </b>Kafka, Spark'),
                ('<b>Data</b> Spark, Kafka', '<b>Data</b> Kafka, Spark'), ('<b>Data: Spark</b>, Kafka', '<b>Data: Spark</b>, Kafka'),
                ('Spark, Kafka', 'Kafka, Spark'), ('Spark; Kafka; Redis', 'Spark; Kafka; Redis'), ('Data – Spark, Kafka', 'Data – Kafka, Spark'),
                ('Spark – 5 years, Kafka', 'Kafka, Spark – 5 years'), ('Data | Spark, Kafka', 'Data | Kafka, Spark'),
                ('Data: Spark, Kafka; Cloud: GCP, AWS', 'Data: Kafka, Spark; Cloud: AWS, GCP'), ('Data: Spark, Kafka, Cloud: GCP, AWS', 'Data: Kafka, Spark, Cloud: AWS, GCP'),
                ('Python (Django, Flask), Kafka', 'Kafka, Python (Django, Flask)'), ('Data: Python (Django, Flask), Kafka', 'Data: Kafka, Python (Django, Flask)'),
                ('Datos: Spark, Kafka', 'Datos: Kafka, Spark'), ('Données : Spark, Kafka', 'Données : Kafka, Spark'), ('数据：Spark, Kafka', '数据：Kafka, Spark'),
                ('Proficient in Spark, Kafka, and Redis.', 'Proficient in Spark, Kafka, and Redis.'), ('<b>A:</b> Spark, Kafka <b>B:</b> GCP, AWS', '<b>A:</b> Spark, Kafka <b>B:</b> AWS, GCP')]:
            self.assertEqual(self.rows(row), [expected])

    def test_rows_under_a_heading_stay_under_it(self):
        self.assertEqual(self.rows('Languages:', 'Python, Go', 'Platform:', 'Spark, Kafka'), ['Platform:', 'Kafka, Spark', 'Languages:', 'Python, Go'])
        self.assertEqual(self.rows('Languages', 'Python, Go', 'Platform', 'Spark, Kafka', kinds=['role', 'paragraph', 'role', 'paragraph']),
                         ['Platform', 'Kafka, Spark', 'Languages', 'Python, Go'])

    def test_the_check_finds_a_skill_under_another_label(self):
        doc = fixture([bullet(sound)])
        doc['sections'][1]['blocks'][0]['text'] = 'Data: Spark, Kafka'
        scrambled = lambda text, *_: 'Kafka, Data: Spark'
        with mock.patch.object(resume, 'read', return_value=dict(document=doc)), mock.patch.object(kit.shelves, 'ordered', scrambled):
            gate = kit.tailor(dict(title='Engineer', target='platform', description='Kafka.'), version=0)[1]['gate']
        self.assertFalse(gate['passed'])
        self.assertIn('A skill moved to another label: "Kafka, Data: Spark"', gate['violations'])

    def test_skills_row_without_a_label(self):
        doc = fixture([bullet(sound)])
        doc['sections'][1]['blocks'][0]['text'] = 'Python, SQL'
        with mock.patch.object(resume, 'read', return_value=dict(document=doc)):
            pdf, info = kit.tailor(dict(title='Engineer', target='platform', description='We use SQL daily.'), version=0)
        with pdfium.PdfDocument(pdf) as file:
            self.assertIn('SQL, Python', page_text(file[0]))


class Targets(unittest.TestCase):
    def test_target_follows_the_role_family(self):
        for title, target in [
            ('Staff Software Engineer, Computer Use Agents', 'genai'), ('Member of Technical Staff, Evals Platform', 'genai'),
            ('Senior Applied AI Engineer, AI Platform', 'genai'), ('Applied AI Engineer, API Platform', 'genai'),
            ('Software Engineer, Agent Infrastructure', 'genai'), ('Principal Engineer, LLM', 'genai'),
            ('Senior Backend Engineer', 'genai'),
            ('Senior/Staff Software Engineer, Search & Retrieval Infrastructure', 'retrieval'),
            ('Machine Learning Engineer, Enterprise Brain', 'retrieval'),
            ('LLM Inference Systems Engineer', 'platform'), ('Sr. Staff Software Engineer, AI Platform', 'platform'),
            ('Software Engineer, Training Infrastructure', 'platform'), ('Data Engineer, Compute', 'platform'),
            ('Senior Machine Learning Engineer, Fulfillment', 'applied-ml'),
            ('Research Engineer - Brain Computer Interface Models', 'applied-ml'), ('Perception Engineer', 'applied-ml'),
            ('AI/ML Developer', 'applied-ml'), ('Senior ML Developer', 'applied-ml'), ('ML Developer Platform Engineer', 'platform'),
            ('Founding Engineer', 'founding-ai'), ('Founding AI Engineer, Agents', 'genai'),
        ]:
            self.assertEqual(kit.target_for(title.lower())[0], target, title)

    def test_reason_names_the_family(self):
        self.assertEqual(kit.target_for('staff software engineer, computer use agents'), ('genai', 'Agents role'))
        self.assertEqual(kit.target_for('account executive'), ('genai', 'No role family in the title'))

    def test_every_target_family_is_a_scorer_family(self):
        for target in kit.profiles.values():
            self.assertLessEqual(set(target['families']), set(kit.score.families()))

    def test_any_users_targets_pick_by_their_own_families(self):
        own = dict(pipelines=dict(name='Data Engineering', families=['Data engineering']), analytics=dict(name='Analytics', families=['Analytics']))
        families = [dict(name='Data engineering', tier='core', pattern='data engineer|pipelines?'), dict(name='Analytics', tier='core', pattern='analyst')]
        with mock.patch.object(kit, 'profiles', own), fixtures.profile(roles=dict(fixtures.load('profile.json')['roles'], families=families)):
            self.assertEqual(kit.target_for('senior data engineer'), ('pipelines', 'Data engineering role'))
            self.assertEqual(kit.target_for('product analyst'), ('analytics', 'Analytics role'))
            self.assertEqual(kit.target_for('account executive'), ('pipelines', 'No role family in the title'))


class PersonaMaster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(os.chdir, os.getcwd())
        os.chdir(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.enterClassContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf')))
        cls.master = fixtures.load('original.json')
        resume.record(1, cls.master, 'Original résumé', resume.render(cls.master))

    def test_kit_reports_the_target_and_why(self):
        role = dict(title='Staff Software Engineer, Computer Use Agents')
        mapped, chosen = kit.tailor(role)[1], kit.tailor(dict(role, target='platform'))[1]
        self.assertEqual((mapped['target'], mapped['targetName'], mapped['targetReason']),
                         ('genai', 'Generative AI Engineering', 'Agents role'))
        self.assertEqual((chosen['target'], chosen['targetReason']), ('platform', 'Chosen in the request'))
        self.assertNotEqual(mapped['headline'], chosen['headline'])

    def test_master_passes_unchanged(self):
        self.assertEqual(advised(self.master), [])

    def test_every_variant_keeps_core_bullets_and_master_claims(self):
        core = [quality.plain(b['text']) for s in self.master['sections'] for b in s['blocks'] if b.get('bullet') and kit.core(b)]
        self.assertTrue(any('catalog search for 140 regional stores' in text for text in core))
        numbers = [quality.plain(t) for t in quality.strings(self.master)]
        for target in kit.profiles:
            for length in ('short', 'long'):
                pdf, info = kit.tailor(dict(title=kit.profiles[target]['name'], target=target, length=length))
                self.assertEqual(info['gate'], dict(passed=True, violations=[], lines=[], suggestions=[]), target)
                with pdfium.PdfDocument(pdf) as file:
                    self.assertEqual(len(file), 1 if length == 'short' else 2, target)
                    page = file[0]
                    text = ' '.join(page_text(page).split())
                    self.assertEqual(pdfium_c.FPDFPage_GetAnnotCount(page.raw), 5, target)
                    body = ' '.join(s['text'] for s in resume.spans(page) if 10.5 < s['size'] < 10.7)
                for bullet_text in core:
                    self.assertIn(bullet_text, text, target)
                self.assertEqual(quality.unclaimed([body], numbers), [], target)

    def test_summaries_only_use_master_numbers(self):
        allowed = quality.strings(self.master)
        for target, profile in kit.profiles.items():
            self.assertEqual(quality.unclaimed([profile.get('summary', '')], allowed), [], target)
            self.assertEqual(quality.wording(profile.get('summary', '')), [], target)
            self.assertLessEqual(len(simpleSplit(profile.get('summary', ''), 'Helvetica', 10.6, 532)), 2, target)


class Publishing(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf')))
        self.doc = fixture([bullet(sound), bullet(plainer)])
        resume.record(1, self.doc, 'Fixture', resume.render(self.doc))

    def edited(self, text):
        return dict(base=1, label='Edit', document=fixture([bullet(sound), bullet(text)]))

    def test_publish_takes_any_wording_and_refuses_what_is_broken(self):
        self.assertEqual(resume.publish(self.edited('Moved meter ingestion to an event queue that seamlessly bills late readings.'))['number'], 2)
        good = self.edited(plainer)
        for change in (dict(contact=[['ada.new@example.com', 'mailto:ada@example.com']]), dict(contact=[['Site', 'http://example.com']]),
                       dict(summary='<b>Builds billing systems.'), dict(sections=[dict(title='EXPERIENCE', blocks=[bullet(plainer)] * 60)])):
            with self.subTest(change=change), self.assertRaises(quality.Rejected):
                resume.publish(dict(good, base=2, document=dict(good['document'], **change)))
        self.assertEqual(resume.versions(), [2, 1])

    def test_every_version_keeps_its_exact_pdf_and_restores_from_it(self):
        first = resume.pdf(1)
        resume.publish(self.edited(plainer+' Verified on one region first.'))
        self.assertNotEqual(resume.pdf(2), first)
        self.assertEqual(resume.publish(dict(base=2, restore=1))['label'], 'Restored version 1')
        db.ready.clear()
        self.assertEqual((resume.pdf(3), resume.read(3)['document'], resume.versions()), (first, resume.read(1)['document'], [3, 2, 1]))

    def test_a_failed_write_leaves_no_version_no_row_and_no_file(self):
        for broken in (mock.patch.object(db, 'put', side_effect=OSError('disk full')), mock.patch.object(resume, 'save_file', side_effect=OSError('disk full'))):
            with broken, self.assertRaises(OSError):
                resume.record(2, self.doc, 'Fixture', b'%PDF second')
            self.assertEqual((resume.versions(), [path.name for path in resume.folder.iterdir()]), ([1], ['master-1.pdf']))
        self.assertEqual(db.connect().execute('SELECT count(*) FROM pdfs').fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            resume.record(1, self.doc, 'Again', b'%PDF another')
        self.assertTrue(resume.pdf(1))

    def test_a_missing_or_altered_pdf_is_reported_and_never_served(self):
        path = resume.folder / 'master-1.pdf'
        content = path.read_bytes()
        for damage, reason in ((lambda: path.write_bytes(content + b' '), 'not the one that was saved'), (path.unlink, 'is missing')):
            damage()
            httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
            self.addCleanup(httpd.server_close)
            for url, body in (('/resume', None), ('/document', None), ('/resume/library', None), ('/document', dict(base=1, restore=1))):
                Thread(target=httpd.handle_request, daemon=True).start()
                request = Request(f'http://127.0.0.1:{httpd.server_port}{url}', body and json.dumps(body).encode(),
                                  {'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'})
                with self.assertRaises(HTTPError) as raised:
                    urlopen(request)
                self.assertEqual(raised.exception.code, 500, url)
                self.assertIn(reason, json.load(raised.exception)['reason'], url)
        self.assertEqual(resume.versions(), [1])

    def test_post_document_returns_422_and_creates_no_version(self):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.handle_request, daemon=True).start()
        request = Request(f'http://127.0.0.1:{httpd.server_port}/document', method='POST',
                          data=json.dumps(self.edited('Moved meter ingestion to a <b>queue that bills late readings.')).encode(),
                          headers={'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'})
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 422)
        self.assertEqual(json.load(raised.exception)['violations'], ['A bold tag is not closed'])
        self.assertEqual(resume.versions(), [1])


posting = """About the role
You will run the billing platform for 40 utilities.
Requirements
- 5+ years building billing or ledger systems
- Strong Python and SQL
- Experience with Kubernetes and Terraform
- Clear written communication with finance stakeholders
Nice to have
- Experience with Rust
- Invoice run tuning on a partitioned ledger
Benefits
- Medical, dental and vision for you and your family
"""


def career():
    """Current role on Rust and Kubernetes, a long earlier Python role and a research assistantship."""
    doc = fixture([])
    doc['sections'][0]['blocks'] = [
        dict(role('Example Utility  /  Staff Engineer'), date='Apr 2025 – Present'),
        bullet('Re-architected the meter gateway into Kubernetes microservices in Rust with tenant isolation per utility.'),
        bullet('Tuned driver and executor memory so the multi-tenant prompt caching job serves 40 customers.'),
        dict(role('Example Utility  /  Engineer'), date='Jan 2015 – Apr 2025'),
        bullet('Wrote the Python ledger service and its Kubernetes deployment for the first 12 utilities.'),
        dict(role('Springfield University  /  Graduate Research Assistant'), date='Jan 2013 – Dec 2014'),
        bullet('Measured invoice errors across 3 regional ledgers in Python.')]
    return doc


class Coverage(Empty):
    def setUp(self):
        super().setUp()
        clock = self.enterContext(mock.patch.object(kit, 'date'))
        clock.today.return_value = date(2026, 12, 15)

    def items(self, text, doc=None):
        found = kit.coverage(text, doc or career())
        return found['source'], {item['text']: item for item in found['items']}

    def status(self, line, doc=None):
        item = self.items('Requirements\n- '+line, doc)[1][line]
        return item['status'], item['matched'], item['missing']

    def test_bullets_under_a_requirements_heading(self):
        source, items = self.items(posting, fixture([bullet(sound), bullet(plainer)]))
        self.assertEqual(source, 'headings')
        self.assertEqual([(item['kind'], item['status']) for item in items.values()], [
            ('required', 'unchecked'), ('required', 'covered'), ('required', 'gap'), ('required', 'unchecked'),
            ('preferred', 'gap'), ('preferred', 'unchecked')])
        skills = items['Strong Python and SQL']
        self.assertEqual((skills['evidence'], skills['matched']), ('Languages: Python, SQL', ['Python', 'SQL']))
        self.assertEqual(items['Experience with Kubernetes and Terraform']['missing'], ['Kubernetes', 'Terraform'])
        self.assertEqual(items['5+ years building billing or ledger systems']['note'], '5+ years: check yourself')
        self.assertNotIn('Medical, dental and vision for you and your family', items)

    def test_word_stems_do_not_hold_a_skill(self):
        for line, missing in [('Experience with fine-tuning', 'fine-tuning'), ('Prompt engineering for support bots', 'prompt engineering'),
                              ('Distributed training of ranking models', 'distributed training')]:
            self.assertEqual(self.status(line), ('gap', [], [missing]), line)
        self.assertEqual(self.status('Text-to-SQL analytics for finance')[0], 'unchecked')

    def test_one_shared_word_covers_nothing(self):
        for line in ['Multi-cloud networking', 'Experience with memory-safe languages', 'Strong written communication with customers']:
            self.assertEqual(self.status(line), ('unchecked', [], []), line)

    def test_a_broad_concept_does_not_cover_a_missing_skill(self):
        doc = career()
        doc['summary'] = 'Builds the LLM gateway that 40 regional utilities bill through.'
        self.assertEqual(self.status('Prompt engineering for production LLM applications', doc)[0], 'gap')
        self.assertEqual(self.status('Prompt engineering or building LLM-powered applications', doc),
                         ('covered', ['LLM applications'], ['prompt engineering']))

    def test_a_line_is_covered_only_when_each_thing_it_asks_for_is(self):
        for line, status, missing in [
                ('Experience with Python and Terraform', 'partial', ['Terraform']), ('Python, Kubernetes and SQL', 'covered', []),
                ('Python, Kubernetes, Terraform', 'partial', ['Terraform']), ('Python, Go, or Terraform', 'covered', ['Go', 'Terraform']),
                ('Python or Terraform, and Kafka or Flink', 'partial', ['Terraform', 'Kafka', 'Flink']), ('Python and/or Terraform', 'covered', ['Terraform']),
                ('Tools such as Kubernetes, Helm and Terraform', 'covered', ['Helm', 'Terraform']), ('Python (Terraform a plus)', 'covered', ['Terraform']),
                ('Kafka and Flink', 'gap', ['Kafka', 'Flink'])]:
            found = self.status(line)
            self.assertEqual((found[0], sorted(found[2])), (status, sorted(missing)), line)

    def test_years_of_a_skill_need_dated_roles_that_show_it(self):
        line = '5+ years of professional Rust experience'
        self.assertEqual(self.status(line), ('unchecked', ['Rust'], []))
        self.assertEqual(self.items('Requirements\n- '+line)[1][line]['note'], '5+ years: check yourself')
        self.assertEqual(self.status('8+ years of experience with Kubernetes'), ('covered', ['Kubernetes', '8+ years'], []))
        self.assertEqual(self.status('15+ years of experience with Kubernetes')[0], 'unchecked')
        self.assertEqual(self.status('3+ years managing a team of engineers'), ('gap', [], ['people management']))
        self.assertEqual(self.status('5+ years of experience with Terraform'), ('gap', [], ['Terraform']))

    def test_general_years_count_employment_only(self):
        _, items = self.items('Requirements\n- 5+ years of software engineering experience\n- 13+ years of professional experience')
        self.assertEqual([(item['status'], item['evidence'], item['missing']) for item in items.values()],
                         [('covered', 'Employment dated Jan 2015 to Present', []), ('gap', None, ['13+ years'])])

    def test_concepts_pick_an_existing_line(self):
        _, items = self.items('Requirements\n- A deep understanding of distributed systems\n- Architectural decisions that hold up\n'
                              '- Secure software with sound access controls\n- Served as a technical lead for a team')
        lead = 'Re-architected the meter gateway into Kubernetes microservices in Rust with tenant isolation per utility.'
        self.assertEqual([(item['status'], item['matched'], item['evidence']) for item in items.values()], [
            ('covered', ['distributed systems'], lead), ('covered', ['architecture'], lead),
            ('covered', ['security and isolation'], lead), ('gap', [], None)])
        self.assertIn(lead, quality.strings(career()))

    def test_go_is_asked_for_beside_another_language(self):
        for line in ('Strong Python and Go, both are core to this role', 'Skilled in Python/Go', 'Experience with Go', 'Go, Docker and Python'):
            self.assertIn('Go', self.status(line)[2], line)
        for line in ('Python, and willing to go above the brief', 'Experience with go-to-market tools in Python'):
            self.assertNotIn('Go', self.status(line)[2], line)
        doc = career()
        doc['sections'][1]['blocks'] = [bullet('Tools: Kafka, Go, Docker')]
        self.assertEqual(self.status('Strong Python and Go', doc), ('covered', ['Python', 'Go'], []))

    def test_a_concept_needs_words_that_name_it(self):
        doc = career()
        doc['sections'][0]['blocks'] = [dict(role('Example Utility  /  Engineer'), date='Jan 2015 – Present'), bullet('Ran model evaluation and monitoring on Kubernetes with Spark.')]
        for line, status in (('Experience with distributed systems', 'gap'), ('Experience with model evaluation', 'covered'), ('Observability', 'covered')):
            self.assertEqual(self.status('Experience with ' + line.lower(), doc)[0], status, line)
        doc['sections'][0]['blocks'][1] = bullet('Bachelor of Arts, History')
        self.assertEqual(self.status("Bachelor's degree in computer science", doc)[0], 'gap')

    def test_evidence_prefers_the_skills_line_then_the_latest_role(self):
        self.assertEqual(self.items('Requirements\n- Strong Python skills')[1]['Strong Python skills']['evidence'], 'Languages: Python, SQL')
        doc = career()
        doc['sections'][1]['blocks'] = []
        self.assertIn('Wrote the Python ledger service', self.items('Requirements\n- Strong Python skills', doc)[1]['Strong Python skills']['evidence'])
        item = self.items('Requirements\n- Kubernetes in production')[1]['Kubernetes in production']
        self.assertIn('Re-architected the meter gateway', item['evidence'])

    def test_soft_lines_are_not_checked(self):
        for line in ['Product judgment and the ability to bring clarity to ambiguous problems', 'Care deeply about AI safety']:
            self.assertEqual(self.status(line), ('unchecked', [], []), line)

    def test_section_ends_at_a_company_blurb_or_unknown_heading(self):
        text = ('Requirements\nStrong Python\nAbout Acme Billing\nAcme Billing, the ledger cloud, serves Python developers.\n'
                'Trusted by 40 utilities for Kubernetes billing.')
        self.assertEqual(list(self.items(text)[1]), ['Strong Python'])
        self.assertEqual(list(self.items('Requirements Strong Python. About Acme Billing Acme Billing, the ledger cloud, serves Python developers.')[1]),
                         ['Strong Python.'])
        text = 'What you bring\n- Strong Python\n- Experience with Rust\nOur Hiring Promise\nWe answer every Python engineer in a week.'
        self.assertEqual(list(self.items(text)[1]), ['Strong Python', 'Experience with Rust'])
        text = 'What you bring\nStrong Python\nOur Hiring Promise\nWe answer every Python engineer in a week.'
        self.assertEqual(list(self.items(text)[1]), ['Strong Python'])

    def test_more_requirement_headings(self):
        text = "SKILLS YOU'LL NEED TO BRING:\n- Strong Python\n- Clear writing about tradeoffs\nNICE TO HAVES:\n- Experience with Rust"
        self.assertEqual([(item['text'], item['kind']) for item in self.items(text)[1].values()],
                         [('Strong Python', 'required'), ('Clear writing about tradeoffs', 'required'), ('Experience with Rust', 'preferred')])
        _, items = self.items("We'd love to hear from you if you have\n- Strong Python\nIt's an added plus if\n- Experience with Go or Rust")
        self.assertEqual([item['kind'] for item in items.values()], ['required', 'preferred'])
        _, items = self.items('Nice to have\n- Experience with Rust')
        self.assertEqual([item['kind'] for item in items.values()], ['preferred'])

    def test_any_of_is_one_item_and_bonus_in_brackets_stays_required(self):
        text = ('Qualifications\n- Proficiency in Python (bonus points for Go).\n- Significant experience in at least one of the following areas:\n'
                '- Terraform\n- Kubernetes operators\n- Reinforcement learning\n- Strong taste for billing workflows.\n- Experience with:\n- Go is a plus')
        _, items = self.items(text)
        group = 'Significant experience in at least one of the following areas: Terraform; Kubernetes operators; Reinforcement learning'
        self.assertEqual([(item['text'], item['kind'], item['status']) for item in items.values()], [
            ('Proficiency in Python (bonus points for Go).', 'required', 'covered'), (group, 'required', 'covered'),
            ('Strong taste for billing workflows.', 'required', 'unchecked'), ('Go is a plus', 'preferred', 'unchecked')])
        self.assertEqual((items[group]['matched'], items[group]['missing']), (['Kubernetes'], ['Terraform', 'reinforcement learning']))

    def test_text_stored_without_line_breaks(self):
        source, items = self.items(' '.join(posting.split()))
        self.assertEqual(source, 'headings')
        self.assertEqual(items['Strong Python and SQL']['status'], 'covered')
        self.assertEqual(items['Experience with Rust']['kind'], 'preferred')
        self.assertFalse(any('Medical' in text or 'run the billing platform' in text for text in items))

    def test_no_heading_falls_back_to_experience_sentences(self):
        source, items = self.items('We bill 40 utilities. You bring experience with Python and partitioned ledgers. '
                                   'Familiarity with Terraform is a plus. Lunch is free.')
        self.assertEqual(source, 'sentences')
        self.assertEqual([(item['kind'], item['status']) for item in items.values()], [('required', 'covered'), ('preferred', 'gap')])

    def test_only_the_stored_description_is_read(self):
        self.assertEqual(kit.coverage('', career()), dict(source='absent', cut=False, items=[]))
        with mock.patch.object(resume, 'read', return_value=dict(document=fixture([bullet(sound)]))):
            info = kit.tailor(dict(title='Engineer', notes='Validate 5+ years of software engineering experience.'), version=0)[1]
        self.assertEqual(info['coverage'], dict(source='absent', cut=False, items=[]))


class Stall(unittest.TestCase):
    def test_an_idle_connection_does_not_block_the_next_request(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.assertEqual(server.Dashboard.timeout, 5)
        self.enterContext(mock.patch.object(server.Dashboard, 'timeout', 0.3))
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.shutdown)
        idle = socket.create_connection(('127.0.0.1', httpd.server_port))
        self.addCleanup(idle.close)
        request = Request(f'http://127.0.0.1:{httpd.server_port}/health', headers={'Host': 'localhost:8741'})
        with urlopen(request, timeout=3) as response:
            self.assertTrue(json.load(response)['ok'])


class Screen(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        server.libraries.clear()
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf').absolute()))
        fixture_summary(self)
        Path('leads.json').write_text(json.dumps([dict(id='gh-acme-1', stage='Saved', version=3, events=[], notes='Mine')]))
        Path('openings.json').write_text(json.dumps(dict(jobs=[
            dict(id='gh-acme-1', company='Acme', title='Billing Engineer', url='https://example.com/1', description=posting),
            dict(id='gh-acme-2', company='Acme', title='Ledger Engineer', url='https://example.com/2', description='')])))
        self.publish(fixture([bullet(sound), bullet(plainer)]))

    def publish(self, doc):
        resume.record(max(resume.versions(), default=0) + 1, doc, 'Fixture', resume.render(doc))

    def request(self, path, body=None):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.handle_request, daemon=True).start()
        request = Request(f'http://127.0.0.1:{httpd.server_port}{path}', data=body and json.dumps(body).encode(),
                          headers={'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'})
        try:
            with urlopen(request) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error) if error.headers.get_content_type() == 'application/json' else None

    def test_library_lists_master_and_targets_with_gate_results(self):
        status, items = self.request('/resume/library')
        self.assertEqual(status, 200)
        self.assertEqual([item['key'] for item in items], ['master', *kit.profiles])
        self.assertEqual(len(items), 6)
        master = items[0]
        self.assertEqual((master['version'], master['pages'], master['detail'], master['gate']),
                         (1, 1, 'Fixture', dict(passed=True, violations=[], lines=[], suggestions=[])))
        for item in items[1:]:
            self.assertEqual((item['name'], item['detail'], item['version'], item['pages'], item['longPages']),
                             (kit.profiles[item['key']]['name'], kit.profiles[item['key']]['detail'], 1, 1, 2))
            self.assertEqual(item['gate']['passed'], not item['gate']['violations'])
        self.assertEqual(items[1]['gate'], dict(passed=True, violations=[], lines=[], suggestions=[]))
        self.assertTrue(any(v.startswith('"11%" is not in the master résumé (') for v in items[2]['gate']['violations']))

    def test_library_counts_open_roles_per_target(self):
        queue = [dict(title='Staff Software Engineer, Computer Use Agents'), dict(title='Account Executive')]
        with mock.patch.object(scored, 'current', lambda: dict(queue=queue)):
            items = self.request('/resume/library')[1]
        self.assertNotIn('roles', items[0])
        self.assertEqual({item['key']: item['roles'] for item in items[1:]}, {key: 2 if key == 'genai' else 0 for key in kit.profiles})

    def test_target_downloads_name_their_length_and_old_urls_still_work(self):
        def disposition(query):
            httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
            self.addCleanup(httpd.server_close)
            Thread(target=httpd.handle_request, daemon=True).start()
            with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}/resume-target/genai.pdf{query}', headers={'Host': 'localhost:8741'})) as response:
                return response.headers['Content-Disposition'].split('filename=')[1].strip('"').split('-', 2)[-1]
        with fixtures.profile(name='Ada Example'):
            self.assertEqual([disposition(query) for query in ('', '?length=one-page', '?length=with-projects', '?length=short', '?length=long')],
                             ['genai-one-page.pdf', 'genai-one-page.pdf', 'genai-with-projects.pdf', 'genai-one-page.pdf', 'genai-with-projects.pdf'])
            self.assertEqual(self.request('/resume/library')[1][0]['fileName'], 'Ada-Example-Resume.pdf')

    def test_a_master_without_experience_or_skills_still_tailors(self):
        full = fixture([bullet(sound)])
        for missing in ({'EXPERIENCE'}, {'TECHNICAL SKILLS'}, {'EXPERIENCE', 'TECHNICAL SKILLS'}):
            for empty in (False, True):
                with self.subTest(missing=missing, empty=empty):
                    self.publish(dict(full, sections=[dict(section, blocks=[]) if section['title'] in missing else section
                                                      for section in full['sections'] if empty or section['title'] not in missing]))
                    status, items = self.request('/resume/library')
                    self.assertEqual((status, len(items)), (200, len(kit.profiles) + 1))

    def test_library_suggests_wording_and_forgets_what_was_dismissed(self):
        self.publish(fixture([bullet(sound), bullet('Moved meter ingestion to a queue that seamlessly bills late readings.')]))
        items = self.request('/resume/library')[1]
        self.assertTrue(items[0]['gate']['passed'])
        found = {item['gate']['suggestions'][0]['text'] for item in items}
        self.assertTrue(len(found) == 1 and 'Banned phrase "seamlessly"' in min(found))
        self.assertEqual(self.request('/document/dismiss', dict(text=min(found), gone=True)), (200, {}))
        self.assertEqual([item['gate']['suggestions'] for item in self.request('/resume/library')[1]], [[]] * len(items))
        self.request('/document/dismiss', dict(text=min(found), gone=False))
        self.assertEqual({item['gate']['suggestions'][0]['text'] for item in self.request('/resume/library')[1]}, found)
        self.assertEqual(self.request('/document/dismiss', dict(text=1, gone=True))[0], 422)

    def test_kit_by_id_returns_coverage_preview_and_lead_state(self):
        status, kit_ = self.request('/kit', dict(id='gh-acme-1', preview=True))
        self.assertEqual(status, 200)
        self.assertEqual((kit_['target'], kit_['targetReason'], kit_['gate']['passed']), ('genai', 'No role family in the title', True))
        self.assertEqual(len(kit_['pages']), 1)
        self.assertTrue(kit_['pdf'])
        self.assertEqual({item['status'] for item in kit_['coverage']['items']}, {'covered', 'gap', 'unchecked'})
        self.assertTrue(all(item['evidence'] for item in kit_['coverage']['items'] if item['status'] == 'covered'))
        self.assertEqual((kit_['job']['company'], kit_['job']['notes'], kit_['job']['lead']),
                         ('Acme', 'Mine', dict(stage='Saved', appliedAt=None, version=3)))
        self.assertNotIn('events', kit_['job'])
        status, kit_ = self.request('/kit', dict(id='gh-acme-2', target='platform', length='long'))
        self.assertEqual((status, kit_['job']['lead'], kit_['coverage']['source'], kit_['targetReason']), (422, None, 'absent', 'Chosen in the request'))
        self.assertEqual(self.request('/kit', dict(id='gh-acme-9'))[0], 422)

    def test_failed_gate_lists_violations_and_sends_no_pdf(self):
        self.enterContext(mock.patch.dict(kit.profiles, genai=dict(kit.profiles['genai'], summary='Builds robust billing systems for 40 regional utilities.')))
        status, kit_ = self.request('/kit', dict(id='gh-acme-1', preview=True))
        self.assertEqual(status, 422)
        self.assertNotIn('pdf', kit_)
        self.assertIn('Banned phrase "robust"', kit_['violations'][0])
        self.assertEqual((kit_['gate']['passed'], kit_['gate']['violations'], kit_['target'], len(kit_['pages'])), (False, kit_['violations'], 'genai', 1))
        self.assertEqual([line['line'] for line in kit_['gate']['lines']], ['summary'])
        self.assertTrue(kit_['coverage']['items'])


if __name__ == '__main__':
    unittest.main()
