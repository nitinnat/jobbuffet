import json
import re
import sys
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

import pypdfium2 as pdfium
from reportlab.pdfgen.canvas import Canvas

import fixtures  # noqa: F401  (puts the backend on the path)
import application
import bidi
import eligibility
import kit
import quality
import resume
import resume_file
import resume_json
import script
import server
import sponsors
import user

sys.path.insert(0, str(Path(__file__).with_name('fakes')))
import scripts

# their letters run from the right; what a program makes of a row that mixes them with Latin words varies
turned = 'Hebrew', 'Arabic', 'Persian'


def bare(text):
    return unicodedata.normalize('NFC', re.sub(r'\s+', '', resume.tag.sub('', text)))


def read(content):
    with resume.pdf_lock, pdfium.PdfDocument(content) as file:
        return ''.join(page.get_textpage().get_text_range() for page in file)


def spans(content):
    with resume.pdf_lock, pdfium.PdfDocument(content) as file:
        return [span for page in file for span in resume.spans(page)]


def texts(doc):
    return {at: unicodedata.normalize('NFC', resume.tag.sub('', value)) for at, value, kind in resume.fields(doc) if kind != 'url' and value}


class Drawn(unittest.TestCase):
    def test_every_script_reads_back_as_written(self):
        for language in scripts.people:
            for make in (scripts.document, scripts.english):
                doc = make(language)
                with self.subTest(language, make=make.__name__):
                    self.assertEqual(resume.problems(doc), [])
                    content, room = resume.draw(doc)
                    self.assertGreater(room, 0)
                    self.assertLess(len(content), 60_000)
                    found = bare(read(content))
                    # a role that wraps has its dates beside the first row
                    for text in [doc['name']] if language in turned else [text for text in resume.shown(doc) if text != doc['sections'][0]['blocks'][0]['text']]:
                        self.assertIn(bare(text), found)

    def test_every_script_survives_being_uploaded_again(self):
        for language in scripts.people:
            if language == 'Symbols':  # they part a contact row
                continue
            for make in (scripts.document, scripts.english):
                doc = make(language)
                with self.subTest(language, make=make.__name__):
                    found = texts(resume_file.read('pdf', resume.draw(doc)[0])['document'])
                    # the reader puts the school before a degree it does not know
                    self.assertEqual({at: text for at, text in found.items() if at != '1.0'}, {at: text for at, text in texts(doc).items() if at != '1.0'})
                    again = resume_file.read('json', json.dumps(resume_json.write(doc), ensure_ascii=False).encode())['document']
                    self.assertEqual(texts(again), texts(doc))

    def test_sizes_and_weights_fill_the_row_and_read_back(self):
        for language, (_, _, sentence) in scripts.people.items():
            speech = script.Speech([sentence])
            for size in (9, 10.6, 14, 26):
                for bold in (False, True):
                    with self.subTest(language, size=size, bold=bold):
                        canvas = Canvas(None, pagesize=(612, 792))
                        text = script.Text(sentence, size, speech, bold, 200)
                        text.draw(canvas, 40, 700, 200, text.above + text.below)
                        self.assertLessEqual(max(text.widths), 200)
                        self.assertGreater(len(text.rows), 1)
                        content = canvas.getpdfdata()
                        self.assertEqual(''.join(bare(part) for row in text.rows for _, part in row), bare(sentence))
                        if language not in turned:
                            self.assertIn(bare(sentence), bare(read(content)))
                        for span in spans(content):
                            self.assertGreaterEqual(span['box'][0], 39, span)
                            self.assertLessEqual(span['box'][2], 242, span)

    def test_a_resume_helvetica_prints_carries_no_font(self):
        doc = scripts.document('Polish')
        plain = json.loads(json.dumps(doc, ensure_ascii=False).translate(str.maketrans('ŻąłęćŹźóńżśĄŁĘŃŚŻ', 'ZalecZzonzsALENSZ')))
        for text in ('Zoë Müller → Lead ✓', 'α β ≤ 5'):
            self.assertNotIn(b'FontFile2', resume.draw(dict(plain, summary=text))[0])
        self.assertIn(b'FontFile2', resume.draw(doc)[0])
        # a date no block shows does not count
        plain['sections'][0]['blocks'][1]['date'] = 'Łódź'
        self.assertNotIn(b'FontFile2', resume.draw(plain)[0])

    def test_what_printed_before_has_a_font_here_too(self):
        lost = [chr(code) for code in range(0x10000) if not 0xd800 <= code < 0xf900 and script.printed(chr(code)) and script.lacking(chr(code))]
        self.assertEqual(lost, [])

    def test_a_long_resume_turns_the_page_and_tightens(self):
        for language in ('Arabic', 'Hindi', 'Japanese', 'Thai'):
            with self.subTest(language):
                doc = scripts.document(language)
                doc['sections'][0]['blocks'] += [doc['sections'][0]['blocks'][1]] * 30
                self.assertLess(resume.draw(doc)[1], 0)
                two = resume.laid(doc, pages=2)
                self.assertEqual((resume.measured(two)['over'], resume.measured(two)['pages']), (0, 2))
                self.assertLess(resume.measured(resume.laid(doc, tight=8))['over'], resume.measured(doc)['over'])
                self.assertEqual(len(resume.page_images(resume.draw(two)[0])), 2)

    def test_a_resume_that_reads_from_the_right_is_mirrored(self):
        boxes = []
        resume.draw(scripts.document('Arabic'), boxes)
        placed = {box['line']: box['box'] for box in boxes}
        self.assertEqual({round(placed[at][2]) for at in ('headline', 'summary', '0.0', 'contact.0')}, {572})
        self.assertEqual((round(placed['0.1'][2]), placed['0.0.date'][0]), (559, 40))
        boxes = []
        resume.draw(scripts.english('Arabic'), boxes)
        self.assertEqual({box['box'][0] for box in boxes if box['line'] in ('headline', 'summary', '0.0', 'contact.0')}, {40})

    def test_the_projects_page_prints_every_script(self):
        name, role, sentence = scripts.people['Tamil']
        with mock.patch.dict(kit.portfolio, {'one': dict(name=role, kind='கருவி', detail=quality.plain(sentence))}, clear=True), fixtures.workdir():
            found = bare(read(kit.with_projects(resume.draw(scripts.document('Tamil'))[0], name, ['one'])))
        self.assertGreater(found.count(bare(name)), 1)
        self.assertIn(bare('கருவி'), found)


