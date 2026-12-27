import base64
import copy
import json
import os
import sys
import tempfile
import unittest
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent / 'fakes'))

import anthropic_api
import canned
import db
import editor
import fixtures
import llm
import quality
import resume
import server
from test_resume import bullet, fixture, plainer, sound

KEY = 'sk-ant-fake-0123456789abcdefWXYZ'
rag = 'Owned RAG for meter search: chunking, hybrid retrieval and reranking over 10,000 documents.'


def master():
    doc = fixture([bullet(sound), bullet(rag), bullet(plainer)])
    doc['contact'] = [['Springfield', ''], ['+1 555-010-0199', 'tel:+15550100199'], ['ada@example.com', 'mailto:ada@example.com']]
    return doc


class Editing(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(resume, 'master_pdf', lambda: Path('latest.pdf').absolute()))
        self.enterContext(fixtures.targets())
        os.environ.pop('ANTHROPIC_API_KEY', None)
        resume.record(1, master(), 'Fixture', resume.render(master()))

    def request(self, path, body):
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


class Draft(Editing):
    def test_draft_renders_the_page_and_locates_violations(self):
        doc = master()
        doc['sections'][0]['blocks'][2]['text'] = 'Moved meter ingestion to a queue that seamlessly bills late readings.'
        status, found = self.request('/document/draft', dict(document=doc))
        self.assertEqual((status, found['latest'], found['problem']), (200, 1, None))
        self.assertGreater(found['room'], 0)
        self.assertTrue(base64.b64decode(found['images'][0]).startswith(b'\x89PNG'))
        self.assertEqual((found['violations'], found['over'], found['pages']), ([], 0, 1))
        self.assertEqual(found['suggestions'], [dict(at='0.2', line='0.2', text=quality.wording(doc['sections'][0]['blocks'][2]['text'], True)[0])])
        self.assertEqual(resume.versions(), [1])

    def test_overflow_is_measured_not_refused(self):
        doc = master()
        doc['sections'][0]['blocks'] += [bullet(plainer)] * 40
        found = self.request('/document/draft', dict(document=doc))[1]
        self.assertLess(found['room'], -100)
        self.assertEqual((len(found['images']), found['pages']), (1, 1))
        self.assertGreater(found['over'], 7)
        with self.assertRaises(ValueError):
            resume.render(doc)

    def test_broken_markup_and_wide_contact_are_reported(self):
        doc = master()
        doc['summary'] = '<b>Builds billing systems for 40 regional utilities.'
        found = self.request('/document/draft', dict(document=doc))[1]
        self.assertEqual((found['images'], found['violations']), (None, [dict(at='summary', text='A bold tag is not closed')]))
        doc = master()
        doc['contact'][2][0] = 'a-very-long-address-for-the-contact-row@example.com ' * 3
        found = self.request('/document/draft', dict(document=doc))[1]
        self.assertEqual((found['images'], found['problem']), (None, 'Contact row exceeds page width'))

    def test_long_fields_and_bad_links_are_located_not_refused(self):
        doc = master()
        doc['summary'] = 'Builds billing systems for 40 regional utilities. ' * 17
        doc['sections'][0]['blocks'][0]['date'] = 'x' * 61
        doc['contact'][2][1] = 'javascript:alert(1)'
        status, found = self.request('/document/draft', dict(document=doc))
        self.assertEqual(status, 200)
        self.assertEqual([v for v in found['violations'] if v['text'].startswith(('Too long', 'A link'))], [
            dict(at='0.0.date', text='Too long: 61 of 60 characters'),
            dict(at='contact.2.url', text='A link must be a web address, an email or a phone number')])
        self.assertIsNone(found['images'])
        status, refused = self.request('/document', dict(base=1, label='Long', document=doc))
        self.assertEqual(status, 422)
        self.assertIn('Too long: 61 of 60 characters', refused['violations'])

    def test_a_label_that_no_longer_matches_its_link(self):
        doc = master()
        doc['contact'][1][0], doc['contact'][2][0] = '+1 555-010-0200', 'ada.new@example.com'
        found = self.request('/document/draft', dict(document=doc))[1]
        self.assertEqual([v['at'] for v in found['violations']], ['contact.1.url', 'contact.2.url'])
        doc['contact'][1][1], doc['contact'][2][1] = 'tel:+15550100200', 'mailto:ada.new@example.com'
        self.assertEqual(self.request('/document/draft', dict(document=doc))[1]['violations'], [])
        doc['contact'][1][0] = '+1 (555) 010-0200'
        self.assertEqual(self.request('/document/draft', dict(document=doc))[1]['violations'], [])
        doc['contact'][1], doc['contact'][2] = ['+44 (0)20 7946 0958', 'tel:+442079460958'], ["o'brien@example.com", "mailto:o'brien@example.com"]
        self.assertEqual(self.request('/document/draft', dict(document=doc))[1]['violations'], [])

    def test_a_resume_with_nothing_in_it_passes_no_check(self):
        doc = master()
        doc['name'] = ' '
        for section in doc['sections']:
            section['blocks'] = [dict(block, text='', date='') for block in section['blocks']]
        found = self.request('/document/draft', dict(document=doc))[1]
        self.assertEqual([v['at'] for v in found['violations']], ['name', '0.0'])
        self.assertEqual(found['suggestions'], [])
        self.assertEqual(self.request('/document', dict(base=1, label='Empty', document=doc))[0], 422)

    def test_what_is_empty_is_not_printed(self):
        doc = master()
        full = resume.clean(doc)
        doc['sections'][0]['blocks'].insert(1, bullet(' '))
        doc['sections'].append(dict(title='PROJECTS', blocks=[dict(kind='role', text='', date='', bullet=False), bullet('')]))
        doc['contact'].insert(1, ['', ''])
        self.assertEqual(self.text(resume.clean(doc)), self.text(full))
        self.assertEqual(resume.measured(resume.clean(doc))['rows'], resume.measured(full)['rows'])
        self.assertEqual(self.request('/document', dict(base=1, label='Blanks', document=doc))[0], 200)
        self.assertEqual([len(section['blocks']) for section in resume.read(2)['document']['sections']], [len(full['sections'][0]['blocks']), *(len(s['blocks']) for s in full['sections'][1:]), 0])

    def test_a_contact_row_goes_on_when_it_is_full(self):
        doc = master()
        doc['contact'] += [[f'example.com/portfolio/{n}', f'https://example.com/portfolio/{n}'] for n in range(5)]
        boxes = []
        resume.draw(resume.clean(doc), boxes)
        found = {box['line']: box['box'] for box in boxes}
        row = [found[f'contact.{n}'] for n in range(8)]
        self.assertEqual(len({box[1] for box in row}), 2)
        self.assertEqual([box[0] for box in row].count(row[0][0]), 2)
        self.assertLess(max(box[2] for box in row), 612 - 36)
        self.assertLess(found['contact.7'][3], found['summary'][1])

    def test_a_section_can_have_another_name(self):
        doc = master()
        doc['sections'][0]['name'] = 'CAREER'
        self.assertIn('CAREER', self.text(resume.clean(doc)))
        self.assertNotIn(doc['sections'][0]['title'], self.text(resume.clean(doc)))
        doc['sections'][0]['name'] = ''
        self.assertEqual(self.request('/document/draft', dict(document=doc))[1]['violations'], [dict(at='section.0', text='Name this section')])

    def text(self, doc):
        with resume.pdf_lock, resume.pdfium.PdfDocument(resume.draw(doc)[0]) as file:
            return file[0].get_textpage().get_text_bounded()

    def test_bodies_must_match_the_route_schema(self):
        for path, body in [('/document/draft', dict(document=master(), extra=1)), ('/document/draft', dict(doc=master())),
                           ('/document/edit', dict(document=master())), ('/document/edit', dict(document=master(), instruction=['x'])),
                           ('/document/draft', dict(document=[]))]:
            self.assertEqual(self.request(path, body)[0], 422, (path, body))

    def test_malformed_documents_are_refused(self):
        for broken in [None, dict(master(), sections='x'), dict(master(), contact=[['only label']]),
                       dict(master(), headline=7), dict(master(), summary='x' * 5001)]:
            self.assertEqual(self.request('/document/draft', dict(document=broken))[0], 422, broken)
        doc = master()
        doc['sections'][0]['blocks'][1]['kind'] = 'image'
        self.assertEqual(self.request('/document/draft', dict(document=doc))[0], 422)


