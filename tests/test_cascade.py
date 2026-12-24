from unittest import mock

import cascade
import db
import eligibility
import judge
import llm
import score
from test_judge import NOW, TEXT, copies
from test_prescreen import Jev
from test_score import STRONG, job

QUIET = 'Applicants must be authorized to work in the United States without requiring current or future visa sponsorship.'
SILENT = job('Senior Software Engineer, Agent Platform', sponsor=STRONG, description=TEXT)
UNSTATED = job('Senior Software Engineer, LLM Platform', id='unstated', sponsor=STRONG, description=TEXT + ' ' + QUIET)
MANAGER = job('Engineering Manager, Agent Runtime', sponsor=STRONG, description=TEXT)
LEAD = job('Agent Platform Lead', sponsor=STRONG, description=TEXT)
SALES = job('Sales Engineer, AI', sponsor=STRONG, description=TEXT)
UNLEVELLED = job('Software Engineer, Agents', sponsor=STRONG, description=TEXT)
DENIED = job('Senior AI Engineer', id='denied', sponsor=STRONG, description=TEXT + ' We are unable to sponsor visas for this role.')


def reads(stance='none', sure=0.9, level=0.9):
    def answer(state, name, question):
        if name == 'stance':
            return dict(type='choice', choice=stance, confidence=sure, probabilities={stance: sure})
        if name == 'level':
            return dict(type='noul', noul=level if 'Lead' not in state['title'] else 0.2)
    return answer


