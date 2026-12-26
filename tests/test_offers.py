import unittest
from datetime import datetime, timezone
from unittest import mock

import db
import fixtures
import insights
import offers
import pipeline
import triage

NOW = datetime(2026, 12, 16, 18, tzinfo=timezone.utc)
LETTER = 'We are delighted to offer you the position of Engineer. Your base salary is {}. Please reply by December 23, 2026.'


def application(id, kind='offer', **fields):
    return dict(id=id, company=fields.pop('company', id.title()), title='Engineer', version=1, stage='Offer', interviews=[],
                events=[dict(at='2026-12-01', type='applied', note=''), dict(at='2026-12-10', type=kind, note='')]) | fields


def agreed(id, pay, offer=(), **fields):
    return application(id, pay=pay, edits=['pay'], offer=dict(offer), **fields)


class Offers(unittest.TestCase):
    def setUp(self):
        self.enterContext(fixtures.workdir())
        self.enterContext(fixtures.profile(baseline='seattle', pay=dict(target=150_000, floor=120_000)))

    def shown(self, *leads):
        if leads:
            pipeline.save(list(leads))
        return {row['id']: row for row in offers.view()['offers']}

    def post(self, action, **item):
        return offers.post(f'/offers/{action}', item)


class Reading(unittest.TestCase):
    def test_one_figure_is_read_with_its_currency_and_unit(self):
        for text, base, currency, per in (
                ('$165,000', 165_000, 'USD', 'year'), ('$165k', 165_000, 'USD', 'year'), ('$92,500 base salary', 92_500, 'USD', 'year'),
                ('$85 per hour', 85, 'USD', 'hour'), ('$62.50/hr', 62.5, 'USD', 'hour'), ('€60.000', 60_000, 'EUR', 'year'), ('60 000 €', 60_000, 'EUR', 'year'),
                ('€4.500 per month', 4_500, 'EUR', 'month'), ('£500 a day', 500, 'GBP', 'day'), ('CA$120,000', 120_000, 'CAD', 'year'),
                ('$120,000 CAD', 120_000, 'CAD', 'year'), ('CHF 130,000 per year', 130_000, 'CHF', 'year'), ('INR 2,400,000 per year', 2_400_000, 'INR', 'year')):
            self.assertEqual(offers.read(text), dict(base=base, currency=currency, per=per), text)

    def test_what_a_text_leaves_open_stays_open(self):
        self.assertEqual(offers.read('$5,000')['per'], None)
        self.assertEqual(offers.read('INR 200,000')['per'], None)
        self.assertEqual(offers.read('120,000')['currency'], None)
        self.assertEqual(offers.read('$120,000', 'Toronto, ON')['currency'], None)
        self.assertEqual(offers.read('$120,000', 'Santa Fe, New Mexico')['currency'], 'USD')
        for text in ('', None, '$150,000 - $180,000', 'up to $180k', '$160,000 plus equity', '24 LPA', '¥6,000,000', 'Competitive'):
            self.assertIsNone(offers.read(text), text)

    def test_a_written_text_is_read_back_as_it_was(self):
        for location in ('Austin, TX', 'Toronto, ON'):
            for base in (85, 62.5, 5_000, 165_000, 9_000_000):
                for per in offers.units:
                    for currency in offers.currencies:
                        self.assertEqual(offers.read(offers.written(base, currency, per, location), location), dict(base=base, currency=currency, per=per))

    def test_figures_are_read_in_either_style(self):
        for text, value in (('165,000', 165_000), ('60.000', 60_000), ('62,50', 62.5), ('62.5', 62.5), ('1.234,56', 1234.56), ('150k', 150_000), ('0', 0), ('', None), (None, None)):
            self.assertEqual(offers.number(text), value, text)
        for text in ('15%', 'ten', '-5', '1-2'):
            with self.assertRaises(ValueError):
                offers.number(text)

    def test_a_place_is_taken_only_from_a_location_that_names_one(self):
        for location, place in (('Seattle, WA', 'seattle'), ('New York, NY', 'nyc'), ('New York City', 'nyc'), ('Seattle, WA; Seattle, WA', 'seattle')):
            self.assertEqual(offers.lived(location), place)
        for location in ('', None, 'Remote', 'Utica, New York', 'Seattle, WA; New York, NY', 'Boise, ID', 'Seattle, Scotland'):
            self.assertIsNone(offers.lived(location), location)