class Empty(Editing):
    def test_no_master_yet(self):
        db.connect().execute('DELETE FROM resume_versions')
        db.connect().execute('DELETE FROM pdfs')
        self.assertEqual(self.request('/document', None), (200, dict(latest=None, history=[])))
        status, found = self.request('/document/draft', dict(document=master()))
        self.assertEqual((status, found['latest']), (200, None))
        status, saved = self.request('/document', dict(base=0, label='First', document=master()))
        self.assertEqual((status, saved['number'], resume.versions()), (200, 1, [1]))


class Publish(Editing):
    def test_publish_keeps_known_fields_and_needs_a_label(self):
        doc = master()
        doc['extra'] = 'x'
        doc['sections'][0]['blocks'][1].update(core=True, id='client-7')
        self.assertEqual(self.request('/document', dict(base=1, label='  ', document=doc))[0], 422)
        status, saved = self.request('/document', dict(base=1, label='Brackets', document=doc))
        self.assertEqual((status, saved['number'], saved['label']), (200, 2, 'Brackets'))
        stored = resume.read(2)['document']
        self.assertNotIn('extra', stored)
        self.assertEqual(stored['sections'][0]['blocks'][1], dict(kind='paragraph', text=sound, date='', bullet=True, core=True))
        self.assertEqual(self.request('/document', dict(base=1, label='Stale', document=doc))[0], 409)
        self.assertEqual(resume.versions(), [2, 1])

    def test_suggestions_are_located(self):
        doc = master()
        doc['headline'] = 'Passionate engineer'
        doc['sections'][0]['blocks'][3]['text'] = 'Worked on search.'
        self.assertEqual([(found['at'], found['text'][:20]) for found in quality.advice(doc)],
                         [('headline', 'Banned phrase "Passi'), ('0.3', 'Banned phrase "Worke'), ('0.3', 'Bullet is under 8 wo')])


