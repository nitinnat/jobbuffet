import json
import tempfile
import unittest
from unittest import mock
import zipfile
from pathlib import Path

import dol
import immigration
import score
import sponsors

# these tests read the rules as an H-1B holder needing a transfer; test_immigration covers the other statuses
transfer = mock.patch('immigration.current', lambda: immigration.resolve(dict(immigration=dict(status='h1b_transfer'))))
setUpModule, tearDownModule = transfer.start, transfer.stop

SHEET = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
         '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="inlineStr"><is><t>EMPLOYER_NAME</t></is></c><c r="C1" t="s"><v>1</v></c></row>'
         '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="C2"><v>125000</v></c></row>'
         '<row r="3"><c r="A3" s="1"/></row></sheetData></worksheet>')
STRINGS = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>CASE_STATUS</t></si>'
           '<si><r><t>WAGE_</t></r><r><t>FROM</t></r></si><si><t>Certified</t></si></sst>')


def lca(employer, soc='15-1252.00', status='Certified', wage='200000', unit='Year', visa='H-1B'):
    return dict(CASE_STATUS=status, VISA_CLASS=visa, EMPLOYER_NAME=employer, SOC_CODE=soc, WAGE_RATE_OF_PAY_FROM=wage,
                WAGE_UNIT_OF_PAY=unit)


def perm(employer, soc='15-1252.00', status='Certified - Expired', wage='190000', unit='Year'):
    return dict(CASE_STATUS=status, EMP_BUSINESS_NAME=employer, PWD_SOC_CODE=soc, JOB_OPP_WAGE_FROM=wage, JOB_OPP_WAGE_PER=unit)


LCA = [lca('GOOGLE LLC'), lca('Google LLC', wage='100', unit='Hour'), lca('Google LLC', status='Withdrawn'),
       lca('Google LLC', soc='15-2051.00', wage='180000'), lca('Google LLC', status='Denied'),
       lca('Google LLC', visa='E-3 Australian'), lca('Acme Bakery LLC', soc='51-3011.00'),
       lca('Hooli Data Services, Inc.'), lca('Hooli, Inc.', wage='150000'), dict(lca(''), CASE_STATUS='')]
PERM = [perm('Google LLC'), perm('Google LLC', status='Denied'), perm('Acme Bakery LLC', soc='51-3011.00'),
        perm('Pied Piper Inc.'), perm('Hooli Data Services, Inc.', soc='15-1221.00', wage='300000')]
LOOKUP = sponsors.index([dict(name='Hooli', aliases=['Hooli Holdings'], slugs=[])])


class Rows(unittest.TestCase):
    def test_streams_shared_and_inline_strings_and_fills_missing_cells(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'book.xlsx'
            with zipfile.ZipFile(path, 'w') as book:
                book.writestr('xl/sharedStrings.xml', STRINGS)
                book.writestr('xl/worksheets/sheet1.xml', SHEET)
            self.assertEqual(list(dol.rows(path)), [dict(CASE_STATUS='Certified', EMPLOYER_NAME='', WAGE_FROM='125000'),
                                                    dict(CASE_STATUS='', EMPLOYER_NAME='', WAGE_FROM='')])


class Build(unittest.TestCase):
    def setUp(self):
        self.built = dol.build(LCA, PERM)

    def test_counts_h1b_cases_by_normalized_employer(self):
        google = self.built['employers']['google']
        self.assertEqual(google['name'], 'Google LLC')
        self.assertEqual({field: google.get(field, 0) for field in dol.counts},
                         dict(h1b=5, h1bCertified=3, h1bDecided=4, perm=2, permCertified=1, permDecided=2))

    def test_keeps_only_employers_with_tech_occupations(self):
        self.assertEqual(sorted(self.built['employers']), ['google', 'hooli', 'hoolidataservices', 'piedpiper'])

    def test_top_roles_carry_annualized_median_wages_of_certified_cases(self):
        self.assertEqual(self.built['employers']['google']['top'], [['15-1252', 3, 200000], ['15-2051', 1, 180000]])

    def test_zero_counts_are_left_out(self):
        self.assertEqual(self.built['employers']['piedpiper'],
                         dict(name='Pied Piper Inc.', perm=1, permCertified=1, permDecided=1, top=[['15-1252', 1, 190000]]))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.built = dol.build(LCA, PERM)

    def test_matches_dol_names_to_the_app_company(self):
        for company in ['Google', 'GOOGLE LLC', 'google']:
            self.assertEqual(dol.evidence(company, LOOKUP, self.built)['h1b'], 5, company)
        self.assertIsNone(dol.evidence('Initech', LOOKUP, self.built))

    def test_alias_table_merges_legal_entities(self):
        with mock.patch.dict(dol.aliases, {'Hooli': ['Hooli Data Services, Inc.']}):
            for company in ['Hooli', 'Hooli Holdings']:
                found = dol.evidence(company, LOOKUP, self.built)
                self.assertEqual((found['h1b'], found['perm'], found['entities']), (2, 1, ['Hooli, Inc.', 'Hooli Data Services, Inc.']))
                self.assertEqual(found['roles'], [dict(title='Software developers', count=2, wage=175000),
                                                  dict(title='Research scientists', count=1, wage=300000)])
        self.assertEqual(dol.evidence('Hooli', LOOKUP, self.built)['h1b'], 1)

    def test_certified_rates_leave_out_withdrawn_cases(self):
        found = dol.evidence('Google', LOOKUP, self.built)
        self.assertEqual((found['h1bCertified'], found['permCertified'], found['year']), (0.75, 0.5, dol.year))
        self.assertIsNone(dol.evidence('Pied Piper', LOOKUP, self.built)['h1bCertified'])

    def test_every_alias_names_an_employer_in_the_committed_data(self):
        employers = json.loads(dol.output().read_text())['employers']
        for company, entities in dol.aliases.items():
            for entity in entities:
                self.assertIn(sponsors.normalize(entity), employers, f'{company}: {entity}')
                self.assertNotEqual(sponsors.normalize(entity), sponsors.normalize(company), entity)


class Factor(unittest.TestCase):
    def sponsor(self, **filed):
        return score.sponsor(dict(title='Engineer', description='', dol=dict(year='FY2026', h1b=0, perm=0) | filed))

    def test_h1b_lca_history_is_the_factor(self):
        points = score.config['sponsor']
        self.assertEqual(self.sponsor(h1b=240), (points['unknown'] + points['lca']['points'], '240 H-1B LCAs in DOL FY2026'))
        self.assertEqual(self.sponsor(h1b=3)[0], points['unknown'])
        self.assertEqual(self.sponsor(perm=40), (points['unknown'] + points['lca']['none'], 'No H-1B LCAs in DOL FY2026'))

    def test_perm_is_shown_never_scored(self):
        self.assertEqual(self.sponsor(h1b=240, perm=0), self.sponsor(h1b=240, perm=900))

    def test_no_record_leaves_the_score_alone(self):
        self.assertEqual(score.sponsor(dict(title='Engineer', description=''))[0], score.config['sponsor']['unknown'])


if __name__ == '__main__':
    unittest.main()
