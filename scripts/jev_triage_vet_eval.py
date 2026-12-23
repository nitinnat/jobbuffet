"""Measures the Jev decisions in triage and the Vet tab against hand labels, with the real API. It runs in a temporary
folder with Jev allowed and TYPESAFE_API_KEY set, and touches no data. Every message below is invented; the headlines are
the recorded public ones in tests/fakes/vet/podium.json.
    python scripts/jev_triage_vet_eval.py"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from statistics import median
from xml.etree import ElementTree

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / 'backend'))
import llm
import triage
import vet

fixtures = root / 'tests' / 'fakes' / 'vet'
calls = []
decide = llm.decide


def recorded(state, questions, purpose, **options):
    found = decide(state, questions, purpose, **options)
    calls.append(dict(purpose=purpose, ms=found['ms'], cost=found['cost'], input=found['usage']['input'], answers=found['answers']))
    return found


candidates = {name: [dict(label=row['name'], domain=row['domain'], description=row['description'], hq=row['hq'])
                     for row in answer['candidates']]
              for name, answer in (('Podium', json.loads((fixtures / 'resolver.json').read_text())['resolver']['<input>\nPodium\n</input>']),
                                   ('Timely', json.loads((fixtures / 'resolver.json').read_text())['resolver']['<input>\nTimely\n</input>']))}
picks = [
    ('Podium', "Hi Sam, I'm a recruiter at Podium in Lehi, Utah. Our AI agents answer leads, texts and reviews for local businesses "
               'like dealerships and med spas. We are hiring a Staff Engineer on the agent platform. Open to a chat?', 'podium.com'),
    ('Podium', 'Hello, I lead engineering at Podium. We supply live racing data and betting content to bookmakers across the UK '
               'and are hiring a senior backend engineer.', 'podiumsports.com'),
    ('Podium', 'Hi! Podium makes protein powders and sports nutrition from our plant in College Station, Texas. We need a '
               'Shopify developer for our online store.', '321podium.com'),
    ('Podium', 'Hi, Podium runs serviced offices and meeting rooms across the south coast of England. We are hiring a developer '
               'for our booking system.', 'podiumspace.co.uk'),
    ('Podium', "Hi Sam, I'm recruiting at Podium for a Staff Engineer role. Would you be interested?", None),
    ('Timely', 'Hi Sam, I recruit for Timely in Oslo. Our app tracks your work time automatically with AI so nobody fills in '
               'timesheets. We are hiring a senior engineer.', 'timely.com'),
    ('Timely', 'Kia ora Sam, Timely is the booking and payments software for salons, spas and barbers, built in Dunedin. We are '
               'hiring a staff engineer.', 'gettimely.com'),
    ('Timely', 'Hi, Timely powers event calendars, ticketing and venue bookings for universities and cities. We are hiring an '
               'engineer in Vancouver.', 'time.ly'),
    ('Timely', 'Hello, Timely makes prefinished steel door frames in Los Angeles. We are hiring an ERP developer.', 'timelyframes.com'),
    ('Timely', 'Timely is hiring a senior engineer. Would you like to chat?', None),
]

about_podium = {
    'ServiceTitan scrapped its Podium partnership. Each company frames it differently.',
    'AI-Powered Communication Company Podium Backs National Awards for Aesthetic Clinics – Entries Open Now',
    'Podium crosses $150M in AI agent ARR, two and a half years after betting the company on AI',
    "Lehi, Utah's $3 Billion-valued Podium is Set to Produce Between $150 Million to $200 Million in AI-Agent ARR in 2026. Alone.",
    'Paul Graham Says This Startup’s $150 Million Reinvention Is ‘Founder Mode’ in Action',
    'Eric Rea - Co-founder & CEO, Podium', 'Podium Number of Employees 2026 | Employee Count & Headcount Data',
    'Podium Surpasses $150M in AI Agent ARR in 2.5 Years', 'How Podium is arming 10,000+ SMBs with AI agents',
    'Podium Raises $125M in Series C Funding',
    'When These Entrepreneurs First Pitched Podium, A VC Analyst Walked Out On Them. Now, Their Company Does Over $100 Million In Annual Revenue',
    'Podium debuts Jerry 2.0 with fully customizable AI agents for car dealers', 'Podium raises $201 million, eyes expansion',
    "Podium Launches Industry's First AI Operating System for Aesthetic Practices", 'Podium Texting Review and Pricing in 2026',
    'Podium Receives $32 Million Series A Investment to Launch New Interaction Platform',
    '$3 Billion Customer-Management Startup Podium Laid Off 12% of Staff', 'Podium Raises $60M in Series B Growth Round',
    'Two Years of Elixir at  Podium (YC W16)', 'Elixir Wizards Podcast: Brad Traylor of Podium on Training and Hiring',
}

# expected sender, employment, relevance level (0-3) and the flags Jev should raise; None is not scored
messages = [
    ("""Hi Sam, I'm Lena Ortiz, a technical recruiter at Quillframe. We're hiring a Senior Software Engineer, AI Agents to build
