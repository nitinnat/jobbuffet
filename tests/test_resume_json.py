import json
import random
import re
import unittest
from http.server import HTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import fixtures
import kit
import resume
import resume_file
import resume_json
import server

official = json.loads((Path(__file__).parent / 'json-resume' / 'schema.json').read_text())
types = dict(object=dict, array=list, string=str, boolean=bool)


def faults(value, schema=official, at='$'):
    """Where a value breaks the schema, for the keywords the official one uses."""
    if '$ref' in schema:
        return faults(value, official['definitions'][schema['$ref'].rpartition('/')[2]], at)
    for word in ('oneOf', 'anyOf'):
        if word in schema:
            fit = sum(not faults(value, option, at) for option in schema[word])
            return [] if fit == 1 or fit and word == 'anyOf' else [f'{at}: {fit} of {word}']
    if 'type' in schema and not isinstance(value, types[schema['type']]):
        return [f'{at}: not {schema["type"]}']
    found = []
    if 'pattern' in schema and not re.search(schema['pattern'], value):
        found.append(f'{at}: {value}')
    if schema.get('format') == 'uri' and not re.fullmatch(r'[a-z][a-z0-9+.-]*:[!-~]+', value, re.I) or schema.get('format') == 'email' and not re.fullmatch(r'[^\s@]+@[^\s@]+', value):
        found.append(f'{at}: {value}')
    if isinstance(value, dict):
        rest = schema.get('additionalProperties')
        for name, item in value.items():
            inner = schema.get('properties', {}).get(name, rest)
            found += faults(item, inner, f'{at}.{name}') if isinstance(inner, dict) else []
    if isinstance(value, list) and 'items' in schema:
        for n, item in enumerate(value):
            found += faults(item, schema['items'], f'{at}[{n}]')
    return found


standard = {
    '$schema': resume_json.schema,
    'basics': dict(name='Mara Vell', label='Data Engineer', image='https://mara.example.com/me.png', email='mara@example.com', phone='+1 (555) 010-0188', url='https://mara.example.com/',
                   summary='Builds pipelines.\nLikes tidy tables.', location=dict(address='12 Quay St', postalCode='04101', city='Portland', countryCode='US', region='Maine'),
                   profiles=[dict(network='GitHub', username='maravell', url='https://github.com/maravell'), dict(network='Mastodon', username='@mara')]),
    'work': [dict(name='Tidewater, Inc.', position='Data Engineer', location='Portland, ME', url='https://tidewater.example.com', description='Ferry software', startDate='2021-03',
                  summary='Owns the warehouse.', highlights=['Cut load time from 6 h to 40 min.', 'Moved 12 jobs to Airflow.'], keywords=['SQL', 'dbt']),
             dict(name='Harbor Co', position='Analyst', startDate='2018-06-01', endDate='2021-02-28')],
    'volunteer': [dict(organization='Code Pier', position='Mentor', startDate='2019', endDate='2020', summary='Taught SQL.', highlights=['Ran 8 classes.'])],
    'education': [dict(institution='Casco College', area='Statistics', studyType='BSc', startDate='2014', endDate='2018', score='3.8', courses=['Bayes', 'Sampling'])],
    'awards': [dict(title='Best Talk', date='2022-11-01', awarder='DataConf', summary='For a talk on joins.')],
    'certificates': [dict(name='Cloud Data', date='2023-05', issuer='Contoso', url='https://contoso.example.com/c/1')],
    'publications': [dict(name='Joins at Sea', publisher='Table Journal', releaseDate='2022', url='https://table.example.com/1', summary='On joins.')],
    'skills': [dict(name='Data', level='Advanced', keywords=['Postgres', 'dbt']), dict(name='Python'), dict(name='Go', level='Beginner')],
    'languages': [dict(language='English', fluency='Native'), dict(language='日本語', fluency='Fluent')],
    'interests': [dict(name='Sailing', keywords=['Dinghies', 'Maps'])],
    'references': [dict(name='Ola Fenn', reference='Mara leaves things tidier.')],
    'projects': [dict(name='Tidebook', description='Tide tables for phones.', highlights=['Works offline.'], keywords=['Swift'], startDate='2020-01', endDate='2020-01', url='https://tidebook.example.com',
                      roles=['Author'], entity='Code Pier', type='application')],
    'meta': dict(version='v1.0.0', theme='plain'),
}