class Facts(unittest.TestCase):
    resume_text = '\n'.join([rag, sound, 'Staff Engineer  /  Billing Systems', 'Northwind Analytics', 'Senior Engineer, Example Utility',
                             'Mar 2022 – Present', '<b>Languages:</b> Python, SQL', 'Cut cost 40K a year.',
                             'Cut lookups from 45 minutes to 12.', 'Worked on Python search. It cut lookups from 45 minutes to 12.'])

    def setUp(self):
        self.enterContext(fixtures.workdir())

    def found(self, kind, before, after, instruction='Make it stronger'):
        return [issue.split('"')[1] for issue in editor.invented(after, kind, before, self.resume_text, instruction)]

    def test_new_facts_are_caught(self):
        cases = [
            ('experience bullet', rag, rag.replace('chunking', 'langchain and pytorch chunking'), ['LangChain', 'PyTorch']),
            ('experience bullet', rag, rag.replace('reranking', 'reranking on vllm'), ['vLLM']),
            ('technical skills line', '<b>Languages:</b> Python, SQL', '<b>Languages:</b> Python, SQL, langgraph, ray', ['LangGraph', 'Ray']),
            ('experience bullet', rag, 'Boeing search: chunking, hybrid retrieval and reranking over 10,000 documents.', ['Boeing']),
            ('experience bullet', rag, rag.replace('meter search', 'meter search for google'), ['Google']),
            ('experience bullet', rag, rag.replace('Owned', 'Owned Kafka-based'), ['Kafka']),
            ('experience bullet', sound, sound.replace('9 hours', '40K hours'), ['40K']),
            ('experience bullet', sound, sound.replace('batching writes', 'batching writes across twelve regions'), ['twelve']),
            ('experience bullet', sound, sound.replace('Cut invoice run time', 'Halved invoice run time'), ['halved']),
            ('experience bullet', sound, sound.replace('by partitioning', 'by a third by partitioning'), ['a third']),
            ('experience bullet', sound, sound + ' Saved 18% of regressions.', ['18%']),
            ('experience bullet', rag, 'Built Boeing search: chunking, hybrid retrieval and reranking over 10,000 documents.', ['Boeing']),
            ('experience bullet', rag, 'Red Hat search: chunking and reranking over 10,000 documents.', ['Red Hat']),
            ('experience bullet', 'Cut lookups from 45 minutes to 12.', 'Cut lookups from 45 minutes to 12 weeks.', ['12 weeks']),
            ('experience bullet', 'Cut lookups from 45 minutes to 12.', 'Cut lookups from 45 to 12.', ['45']),
            ('summary', 'Engineer for billing.', 'Engineer for billing over 11,000 documents.', ['11,000']),
            ('experience role', 'Senior Engineer, Example Utility', 'Staff Engineer, Example Utility', ['Staff']),
            ('experience role', 'Senior Engineer, Example Utility', 'Senior Engineer / tech lead, Example Utility', ['tech', 'lead']),
            ('experience employer', 'Northwind Analytics', 'Bluefin Payments', ['Bluefin', 'Payments']),
            ('date', 'Mar 2022 – Present', 'Mar 2019 – Present', ['2019']),
            ('date', 'Mar 2022 – Present', 'Jun 2019 – Mar 2022', ['Jun', '2019']),
            ('headline', 'Staff Engineer  /  Billing Systems', 'Principal Engineer  /  Billing Systems', ['Principal']),
        ]
        for kind, before, after, expected in cases:
            found = self.found(kind, before, after)
            self.assertTrue(set(expected) <= set(found), (after, found))

    def test_rewording_and_reformatting_pass(self):
        cases = [
            ('experience bullet', rag, 'Designed and owned RAG for meter search: chunking, hybrid retrieval and reranking over 10,000 documents.'),
            ('experience role', 'Senior Engineer, Example Utility', 'Example Utility  /  Senior Engineer'),
            ('contact', '+1 555-010-0199', '+1 (555) 010-0199'),
            ('date', 'Mar 2022 – Present', 'Mar 2022 to Present'),
            ('experience bullet', rag, rag.replace('Owned', 'Rebuilt')),
            ('experience bullet', rag, rag.replace('Owned', 'Co-developed')),
            ('experience bullet', 'Worked on Python search. It cut lookups from 45 minutes to 12.', 'Wrote Python search, cutting lookups from 45 minutes to 12 minutes.'),
            ('experience bullet', 'Cut lookups from 45 minutes to 12.', 'Cut lookups from 45 to 12 minutes.'),
            ('summary', 'Engineer for billing.', 'Engineer for billing. Owned search over 10,000 documents.'),
        ]
        for kind, before, after in cases:
            self.assertEqual(self.found(kind, before, after), [], after)

    def test_a_bigger_part_in_the_work_is_pointed_out(self):
        doc = dict(name='A', headline='', contact=[], summary='', sections=[dict(title='EXPERIENCE', blocks=[
            dict(kind='paragraph', text='Helped the data team move 60 jobs to Airflow.', date='', bullet=True)])])
        for after, asks, refused in (('Led the move of 60 data team jobs to Airflow.', False, True), ('Moved 60 data team jobs to Airflow.', True, False),
                                     ('Contributed to moving 60 data team jobs to Airflow.', False, False)):
            change, = editor.review(doc, [dict(op='rewrite', line='0.0', text=after, lines=[], after='')], 'Fix it')
            self.assertEqual(('check' in change, bool(change['issues'])), (asks, refused), after)

    def test_the_instruction_counts_as_a_source(self):
        self.assertEqual(self.found('experience bullet', rag, 'Owned RAG on Kafka and langchain across 12 regions.',
                                    'mention Kafka, LangChain and 12 regions'), [])
        self.assertEqual(self.found('experience role', 'Senior Engineer, Example Utility', 'Staff Engineer, Example Utility',
                                    'my title is now Staff Engineer'), [])


