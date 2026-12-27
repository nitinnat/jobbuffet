import re
from datetime import date
from urllib.parse import urlencode
from uuid import uuid4

import quality

relationships = ('colleague', 'alumni', 'second', 'recruiter', 'first', 'none')
statuses = ('referred', 'agreed', 'asked', 'to_ask', 'no_reply', 'declined')  # strongest first: the summary reports the first that applies
limits = dict(name=120, via=120, url=500, notes=1000)
most = 100
people = 'https://www.linkedin.com/search/results/people/?'
labels = dict(colleague='Former colleague', weak='Referral request', recruiter='Recruiter', followup='Follow-up')
bidi = re.compile('[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]')


def links(company, schools=()):
    """LinkedIn people-search addresses for the owner's own browser. Nothing here requests them."""
    company, *schools = ('"' + name.replace('"', '') + '"' for name in (company, *schools))
    return dict(search=people + urlencode(dict(keywords=company, network='["F","S"]')),
                alumni=[dict(school=school.strip('"'), url=people + urlencode(dict(keywords=f'{company} {school}'))) for school in schools])


def summary(company, contacts, schools=()):
    best = min(contacts, key=lambda contact: statuses.index(contact['status']), default=None)
    return dict(count=len(contacts), status=best and best['status'], name=best and best['name'], **links(company, schools))


def schools(value):
    if not isinstance(value, list) or len(value) > 5 or not all(isinstance(school, str) and 0 < len(school.strip()) <= 100 for school in value):
        raise ValueError('schools must be up to 5 names')
    return [school.strip() for school in value]


def clean(item, today):
    contact = {field: item.get(field, '') for field in ('name', 'relationship', 'via', 'url', 'status', 'contactedOn', 'notes')}
    if not all(isinstance(value, str) for value in contact.values()):
        raise ValueError('contact fields must be text')
    contact = {field: value.strip() for field, value in contact.items()}
    if not contact['name'] or any(len(contact[field]) > limit for field, limit in limits.items()):
        raise ValueError('a contact needs a name, and its fields have length limits')
    if contact['relationship'] not in relationships or contact['status'] not in statuses:
        raise ValueError('unknown relationship or status')
    if contact['url'] and not re.fullmatch(r'https://[!-~]+', contact['url']):
        raise ValueError('profile URL must be an https:// address in plain characters')
    if any(bidi.search(value) for value in contact.values()):
        raise ValueError('text direction control characters are not accepted')
    if contact['contactedOn'] and (len(contact['contactedOn']) != 10 or date.fromisoformat(contact['contactedOn']) > today):
        raise ValueError('last contacted must be YYYY-MM-DD and not in the future')
    return contact


def edited(contacts, item, today):
    rest = [contact for contact in contacts if contact['id'] != item.get('id')]
    if 'id' in item and len(rest) == len(contacts):
        raise LookupError('unknown contact')
    if item.get('deleted'):
        return rest
    if len(rest) >= most:
        raise ValueError(f'at most {most} contacts per company')
    contact = dict(clean(item, today), id=item.get('id') or uuid4().hex[:8])
    return [row | contact if row['id'] == contact['id'] else row for row in contacts] if 'id' in item else contacts + [contact]


def blurb(document):
    """Two lines about the owner, copied from the master résumé: its headline and the first sentence of its summary."""
    return '\n'.join([' '.join(quality.plain(document['headline']).split()),
                      re.split(r'(?<=[.!?])\s+', quality.plain(document['summary']).strip())[0]])


def drafts(contact, role, company, document, team=None):
    first, me, via, relationship = contact['name'].split()[0], document['name'].split()[0], contact['via'], contact['relationship']
    about = blurb(document)
    posting = f'the {role["title"]} role at {company}:\n{role["url"]}'
    opener = {'alumni': f'We both went to {via}. ', 'second': f'We are both connected to {via}. '}.get(relationship, '') if via else ''
    opener += f'I saw you work on {team}, the team this role is on. ' if team else ''
    # what they are to the person is only said when the person said it
    apart = relationship in ('alumni', 'second')
    recruiting = 'Are you recruiting for it? If not, could you tell me who is?'
    earlier = f'my note from {(sent := date.fromisoformat(contact["contactedOn"])):%b} {sent.day}' if contact['contactedOn'] else 'my earlier note'
    first_ask = dict(
        colleague=f'''Hi {first},

I'm applying for {posting}

{f"We worked together at {via}." if via else "We've worked together, so I wanted to ask you."} Would you refer me for it?

If the referral form asks about me, you can paste this:
{about}

If you'd rather not, that's fine. Just let me know.

{me}''',
        weak=f'''Hi {first},

{opener}I'm applying for {posting}

Would you be open to referring me? {"We haven't worked together, so here is what I do:" if apart else "Here is what I do:"}
{about}

If you'd rather not{" refer someone you haven't worked with" if apart else ""}, I understand. Pointing me to the recruiter or the hiring manager would help as much.

{me}''',
        recruiter=f'''Hi {first},

I'm applying for {posting}

{recruiting}

Two lines on me:
{about}

{me}''')
    kind = 'colleague' if relationship == 'colleague' else 'recruiter' if 'recruiter' in (relationship, contact.get('kind')) else 'weak'
    asked = contact['status'] in ('asked', 'no_reply')
    texts = {kind: first_ask[kind]} | ({'followup': f'''Hi {first},

Following up on {earlier} about {posting}

{recruiting if kind == 'recruiter' else "I'd still like to apply with a referral. Are you able to refer me? A no is fine; I'd just like to know either way."}

In case it saves you time, two lines on me:
{about}

{me}'''} if asked else {})
    return dict(blurb=about, suggested='followup' if asked else kind,
                drafts=[dict(kind=kind, label=labels[kind], text=text, gate=gate(text)) for kind, text in texts.items()])


def intro(name, kind, role, company, document):
    """A first referral ask to a LinkedIn connection, filled from a template: no AI and nothing sent."""
    ask = ('Are you recruiting for it? If not, could you tell me who is?' if kind == 'recruiter' else
           'Would you be open to referring me? If not, pointing me to the hiring manager or the recruiter would help as much.')
    return f'''Hi {name.split()[0]},

I'm applying for the {role["title"]} role at {company}:
{role["url"]}

{ask}

Two lines on me:
{blurb(document)}

{document["name"].split()[0]}'''


def gate(text):
    violations = quality.message(text, 'referral')
    return dict(passed=not violations, violations=violations)