def rich(*items):
    return '<ul>' + ''.join(f'<li><p>{item}</p></li>' for item in items) + '</ul>'


def current(**changes):
    """An export of Reactive Resume 5 or 6."""
    site = dict(url='', label='', inlineLink=False)
    section = lambda title, *items: dict(title=title, icon='', columns=1, hidden=False, items=[dict(id=f'i{n}', hidden=False, **item) for n, item in enumerate(items)])
    names = 'profiles experience education projects skills languages interests awards certifications publications volunteer references'.split()
    data = dict(
        picture=dict(hidden=False, url='https://example.com/me.png', size=80),
        basics=dict(name='Tomás Ibarra', headline='Backend Developer', email='tomas@example.com', phone='+34 555 010 019', location='Vigo, Spain',
                    website=dict(url='https://tomas.example.com', label='My site'), customFields=[dict(id='c', icon='', text='Open to travel', link='')]),
        summary=dict(title='', hidden=False, columns=1, content='<p>Writes <strong>small</strong> services &amp; tests them.</p>'),
        sections={**{name: section('') for name in names},
                  'profiles': section('', dict(icon='', network='LinkedIn', username='tomas', website=dict(site, url='https://linkedin.com/in/tomas'))),
                  'experience': section('Experience', dict(company='Faro Pay', position='Backend Developer', location='Vigo', period='March 2022 - Present', website=site, roles=[],
                                                           description='<p>Payments team.</p>' + rich('Cut <em>p99</em> to 80 ms.', 'Wrote the ledger.') + '<p>Stack: Go, Postgres</p>'),
                                        dict(company='Ría Labs', position='', location='', period='2017 - 2022', website=site, description='',
                                             roles=[dict(id='r1', position='Senior Developer', period='2020 - 2022', description=rich('Led the rewrite.')),
                                                    dict(id='r2', position='Developer', period='2017 - 2020', description='')])),
                  'education': section('', dict(school='Universidade de Vigo', degree='BSc', area='Computer Science', grade='8.9', location='Vigo', period='2013 - 2017', website=site, description='')),
                  'skills': section('', dict(name='Languages', proficiency='Advanced', level=4, keywords=['Go', 'SQL'], icon=''), dict(name='Hidden', proficiency='', level=0, keywords=[]) | dict(icon='x')),
                  'references': dict(section('', dict(name='Available upon request', position='', phone='', website=site, description='')), hidden=True)},
        customSections=[dict(section('Charlas', dict(name='Ledgers for humans', period='Otoño 2021', website=dict(site, url='https://talks.example.com/1', label='Slides'), description='<p>A talk.</p>')),
                             id='custom-1', type='projects')],
        metadata=dict(template='onyx', notes='private', layout=dict(sidebarWidth=30, pages=[dict(fullWidth=False, main=['summary', 'custom-1', 'experience'], sidebar=['skills', 'education'])])))
    data['sections']['skills']['items'][1]['hidden'] = True
    return dict(data, **changes)


def previous():
    """An export of Reactive Resume 4."""
    link = dict(label='', href='')
    section = lambda name, *items: dict(name=name, columns=1, separateLinks=True, visible=True, id=name.lower(), items=[dict(id=f'i{n}', visible=True, url=link) | item for n, item in enumerate(items)])
    names = 'awards certifications education experience volunteer interests languages profiles projects publications references skills'.split()
    return dict(
        basics=dict(name='Ines Okoro', headline='Web Developer', email='ines@example.com', phone='(555) 010-0144', location='Leeds, UK', url=dict(label='', href='https://ines.example.com/'), customFields=[],
                    picture=dict(url='', size=64)),
        sections={**{name: section(name.title()) for name in names},
                  'summary': dict(name='Summary', visible=True, id='summary', content='<p>Front end first.</p>'),
                  'experience': section('Experience', dict(company='Moor Studio', position='Web Developer', location='Leeds, UK', date='January 2019 to Present', summary=rich('Built the shop.'))),
                  'projects': section('Projects', dict(name='Dashboard', description='Frontend Developer', date='', summary='<p>Charts for clients.</p>', keywords=['React'])),
                  'skills': section('Skills', dict(name='Web', description='Advanced', level=3, keywords=['HTML', 'CSS'])),
                  'languages': section('Languages', dict(name='English', description='Native', level=5), dict(name='Igbo', description='', level=0)),
                  'references': dict(section('References', dict(name='Available upon request', description='', summary='')), visible=False),
                  'custom': dict(abc=section('Talks', dict(name='CSS Day', description='Speaker', date='2020', location='Leeds', summary='<p>On grids.</p>', keywords=[])))},
        metadata=dict(template='onyx', layout=[[['summary', 'experience', 'custom.abc'], ['skills', 'projects', 'languages']]], notes=''))