class Refused(unittest.TestCase):
    def test_a_character_no_font_has_stops_a_publish_by_name(self):
        doc = dict(scripts.document('Chinese'), headline='Scribe 𓀀 𓀀 \ue123')
        self.assertEqual(resume.problems(doc), [dict(at='headline', text='Can’t be printed: 𓀀 (U+13000), \ue123 (U+E123)')])

    def test_variants_and_hidden_characters_print_as_their_letters(self):
        speech = script.Speech(['Ł'])
        for text, shown in (('oﬀer Ł', 'offer Ł'), ('a\u200bb\ufeff Łc\u00adk', 'ab Łck'), ('Łu\u0301', 'Łú'), ('Ｇｏ Ł', 'Ｇｏ Ł')):
            self.assertEqual(''.join(part for _, part in script.Text(text, 10, speech).rows[0]), shown)

    def test_a_row_cut_inside_a_word_is_said(self):
        doc = scripts.document('Thai')
        self.assertEqual(resume.measured(doc)['loose'], [])
        doc['summary'] = quality.plain(scripts.people['Thai'][2]).replace(' ', '') * 3
        self.assertEqual(resume.measured(doc)['loose'], [('summary', 'Rows may break inside a word: Thai')])


class Rows(unittest.TestCase):
    def rows(self, text, width):
        return [''.join(part for _, part in row) for row in script.Text(text, 10, script.Speech([text]), width=width).rows]

    def test_a_row_breaks_where_the_script_allows(self):
        self.assertEqual(self.rows('负责支付系统，处理交易。', 60), ['负责支付系', '统，处理交', '易。'])
        for width in range(30, 120, 3):
            for row in self.rows('用（测试）系统，处理「交易」。快速、稳定！コーヒーをちょっと', width):
                self.assertNotIn(row[0], script.closing)
                self.assertNotIn(row[-1], script.opening)
        self.assertTrue(all(' '.join(self.rows('결제 시스템을 다시 작성', width)) == '결제 시스템을 다시 작성' for width in (60, 80, 100)))

    def test_a_row_without_room_still_ends(self):
        doc = scripts.document('Japanese')
        doc['sections'][0]['blocks'][0]['date'] = '二〇一九年四月' * 10
        self.assertIn('Too long', resume.problems(doc)[0]['text'])
        self.assertLess(resume.draw(doc)[1], 700)

    def test_mixed_text_is_ordered_as_it_is_read(self):
        def seen(text, base):
            levels = bidi.levels(text, base)
            return ''.join(bidi.mirrored.get(text[at], text[at]) if levels[at] % 2 else text[at] for at in bidi.order(levels))
        for text, base, shown in (
                ('אבג 12 דה', 1, 'הד 12 גבא'), ('abc אבג 12, דה def', 0, 'abc הד ,12 גבא def'), ('אב (Go, C) ג', 1, 'ג (Go, C) בא'),
                ('Go (אב) x', 0, 'Go (בא) x'), ('ab אב.', 0, 'ab בא.'), ('אב ab.', 1, '.ab בא'), ('خطا ۳۵٪ ب', 1, 'ب ٪۳۵ اطخ')):
            self.assertEqual(seen(text, base), shown, text)

    def test_the_east_asian_shapes_follow_the_language(self):
        for language, name in (('Chinese', 'zh'), ('Traditional Chinese', 'zh'), ('Japanese', 'ja'), ('Korean', 'ko')):
            self.assertEqual(script.Speech(resume.shown(scripts.document(language))).east, name, language)
        self.assertEqual(script.Speech(['高级软件工程师，晨星科技有限公司，日语（にほんご）良好，负责支付系统与上线后的值班与复盘。']).east, 'zh')