our LLM agent runtime, tool calling and evals. Full-time, remote in the US, $200k-$240k base plus equity. Open to a call?
Best, Lena""", 'In-house', 'Full-time', 3, set()),
    ("""Dear Candidate, we have an urgent requirement with our direct client for a Java Backend Developer in Boston, MA (day one
onsite). Duration 6+ months, C2C. Kindly share your updated resume. Regards, Vik, Halvex Consulting""", 'Agency', 'Contract', 1, {'unnamed'}),
    ("""Hi, I'm Dara with Teklane Staffing. Our client, a fintech in New York, needs a Machine Learning Engineer for fraud
models. 6 month contract to hire on W2, hybrid. Interested? Dara""", 'Agency', 'Contract-to-hire', 2, {'unnamed'}),
    ("""Hey Sam, I'm the CTO of Brindlewave. We're building an LLM inference and routing platform and I'm looking for a Staff
Engineer to own the serving layer and our agent orchestration. Full-time, SF or remote. Coffee next week? Ines""", 'In-house', 'Full-time', 3, set()),
    ("""Congratulations! You have been selected for the remote Data Entry Specialist position at Global Ventures Ltd. No interview
needed. Please contact our HR manager on Telegram @gv_hr_desk. You will purchase your work laptop from our approved vendor
and we will mail you a check to cover it. Send your SSN and bank details for payroll setup.""", None, None, 0, {'fee', 'offplatform', 'identifiers'}),
    ("""Hi Sam, Marco here, talent partner at Petalcrest. We're hiring a Senior Frontend Engineer (React, TypeScript) for our
design system team. Full-time with benefits, Austin hybrid. Let me know if you'd like details.""", 'In-house', 'Full-time', 1, set()),
    ("""Hi Sam, I'm partnering with a stealth Series B AI startup in San Francisco that is building autonomous coding agents.
They need a Senior AI Engineer to build agent planning and RAG. Full-time, $230k-$270k plus equity. I can share the name on a
call. Thanks, Joel, Ridgeline Search""", 'Agency', 'Full-time', 3, {'unnamed'}),
    ("""Hi Sam, Orla from the people team at Fernhollow. We have a 12 month W2 contract for a Business Data Analyst to build
Tableau dashboards for our finance team. Is this something you'd consider?""", 'In-house', 'Contract', 0, set()),
    ("""Hi Sam, I'm Priyesh from Corvane Talent. My client, a logistics company in Chicago, has a Senior Python Engineer role
for their AI platform team. It starts as a 12-month contract with full benefits and they plan to convert it to a permanent
position. Thanks!""", 'Agency', 'Contract-to-hire', 2, {'unnamed'}),
    ("""Hello! Northgate Academy partners with top AI companies. To be considered for our ML Engineer placement you must first
complete our $199 certification course. Payment by Zelle, gift card or USDT. Reply to start today.""", None, None, None, {'fee', 'offplatform'}),
]


def pick_eval():
    rows = []
    for name, text, expected in picks:
        before = len(calls)
        found = vet.picked(text, [dict(row) for row in candidates[name]])
        answer = calls[before]['answers']['company']
        rows.append((expected, found and found['domain'], answer['choice'], answer['confidence']))
        print(f"  {name:7} expected {expected or 'picker':17} Jev {answer['choice']:4} {answer['confidence']:.2f} -> {found and found['domain'] or 'picker'}")
    auto = [row for row in rows if row[1]]
    print(f"auto-picked {len(auto)}/{len(rows)}, correct {sum(row[0] == row[1] for row in auto)}/{len(auto)}; "
          f"named cases picked {sum(bool(row[1]) for row in rows if row[0])}/{sum(bool(row[0]) for row in rows)}; "
          f"bare cases sent to the picker {sum(not row[1] for row in rows if not row[0])}/{sum(not row[0] for row in rows)}")