def read(data):
    return resume_json.read(json.dumps(data).encode())


def blocks(document, title):
    found = next(section['blocks'] for section in document['sections'] if section['title'] == title)
    return [(block['text'], block['date']) if block['kind'] == 'role' else '• ' * block['bullet'] + block['text'] for block in found]


class Trips(unittest.TestCase):
    def same(self, data):
        found = read(data)
        self.assertEqual(found.get('error'), None)
        document = found['document']
        self.assertEqual(resume.clean(document), document)
        written = resume_json.write(document)
        self.assertEqual(faults(written), [])
        self.assertEqual(read(written)['document'], document)
        return found


class JsonResume(Trips):
    def test_every_field_has_a_place(self):
        found = self.same(standard)
        document = found['document']
        self.assertEqual((document['name'], document['headline'], document['summary']), ('Mara Vell', 'Data Engineer', 'Builds pipelines. Likes tidy tables.'))
        self.assertEqual(document['contact'], [['12 Quay St, Portland, Maine, 04101, US', ''], ['+1 (555) 010-0188', 'tel:+15550100188'], ['mara@example.com', 'mailto:mara@example.com'],
                                               ['mara.example.com', 'https://mara.example.com/'], ['GitHub', 'https://github.com/maravell'], ['Mastodon: @mara', '']])
        self.assertEqual(blocks(document, 'EXPERIENCE'), [
            ('Data Engineer, Tidewater, Inc., Portland, ME', 'Mar 2021 – Present'), 'https://tidewater.example.com', 'Ferry software', 'Owns the warehouse.',
            '• Cut load time from 6 h to 40 min.', '• Moved 12 jobs to Airflow.', 'Keywords: SQL, dbt', ('Analyst, Harbor Co', 'Jun 1, 2018 – Feb 28, 2021')])
        self.assertEqual(blocks(document, 'PROJECTS'), [('Tidebook, Code Pier', 'Jan 2020'), 'https://tidebook.example.com', 'Tide tables for phones.', '• Works offline.', 'Keywords: Swift', 'Roles: Author',
                                                        'Type: application'])
        self.assertEqual(blocks(document, 'TECHNICAL SKILLS'), ['<b>Data (Advanced):</b> Postgres, dbt', 'Python, Go (Beginner)'])
        self.assertEqual(blocks(document, 'EDUCATION'), [('BSc, Statistics, Casco College', '2014 – 2018'), 'Score: 3.8', 'Courses: Bayes, Sampling'])
        self.assertEqual(blocks(document, 'LANGUAGES'), ['English (Native), 日本語 (Fluent)'])
        # the format leaves the end out of a current role, which the person confirms
        self.assertEqual(found['check'], ['0.0.date'])

    def test_no_word_is_lost_or_added(self):
        said = json.dumps(read(standard)['document'], ensure_ascii=False)
        for text in ('Tidewater, Inc.', 'Ferry software', 'Best Talk, DataConf', 'For a talk on joins.', 'Cloud Data, Contoso', 'Joins at Sea, Table Journal', 'Sailing: Dinghies, Maps',
                     'Ola Fenn', 'Mara leaves things tidier.', 'Mentor, Code Pier', 'Ran 8 classes.'):
            self.assertIn(text, said)
        for text in ('me.png', 'v1.0.0', 'theme'):
            self.assertNotIn(text, said)

    def test_the_standard_fields_come_back_out(self):
        written = resume_json.write(read(standard)['document'])
        for key in ('education', 'awards', 'certificates', 'publications', 'skills', 'languages', 'interests', 'references', 'volunteer'):
            self.assertEqual(written[key], standard[key], key)
        self.assertEqual({name: written['work'][0][name] for name in ('position', 'name', 'location', 'startDate', 'highlights', 'keywords')},
                         {name: standard['work'][0][name] for name in ('position', 'name', 'location', 'startDate', 'highlights', 'keywords')})
        self.assertNotIn('endDate', written['work'][0])
        self.assertEqual(written['basics']['location'], standard['basics']['location'])
        # the only note: the person has seen that this role is a current one
        self.assertEqual(written['work'][0].pop('custom'), dict(jobbuffet=dict(date='Mar 2021 – Present')))
        self.assertNotIn('custom', json.dumps(written))

    def test_what_has_no_place_becomes_a_line_to_check(self):
        found = self.same(dict(basics=dict(name='A B', nationality='Danish'), work=[dict(name='X', position='Y', teamSize=4, endDate='2020', startDate='2019', remote=True)],
                               talks=[dict(title='Joins', year=2020), 'Keynote']))
        self.assertEqual(found['document']['summary'], 'Nationality: Danish')
        self.assertEqual(blocks(found['document'], 'EXPERIENCE'), [('Y, X', '2019 – 2020'), 'Team size: 4', 'Remote'])
        self.assertEqual(blocks(found['document'], 'TALKS'), ['Title: Joins, Year: 2020', 'Keynote'])
        self.assertEqual(found['check'], ['summary', '0.1', '0.2', '1.0', '1.1'])

    def test_partial_files_and_wrong_types(self):
        for data in (dict(basics=dict(name='Only Name')), dict(work=[dict(summary='No employer.')]), dict(basics=dict(name='A'), work=dict(name='One', position='Role')),
                     dict(basics=dict(name=7, email=['x'], phone=dict(a=1), location='Oslo', profiles='site', url=3), work=['text', None, 5, [], [['deep']]], skills=['HTML', None, dict(name=['a', 'b'], keywords='c')],
                          education='BSc', awards=[dict(title=dict(a='b'), date=5)], languages=dict(language='Thai'), custom=dict(jobbuffet=[1])),
                     dict(basics=dict(name='A', summary='a\n\nb'), work=[dict(name='X', startDate='Spring', endDate='', highlights='one\ntwo', summary=['p', 'q'])]),
                     dict(basics=dict(name='A'), work=[dict(company='Older Co', position='Dev', website='http://old.example.com', startDate='2010-01', endDate='Present')])):
            with self.subTest(data=data):
                self.same(data)

    def test_notes_of_the_wrong_kind_or_out_of_date_are_ignored(self):
        item = dict(name='X', position='Y', startDate='2020', endDate='2021', summary='a\nb', highlights=['c'],
                    custom=dict(jobbuffet={'date': 'Summer 2010', 'lines': 'x', 'bullets': [None, 9], 'as': 5, 'section': ['s']}))
        found = read(dict(basics=dict(name='A'), work=[item], custom=dict(jobbuffet=dict(sections=5, contact=[1]))))
        self.assertEqual(blocks(found['document'], 'EXPERIENCE'), [('Y, X', '2020 – 2021'), 'a', 'b', '• c'])


