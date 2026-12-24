import unittest
from datetime import date, datetime, timezone
from unittest import mock

import cascade
import careers
import community_boards
import db
import demo
import discover
import eligibility
import fixtures
import immigration
import judge
import score
import setup
import user

NOW = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
TITLES = ['Senior Software Engineer', 'Sr. Backend Engineer', 'Staff Engineer, Platform', 'Principal Engineer', 'Senior Staff Engineer', 'Lead Engineer',
          'Policy Lead', 'Founding Engineer', 'Member of Technical Staff', 'Distinguished Engineer', 'Engineering Manager', 'Software Engineer',
          'Software Engineer I', 'Software Engineer II', 'Software Engineer III', 'Full-stack Engineer 5', 'Junior Developer', 'Associate Engineer',
          'Software Engineer, New Grad', 'Software Engineer Intern', 'Engineer L2', 'Engineer L5', 'Senior Principal Engineer']
# what the app scored before entry and mid level existed: the demo and fixture feed, then each title alone, asking for 6+ and for 12+ years
BEFORE = {
    'fixture': dict(
        feed=[78, 51, 79, 78, 89, 55, 75, 90, 64, 46, 86, 89, 68, 55, 92],
        titles=[[20, 20, 12], [20, 20, 12], [20, 20, 12], [12, 12, 6], [12, 12, 6], [20, 20, 12], [10, 10, 10], [20, 20, 12], [20, 20, 12],
                [5, 5, 5], [0, 0, 0], [16, 20, 12], [4, 4, 4], [10, 10, 10], [16, 20, 12], [16, 20, 12], [4, 4, 4], [4, 4, 4], [4, 4, 4],
                [16, 20, 12], [4, 4, 4], [16, 20, 12], [20, 20, 12]]),
    'senior': dict(
        feed=[78, 51, 69, 78, 89, 45, 75, 90, 64, 46, 86, 89, 68, 55, 82],
        titles=[[20, 20, 12], [20, 20, 12], [12, 12, 6], [12, 12, 6], [20, 20, 12], [20, 20, 12], [10, 10, 10], [20, 20, 12], [12, 12, 6],
                [5, 5, 5], [0, 0, 0], [16, 20, 12], [4, 4, 4], [10, 10, 10], [16, 20, 12], [16, 20, 12], [4, 4, 4], [4, 4, 4], [4, 4, 4],
                [4, 4, 4], [4, 4, 4], [16, 20, 12], [20, 20, 12]]),
    'senior or staff': dict(
        feed=[78, 51, 79, 78, 89, 55, 75, 90, 64, 46, 86, 89, 68, 55, 92],
        titles=[[20, 20, 12], [20, 20, 12], [20, 20, 12], [12, 12, 6], [12, 12, 6], [20, 20, 12], [10, 10, 10], [20, 20, 12], [20, 20, 12],
                [5, 5, 5], [0, 0, 0], [16, 20, 12], [4, 4, 4], [10, 10, 10], [16, 20, 12], [16, 20, 12], [4, 4, 4], [4, 4, 4], [4, 4, 4],
                [16, 20, 12], [4, 4, 4], [16, 20, 12], [20, 20, 12]]),
    'staff or principal': dict(
        feed=[78, 51, 79, 78, 84, 55, 70, 85, 64, 41, 86, 84, 68, 50, 92],
        titles=[[16, 20, 12], [16, 20, 12], [20, 20, 12], [20, 20, 12], [20, 20, 12], [16, 20, 12], [16, 20, 12], [20, 20, 12], [20, 20, 12],
                [5, 5, 5], [0, 0, 0], [16, 20, 12], [4, 4, 4], [4, 4, 4], [16, 20, 12], [16, 20, 12], [4, 4, 4], [4, 4, 4], [4, 4, 4],
                [16, 20, 12], [4, 4, 4], [16, 20, 12], [12, 12, 6]])}


def profile(level, track='backend'):
    """The profile the wizard saves, as a context manager."""
    found = setup.build(dict(name='Riley Example', github='', timezone='America/Chicago', track=track, targets=list(setup.catalog['tracks'][track]['targets']),
                             level=level, markets=['NYC'], remote=True, pay=dict(target=None, floor=None)))[0]
    return mock.patch.object(user, 'current', lambda: found)


def job(title, description='', **fields):
    return dict(dict(id=title, company='Contoso', title=title, url='', location='New York, NY', cities=['NYC'], posted='2026-12-14', pay='',
                     description=description, sponsor=None), **fields)


def total(title, description='', **fields):
    return score.score(job(title, description, **fields), NOW.date())[0]


def level(title, description=''):
    return score.seniority(job(title, description))


class Case(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())


