import copy
import json
import unittest
from pathlib import Path
from unittest import mock

import demo
import discover
import fixtures
import kit
import layers
import pipeline
import quality
import resume
import server
from test_application import Http, JOB, text
from test_layers import texts
from test_resume import bullet, fixture, plainer, posting, role, sound

duties = [f'Rebuilt reconciliation job {n} so finance closes the month from one ledger instead of three spreadsheets, then moved its alerts to on call.' for n in range(40)]


def career(*counts, **more):
    """One job for each count, with that many bullets."""
    lines = iter(duties)
    doc = fixture([])
    doc['sections'][0]['blocks'] = [block for n, count in enumerate(counts) for block in (role(f'Engineer, Utility {n}'), *(bullet(next(lines)) for _ in range(count)))]
    return dict(doc, **more)


class Tailored(Http):
    """What a tailored résumé prints when targets carry nothing of their own but a name and a focus, as setup leaves them."""

    def setUp(self):
        super().setUp()
        plain = {key: {name: value for name, value in target.items() if name not in ('headline', 'title', 'summary')} | dict(projects=[]) for key, target in kit.profiles.items()}
        self.enterContext(mock.patch.object(kit, 'profiles', plain))

    def kit(self, **choice):
        return self.call('POST', '/kit', dict(id=JOB['id'], preview=True, **choice))[1]

    def printed(self, made):
        return [line for line in duties if any(line == quality.plain(work) for item in made['json']['work'] for work in item['highlights'])]

    def crowd(self, **profile):
        """A target whose own summary takes the room of some of the master's lines."""
        kit.profiles['genai'].update(summary='Builds billing systems for 40 regional utilities. ' * 12, **profile)

    def put(self, *keys, base=0, **copy_):
        return self.call('POST', '/document/copy', dict(copy_ or dict(target='genai', posting=JOB['id']), base=base, put=keys))


class Whole(Tailored):
    def test_every_line_that_fits_is_printed(self):
        for doc in (career(8, 3), career(2), career(14, 12, 8, 6, layout=dict(pages=2, tight=0))):
            self.publish(resume.latest() + 1, doc)
            made, count = self.kit(), sum(block['bullet'] for block in doc['sections'][0]['blocks'])
            self.assertEqual((len(self.printed(made)), made['left'], len(made['pages'])), (count, [], doc.get('layout', {}).get('pages', 1)))

    def test_lines_with_no_room_are_named_and_the_first_of_each_job_go_in_before_the_rest(self):
        self.publish(2, career(11, 6))
        self.crowd()
        made = self.kit()
        printed, left = self.printed(made), [line['text'] for line in made['left']]
        self.assertTrue(left and made['gate']['passed'])
        self.assertEqual(sorted(printed + left), sorted(duties[:17]))
        self.assertGreaterEqual(min(sum(line in printed for line in duties[:11]), sum(line in printed for line in duties[11:17])), kit.most)
        self.assertEqual({line['under'] for line in made['left']} - {'Engineer, Utility 0', 'Engineer, Utility 1'}, set())
        card = next(item for item in self.call('GET', '/resume/library')[1] if item['key'] == 'genai')
        self.assertEqual([line['text'] for line in card['left']], left)

    def test_a_chosen_layout_is_set_tighter_before_a_line_goes(self):
        self.publish(2, career(11, 6, layout=dict(pages=1, tight=1)))
        self.crowd()
        self.assertEqual((len(self.printed(self.kit())), self.kit()['left']), (17, []))

    def test_a_target_says_when_it_is_the_master_again(self):
        self.publish(2, career(1))
        self.assertEqual({item['same'] for item in kit.library()[1:]}, {'text'})
        kit.profiles['genai']['headline'] = 'Ledgers'
        self.assertIsNone(kit.library()[1]['same'])