class ReactiveResume(Trips):
    def test_the_current_version(self):
        document = self.same(current())['document']
        self.assertEqual((document['name'], document['summary']), ('Tomás Ibarra', 'Writes small services & tests them.'))
        self.assertEqual(document['contact'][3:], [['My site', 'https://tomas.example.com'], ['Open to travel', ''], ['LinkedIn', 'https://linkedin.com/in/tomas']])
        self.assertEqual([section['title'] for section in document['sections']], ['CHARLAS', 'EXPERIENCE', 'TECHNICAL SKILLS', 'EDUCATION'])
        self.assertEqual(blocks(document, 'EXPERIENCE'), [
            ('Backend Developer, Faro Pay, Vigo', 'March 2022 - Present'), 'Payments team.', '• Cut p99 to 80 ms.', '• Wrote the ledger.', 'Stack: Go, Postgres',
            ('Ría Labs', '2017 - 2022'), ('Senior Developer, Ría Labs', '2020 - 2022'), '• Led the rewrite.', ('Developer, Ría Labs', '2017 - 2020')])
        self.assertEqual(blocks(document, 'CHARLAS'), [('Ledgers for humans', 'Otoño 2021'), 'Slides: https://talks.example.com/1', 'A talk.'])
        self.assertEqual(blocks(document, 'EDUCATION'), [('BSc, Computer Science, Universidade de Vigo, Vigo', '2013 - 2017'), 'Score: 8.9'])
        self.assertEqual(blocks(document, 'TECHNICAL SKILLS'), ['<b>Languages (Advanced):</b> Go, SQL'])
        self.assertNotIn('Available', str(document))

    def test_version_4(self):
        document = self.same(previous())['document']
        self.assertEqual([section['title'] for section in document['sections']], ['EXPERIENCE', 'TALKS', 'TECHNICAL SKILLS', 'PROJECTS', 'LANGUAGES'])
        self.assertEqual(blocks(document, 'EXPERIENCE'), [('Web Developer, Moor Studio, Leeds, UK', 'January 2019 to Present'), '• Built the shop.'])
        self.assertEqual(blocks(document, 'TALKS'), [('CSS Day, Leeds', '2020'), 'Speaker', 'On grids.'])
        self.assertEqual(blocks(document, 'PROJECTS'), [('Dashboard', ''), 'Frontend Developer', 'Charts for clients.', 'Keywords: React'])
        self.assertEqual(blocks(document, 'LANGUAGES'), ['English (Native), Igbo'])
        self.assertEqual(document['contact'][3], ['ines.example.com', 'https://ines.example.com/'])

    def test_missing_and_wrong_parts(self):
        broken = current(summary=None, customSections=[None, dict(type=['x'], items='no'), dict(type='summary', title='About', items=[dict(content='<p>Hi.</p>')])], metadata=[])
        broken['sections'].update(skills=None, projects=dict(items=[None, 4, dict(name=None, description=5)]), education=[], languages=dict(items=dict(language='Thai')))
        broken['basics'].update(website='https://a.example.com', customFields=dict(text='x', link=['y']), location=None)
        document = self.same(broken)['document']
        self.assertEqual(blocks(document, 'ABOUT'), ['Hi.'])


