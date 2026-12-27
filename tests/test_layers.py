import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import changes
import discover
import kit
import layers
import resume
from test_editor import Editing, master, rag
from test_resume import bullet, fixture_summary, plainer, posting, sound

grid = 'Indexed the support archive so agents answer from every past ticket instead of the newest ones.'


def keyed(doc):
    doc = copy.deepcopy(doc)
    for section in doc['sections']:
        for b, block in enumerate(section['blocks']):
            block['key'] = f"{section['title']}.{b}"
    return doc


def texts(doc, title='EXPERIENCE'):
    return [block['text'] for section in doc['sections'] if section['title'] == title for block in section['blocks']]


class Merge(unittest.TestCase):
    def setUp(self):
        self.base = keyed(master())

    def edit(self, change):
        edited = copy.deepcopy(self.base)
        change(edited)
        return layers.diff(self.base, edited)

    def test_untouched_lines_follow_the_master_and_edited_ones_stay(self):
        layer = self.edit(lambda doc: (doc.update(headline='Staff Engineer  /  Search'),
                                       doc['sections'][0]['blocks'][1].update(text=grid)))
        newer = copy.deepcopy(self.base)
        newer['summary'] = 'Builds billing and search systems for 40 regional utilities.'
        newer['sections'][0]['blocks'][2]['text'] = rag.replace('Owned', 'Ran')
        doc, conflicts = layers.apply(newer, layer)
        self.assertEqual(conflicts, [])
        self.assertEqual((doc['headline'], doc['summary']), ('Staff Engineer  /  Search', newer['summary']))
        self.assertEqual(texts(doc)[1:], [grid, rag.replace('Owned', 'Ran'), plainer])

    def test_a_line_both_changed_is_a_conflict_that_keeps_the_owners_text(self):
        layer = self.edit(lambda doc: doc['sections'][0]['blocks'][1].update(text=grid))
        newer = copy.deepcopy(self.base)
        newer['sections'][0]['blocks'][1]['text'] = sound.replace('9 hours', '8 hours')
        doc, conflicts = layers.apply(newer, layer)
        self.assertEqual(conflicts, [dict(key='EXPERIENCE.1', mine=[grid, ''], master=[newer['sections'][0]['blocks'][1]['text'], ''])])
        self.assertEqual(texts(doc)[1], grid)
        kept = layers.diff(layers.apply(newer, {})[0], doc)
        self.assertEqual(layers.apply(newer, kept), (doc, []))

    def test_order_and_removals_hold_while_the_master_adds_a_line_above(self):
        def change(doc):
            blocks = doc['sections'][0]['blocks']
            blocks[1:] = [blocks[3], blocks[1], dict(kind='paragraph', text=grid, date='', bullet=True)]
        layer = self.edit(change)
        newer = master()
        newer['sections'][0]['blocks'].insert(1, bullet('Wrote the runbook the on-call rotation follows for failed invoice runs.'))
        doc, conflicts = layers.apply(keyed(newer), layer)
        self.assertEqual(conflicts, [])
        self.assertEqual(texts(doc)[1:], ['Wrote the runbook the on-call rotation follows for failed invoice runs.', plainer, sound, grid])

    def test_a_removed_master_line_drops_unless_the_owner_edited_it(self):
        untouched = self.edit(lambda doc: doc['sections'][0]['blocks'].pop(1))
        edited = self.edit(lambda doc: doc['sections'][0]['blocks'][3].update(text=grid))
        newer = copy.deepcopy(self.base)
        del newer['sections'][0]['blocks'][3]
        self.assertEqual(texts(layers.apply(newer, untouched)[0])[1:], [rag])
        doc, conflicts = layers.apply(newer, edited)
        self.assertEqual(texts(doc)[1:], [sound, rag, grid])
        self.assertEqual((conflicts[0]['mine'], conflicts[0]['master'], conflicts[0]['key'][:4]), ([grid, ''], None, 'add.'))