class Comparison(Offers):
    def test_a_first_offer_against_the_persons_own_pay(self):
        row = self.shown(agreed('acme', '$125,000', location='Seattle, WA', due='2026-12-20'), application('other', 'interview', stage='Interview'))['acme']
        self.assertEqual((row['base'], row['due'], row['place'], row['without']), (125_000, '2026-12-20', 'seattle', ['bonus', 'equity']))
        self.assertEqual((row['against'], row['result']['recurring'], row['result']['first']), (dict(target=-25_000, floor=5_000), 125_000, None))
        self.assertEqual(row['result']['net'], round(insights.net(125_000, 'seattle')))
        self.assertEqual(set(self.shown()), {'acme'})
        self.assertFalse(any(offers.view()['highest'].values()))

    def test_a_posted_range_or_figure_is_not_the_offer(self):
        rows = self.shown(application('range', pay='$150,000 - $180,000'), application('posted', pay='$140,000'))
        self.assertEqual([(rows[id]['base'], rows[id]['recorded'], rows[id]['result']['base']) for id in ('range', 'posted')],
                         [(None, '$150,000 - $180,000', None), (None, '$140,000', None)])
        self.assertEqual((rows['range']['single'], rows['posted']['single']['base']), (None, 140_000))

    def test_every_offer_is_there_and_the_highest_of_each_line_is_marked(self):
        whole = dict(bonus=20_000, signOn=0, equity=200_000, years=4, place='seattle')
        view = self.shown(agreed('a', '$200,000', whole), agreed('b', '$210,000', whole | dict(equity=300_000, years=5)), agreed('c', '$190,000', whole | dict(signOn=50_000)))
        self.assertEqual({id: row['result']['equity'] for id, row in view.items()}, dict(a=50_000, b=60_000, c=50_000))
        best = offers.view()['highest']
        self.assertEqual((best['base'], best['equity'], best['signOn'], best['recurring'], best['first'], best['bonus']), (['b'], ['b'], ['c'], ['b'], ['c'], []))

    def test_equity_with_no_vesting_years_is_left_out_and_named(self):
        row = self.shown(agreed('a', '$200,000', dict(bonus=0, equity=400_000)))['a']
        self.assertEqual((row['result']['equity'], row['result']['recurring'], row['without']), (None, 200_000, ['equity']))

    def test_totals_that_count_different_parts_are_not_ranked(self):
        self.shown(agreed('a', '$200,000', dict(bonus=0, equity=0)), agreed('b', '$190,000'))
        best = offers.view()['highest']
        self.assertEqual((best['base'], best['recurring']), (['a'], []))

    def test_hourly_pay_needs_its_hours_and_is_not_ranked_with_a_salary(self):
        rows = self.shown(agreed('contract', '$100 per hour'), agreed('salary', '$150,000'))
        self.assertEqual((rows['contract']['needs'], rows['contract']['result']['base'], rows['contract']['against']), (['hours', 'weeks'], None, {}))
        self.assertEqual(self.post('edit', id='contract', version=1, hours='40', weeks='46')[1], 200)
        self.assertEqual(self.shown()['contract']['result']['base'], 184_000)
        self.assertEqual(offers.view()['highest']['base'], [])

    def test_currencies_are_kept_apart_and_only_dollars_are_taxed(self):
        rows = self.shown(agreed('berlin', '€5,000 per month', dict(payments=13, place='seattle'), location='Berlin'), agreed('x', '$100,000'), agreed('y', '$90,000'))
        self.assertEqual((rows['berlin']['result']['base'], rows['berlin']['against'], 'net' in rows['berlin']['result']), (65_000, {}, False))
        self.assertEqual(offers.view()['highest']['base'], ['x'])

    def test_the_nearest_deadline_comes_first(self):
        self.assertEqual(list(self.shown(agreed('late', '$1', due='2027-01-04'), agreed('none', '$1'), agreed('soon', '$1', due='2026-12-18'))), ['soon', 'late', 'none'])