class Own(Trips):
    def words(self, document):
        return sorted(re.findall(r'\w+', re.sub('</?b>', '', ' '.join([document['name'], document['headline'], document['summary'], *(name for name, _ in document['contact']), *(
            text for section in document['sections'] for text in (section['title'], *(part for block in section['blocks'] for part in (block['text'], block['date']))))]))))

    def test_the_apps_own_resume_goes_out_and_comes_back(self):
        document = fixtures.load('original.json')
        written = resume_json.write(document)
        self.assertEqual(faults(written), [])
        back = read(written)['document']
        self.assertEqual(self.words(back), self.words(document))
        self.assertEqual(back['contact'], document['contact'])
        self.assertEqual(blocks(back, 'TECHNICAL SKILLS'), blocks(document, 'TECHNICAL SKILLS'))
        first = written['work'][0]
        self.assertEqual((first['position'], first['name'], first['startDate'], 'endDate' in first), ('Senior Software Engineer', 'Northwind Labs', '2023-03', False))
        self.assertEqual(written['skills'][0], dict(name='Languages', keywords=['Python', 'SQL', 'Go', 'TypeScript']))

    def test_sections_added_and_renamed_in_the_editor(self):
        role = lambda text, date='2024': dict(kind='role', text=text, date=date, bullet=False)
        line = lambda text, bullet=False: dict(kind='paragraph', text=text, date='', bullet=bullet)
        document = dict(name='A', headline='', contact=[['a@example.com', '']], summary='', sections=[
            dict(title='EXPERIENCE', name='WHERE I WORKED', blocks=[role('Engineer, Contoso'), line('Built 4 reports.', True)]),
            dict(title='PROJECTS 2', name='THINGS I MADE', blocks=[role('Bus map')]), dict(title='CERTIFICATIONS', blocks=[role('Cloud Developer, Contoso')]),
            dict(title='LANGUAGES', blocks=[line('Spanish (fluent)')]), dict(title='PUBLICATIONS', blocks=[role('On Buses, Campus Press')]),
            dict(title='CUSTOM', name='PATENTS', blocks=[role('A bus stop')]), dict(title='AWARDS', blocks=[], blank=True)])
        written = resume_json.write(document)
        self.assertEqual(faults(written), [])
        self.assertEqual((written['basics']['email'], written['work'][0]['name'], written['certificates'][0]['issuer'], written['languages'][0]['fluency'], written['publications'][0]['publisher']),
                         ('a@example.com', 'Contoso', 'Contoso', 'fluent', 'Campus Press'))
        self.assertEqual([(section['title'], section['blocks']) for section in read(written)['document']['sections']],
                         [(section.get('name', section['title']), section['blocks']) for section in document['sections'][:-1]])

    def test_a_role_line_becomes_fields(self):
        for key, text, said in [
                ('work', 'Data Engineer, Tidewater, Inc., Portland, ME', dict(position='Data Engineer', name='Tidewater, Inc.', location='Portland, ME')),
                ('work', 'Contoso, Senior Engineer', dict(position='Senior Engineer', name='Contoso')), ('work', 'Contoso Labs', dict(name='Contoso Labs')),
                ('work', 'Engineer', dict(position='Engineer')), ('work', 'Vice President, Engineering, Contoso Group', dict(position='Vice President, Engineering', name='Contoso Group')),
                ('education', 'State University / BS, Statistics', dict(studyType='BS', area='Statistics', institution='State University')),
                ('education', 'B.S. Mathematics, Prairie View College, Omaha, NE', dict(studyType='B.S. Mathematics', institution='Prairie View College', location='Omaha, NE')),
                ('education', 'Prairie View College', dict(institution='Prairie View College')), ('awards', 'Best Paper, Runner-up, Contoso, Inc.', dict(title='Best Paper, Runner-up', awarder='Contoso, Inc.'))]:
            self.assertEqual(resume_json.split(key, text), said)
            title = resume_json.kinds[key].title
            document = dict(name='A', headline='', contact=[], summary='', sections=[dict(title=title, blocks=[dict(kind='role', text=text, date='2020', bullet=False)])])
            self.assertEqual(read(resume_json.write(document))['document'], document)

    def test_dates(self):
        for text, start, end in [('Mar 2021 – Present', '2021-03', None), ('2019-2022', '2019', '2022'), ('January 5, 2020 to 03/2021', '2020-01-05', '2021-03'), ('2020', '2020', '2020'),
                                 ('Summer 2019 – now', '2019', None), ('Sept. 2020 - Oct 2020', '2020-09', '2020-10'), ('Expected 2027', '2027', '2027'), ('soon', None, None), ('13/2020', '2020', '2020')]:
            role = dict(kind='role', text='Engineer, Contoso', date=text, bullet=False)
            document = dict(name='A', headline='', contact=[], summary='', sections=[dict(title='EXPERIENCE', blocks=[role])])
            written = resume_json.write(document)
            item = written['work'][0]
            self.assertEqual((item.get('startDate'), item.get('endDate')), (start, end), text)
            self.assertEqual(faults(written), [])
            self.assertEqual(read(written)['document'], document)
            self.assertEqual('summary' in item, text in ('Summer 2019 – now', 'Expected 2027', 'soon', '13/2020'), text)

    def test_another_programs_change_wins_over_the_notes(self):
        document = dict(name='A', headline='', contact=[], summary='', sections=[dict(title='EXPERIENCE', blocks=[dict(kind='role', text='Engineer, Contoso', date='March 2020 - May 2021', bullet=False)])])
        written = resume_json.write(document)
        written['work'][0]['endDate'] = '2022-01'
        self.assertEqual(blocks(read(written)['document'], 'EXPERIENCE'), [('Engineer, Contoso', 'Mar 2020 – Jan 2022')])

    def test_any_document_keeps_its_lines(self):
        chance = random.Random(4)
        pieces = ['Engineer', 'Contoso', 'Oslo, Norway', 'BSc', 'University of Oslo', 'https://a.example.com/x', 'Keywords: a, b', 'Score: 4', 'Courses: x', 'Python (Expert)', 'C: low, high', 'a ** b', '王小明',
                  'x < y > z', 'State University / BS', 'Contoso Labs', 'Type: talk', '2020', 'Go, Rust', '(x)', ':', 'a: b: c', 'محمد', '5 * 3 * 2', 'A, , B']
        titles = ['EXPERIENCE', 'WORK HISTORY', 'EDUCATION', 'TECHNICAL SKILLS', 'TOOLS', 'PROJECTS', 'PATENTS', 'AWARDS', 'LANGUAGES', 'INTERESTS', 'REFERENCES', 'CERTIFICATIONS', 'VOLUNTEERING', 'BERUFSERFAHRUNG', '職歴']
        dates = ['', '2020', '2019 – 2021', 'Mar 2020 – Present', 'Summer 2020', 'x', '2020 bis heute', '01/2020', '2020-05-06']
        for turn in range(1500):
            text = lambda: resume_json.tidy(chance.choice([' ', ', ', ': ']).join(chance.choices(pieces, k=chance.randint(1, 3))))
            def block(rows):
                kind = 'paragraph' if rows else chance.choice(['role', 'role', 'line', 'paragraph', 'paragraph', 'paragraph', 'paragraph'])
                return dict(kind=kind, text=text(), date='' if kind == 'paragraph' else chance.choice(dates), bullet=kind == 'paragraph' and chance.random() < .5)
            sections = []
            for title in chance.sample(titles, chance.randint(1, 5)):
                rows = title in ('TECHNICAL SKILLS', 'TOOLS', 'LANGUAGES', 'INTERESTS')
                found = [block(rows) for _ in range(chance.randint(1, 6))]
                sections.append(dict(title=title, blocks=[dict(b, text=resume_json.skill(b['text'])) for b in found] if title in ('TECHNICAL SKILLS', 'TOOLS') else found))
            document = dict(name='A', headline=text(), contact=[], summary=text(), sections=sections)
            written = resume_json.write(document)
            self.assertEqual(faults(written), [], turn)
            self.assertEqual(read(written)['document'], document, turn)