class Copies(Editing):
    def setUp(self):
        super().setUp()
        fixture_summary(self)
        Path('leads.json').write_text('[]')
        discover.save(dict(jobs=[
            dict(id='gh-acme-1', company='Acme', title='Billing Engineer', url='https://example.com/1', description=posting)]))

    def get(self, query):
        status, found = self.request(f'/document/copy?{query}', None)
        self.assertEqual(status, 200)
        return found

    def save(self, doc, base=0, **ident):
        return self.request('/document/copy', dict(ident or dict(target='genai'), base=base, label='Edit', document=doc, requestId=None))

    def test_a_target_saves_its_edits_and_every_output_uses_them(self):
        found = self.get('target=genai')
        self.assertEqual((found['number'], found['history'], found['document'], found['conflicts']), (0, [], found['generated'], []))
        doc = found['document']
        doc['headline'] = 'Staff Engineer  /  Billing Search'
        experience = doc['sections'][0]['blocks']
        experience[1], experience[2] = experience[2], experience[1]
        status, entry = self.save(doc)
        self.assertEqual((status, entry['number'], entry['master'], entry['label']), (200, 1, 1, 'Edit'))
        pdf, info = kit.tailor(dict(title='Generative AI Engineering', target='genai'))
        self.assertEqual((info['headline'], info['edits'], info['gate']['passed']), (doc['headline'], dict(number=1, conflicts=0), True))
        self.assertEqual([item['edits']['number'] for item in kit.library()[1:]], [1, 0, 0, 0, 0])
        self.assertEqual(self.request('/document/copy', dict(target='genai', base=1, reset=True))[1]['label'], 'Reset to generated')
        self.assertNotEqual(kit.tailor(dict(title='x', target='genai'))[1]['headline'], doc['headline'])
        status, entry = self.request('/document/copy', dict(target='genai', base=2, restore=1, requestId='r1'))
        self.assertEqual((status, entry['number'], entry['label']), (200, 3, 'Restored version 1'))
        self.assertEqual(self.request('/document/copy', dict(target='genai', base=2, restore=1, requestId='r1'))[1]['number'], 3)
        self.assertEqual(kit.tailor(dict(title='x', target='genai'))[1]['headline'], doc['headline'])
        found = self.get('target=genai&version=2')
        self.assertEqual(len(found['images']), 1)
        self.assertEqual([entry['number'] for entry in self.get('target=genai')['history']], [3, 2, 1])

    def test_master_edits_reach_untouched_lines_and_conflicts_are_reported(self):
        doc = self.get('target=genai')['document']
        doc['sections'][0]['blocks'][1]['text'] = grid
        self.assertEqual(self.save(doc)[0], 200)
        newer = master()
        newer['sections'][0]['blocks'][1]['text'] = sound.replace('9 hours', '8 hours')
        newer['sections'][0]['blocks'][2]['text'] = rag.replace('Owned', 'Ran')
        resume.publish(dict(base=1, label='Master edit', document=newer))
        found = self.get('target=genai')
        self.assertLessEqual({grid, rag.replace('Owned', 'Ran')}, set(texts(found['document'])))
        self.assertEqual([(c['key'], c['mine'][0], c['master'][0]) for c in found['conflicts']],
                         [('EXPERIENCE.1', grid, newer['sections'][0]['blocks'][1]['text'])])
        self.assertEqual(kit.tailor(dict(title='x', target='genai'))[1]['edits'], dict(number=1, conflicts=1))
        self.assertEqual(self.save(found['document'], base=1)[0], 200)
        self.assertEqual(self.get('target=genai')['conflicts'], [])

    def test_the_gate_the_page_and_the_base_version_are_checked(self):
        doc = self.get('target=genai')['document']
        doc['sections'][0]['blocks'][1]['text'] = 'Cut invoice run time by 75% with a ledger that seamlessly partitions by region.'
        status, found = self.save(doc)
        self.assertEqual(status, 422)
        self.assertFalse(any('seamlessly' in text and 'Banned' in text for text in found['violations']))
        self.assertIn('"75%" is not in the master résumé (Experience, bullet 1 under Example Utility  /  Engineer: '
                      '"… invoice run time by 75% with a ledger that …")', found['violations'])
        status, found = self.request('/document/copy/draft', dict(target='genai', document=doc))
        self.assertEqual((status, found['latest']), (200, 0))
        self.assertIn('"75%" is not in the master résumé', [v['text'] for v in found['violations'] if v['at'] == '0.1'])
        doc = self.get('target=genai')['document']
        doc['sections'][0]['blocks'] += [bullet(sound)] * 40
        self.assertIn('Content exceeds one page. Shorten the edit and retry.', self.save(doc)[1]['violations'])
        self.assertEqual(layers.versions(layers.folder('genai')), [])
        self.assertEqual(self.save(self.get('target=genai')['document'], base=3)[0], 409)
        for body in [dict(target='nope', base=0, reset=True), dict(target='genai', base=0, reset=True, label='x'),
                     dict(target='genai', base=True, reset=True), dict(target='genai', base=0, restore=4), dict(target='genai', posting='gh-acme-9', base=0, reset=True)]:
            self.assertEqual(self.request('/document/copy', body)[0], 422, body)

    def test_a_second_page_offers_the_master_lines_a_target_leaves_out(self):
        doc = self.get('target=genai')['document']
        gone = [doc['sections'][0]['blocks'].pop() for _ in range(2)][::-1]
        ask = lambda **layout: self.request('/document/copy/draft', dict(target='genai', document=dict(doc, **layout)))[1]
        self.assertEqual(ask()['left'], [])
        left = ask(layout=dict(pages=2, tight=0))['left']
        back = texts(changes.accept(doc, left))
        for block in gone:
            self.assertIn(block['text'], back)
        self.assertEqual(len(back), len(set(back)))
        self.assertEqual(self.request('/document/draft', dict(document=dict(doc, layout=dict(pages=2, tight=0))))[1]['left'], [])

    def test_a_posting_copy_is_what_the_panel_downloads_and_apply_records(self):
        found = self.get('target=platform&posting=gh-acme-1')
        doc = found['document']
        doc['summary'] = 'Builds billing systems for 40 regional utilities, now on one ledger.'
        self.assertEqual(self.save(doc, target='platform', posting='gh-acme-1')[0], 200)
        status, panel = self.request('/kit', dict(id='gh-acme-1'))
        self.assertEqual((status, panel['target'], panel['targetReason'], panel['summary'], panel['edits']),
                         (200, 'platform', 'Your edited copy', doc['summary'], dict(number=1, conflicts=0)))
        lead = discover.load()['jobs'][0]
        self.assertEqual(kit.tailor(dict(lead, target='platform', length='long'), 1)[1]['summary'], doc['summary'])
        self.assertNotEqual(kit.tailor(dict(lead, target='genai'))[1]['summary'], doc['summary'])
        self.assertNotEqual(kit.tailor(dict(title='x', target='platform'))[1]['summary'], doc['summary'])

        self.assertEqual([(entry['posting'], entry['company'], entry['title'], entry['target'], entry['number'])
                          for entry in self.request('/document/copies', None)[1]],
                         [('gh-acme-1', 'Acme', 'Billing Engineer', 'platform', 1)])

    def test_restoring_an_old_master_previews_and_can_align_the_targets(self):
        newer = master()
        newer['sections'][0]['blocks'][2]['text'] = rag.replace('10,000', '12,000')
        resume.publish(dict(base=1, label='More documents', document=newer))
        doc = self.get('target=genai')['document']
        doc['summary'] = 'Builds billing systems for 40 regional utilities and search over 12K documents.'
        self.assertEqual(self.save(doc)[0], 200)
        status, found = self.request('/document/impact?version=1', None)
        genai = next(item for item in found if item['key'] == 'genai')
        self.assertEqual((status, [(f['line'], f['text']) for f in genai['facts']]), (200, [('summary', '"12K" is not in the master résumé')]))
        self.assertEqual(next(i for i in self.request('/document/impact?version=2', None)[1] if i['key'] == 'genai')['facts'], [])
        self.assertEqual(self.request('/document/impact?version=9', None)[0], 404)
        status, entry = self.request('/document', dict(base=2, restore=1, align=True))
        self.assertEqual((status, entry['number'], entry['aligned']), (200, 3, list(kit.profiles)))
        self.assertEqual(layers.latest(layers.folder('genai'))['label'], 'Matched master v3')
        found = self.get('target=genai')
        self.assertEqual((found['number'], found['document']['summary']), (2, master()['summary']))
        self.assertTrue(all(item['gate']['passed'] for item in kit.library()))
        self.assertEqual(self.request('/document', dict(base=3, restore=2, align='yes'))[0], 422)


if __name__ == '__main__':
    unittest.main()
