import subprocess
import time
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest import mock

import fixtures
import resume
import resume_file
import resume_layout

# invented résumés, printed by Chromium and LibreOffice
samples = Path(__file__).parent / 'resumes'
word = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def pasted(text):
    return resume_file.read('text', text.encode())


def experience(text):
    found = pasted(f'Riley Example\nriley@example.com\n\nEXPERIENCE\n{text}')
    blocks = found['document']['sections'][0]['blocks']
    return [(block['text'], block['date']) if block['kind'] == 'role' else block['text'] for block in blocks], found['check']


def packed(body, **parts):
    archive = BytesIO()
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as found:
        found.writestr('word/document.xml', f'<w:document {word}><w:body>{body}</w:body></w:document>')
        for name, text in parts.items():
            found.writestr(f'word/{name}.xml', text)
    return archive.getvalue()


def paragraph(text):
    return f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p>'


def section(document, title):
    return next(section['blocks'] for section in document['sections'] if section['title'] == title)


class Files(unittest.TestCase):
    def read(self, name):
        path = samples / name
        found = resume_file.ask('pdf' if path.suffix == '.pdf' else 'docx', path.read_bytes())
        self.assertEqual(resume.clean(found['document']), found['document'])
        return found

    def test_a_sidebar_keeps_its_own_sections(self):
        found = self.read('sidebar.pdf')
        document = found['document']
        self.assertEqual((document['name'], document['headline'], found['check']), ('Zoë Brännström', 'Product Designer', []))
        self.assertEqual([label for label, _ in document['contact']], ['Minneapolis, MN', '+1 555 010 0133', 'zo.t03@example.com', 'zoe-brannstrom.example.com'])
        self.assertEqual([section['title'] for section in document['sections']], ['EXPERIENCE', 'EDUCATION', 'TECHNICAL SKILLS', 'LANGUAGES'])
        roles = [(block['text'], block['date']) for block in section(document, 'EXPERIENCE') if block['kind'] == 'role']
        self.assertEqual(roles, [('Lead Product Designer, Fernhollow Clinics, Minneapolis, MN', '2022 – Present'),
                                 ('Product Designer, Waymark Travel, Remote', '2019 – 2022'),
                                 ('UX Researcher, Studio Nordlys, Duluth, MN', '2017 – 2019')])
        self.assertIn('Launched self-serve onboarding, raising activation in the first week from 31% to 46%.',
                      [block['text'] for block in section(document, 'EXPERIENCE') if block['bullet']])
        self.assertEqual([block['text'] for block in section(document, 'TECHNICAL SKILLS')],
                         ['Product: Roadmapping, User interviews, A/B testing', 'Tools: Jira, Amplitude, Figma, Excel'])

    def test_two_pages_read_as_one_without_their_header_and_page_numbers(self):
        document = self.read('two-pages.pdf')['document']
        blocks = section(document, 'EXPERIENCE')
        self.assertEqual([sum(block['kind'] == kind for block in blocks) for kind in ('role', 'paragraph')], [4, 18])
        self.assertEqual(blocks[-1]['text'], 'Ran the incident review program for the platform group and published a write-up for each outage.')
        self.assertEqual([(block['text'], block['date']) for block in section(document, 'EDUCATION')],
                         [('M.S. Computer Engineering, Front Range Institute of Technology, Boulder, CO', '2012'), ('B.S. Mathematics, Prairie View College, Omaha, NE', '2010')])
        self.assertNotIn('Page', str(document))

    def test_a_short_line_keeps_its_bullet_beside_a_longer_one(self):
        bullet = lambda text: f'<w:p><w:pPr><w:pStyle w:val="ListBullet"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>'
        head = lambda text: f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>'
        body = (paragraph('Robin Example') + paragraph('robin@example.com')
                + head('Volunteering') + bullet('Mentor, Sample Meetup, 2022 - Present')
                + head('Awards') + bullet('Operations Award, 2022') + bullet('Example Outfitters Award for the demand forecast that cut stockouts, 2021')
                + head('Certifications') + bullet('Tableau Certified Data Analyst, 2022'))
        document = resume_file.ask('docx', packed(body))['document']
        self.assertEqual({s['title']: [block['bullet'] for block in s['blocks']] for s in document['sections']},
                         dict(VOLUNTEERING=[True], AWARDS=[True, True], CERTIFICATIONS=[False]))

    def test_a_word_file(self):
        document = self.read('word.docx')['document']
        self.assertEqual((document['name'], document['headline'], document['summary']),
                         ('Anneliese Vorhees', 'Analytics Engineer', 'Analytics engineer who keeps one definition of every metric.'))
        self.assertEqual(document['contact'][3], ['linkedin.com/in/avorhees', 'https://www.linkedin.com/in/avorhees'])
        self.assertEqual([(block['text'], block['date']) for block in section(document, 'EXPERIENCE') if block['kind'] == 'role'],
                         [('Analytics Engineer, Schuylkill Energy, Philadelphia, PA', 'April 2022 - Present'),
                          ('Business Intelligence Analyst, Liberty Parcel Co., Camden, NJ', 'May 2019 - March 2022')])

    def test_the_apps_own_pdf_comes_back(self):
        original = fixtures.load('original.json')
        found = resume_file.ask('pdf', resume.render(original))['document']
        for before, after in zip(original['sections'][:2], found['sections']):
            self.assertEqual([(block['text'].replace('<b>', '').replace('</b>', ''), block['date'], block['bullet']) for block in before['blocks']],
                             [(block['text'], block['date'], block['bullet']) for block in after['blocks']])
        self.assertEqual((found['contact'], found['headline']), (original['contact'], 'Senior Software Engineer / Search and Demand Forecasting'))