class Existing(Case):
    def test_the_three_older_levels_and_a_stored_profile_score_as_before(self):
        demo.build(NOW)
        jobs, stored = discover.load()['jobs'], user.current()
        for name, before in BEFORE.items():
            with mock.patch.object(user, 'current', lambda: dict(stored, level=setup.catalog['levels'].get(name, stored['level']))):
                self.assertEqual([score.score(item, NOW.date())[0] for item in jobs], before['feed'], name)
                self.assertEqual([[score.seniority(dict(title=title, description=text))[0] for text in ('', '6+ years', '12+ years')] for title in TITLES],
                                 before['titles'], name)

    def test_a_stored_profile_without_the_new_fields_loads(self):
        stored = fixtures.load('profile.json')
        self.assertFalse({'band', 'above'} & set(stored['level']))
        self.assertEqual(user.validate(stored), stored)
        for change in (dict(band='entry'), dict(band='lead', above='x'), dict(above='x')):
            with self.assertRaises(ValueError):
                user.validate(dict(stored, level=dict(stored['level'], **change)))

    def test_every_reason_names_the_users_own_level(self):
        for name in setup.catalog['levels']:
            with profile(name):
                self.assertIn(f'{name}-level' if name in ('entry', 'mid') else name, user.wanted())
                if name not in ('entry', 'mid'):
                    self.assertEqual(level('Software Engineer')[1], f'No level in the title, open to {name} engineers')
        with profile('senior'):
            self.assertEqual(level('Staff Engineer')[1], 'Staff level, a stretch')


class Entry(Case):
    def setUp(self):
        super().setUp()
        self.enterContext(profile('entry'))

    def test_entry_titles_lead_and_higher_ones_fall_well_below(self):
        entry = ['Software Engineer, New Grad', 'Junior Backend Engineer', 'Associate Software Engineer', 'Software Engineer I', 'Backend Engineer 1',
                 'Software Engineer, Early Career', 'Software Engineer, University Graduate', 'New Graduate Software Engineer - 2027 Start',
                 'Software Engineer, New Grad (Staff Tools)', 'Software Engineer L3']
        higher = ['Senior Backend Engineer', 'Sr. Software Engineer', 'Staff Platform Engineer', 'Lead Backend Engineer', 'Principal Engineer, Platform',
                  'Full-stack Engineer 5', 'Backend Engineer III', 'Software Engineer IV', 'Backend Engineer L5', 'Senior Software Engineer I',
                  'Software Engineering Manager, Backend', 'Founding Backend Engineer', 'Associate Principal Engineer, Platform']
        text = 'Backend services and APIs. ' * 40
        least = min(total(title) for title in entry)
        for title in entry:
            self.assertEqual(level(title), (40, 'Entry level'), title)
        for title in higher:
            self.assertLess(total(title, text) + 20, least, title)

    def test_a_title_with_no_level_is_read_by_the_years_it_asks_for(self):
        for text, points in [('', 12), ('0-1 years of experience', 18), ('1+ years building services', 18), ('2 years of experience', 12),
                             ('3+ years', 6), ('8+ years', -15), ('5-7 years of professional experience', -15), ('Minimum of 6 yrs experience', -15),
                             ('five (5) years of experience', -15), ('Our 4 year vesting schedule', 12), ('Must be 18+ years old', 12),
                             ('A company with 30+ years of history', 12)]:
            self.assertEqual(level('Software Engineer', text)[0], points, text)
        self.assertLess(total('Backend Engineer', 'APIs and services. ' * 40 + '8+ years') + 20, total('Software Engineer, New Grad'))
        self.assertEqual(level('Associate Engineer', '6+ years')[0], 9)

    def test_words_that_only_look_like_a_level(self):
        for title in ['Software Engineer, Mid-Market', 'Software Engineer, I/O', 'Software Engineer, V&V', 'Software Engineer, 3D Rendering', 'Software Engineer, 401(k)']:
            self.assertEqual(level(title)[0], 12, title)

    def test_mid_level_is_a_stretch(self):
        for title in ['Software Engineer II', 'Backend Engineer 2', 'Mid-level Developer', 'Member of Technical Staff']:
            self.assertEqual(level(title), (9, 'Mid level, a stretch'), title)

    def test_internships_reach_only_entry_and_are_marked_below_full_time_roles(self):
        title = 'Software Engineer Intern'
        for name in setup.catalog['levels']:
            with profile(name):
                self.assertEqual(eligibility.check('Contoso', title, 'New York, NY')[0], name == 'entry', name)
        self.assertEqual(level(title)[1], 'Internship, not a full-time job')
        self.assertLess(total(title), total('Software Engineer, New Grad'))
        item, = score.rate([job(title)], NOW.date())
        self.assertEqual(score.caveat(item), 'Internship, not a full-time job')

    def test_a_graduate_posting_stays_while_employers_keep_it_open(self):
        old = dict(posted='2026-08-14')
        self.assertEqual([item['title'] for item in score.open_roles([job('Software Engineer, New Grad', **old), job('Backend Engineer', **old)], {}, [], NOW)],
                         ['Software Engineer, New Grad'])
        self.assertGreater(score.freshness(job('Software Engineer, New Grad', **old), NOW.date())[0], 0)
        self.assertLess(score.freshness(job('Software Engineer, New Grad', posted='2025-01-01'), NOW.date())[0], 0)
        with profile('senior'):
            self.assertLess(score.freshness(job('Software Engineer, New Grad', **old), NOW.date())[0], 0)