class Ask(Editing):
    def setUp(self):
        super().setUp()
        self.fake = anthropic_api.serve()
        Thread(target=self.fake.serve_forever, daemon=True).start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        self.enterContext(mock.patch.dict(os.environ, ANTHROPIC_BASE_URL=f'http://127.0.0.1:{self.fake.server_port}'))
        self.enterContext(mock.patch.dict(llm.config, retries=0))
        llm.update(dict(order=['anthropic'], keys=dict(anthropic=KEY), allowed=dict(anthropic=True)))

    def ask(self, instruction, doc=None):
        return self.request('/document/edit', dict(document=doc or master(), instruction=instruction))

    def test_not_allowed_sends_nothing_and_the_fit_read_switch_does_not_matter(self):
        self.assertFalse(llm.load()['enabled'])
        llm.update(dict(allowed=dict(anthropic=False)))
        status, found = self.ask('Put the phone area code in brackets')
        self.assertEqual((status, found['allowed'], self.fake.seen), (503, False, []))
        llm.update(dict(allowed=dict(anthropic=True)))
        self.assertEqual(self.ask('Put the phone area code in brackets')[0], 200)

    def test_proposal_is_reviewed_line_by_line(self):
        status, found = self.ask('Put the phone area code in brackets and make the RAG bullet stronger')
        self.assertEqual(status, 200)
        self.assertIn('[fake provider]', found['note'])
        changes = {change['line']: change for change in found['changes']}
        self.assertEqual(list(changes), ['contact.1', '0.2', '0.3'])
        self.assertEqual((changes['contact.1']['before'], changes['contact.1']['after'], changes['contact.1']['issues']),
                         ('+1 555-010-0199', '+1 (555) 010-0199', []))
        self.assertEqual((changes['0.2']['after'][:22], changes['0.2']['kind'], changes['0.2']['issues']),
                         ('Designed and owned RAG', 'experience bullet', []))
        self.assertEqual(changes['0.3']['issues'], ['Adds "12", which is not in this line or your instruction'])
        self.assertEqual(resume.versions(), [1])

    def test_only_the_document_lines_and_the_instruction_are_sent(self):
        Path('openings.json').write_text(json.dumps(dict(jobs=[dict(id='x', title='Secret posting title')])))
        self.ask('Make the RAG bullet stronger')
        body = self.fake.seen[0]['body']
        self.assertEqual(body['system'][0]['text'], editor.system)
        sent = body['messages'][0]['content']
        self.assertEqual(sent, 'Résumé lines:\n<resume>\n' + '\n'.join('\t'.join(line) for line in editor.lines(resume.clean(master())))
                         + '\n</resume>\n\nPage: the résumé fits on one page as it is.\n\nPage: the résumé fits on two pages as it is.\n\nInstruction:\nMake the RAG bullet stronger')
        self.assertIn('0.0.date\tdate\t2020 – 2024', sent)
        self.assertNotIn('mailto:', sent)
        self.assertNotIn('Ada Example', sent)
        self.assertNotIn('Secret', sent)

    def test_unknown_lines_unchanged_lines_and_gate_failures(self):
        self.fake.script.append(json.dumps(dict(note='n', pages='any', fix_wording=False, changes=[
            canned.change('rewrite', '9.9', 'Anything'), canned.change('rewrite', 'summary', master()['summary']),
            canned.change('rewrite', '0.3', 'Moved meter ingestion to a queue that seamlessly bills late readings.'),
            canned.change('rewrite', 'headline', '<b>Staff Engineer')])))
        found = self.ask('Tighten the last bullet')[1]
        self.assertEqual([(change['line'], len(change['issues'])) for change in found['changes']], [('0.3', 1), ('headline', 1)])
        self.assertIn('seamlessly', found['changes'][0]['issues'][0])
        self.assertEqual(found['changes'][1]['issues'], ['A bold tag is not closed'])

    def test_provider_failures_leave_the_editor_usable(self):
        self.fake.script.append('401')
        status, found = self.ask('Make the RAG bullet stronger')
        self.assertEqual((status, found['reason'], found['allowed']), (503, 'Claude API: The key was rejected.', True))
        self.fake.script.append('invalid')
        self.assertEqual(self.ask('Make the RAG bullet stronger')[0], 502)
        self.assertEqual(self.request('/document/draft', dict(document=master()))[0], 200)

    def test_a_target_is_edited_through_the_same_path(self):
        doc = self.request('/document/copy?target=genai', None)[1]['document']
        status, found = self.ask('Make the RAG bullet stronger', doc)
        self.assertEqual(status, 200)
        self.assertTrue(found['changes'])
        self.assertLessEqual({change['line'] for change in found['changes']}, {at for at, _, _ in editor.lines(resume.clean(doc))})

    def test_instruction_is_required_and_bounded(self):
        for instruction in ['', '   ', 'x' * 501, 7]:
            self.assertEqual(self.ask(instruction)[0], 422)
        self.assertEqual(self.fake.seen, [])


if __name__ == '__main__':
    unittest.main()
