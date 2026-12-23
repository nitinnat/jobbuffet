import json
import os
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest import mock

import db
import editor
import llm
import quality
import resume
import studio
from test_editor import KEY, Editing, anthropic_api, master
from test_resume import bullet


class Layout(unittest.TestCase):
    def setUp(self):
        self.doc = resume.clean(master())
        self.found = studio.layout(self.doc)
        self.boxes = {line['line']: line['box'] for line in self.found['lines']}

    def middle(self, at):
        left, top, right, bottom = self.boxes[at]
        return (left + right) / 2, (top + bottom) / 2

    def target(self, *rects):
        return [line['line'] for line in studio.covered(self.found['lines'], studio.rectangles(list(rects)))]

    def test_every_editor_line_has_a_box_in_reading_order(self):
        self.assertEqual([line['line'] for line in self.found['lines']], [at for at, _, _ in editor.lines(self.doc)])
        tops = [self.boxes[at][1] for at in ['headline', 'summary', '0.0', '0.1', '0.2', '0.3', '1.0']]
        self.assertEqual(tops, sorted(tops))
        for left, top, right, bottom in self.boxes.values():
            self.assertTrue(0 <= left < right <= 612 and 0 <= top < bottom <= 792)

    def test_each_text_span_sits_inside_the_box_of_its_line(self):
        rag = self.boxes['0.2']
        inside = [span['text'] for span in self.found['spans']
                  if rag[0] - 1 <= span['box'][0] and span['box'][2] <= rag[2] + 1 and rag[1] - 1 <= span['box'][1]
                  and span['box'][3] <= rag[3] + 1]
        self.assertEqual(' '.join(inside).split(), quality.plain(self.doc['sections'][0]['blocks'][2]['text']).split())

    def test_a_box_around_one_bullet_targets_that_bullet_only(self):
        left, top, right, bottom = self.boxes['0.2']
        self.assertEqual(self.target([left - 6, top - 1, right + 6, bottom + 1]), ['0.2'])
        x, y = self.middle('0.2')
        self.assertEqual(self.target([x - 20, y - 2, x + 20, y + 2]), ['0.2'])

    def test_grazing_the_next_line_does_not_target_it(self):
        _, top, _, bottom = self.boxes['0.2']
        self.assertEqual(self.target([40, top, 400, self.boxes['0.3'][1] + 1]), ['0.2'])
        self.assertEqual(self.target([40, self.boxes['0.1'][3] - 1, 400, bottom]), ['0.2'])

    def test_a_box_across_lines_targets_each_and_the_direction_does_not_matter(self):
        top, bottom = self.boxes['0.1'][1] + 4, self.boxes['0.3'][3] - 4
        self.assertEqual(self.target([560, bottom, 50, top]), ['0.1', '0.2', '0.3'])

    def test_role_title_and_date_are_separate_targets(self):
        date = self.boxes['0.0.date']
        self.assertEqual(self.target([date[0] - 2, date[1], 580, date[3]]), ['0.0.date'])
        self.assertEqual(self.target(self.boxes['0.0']), ['0.0'])
        self.assertEqual(self.target([40, date[1], 580, date[3]]), ['0.0', '0.0.date'])

    def test_contact_items_and_margins(self):
        self.assertEqual(self.target(self.boxes['contact.1']), ['contact.1'])
        self.assertEqual(self.target([0, 0, 30, 792], [580, 0, 612, 792], [40, 770, 572, 792]), [])

    def test_text_selection_rectangles_map_to_their_lines(self):
        spans = [span['box'] for span in self.found['spans'] if span['text'].startswith(('Owned RAG', 'Moved meter'))]
        self.assertEqual(self.target(*spans), ['0.2', '0.3'])

    def test_a_wrapped_bullet_is_one_target(self):
        long = 'Moved meter ingestion to an event queue so late readings are billed in the next cycle; ' * 2
        doc = resume.clean(master())
        doc['sections'][0]['blocks'].append(bullet(long.strip()))
        lines = studio.layout(doc)['lines']
        box = next(line['box'] for line in lines if line['line'] == '0.4')
        self.assertGreater(box[3] - box[1], 25)
        self.assertEqual([line['line'] for line in studio.covered(lines, [[300, box[3] - 6, 310, box[3] - 2]])], ['0.4'])

    def test_bad_rectangles_are_refused(self):
        for value in [None, [], [[1, 2, 3]], [['a', 1, 2, 3]], [[0, 0, 1, 1]] * 201]:
            with self.assertRaises(ValueError):
                studio.rectangles(value)


class Routes(Editing):
    def test_target_and_layout_routes(self):
        status, found = self.request('/studio/layout', dict(document=master()))
        self.assertEqual((status, len(found['lines'])), (200, len(list(editor.lines(resume.clean(master()))))))
        box = next(line['box'] for line in found['lines'] if line['line'] == '0.2')
        self.assertEqual(self.request('/studio/target', dict(document=master(), boxes=[box])), (200, dict(lines=['0.2'])))
        self.assertEqual(self.request('/studio/target', dict(document=master(), boxes='all'))[0], 422)
        self.assertEqual(self.request('/studio/history', None), (200, []))


class Edit(Editing):
    def setUp(self):
        super().setUp()
        self.fake = anthropic_api.serve()
        Thread(target=self.fake.serve_forever, daemon=True).start()
        self.addCleanup(self.fake.server_close)
        self.addCleanup(self.fake.shutdown)
        self.enterContext(mock.patch.dict(os.environ, ANTHROPIC_BASE_URL=f'http://127.0.0.1:{self.fake.server_port}'))
        llm.update(dict(order=['anthropic'], keys=dict(anthropic=KEY), allowed=dict(anthropic=True)))

    def edit(self, lines, target=''):
        return self.request('/studio/edit', dict(document=master(), instruction='Make the RAG bullet stronger', lines=lines,
                                                 target=target, base=1))

    def test_targeted_request_is_scoped_and_kept_in_history(self):
        status, found = self.edit(['0.2'], 'Owned RAG for meter search')
        self.assertEqual((status, [change['line'] for change in found['changes']]), (200, ['0.2']))
        self.assertIn('Change only these lines: 0.2\n\nInstruction:', self.fake.seen[0]['body']['messages'][0]['content'])
        self.assertEqual(self.edit([])[1]['changes'][1]['line'], '0.3')
        self.assertEqual(self.edit(['9.9'])[0], 422)
        rows = studio.history()
        self.assertEqual([(row['target'], row['lines'], row['base'], len(row['changes'])) for row in rows],
                         [('Whole résumé', [], 1, 2), ('Owned RAG for meter search', ['0.2'], 1, 1)])
        self.assertEqual(self.request('/studio/history', None)[1], rows)
        db.ready.clear()
        self.assertEqual(studio.history(), rows)


class History(unittest.TestCase):
    def test_the_json_history_comes_first_to_last_and_new_edits_go_in_front(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.enterContext(tempfile.TemporaryDirectory()))
        old = [dict(base=2, status=200, note=None, changes=[]), dict(base=1, status=503, note='No provider', changes=[])]
        Path('studio-history.json').write_text(json.dumps(old))
        for base in (3, 4):
            studio.record(dict(base=base, status=200, changes=[]))
        self.assertEqual(studio.history(), [dict(base=4, status=200, changes=[]), dict(base=3, status=200, changes=[]), *old])


if __name__ == '__main__':
    unittest.main()