class Downloads(Trips):
    def setUp(self):
        self.folder = self.enterContext(fixtures.workdir())
        self.enterContext(fixtures.targets())
        self.enterContext(fixtures.profile(name='Zoë 王'))

    def request(self, path, body=None):
        httpd = HTTPServer(('127.0.0.1', 0), server.Dashboard)
        self.addCleanup(httpd.server_close)
        Thread(target=httpd.handle_request, daemon=True).start()
        with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}{path}', data=body and json.dumps(body).encode(),
                             headers={'Host': 'localhost:8741', 'Origin': 'http://localhost:8741', 'Content-Type': 'application/json'})) as response:
            return json.load(response), response.headers

    def test_the_master_a_target_and_a_copy_for_a_role(self):
        with self.assertRaises(HTTPError) as refused:
            self.request('/resume.json')
        self.assertEqual(refused.exception.code, 404)
        fixtures.install(self.folder)
        found, headers = self.request('/resume.json')
        self.assertEqual(found, resume_json.write(fixtures.load('original.json')))
        self.assertEqual(headers['Content-Disposition'], "attachment; filename*=UTF-8''Zo%C3%AB-%E7%8E%8B-Resume.json")
        for target in kit.profiles:
            found, _ = self.request(f'/resume-target/{target}.json')
            self.assertEqual(faults(found), [])
            self.assertEqual(found['basics']['summary'], kit.profiles[target]['summary'])
            again = read(found)['document']
            self.assertEqual(read(resume_json.write(again))['document'], again)
        role = dict(title='Search Engineer', company='Contoso', description='OpenSearch ranking', target='genai')
        short, long = (self.request('/kit', dict(role, length=length))[0] for length in ('short', 'long'))
        self.assertEqual(faults(long['json']), [])
        self.assertNotIn('document', short)
        told = lambda kit_: {item['name'] for item in kit_['json'].get('projects', [])}
        self.assertGreaterEqual(told(long), {kit.portfolio[key]['name'] for key in kit.profiles['genai']['projects']})
        self.assertLess(len(told(short)), len(told(long)))