class Named(unittest.TestCase):
    def test_a_file_is_named_in_the_script_of_the_person(self):
        self.assertEqual(kit.file_name('Łukasz Żółć', 'Ørsted', 'Engineer (Remote)'), 'Lukasz-Zolc-Orsted-Engineer.pdf')
        self.assertEqual(kit.file_name('欧阳雨桐', 'Acme, Inc.', 'Engineer'), '欧阳雨桐-Acme-Inc-Engineer.pdf')
        self.assertEqual(kit.file_name('श्रद्धा त्रिवेदी', None, 'Engineer'), 'श्रद्धा-त्रिवेदी-Engineer.pdf')
        self.assertEqual(server.inline('Ada-Example.pdf'), 'inline; filename="Ada-Example.pdf"')
        self.assertEqual(server.inline('王.pdf'), "inline; filename*=UTF-8''%E7%8E%8B.pdf")

    def test_employers_in_other_scripts_are_told_apart(self):
        names = ['晨星科技', '北风科技', 'Северный Ветер', 'नेरुदा टेक', 'شركة المنارة']
        self.assertEqual(len({sponsors.normalize(name) for name in names} - {''}), len(names))
        self.assertEqual(sponsors.normalize('СЕВЕРНЫЙ  ветер'), sponsors.normalize('Северный Ветер'))
        self.assertEqual((sponsors.normalize('Initech AI, Inc.'), sponsors.normalize('Nestlé')), ('initech', 'nestle'))
        with fixtures.workdir(), mock.patch.object(user, 'blocked', lambda: [user.bare('晨星科技')]):
            self.assertEqual(['Blocked company' in str(eligibility.check(name, 'Engineer', 'Remote')) for name in ('晨星科技有限公司', 'Initech', '北风科技')],
                             [True, False, False])

    def test_wording_rules_do_not_count_spaces_in_a_script_without_them(self):
        self.assertEqual(quality.wording('重写支付系统并负责上线后的值班与复盘', True), [])
        self.assertEqual(quality.wording('ลดเวลาการประมวลผลด้วยระบบใหม่', True), [])
        self.assertIn('under 8 words', quality.wording('重写系统', True)[0])
        self.assertIn('verb and a tool', quality.wording('Used Kubernetes, and then moved the whole of the team there', True)[0])
        self.assertEqual(quality.wording('Führte Zahlungssystem ein, und die ganze Gruppe nutzte es bald danach', True), [])

    def test_a_name_with_the_family_first_is_to_be_checked(self):
        for name, check in (('小野寺 さくら', True), ('欧阳雨桐', True), ('Ada Example', False)):
            with fixtures.workdir(), mock.patch.object(user, 'current', lambda: dict(name=name, links=dict(github=''))), mock.patch.object(application.answers, 'written', lambda job: {}):
                self.assertEqual(application.facts(dict(id='x'))['first']['check'], check, name)


if __name__ == '__main__':
    unittest.main()