class Saving(Offers):
    def test_what_is_typed_is_saved_on_the_application(self):
        self.shown(application('acme', pay='$150,000 - $180,000', location='Seattle, WA', notes='kept', link=dict(id='acme', filled=['pay'])))
        view, status = self.post('edit', id='acme', version=1, base='165,000', currency='USD', per='year', bonus='0', equity='100k', years='4', due='2026-12-22', place='')
        lead, = pipeline.load()
        self.assertEqual((status, lead['pay'], lead['due'], lead['version'], lead['notes'], lead['stage']), (200, '$165,000', '2026-12-22', 2, 'kept', 'Offer'))
        self.assertEqual(lead['offer'], dict(bonus=0, equity=100_000, years=4, place=None))
        self.assertEqual((lead['link']['filled'], view['offers'][0]['place'], view['offers'][0]['recorded']), ([], None, None))

    def test_one_field_leaves_the_others_and_the_posted_range(self):
        self.shown(application('acme', pay='$150,000 - $180,000', offer=dict(bonus=5_000)))
        self.post('edit', id='acme', version=1, signOn='10,000', currency='EUR')
        lead, = pipeline.load()
        self.assertEqual((lead['pay'], lead['offer'], lead['version']), ('$150,000 - $180,000', dict(bonus=5_000, signOn=10_000), 2))

    def test_the_posted_figure_becomes_the_offer_once_confirmed(self):
        self.shown(application('acme', pay='$140,000'))
        self.post('edit', id='acme', version=1, base='140,000', currency='USD', per='year')
        self.assertEqual(self.shown()['acme']['base'], 140_000)

    def test_a_stale_or_wrong_edit_saves_nothing(self):
        self.shown(agreed('acme', '$140,000'))
        for status, item in ((409, dict(id='acme', version=7, bonus='1')), (404, dict(id='nobody', bonus='1')), (422, dict(id='acme', version=1, bonus='15%')),
                             (422, dict(id='acme', version=1, years='0')), (422, dict(id='acme', version=1, hours='200')), (422, dict(id='acme', version=1, due='soon')),
                             (422, dict(id='acme', version=1, currency='XXX')), (422, dict(id='acme', version=1, place='mars'))):
            self.assertEqual(self.post('edit', **item)[1], status, item)
        self.assertEqual(pipeline.load()[0]['version'], 1)

    def test_a_details_edit_keeps_the_offer_and_a_new_figure_replaces_its_base(self):
        self.shown(agreed('acme', '$140,000', dict(bonus=5_000)))
        lead, = pipeline.load()
        lead.update(pipeline.edited(lead, dict(id='acme', pay='$150,000', offer='x'), NOW))
        self.assertEqual((offers.of_lead(lead)['base'], offers.of_lead(lead)['bonus']), (150_000, 5_000))

    def test_declining_leaves_the_comparison_and_undo_brings_it_back(self):
        self.shown(agreed('acme', '$140,000', dict(bonus=5_000), due='2026-12-20'))
        lead, status = pipeline.post('/leads/acme/event', dict(type='closed', note='Declined the offer', requestId='r', version=1), NOW)
        self.assertEqual((status, lead['stage'], self.shown()), (200, 'Closed', {}))
        pipeline.post('/leads/acme/undo', dict(requestId='r', version=2), NOW)
        row = self.shown()['acme']
        self.assertEqual((row['base'], row['bonus'], row['due']), (140_000, 5_000, '2026-12-20'))


class Letters(Offers):
    def test_an_offer_message_fills_the_comparison(self):
        for text, base, currency, per in (('$165,000', 165_000, 'USD', 'year'), ('CA$120,000', 120_000, 'CAD', 'year'), ('$120,000 CAD', 120_000, 'CAD', 'year'),
                                          ('€4,500 per month', 4_500, 'EUR', 'month'), ('$85 per hour', 85, 'USD', 'hour')):
            pay = triage.offered_pay.search(LETTER.format(text))[0]
            self.shown(application('acme', 'interview', stage='Interview', pay='$150,000 - $180,000'))
            lead, status = triage.act(dict(leadId='acme', version=1, kind='offer', text=LETTER.format(text), pay=pay, due='2026-12-23', received='2026-12-16', requestId='m'), NOW)
            self.assertEqual(status, 200)
            row = self.shown()['acme']
            self.assertEqual((row['base'], row['currency'], row['per'], row['due'], row['message']), (base, currency, per, '2026-12-23', LETTER.format(text)))


class ByHand(Offers):
    def test_offers_from_before_survive_with_all_they_held(self):
        old = [dict(place='nyc', base=200_000, bonus=10_000, equity=80_000, years=4, signOn=None), dict(place='seattle', base=None, bonus=None, equity=None, years=4, signOn=None)]
        db.put_document('insights-inputs', dict(offers=old, move=dict(cost=5)))
        row, = self.shown().values()
        self.assertEqual({name: row[name] for name in old[0]}, old[0])
        self.assertEqual((row['company'], row['currency'], row['per'], row['result']['recurring']), ('Offer A', 'USD', 'year', 230_000))
        self.post('edit', id=row['id'], signOn='7,000')
        kept = db.document('insights-inputs')
        self.assertEqual((kept['offers'][0]['base'], kept['offers'][0]['signOn'], kept['move']), (200_000, 7_000, dict(cost=5)))

    def test_one_is_added_edited_removed_and_put_back(self):
        self.shown(agreed('acme', '$140,000'))
        self.assertEqual(self.post('add', base='5')[1], 422)
        self.post('add', company='Globex', title='Analyst', base='90', currency='GBP', per='day')
        row, = [row for row in self.shown().values() if row['company'] == 'Globex']
        self.assertEqual((row['base'], row['needs'], len(pipeline.load())), (90, ['days', 'weeks'], 1))
        self.post('remove', id=row['id'])
        self.assertEqual(set(self.shown()), {'acme'})
        self.post('add', **row)
        self.assertEqual(sorted(row['company'] for row in self.shown().values()), ['Acme', 'Globex'])


if __name__ == '__main__':
    unittest.main()
