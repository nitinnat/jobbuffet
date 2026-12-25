"""Invented résumés that run 10 to 60 lines past one page, each built differently. Run this file to print how far a tighter
layout alone, the cuts named without AI and the fake provider's edit get each of them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proposals import bullet, role, row

verbs = 'Rebuilt Moved Added Replaced Wrote Designed Measured Automated Split Traced Merged Tuned'.split()
things = ('the nightly stock export', 'the returns ledger', 'the courier label service', 'the store pricing job', 'the refund queue', 'the loyalty import',
          'the depot schedule', 'the supplier feed', 'the shelf audit', 'the basket model', 'the till reconciliation', 'the delivery planner')
results = ('so {n} stores open with the right stock', 'which cut the run from {n} minutes to 6', 'and halved the pages the on-call engineer gets',
           'after {n} late deliveries were traced to it', 'so finance closes the month {n} hours sooner', 'and kept the old one running beside it for {n} days')
extra = (', with a dry run that prints every change before it is made', ', reviewed with the depot managers each week',
         ', and moved its alerts into the shared rotation so one person holds them at a time')


def point(n, long=0):
    """A bullet of one, two or three rows."""
    text = f'{verbs[n % 12]} {things[n * 5 % 12]} {results[n % 6].format(n=12 + n)}{"".join(extra[(n + i) % 3] for i in range(long))}.'
    return bullet(f'<b>{text.split(" so ")[0].split(" which ")[0].rstrip(".")}</b>{text[len(text.split(" so ")[0].split(" which ")[0].rstrip(".")):]}' if n % 4 == 0 else text)


def job(n, count, long=0, start=0):
    title = ('Senior Engineer', 'Data Engineer', 'Platform Engineer', 'Software Engineer', 'Support Engineer', 'Junior Developer', 'Research Assistant', 'Intern')[n]
    employer = ('Contoso', 'Fabrikam', 'Litware', 'Proseware', 'Tailspin', 'Wingtip', 'Springfield University', 'Adatum')[n]
    return [role(f'{title}, {employer}', f'{2023 - 2 * n} – {"Present" if not n else 2025 - 2 * n}'), *(point(start + n * 7 + i, long) for i in range(count))]


skills = [row(f'<b>{label}:</b> {items}') for label, items in (
    ('Languages', 'Python, SQL, Go, TypeScript, Bash'), ('Data', 'Postgres, Airflow, dbt, Kafka, Spark, DuckDB'), ('Cloud', 'AWS, Kubernetes, Terraform, Docker'),
    ('Practice', 'code review, on-call, incident reviews, load tests, runbooks'))]
education = [role('BS Computer Science, Springfield University', '2005 – 2009')]


def made(experience, *more, summary='Engineer who runs the services 140 stores open with: stock, prices and deliveries.', skill=skills, taught=education):
    return dict(name='Sam Example', headline='Senior Engineer  /  Retail Systems',
                contact=[['Springfield', ''], ['+1 555-010-0117', 'tel:+15550100117'], ['sam@example.com', 'mailto:sam@example.com'], ['Site', 'https://example.com/sam']],
                summary=summary, sections=[dict(title='EXPERIENCE', blocks=experience), *more, dict(title='TECHNICAL SKILLS', blocks=skill),
                                           dict(title='EDUCATION', blocks=taught)])


def jobs(*counts, long=0):
    return [block for n, count in enumerate(counts) for block in job(n, count, long)]


def employers():
    """Two employers with several roles each."""
    line = lambda text: dict(kind='line', text=text, date='', bullet=False)
    return [line('Contoso'), *job(0, 7, 1), *job(1, 6, 1), line('Fabrikam'), *job(2, 6, 1), *job(3, 5, 1)]


projects = dict(title='PROJECTS', blocks=[row(f'<b>Tool {n}:</b> {point(n + 30, 1)["text"].replace("<b>", "").replace("</b>", "")}') for n in range(6)])
awards = dict(title='CERTIFICATIONS', blocks=[bullet(f'Certified in {name}, 20{15 + n}') for n, name in enumerate(('incident command', 'data protection', 'first aid', 'cloud practice'))])


def documents():
    return {
        'one long job': made(jobs(26, 4, long=1)),
        'many short jobs': made(jobs(4, 4, 4, 4, 4, 4, 3, 3)),
        'five jobs, long bullets': made(jobs(6, 6, 5, 4, 4, long=1)),
        'employers with several roles': made(employers()),
        'projects and certificates': made(jobs(8, 7, 6), projects, awards),
        'three rows a bullet': made(jobs(8, 7, 6, 5, long=2)),
        'long summary and skills': made(jobs(9, 8, 6), summary=' '.join(['Engineer who runs the services 140 stores open with: stock, prices and deliveries.'] * 7), skill=skills * 3),
        'school first and detailed': dict(made(jobs(10, 9, 8, 6), taught=[*education, bullet('Thesis on stock forecasts for perishable goods, 2009'), bullet('Tutored first-year students in databases for two terms'),
                                                                     role('MS Statistics, Springfield University', '2009 – 2011'), bullet('Studied sampling and experiment design')])),
        'a little over': made(jobs(10, 9, 9, 7)),
        'four jobs, all of it': made(jobs(11, 10, 7, 6, long=1)),
        'six jobs, all of it': made(jobs(9, 8, 7, 6, 5, 4, long=1)),
    }


def facts(doc):
    """What must be there whatever is cut: every job and degree, its dates, and the contact line."""
    return [doc['contact'], [[block['text'], block['date']] for section in doc['sections'] for block in section['blocks'] if block['kind'] != 'paragraph']]


def table():
    import changes
    import editor
    import resume
    found = []
    for name, doc in documents().items():
        doc = resume.clean(doc)
        offered, _ = editor.fit(doc)
        asked, _ = editor.edit(dict(document=doc, instruction='Fit the résumé on one page.'))
        cut, edited = changes.accept(doc, offered['changes'] + offered['cuts']), changes.accept(doc, asked['changes'])
        found.append(dict(name=name, over=resume.measured(doc)['over'], left=offered['result']['over'], text=resume.described(cut)['text'],
                          cuts=len(offered['cuts']), after=offered['cut']['over'], ai=sum(change['op'] != 'layout' for change in asked['changes']),
                          aiAfter=asked['result']['over'], kept=facts(cut) == facts(doc) == facts(edited),
                          lines=sum(len(section['blocks']) for section in doc['sections'])))
    return found


if __name__ == '__main__':
    import canned
    import fixtures
    import llm
    with fixtures.workdir():
        llm.ask = lambda system, user, schema, purpose: dict(data=canned.answer(schema, user), model='fake', provider='fake')
        rows = table()
    print('| Résumé | Over by | Left at 9 pt | Text | Cuts without AI | Left | AI cuts | Left | Facts kept |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- |')
    for item in rows:
        print('|', ' | '.join(str(item[key]) for key in ('name', 'over', 'left', 'text', 'cuts', 'after', 'ai', 'aiAfter', 'kept')), '|')