class PutBack(Tailored):
    def setUp(self):
        super().setUp()
        self.publish(2, career(11, 6))
        self.crowd()

    def test_each_line_comes_back_alone_and_stays(self):
        first = self.kit()
        line, *others = first['left']
        status, entry, _ = self.put(line['key'])
        self.assertEqual((status, entry['number'], entry['label']), (200, 1, 'Put back a line'))
        made = self.kit()
        self.assertEqual([left['key'] for left in made['left']], [left['key'] for left in others])
        self.assertEqual(set(self.printed(made)), {*self.printed(first), line['text']})
        self.assertEqual((len(made['pages']), made['edits']), (1, dict(number=1, conflicts=0)))
        self.assertEqual(self.put(others[0]['key'], base=0)[0], 409)
        self.assertEqual(self.put(line['key'], base=1)[0], 422)
        self.assertEqual(self.put(*(left['key'] for left in others), base=1)[1]['label'], 'Put back a line' if len(others) == 1 else f'Put back {len(others)} lines')
        self.assertEqual((self.kit()['left'], len(self.printed(self.kit()))), ([], 17))

    def test_a_target_takes_one_back_for_every_role(self):
        line = self.kit()['left'][0]
        self.assertEqual(self.put(line['key'], target='genai')[0], 200)
        self.assertIn(line['text'], self.printed(self.kit()))

    def test_a_line_taken_out_of_the_target_by_hand_is_not_one_left_out_of_its_roles(self):
        doc = kit.compose(dict(title='x', target='genai'))[0]
        gone = doc['sections'][0]['blocks'].pop(2)
        self.assertEqual(self.call('POST', '/document/copy', dict(target='genai', base=0, label='Edit', document=doc))[0], 200)
        first, *others = [line['key'] for line in self.kit()['left']]
        self.assertEqual(self.put(first)[0], 200)
        self.assertEqual([line['key'] for line in self.kit()['left']], others)
        self.assertNotIn(gone['text'], self.printed(self.kit()))

    def test_a_line_put_back_follows_the_master(self):
        line = self.kit()['left'][0]
        self.put(line['key'])
        newer = career(11, 6)
        block = next(block for block in newer['sections'][0]['blocks'] if block['text'] == line['text'])
        block['text'] = 'Closed the books from one ledger.'
        self.publish(3, newer)
        doc, made = kit.compose(dict(server.stored(JOB['id']), target='genai'))
        self.assertIn('Closed the books from one ledger.', texts(doc))
        self.assertEqual(made['edits']['conflicts'], [])

    def test_no_room_even_in_the_tightest_layout_is_said(self):
        self.publish(3, career(30, layout=dict(pages=1, tight=len(resume.looks) - 1)))
        self.crowd()
        made = self.kit()
        for base, line in enumerate(made['left']):
            status, body, _ = self.put(line['key'], base=base)
            if status == 422:
                return self.assertEqual(json.loads(body)['violations'], ['No room for this line. Take another one out first.'])
        self.fail('every line fitted')

    def test_an_edited_copy_keeps_its_lines_and_takes_what_the_master_gained(self):
        doc = kit.compose(dict(server.stored(JOB['id']), target='genai'))[0]
        gone = doc['sections'][0]['blocks'].pop(2)
        left = [line['key'] for line in self.kit()['left']]
        self.assertEqual(self.call('POST', '/document/copy', dict(target='genai', posting=JOB['id'], base=0, label='Edit', document=doc))[0], 200)
        self.assertEqual(texts(kit.compose(dict(server.stored(JOB['id']), target='genai'))[0]), texts(doc))
        self.assertEqual([line['key'] for line in self.kit()['left']], left)
        self.assertNotIn(gone['key'], left)
        newer = career(11, 6)
        newer['sections'][0]['blocks'].insert(1, bullet('Paid 40 utilities on time.'))
        self.publish(3, newer)
        doc = kit.compose(dict(server.stored(JOB['id']), target='genai'))[0]
        self.assertIn('Paid 40 utilities on time.', texts(doc))
        self.assertNotIn(gone['text'], texts(doc))


class Kept(Tailored):
    """A role whose résumé went out under the first rule."""

    def test_what_was_sent_is_made_the_same_way_again_until_it_is_edited(self):
        self.publish(2, career(8, 3))
        with mock.patch.object(kit, 'earlier', return_value=True), mock.patch.object(kit, 'rule', 1):
            old = self.kit()
            self.apply('r1', resume='auto')
        self.assertEqual(len(self.printed(old)), 7)
        made = self.kit()
        self.assertEqual((made['pages'], made['target'], made['targetReason'], len(made['left'])), (old['pages'], old['target'], 'Sent with your application', 4))
        self.assertEqual(self.put(made['left'][0]['key'])[0], 200)
        self.assertEqual((len(self.printed(self.kit())), len(self.kit()['left'])), (8, 3))

    def test_a_role_sent_now_is_not_one_of_them(self):
        self.publish(2, career(8, 3))
        self.apply('r1', resume='auto')
        self.assertEqual((pipeline.load()[0]['sent'][0]['rule'], len(self.printed(self.kit()))), (kit.rule, 11))


class Choice(unittest.TestCase):
    def test_a_specific_family_comes_before_one_that_takes_every_engineer(self):
        tracks = json.loads((Path(kit.paths.config('setup.json'))).read_text())['tracks']
        for track, title, said, wanted in [
                ('frontend', 'Full Stack Software Engineer I', '', ('fullstack', 'Full stack role')), ('frontend', 'Software Engineer, iOS', '', ('mobile', 'Mobile role')),
                ('frontend', 'Backend Software Engineer', '', ('fullstack', 'Backend role')), ('frontend', 'Software Engineer II', '', ('frontend', 'Software role')),
                ('frontend', 'Software Engineer II', 'Ship our Android app and track crash reports for each release.', ('mobile', 'Posting says android, app, release')),
                ('backend', 'Full Stack Engineer', 'Platform infrastructure on Kubernetes in the cloud.', ('backend', 'Full stack role')), ('backend', 'Software Engineer', 'Platform infrastructure on Kubernetes in the cloud.', ('platform', 'Posting says platform, infrastructure, cloud')),
                ('backend', 'Site Reliability Engineer', '', ('platform', 'Platform role')), ('data', 'Senior Software Engineer, ETL', '', ('data-engineering', 'Data engineering role'))]:
            own = dict(fixtures.load('profile.json')['roles'], families=tracks[track]['roles']['families'])
            with self.subTest(title=title, said=said), mock.patch.object(kit, 'profiles', tracks[track]['targets']), fixtures.profile(roles=own):
                self.assertEqual(kit.target_for(title.lower(), said), wanted)


