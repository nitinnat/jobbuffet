"""Proposals a model could make for one résumé, and what it becomes with them. Run this file to print changes.json, which the
server's tests and web/src/editor/changes.test.js both read."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
file = Path(__file__).with_name('changes.json')


def bullet(text):
    return dict(kind='paragraph', text=text, date='', bullet=True)


def row(text):
    return dict(kind='paragraph', text=text, date='', bullet=False)


def role(text, date):
    return dict(kind='role', text=text, date=date, bullet=False)


billing = 'Cut invoice run time from 9 hours to 40 minutes by partitioning the ledger by region.'
queue = 'Moved meter ingestion to a queue so late readings are billed in the next cycle.'
alerts = 'Added alerts that page the on-call engineer when 3 invoice runs fail in a row.'
runbook = 'Wrote the runbook the on-call rotation follows for failed invoice runs.'
tracker = 'Replaced a spreadsheet tracker with a warehouse that 30 dispatchers query directly.'
loads = 'Built an alert that flags late loads 6 hours ahead from carrier pings.'


def document():
    return dict(name='Ada Example', headline='Staff Engineer  /  Billing Systems',
                contact=[['Springfield', ''], ['+1 555-010-0199', 'tel:+15550100199'], ['ada@example.com', 'mailto:ada@example.com']],
                summary='Builds billing systems for 40 regional utilities.',
                sections=[dict(title='EXPERIENCE', blocks=[
                    role('Senior Engineer, Example Utility', 'Mar 2020 – Present'), bullet(billing), bullet(queue), bullet(alerts), bullet(runbook),
                    role('Data Engineer, Contoso Freight', 'Jun 2015 – Feb 2020'), bullet(tracker), bullet(loads)]),
                          dict(title='TECHNICAL SKILLS', blocks=[row('<b>Languages:</b> Python, SQL'), row('<b>Tools:</b> Airflow, Postgres')]),
                          dict(title='EDUCATION', blocks=[role('BS Computer Science, Springfield University', '2011 – 2015')])])


def op(op, line, text='', lines=(), after=''):
    return dict(op=op, line=line, text=text, lines=list(lines), after=after)


cases = {
    'reorder within a role': ('Lead with the newest work', [op('move', '0.4', after='0.0'), op('move', '0.1', after='0.3'), op('move', '0.3', after='0.4')]),
    'merge, remove and move together': ('Make it shorter', [
        op('merge', '0.3', 'Added alerts that page the on-call engineer when 3 invoice runs fail in a row, with the runbook the rotation follows.', ['0.4']),
        op('remove', '0.2'), op('move', '0.3', after='0.0'), op('move', '0.1', after='0.2')]),
    'a job goes when it is named': ('Remove the Contoso Freight job', [op('remove', '0.5'), op('remove', '0.6'), op('rewrite', '0.7', 'Built an alert that flags late loads 6 hours ahead.')]),
    'a role moves with its bullets': ('Put the older role first', [op('move', '0.5', after='section.0'), op('move', '0.7', after='0.5')]),
    'a new line and an empty section': ('Drop the skills, and add that I set up the on-call rotation for the billing services team', [
        op('remove', '1.0'), op('remove', '1.1'), op('add', '', 'Set up the on-call rotation for the billing services team.', after='0.2'),
        op('move', '0.1', after='0.3')]),
    'contact details and texts': ('Take out my phone number and shorten the summary', [
        op('remove', 'contact.1'), op('rewrite', 'summary', 'Builds billing systems for utilities.'), op('rewrite', 'contact.2', 'Ada@example.com')]),
    'a skill row from a job': ('Tidy up', [op('move', '0.7', after='1.1')]),
}


def outline(doc):
    return [doc['summary'], [label for label, _ in doc['contact']], [[section['title'], [block['text'] for block in section['blocks']]] for section in doc['sections']]]


def results():
    import changes
    import editor
    import resume
    doc = resume.clean(document())
    found = []
    for name, (instruction, proposed) in cases.items():
        made = editor.review(doc, proposed, instruction)
        after = lambda taken: outline(changes.accept(doc, taken))
        found.append(dict(name=name, changes=made, all=after(made), alone=[after([change]) for change in made]))
    return dict(document=doc, cases=found)


if __name__ == '__main__':
    os.chdir(tempfile.mkdtemp())
    print(json.dumps(results(), ensure_ascii=False, indent=1))