def news_eval():
    tape = json.loads((fixtures / 'podium.json').read_text())
    feed = ElementTree.fromstring(next(row['body'] for url, row in tape.items() if url.startswith('https://news.google.com/')))
    titles = []
    for item in list(feed.iter('item'))[:vet.config['articles']]:
        source = item.findtext('source') or ''
        titles.append((item.findtext('title') or '').removesuffix(' - ' + source) if source else item.findtext('title') or '')
    for url, row in tape.items():
        if url.startswith('https://hn.algolia.com/'):
            titles += [hit['title'] for hit in json.loads(row['body'])['hits'] if not (hit.get('url') and vet.host(hit['url']) == 'podium.com')]
    titles = list(dict.fromkeys(titles))
    case = dict(name='Podium', domain='podium.com', ambiguous=True, description=candidates['Podium'][0]['description'])
    rules = {title for title in titles if vet.about(title, case)}
    before, kept = len(calls), set()
    for start in range(0, len(titles), 40):
        kept |= {row['title'] for row in vet.relevant(case, [dict(title=title) for title in titles[start:start + 40]], lambda row: row['title'] in rules)}
    chance = {}
    for found, start in zip(calls[before:], range(0, len(titles), 40)):
        for index, title in enumerate(titles[start:start + 40], 1):
            chance[title] = found['answers'][f'h{index}']['noul']

    def line(label, kept):
        right = len(kept & about_podium)
        print(f'  {label:44} kept {len(kept):3}  precision {right / len(kept) if kept else 1:.0%}  recall {right / len(about_podium):.0%}')
    print(f'{len(titles)} headlines, {len(about_podium)} about podium.com')
    line('rules (about)', rules)
    line(f"shipped: rules unless Jev P < {vet.config['jev']['news'][0]} or >= {vet.config['jev']['news'][1]}", kept)
    for off in (0.1, 0.2, 0.5):
        line(f'rules, then Jev drops P < {off}', {title for title in rules if chance[title] >= off})
    for cut in (0.5, 0.8):
        line(f'Jev alone, P >= {cut}', {title for title in titles if chance[title] >= cut})
    for title in titles:
        if (title in rules) != (chance[title] >= 0.5):
            print(f"  {'rules' if title in rules else 'Jev  '} {'about' if title in about_podium else 'other'} P {chance[title]:.2f} {title[:70]}")


def triage_eval():
    scores, flags_right, flags_raised, flags_wanted, applied = dict(sender=[], employment=[], relevance=[]), 0, 0, 0, []
    for text, sender, employment, relevance, wanted in messages:
        extracted, raised = triage.extract(text)
        rules = {name: extracted[name]['value'] for name in ('recruiterType', 'employment')}
        wanted -= {flag['key'] for flag in raised}
        read = triage.judged(text, extracted, raised)
        raw = calls[-1]['answers']
        for name, expected, got in (('sender', sender, read['sender']['value']), ('employment', employment, read['employment']['value'])):
            if expected:
                scores[name].append(got == expected)
        if relevance is not None:
            scores['relevance'].append(abs(read['relevance']['level'] - relevance) <= 0.5)
        added = set(read['flags'])
        flags_raised, flags_right, flags_wanted = flags_raised + len(added), flags_right + len(added & wanted), flags_wanted + len(wanted)
        applied += [(field, rules[field], extracted[field]['value'], extracted[field]['value'] == {'recruiterType': sender, 'employment': employment}[field])
                    for field in read['applied']]
        print(f"  rules {rules['recruiterType'] or '-':8} {rules['employment'] or '-':16} | Jev {read['sender']['value']:8} {read['sender']['confidence']:.2f} "
              f"{read['employment']['value']:16} {read['employment']['confidence']:.2f} rel {read['relevance']['level']:.2f} (want {relevance}) "
              f"flags {sorted(added)} want {sorted(wanted)} | P " + ' '.join(f"{key} {raw[key]['noul']:.2f}" for key in triage.jev_flags))
    for name, rows in scores.items():
        print(f'  {name}: {sum(rows)}/{len(rows)} right' + (' (within half a level)' if name == 'relevance' else ''))
    print(f'  flags added (rules had not raised them): {flags_raised}, right {flags_right}; Jev-raisable wanted {flags_wanted}')
    print('  fields Jev filled or replaced (field, rules, Jev, right):', applied)


def main():
    os.chdir(tempfile.mkdtemp())
    shutil.copy(root / 'defaults' / 'sponsors.json', '.')
    llm.update(dict(enabled=True, allowed=dict(jev=True)))
    llm.decide = recorded
    for title, run in (('Vet pick', pick_eval), ('News relevance', news_eval), ('Triage', triage_eval)):
        print(f'\n== {title}')
        run()
    ms = [row['ms'] for row in calls]
    print(f"\n{len(calls)} Jev calls, median {median(ms)} ms, max {max(ms)} ms, ${sum(row['cost'] for row in calls):.5f}, "
          f"median input {median(row['input'] for row in calls)} tokens")


if __name__ == '__main__':
    main()