class Roles(unittest.TestCase):
    done = 'Did a big thing for the group with care.'

    def test_a_role_is_named_in_any_order_over_one_to_three_lines(self):
        for head, expected in [
            ('Senior Engineer, Contoso, Seattle, WA    Jan 2020 – Present', ('Senior Engineer, Contoso, Seattle, WA', 'Jan 2020 – Present')),
            ('Contoso | Senior Engineer | Remote | 01/2020 - 05/2022', ('Senior Engineer, Contoso, Remote', '01/2020 - 05/2022')),
            ('Senior Engineer\nContoso (Remote)\nJanuary 2020 to Present', ('Senior Engineer, Contoso, Remote', 'January 2020 to Present')),
            ('2018 – 2020\nContoso — Austin, TX\nDirector, Data Platform', ('Director, Data Platform, Contoso, Austin, TX', '2018 – 2020')),
            ('Engineering Intern at Contoso (Summer 2019)', ('Engineering Intern, Contoso', 'Summer 2019')),
            ('Contoso Ltd., Senior Consultant, Leeds, England, Sept. 2018 – Aug. 2021', ('Senior Consultant, Contoso Ltd., Leeds, England', 'Sept. 2018 – Aug. 2021'))]:
            self.assertEqual(experience(f'{head}\n• {self.done}'), ([expected, self.done], []), head)

    def test_a_company_above_several_titles_belongs_to_each(self):
        blocks, _ = experience(f'CONTOSO, Seattle, WA\nSenior Engineer (2020 – Present)\n• {self.done}\nEngineer (2018 – 2020)\n• {self.done}\n'
                               f'FABRIKAM, Austin, TX\nAnalyst (2016 – 2018)\n• {self.done}')
        self.assertEqual(blocks[::2], [('Senior Engineer, CONTOSO, Seattle, WA', '2020 – Present'), ('Engineer, CONTOSO, Seattle, WA', '2018 – 2020'),
                                       ('Analyst, FABRIKAM, Austin, TX', '2016 – 2018')])

    def test_what_it_is_unsure_of_is_marked_and_nothing_is_guessed(self):
        self.assertEqual(experience(f'Community Wrangler\nPlover\n2013 – 2015\n• {self.done}'), ([('Community Wrangler, Plover', '2013 – 2015'), self.done], ['0.0']))
        self.assertEqual(experience(f'Engineer, Contoso\n• {self.done}'), ([('Engineer, Contoso', ''), self.done], ['0.0.date']))

    def test_a_date_in_a_sentence_is_not_the_roles(self):
        blocks, _ = experience('Engineer, Contoso, 2018 – 2020\nRan the platform since 2019 and moved it to new hosts without downtime.')
        self.assertEqual(blocks[1], 'Ran the platform since 2019 and moved it to new hosts without downtime.')

    def test_wrapped_lines_join_and_a_hyphen_goes_only_where_the_break_put_it(self):
        reader = resume_file.Reader(resume_layout.pasted('engineering')[0])
        for before, after, joined in [('the engi-', 'neering group', 'the engineering group'), ('a write-', 'up for each', 'a write-up for each'),
                                      ('end-to-', 'end tests', 'end-to-end tests'), ('2019 -', 'Present', '2019 - Present'), ('one', 'two', 'one two')]:
            self.assertEqual(reader.join(before, after)[0], joined)

    def test_no_words_are_lost_or_added(self):
        text = ('Riley Example\nPlatform person | Lakeview\nriley@example.com | (555) 010-0123 | riley.example.com\nSome words about me.\n\nEXPERIENCE\nThing Doer; Plover; 1999\n'
                '• Did it.\nstray words here\n\nODDS AND ENDS\nzither, kazoo\n\nSKILLS\nGo\nRust\nMaking: tea, toast\n')
        words = lambda text: set(resume_file.re.findall(r'\w+', text.lower()))
        document = pasted(text)['document']
        everything = ' '.join([document['name'], document['headline'], document['summary'], *(label for label, _ in document['contact']),
                               *(f"{section['title']} {block['text']} {block['date']}" for section in document['sections'] for block in section['blocks'])])
        self.assertEqual(words(everything) - {'technical'}, words(text))