class Mid(Case):
    def setUp(self):
        super().setUp()
        self.enterContext(profile('mid'))

    def test_two_and_no_level_lead_senior_is_a_stretch_and_staff_is_out(self):
        self.assertEqual([level(title)[0] for title in ('Software Engineer II', 'Backend Engineer 2', 'Software Engineer')], [40, 40, 36])
        self.assertEqual(level('Senior Software Engineer'), (14, 'Senior level, a stretch'))
        self.assertEqual(level('Software Engineer, New Grad'), (12, 'Entry level, below yours'))
        self.assertEqual([level('Software Engineer', text)[0] for text in ('3+ years', '5+ years', '6+ years', '8+ years')], [40, 36, 6, -15])
        text = 'Backend services and APIs. ' * 40
        order = [total('Software Engineer II'), total('Senior Backend Engineer', text), total('Staff Backend Engineer', text)]
        self.assertEqual(order, sorted(order, reverse=True))
        self.assertGreater(order[0], order[2] + 20)
        for title in ['Staff Engineer', 'Senior Staff Engineer', 'Principal Engineer', 'Full-stack Engineer 5', 'Software Engineer IV']:
            self.assertEqual(level(title)[0], -15, title)


class Pipeline(Case):
    def test_a_scan_keeps_generic_early_titles_and_leaves_the_older_levels_alone(self):
        for title in ('Software Engineer, New Grad', 'Associate Software Engineer', 'Software Engineer I', 'Software Engineer Intern'):
            for name, kept in (('entry', True), ('mid', True), ('senior', False)):
                with profile(name, 'frontend'):
                    self.assertEqual(bool(discover.wanted(title, 'New York, NY', {})), kept, (title, name))
            with profile('entry'):
                self.assertEqual(eligibility.check('Contoso', title, 'New York, NY'), (True, []), title)
                self.assertTrue(community_boards.tags_for(title, ''))
        with profile('entry', 'frontend'):
            self.assertFalse(discover.wanted('Staff Software Engineer', 'New York, NY', {}))

    def test_searched_career_sites_are_asked_for_the_level(self):
        amazon, workday = dict(platform='Amazon', slug='USA'), dict(platform='Workday', slug='a.wd1/b')
        for name, first in (('entry', 'early career software development engineer'), ('mid', 'software development engineer II'), ('senior', 'AI agent')):
            with profile(name):
                self.assertEqual(careers.limits_for(amazon)['queries'][0], first)
                self.assertEqual(careers.limits_for(workday)['queries'], careers.limits['Workday']['queries'])

    def test_jev_is_asked_about_the_users_level_and_can_confirm_it(self):
        status = immigration.resolve({})
        for name in ('entry', 'mid'):
            with profile(name):
                found = job('Backend Engineer')
                self.assertEqual(cascade.asks(found, status)[1]['target_level'], f'{name}-level')
                self.assertEqual(level('Backend Engineer')[0], score.scale()['unlevelled'])
                self.assertEqual(score.seniority(dict(found, jev=dict(senior=True, level=0.9))),
                                 (40, f'No level in the title; Jev reads it as {name} level (90%)'))

    def test_the_ai_prompts_grade_for_the_users_level(self):
        for name, poor in (('entry', 'A senior, staff or higher'), ('mid', 'A staff-or-above'), ('senior', 'A junior, mid-level')):
            with profile(name):
                self.assertIn('actually asks for. ' + poor, judge.rubric())
        with profile('entry'):
            self.assertIn('or a senior or higher role.', judge.questions()['fit']['criteria'][0])


class Uncovered(Case):
    def test_other_work_gets_no_software_jobs(self):
        with profile('entry', 'other'):
            for title in ('Senior Software Engineer', 'Data Scientist', 'Founding Engineer', 'Registered Nurse'):
                self.assertFalse(discover.wanted(title, 'New York, NY', {}), title)
                self.assertEqual(list(score.open_roles([job(title)], {}, [], NOW)), [], title)


if __name__ == '__main__':
    unittest.main()