class Length(Tailored):
    def test_projects_are_offered_only_where_there_are_some(self):
        found = self.kit(length='long')
        self.assertEqual((found['projects'], found['length'], len(found['pages'])), (False, 'short', 1))
        self.assertTrue(all('longPages' not in item for item in kit.library()))
        kit.profiles['genai']['projects'] = ['contract-qa']
        self.assertEqual((self.kit(length='long')['length'], self.kit()['projects'], kit.library()[1]['longPages']), ('long', True, 2))

    def test_a_file_is_named_for_the_pages_it_has(self):
        self.publish(2, career(14, 12, 8, 6, layout=dict(pages=2, tight=0)))
        self.assertIn('genai-two-pages.pdf', self.call('GET', '/resume-target/genai.pdf')[2].getheader('Content-Disposition'))


class Employers(Tailored):
    def test_an_edit_cannot_name_an_employer_the_master_does_not(self):
        doc = kit.compose(dict(title='x', target='genai'))[0]
        for line, name in (('Engineer at Google leading billing for 40 regional utilities.', 'Google'), ('Engineer at Vandelay who builds billing systems.', 'Vandelay'),
                           ('Joined Initech AI to build billing systems.', 'Initech AI')):
            edited = dict(copy.deepcopy(doc), summary=line)
            with self.subTest(line=line):
                found = self.call('POST', '/document/copy/draft', dict(target='genai', document=edited))[1]['violations']
                self.assertEqual([(flaw['at'], flaw['text']) for flaw in found], [('summary', f'"{name}" is not in the master résumé')])
                self.assertEqual(self.call('POST', '/document/copy', dict(target='genai', base=0, label='Edit', document=edited))[0], 422)

    def test_the_masters_employers_ordinary_words_and_the_role_applied_to_are_no_claims(self):
        doc = kit.compose(dict(title='x', target='genai'))[0]
        for line in ('Built billing at Example Utility for 40 regional utilities.', 'Target of 40 regional utilities, met with linear ledgers and a match on scale.',
                     'Wants to bring billing systems to Initech AI.'):
            with self.subTest(line=line):
                self.assertEqual(self.call('POST', '/document/copy/draft', dict(target='genai', posting=JOB['id'], document=dict(copy.deepcopy(doc), summary=line)))[1]['violations'], [])

    def test_a_copy_saved_before_the_check_still_downloads(self):
        doc, made = kit.compose(dict(title='x', target='genai'))
        layers.record(layers.folder('genai'), layer=layers.diff(doc, dict(copy.deepcopy(doc), summary='Engineer at Google.')), label='Old', master=1, target='genai', posting=None, requestId=None)
        gate = kit.tailor(dict(title='x', target='genai'))[1]['gate']
        self.assertEqual((gate['passed'], gate['suggestions'][0]), (True, dict(line='summary', text='"Google" is not in the master résumé (Summary)')))


class Headline(unittest.TestCase):
    def test_a_word_in_the_headline_meets_no_must_have(self):
        asked = 'Requirements\n- Experience shipping customer-facing marketplace features\n- Strong Python'
        doc = fixture([bullet(sound), bullet(plainer)])
        met = lambda doc: [item['status'] for item in kit.coverage(asked, doc)['items']]
        self.assertEqual(met(dict(doc, headline='Engineer  /  customer-facing work, Rust')), ['gap', 'covered'])
        doc['sections'][0]['blocks'].append(bullet('Shipped the customer-facing billing page that 40 utilities use.'))
        self.assertEqual(met(doc), ['covered', 'covered'])


class Demo(Tailored):
    def test_answers_open_and_a_save_says_why_not(self):
        self.enterContext(mock.patch.object(demo, 'mode', 'try'))
        self.assertEqual(self.call('POST', '/answers', dict(id=JOB['id'], draft=False))[0], 200)
        for path in ('/answers/edit', '/document', '/document/copy'):
            status, body, _ = self.call('POST', path, dict(id=JOB['id']))
            self.assertEqual((status, json.loads(body)['violations']), (403, ['Demo data is read-only, so nothing was saved.']))


if __name__ == '__main__':
    unittest.main()