class Letters(unittest.TestCase):
    def line(self, *found):
        chars, at = [], 0
        for char, gap in found:
            at += gap
            chars.append(dict(char=char, x0=at, x1=at + 5, y=100, size=10, bold=False, spaces=0, likely=False))
            at += 5
        return [cell.text for cell in resume_layout.cells(dict(chars=chars))]

    def test_gaps_make_words_and_cells_and_letter_spacing_does_not(self):
        self.assertEqual(self.line(*zip('atop', (0, 0, 2.5, 0))), ['at op'])
        self.assertEqual(self.line(*zip('SKILLS', (0, 3, 3, 3, 3, 3))), ['SKILLS'])
        self.assertEqual(self.line(*zip('ab21', (0, 0, 80, 0))), ['ab', '21'])

    def test_an_accent_drawn_on_its_own_joins_its_letter(self):
        letter = lambda char, x0: dict(char=char, x0=x0, x1=x0 + 5, y=100, size=10, spaces=0)
        mark = letter('´', 10)
        self.assertTrue(resume_layout.combine(mark, letter('ı', 10)))
        self.assertEqual(mark['char'], 'í')
        self.assertFalse(resume_layout.combine(letter('´', 10), letter('e', 20)))

    def test_ligatures_are_letters(self):
        self.assertEqual(resume_layout.tidy('e\ufb03cient o\ufb00er'), 'efficient offer')


class Untrusted(unittest.TestCase):
    def refused(self, kind, content):
        with self.assertRaises(resume_file.Unreadable):
            resume_file.ask(kind, content)

    def test_entities_are_refused_in_any_encoding(self):
        text = f'<!DOCTYPE x [<!ENTITY a "aaaa">]><w:document {word}><w:body>{paragraph("&a;")}</w:body></w:document>'
        for content in (text.encode(), ('<?xml version="1.0" encoding="utf-16"?>' + text).encode('utf-16')):
            archive = BytesIO()
            with zipfile.ZipFile(archive, 'w') as found:
                found.writestr('word/document.xml', content)
            self.refused('docx', archive.getvalue())

    def test_a_part_that_unpacks_too_large_is_refused(self):
        self.refused('docx', packed(paragraph('a' * 11_000_000)))

    def test_large_and_odd_files_end_quickly_within_the_editors_limits(self):
        styles = f'<w:styles {word}><w:style w:styleId="a"><w:basedOn w:val="a"/></w:style></w:styles>'
        for kind, content in [('docx', packed(paragraph('ab') * 100_000)), ('docx', packed(paragraph('a' * 9_000_000))),
                              ('docx', packed('<w:tbl><w:tr><w:tc>' * 2000 + paragraph('x') + '</w:tc></w:tr></w:tbl>' * 2000)),
                              ('docx', packed('<w:p><w:pPr><w:pStyle w:val="a"/></w:pPr><w:r><w:t>hello</w:t></w:r></w:p>', styles=styles)),
                              ('text', b'Aa Bb ' * 4900), ('text', b'a-' * 14_000), ('text', b'Experience\n' + b'- a b\n' * 4800),
                              ('text', b''.join(b'%s projects\nab cd\n' % name for name in (b'Main', b'Other', b'Side') * 40)), ('text', b'word. ' * 4900)]:
            start = time.monotonic()
            found = resume_file.ask(kind, content)
            self.assertLess(time.monotonic() - start, 10)
            if found['document']:
                self.assertEqual(resume.clean(found['document']), found['document'])

    def test_a_file_that_takes_too_long_is_refused(self):
        with mock.patch.object(resume_file.subprocess, 'run', side_effect=subprocess.TimeoutExpired('python', 20)):
            self.refused('pdf', b'%PDF')


if __name__ == '__main__':
    unittest.main()