class Cascade(Jev):
    def review(self, *rows):
        found = copies(*rows)
        cascade.review(found, NOW)
        return found, eligibility.screen([dict(row) for row in found])

    def test_only_roles_the_rules_cannot_settle_are_asked_once_each_with_their_questions(self):
        self.jev.answer = reads()
        rows = SILENT, UNSTATED, MANAGER, SALES, UNLEVELLED, DENIED, dict(UNLEVELLED, id='years', description=TEXT + ' 3+ years of Python.')
        self.review(*rows)
        asked = {seen['body']['state'].get('title', 'stance only'): set(seen['body']['questions']) for seen in self.jev.seen}
        self.assertEqual(asked, {'stance only': {'stance'}, MANAGER['title']: {'level'}, UNLEVELLED['title']: {'level'}})
        self.assertEqual(llm.spent()['features'], dict(cascade=3))
        self.assertEqual(oct(db.file.stat().st_mode)[-3:], '600')
        self.review(*rows)
        self.assertEqual(len(self.jev.seen), 3)

    def test_answers_move_from_their_file_none_is_asked_again_and_old_ones_are_dropped(self):
        self.jev.answer = reads()
        self.review(UNSTATED, MANAGER, UNLEVELLED)
        rows = judge.load('cascade_reads')
        self.restart(cascade=rows | dict(old=dict(at='2026-01-01', model='jev-1', level=0.5)))
        found, _ = self.review(UNSTATED, MANAGER, UNLEVELLED)
        self.assertEqual((len(self.jev.seen), [item['jev']['model'] for item in found]), (3, ['jev-1.14.0'] * 3))
        self.restart()
        self.assertEqual(judge.load('cascade_reads'), rows)

    def test_a_stance_fills_an_unknown_and_scores_as_a_factor_but_never_excludes(self):
        self.jev.answer = reads('none')
        found, (kept, excluded) = self.review(UNSTATED, DENIED)
        self.assertEqual(([item['id'] for item in kept], [item['id'] for item in excluded]), (['unstated'], ['denied']))
        unstated = found[0]
        self.assertEqual(unstated['jev']['stance'], dict(label='none', sure=0.9, said=QUIET))
        points, reason = score.sponsor(unstated)
        self.assertEqual(points, score.config['sponsor']['strong'] + score.config['sponsor']['denied'])
        self.assertIn('Jev reads the posting as one that does not sponsor visas (90%), unconfirmed by the rules', reason)
        self.assertEqual(score.sponsor(dict(unstated, jev={}))[0], score.config['sponsor']['strong'])

    def test_a_transfers_only_reading_counts_for_a_transfer_and_against_anyone_else(self):
        self.jev.answer = reads('transfer')
        found, _ = self.review(dict(UNSTATED, visa='Unknown'))
        self.assertEqual(found[0]['visa'], 'Transfers only (Jev read)')
        sponsor = score.config['sponsor']
        self.assertEqual(score.sponsor(found[0])[0], min(sponsor['max'], sponsor['strong'] + sponsor['transfer']))
        new = score.immigration.resolve(dict(immigration=dict(status='h1b_cap')))
        self.assertEqual(score.sponsor(found[0], new)[0], sponsor['strong'] + sponsor['denied'])

    def test_an_unsure_or_unclear_stance_leaves_the_role_unknown(self):
        for stance, sure in (('none', 0.75), ('unclear', 0.99)):
            self.fill('cascade_reads', {})
            self.jev.answer = reads(stance, sure)
            found, _ = self.review(dict(UNSTATED, visa='Unknown'))
            self.assertEqual((found[0]['visa'], 'stance' in found[0]['jev']), ('Unknown', False))

    def test_a_manager_or_lead_title_exclusion_is_rescued_only_when_jev_is_sure_and_says_why(self):
        self.jev.answer = reads(level=0.9)
        _, (kept, excluded) = self.review(MANAGER, LEAD, SALES)
        self.assertEqual(([item['title'] for item in kept], [item['title'] for item in excluded]), ([MANAGER['title']], [LEAD['title'], SALES['title']]))
        self.assertEqual(kept[0]['rescued'], ['People-management title'])
        self.assertEqual(score.seniority(kept[0]), (score.config['seniority']['full'], 'Rescued by Jev: its title was excluded, but it reads '
                                                    'as an IC engineering role at senior or staff level (90%)'))
        self.assertEqual([item['id'] for item in score.unclaimed(score.rate(kept, NOW.date()), {}, [], NOW)], [MANAGER['id']])
        self.fill('cascade_reads', {})
        self.jev.answer = reads(level=0.75)
        self.assertEqual(self.review(MANAGER)[1][0], [])

    def test_an_unlevelled_title_is_only_ever_lifted(self):
        base = score.seniority(UNLEVELLED)
        self.assertEqual(base, (score.config['seniority']['unlevelled'], 'No level in the title, open to senior or staff engineers'))
        self.jev.answer = reads(level=0.95)
        found, _ = self.review(UNLEVELLED)
        self.assertEqual(score.seniority(found[0]), (score.config['seniority']['full'],
                                                     'No level in the title; Jev reads it as a senior or staff IC role (95%)'))
        self.fill('cascade_reads', {})
        self.jev.answer = reads(level=0.05)
        found, (kept, _) = self.review(UNLEVELLED)
        self.assertEqual((score.seniority(found[0]), len(kept)), (base, 1))

    def test_without_jev_the_rules_decide_alone(self):
        llm.update(dict(allowed=dict(jev=False)))
        found, (kept, excluded) = self.review(UNSTATED, MANAGER)
        self.assertEqual((self.jev.seen, [item['id'] for item in kept], 'jev' in found[0]), ([], ['unstated'], False))

    def test_an_account_error_stops_asking_and_keeps_what_was_read(self):
        self.jev.answer = reads()
        self.jev.script.extend(['ok', 401, 401, 401])
        with mock.patch.dict(cascade.config, workers=1):
            found, (kept, _) = self.review(MANAGER, LEAD, UNLEVELLED)
        self.assertEqual(len(self.jev.seen), 2)
        self.assertEqual([item['title'] for item in kept], [MANAGER['title'], UNLEVELLED['title']])
        self.assertEqual(list(judge.load('cascade_reads').values())[0]['level'], 0.9)