class Untrusted(Trips):
    def test_other_json_and_broken_files_say_so(self):
        for content, said in [(b'{"name": "app", "version": "1.0"}', 'not a résumé'), (b'[1, 2]', 'not a résumé'), (b'"x"', 'not a résumé'), (b'{"basics": ', 'valid JSON'), (b'\xff\xfe\x00', 'valid JSON'), (b'', 'valid JSON'),
                              (b'[' * 400_000, 'nested'), (b'{"basics":' * 40 + b'1' + b'}' * 40, 'nested'), (b'{"basics": {}}', 'no text'),
                              (json.dumps(dict(basics=dict(name='A'), sections=dict(work=dict(items=[])))).encode(), None)]:
            found = resume_file.ask('json', content)
            self.assertIn(said, found['error']) if said else self.assertNotIn('error', found)
            self.assertEqual(found['document'] is None, bool(said))

    def test_only_web_mail_and_phone_links(self):
        document = self.same(dict(basics=dict(name='A', url='java\nscript:alert(1)', profiles=[dict(network='B', url='data:text/html,x'), dict(network='C', url='http://c.example.com/ü x'),
                                                                                             dict(network='D', url='file:///etc/passwd'), dict(network='E', url='mailto:e@example.com')]),
                                  work=[dict(name='X', position='Y', url='javascript:alert(1)')]))['document']
        self.assertEqual(document['contact'], [['B', ''], ['C', 'https://c.example.com/%C3%BCx'], ['D', ''], ['E', 'mailto:e@example.com']])
        self.assertNotIn('javascript', str(document))

    def test_no_markup_comes_through(self):
        text = '<img src=x onerror=alert(1)>Fast <b>and</b> **bold** <<b>i>one\u0000\ud800, p99 <200 ms & x<y>z'
        document = self.same(dict(basics=dict(name=text, summary=text), work=[dict(name='X', position='Y', summary='<p>a</p><p>b</p>', highlights=['<script>c</script>', '• d'])]))['document']
        self.assertEqual((document['name'], document['summary']), ('Fast and bold one, p99 <200 ms & x<y>z',) * 2)
        self.assertEqual(blocks(document, 'EXPERIENCE')[1:], ['a', 'b', '• c', '• d'])
        html = current(summary=dict(content='<script>alert(1)</script><style>p{}</style><p>Kept &lt;b&gt;words&lt;/b&gt;.</p><iframe src="x">'))
        self.assertEqual(self.same(html)['document']['summary'], 'Kept words.')

    def test_large_files_are_cut_within_the_limits(self):
        for data in (dict(basics=dict(name='A' * 200_000)), dict(basics=dict(name='A', profiles=[dict(network=f'n{n}') for n in range(20_000)])),
                     dict(basics=dict(name='A'), work=[dict(name=f'Co {n}', position='Dev', highlights=['word ' * 20] * 5) for n in range(2_000)]),
                     dict(basics=dict(name='A', summary='word ' * 200_000)), dict(basics=dict(name='A'), skills=[dict(name='s')] * 80_000),
                     dict(basics=dict(name='A', summary='<' * 60_000 + 'b>' * 60_000)), {'basics': dict(name='A'), **{f'part{n}': ['x'] for n in range(5_000)}}):
            found = resume_file.ask('json', json.dumps(data).encode())
            document = resume.clean(found['document'])
            self.assertLess(len(json.dumps(document)), 60_000)
            self.assertEqual(faults(resume_json.write(document)), [])
        self.assertTrue(found['cut'] or len(document['sections']) == 12)

    def test_non_latin_names(self):
        for name in ('王小明', 'محمد علي', 'Željko Đurić', 'Анна Каренина'):
            self.assertEqual(self.same(dict(basics=dict(name=name, location=dict(city='東京')), work=[dict(name='会社', position='技術者', startDate='2020', endDate='2021')]))['document']['name'], name)
