import csv
import json
import re
import statistics
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

import dol
import eligibility
import paths
import user

uscis = Path('research/h1b/uscis2023.csv')
# H-1B LCAs received in calendar 2025-2026, from the public-domain DOL OFLC disclosures dol.py downloads
period = 'CY2025-2026'
received = (date(2025, 1, 1) - date(1899, 12, 30)).days
suffixes = set('inc incorporated llc corp corporation co pbc ltd lp na us usa ai lab labs technologies and'.split())
metros = {m['region']: set(m['cities']) for m in user.catalogue if m.get('region')}
regions = [*metros, 'Oth']
# a job title that names AI or ML work
ai = re.compile(r'MACHINE LEARNING|\bML\b|\bAI\b|ARTIFICIAL|APPLIED (AI|SCIEN)|RESEARCH (SCIEN|ENG)|DEEP LEARNING|\bLLM|GENERATIVE|GEN AI'
                r'|GENAI|MEMBER OF TECHNICAL STAFF|DATA SCIEN|NLP|COMPUTER VISION|APPLIED ENG|AGENT')
# company -> its employer names in the DOL disclosures, other public names, ATS board slugs
companies = {
    'Anthropic': (['ANTHROPIC PBC'], [], []),
    'OpenAI': (['OPENAI OPCO LLC'], ['OpenAI OpCo'], []),
    'xAI': (['X AI LLC', 'X AI CORP', 'X AI', 'XAI INC'], [], []),
    'Thinking Machines': (['THINKING MACHINES LAB INC', 'THINKING MACHINES LAB'], [], []),
    'Mistral AI': (['MISTRAL AI INC'], [], ['mistralai']),
    'Cohere': (['COHERE US INC'], [], []),
    'Perplexity': (['PERPLEXITY AI INC'], [], ['perplexityai']),
    'Reflection AI': (['REFLECTION AI INC', 'REFLECTION AI'], [], []),
    'Physical Intelligence': (['PHYSICAL INTELLIGENCE (PI) INC', 'PHYSICAL INTELLIGENCE PI INC'], [], []),
    'Character.AI': (['CHARACTER TECHNOLOGIES INC'], [], ['characterai']),
    'Glean': (['GLEAN TECHNOLOGIES INC'], [], ['gleanwork']),
    'Sierra': (['SIERRA TECHNOLOGIES INC'], [], []),
    'Decagon': (['DECAGON AI INC'], [], []),
    'Harvey': (['HARVEY AI CORPORATION', 'COUNSEL AI CORPORATION'], ['Counsel AI'], []),
    'Cursor': (['ANYSPHERE INC'], ['Anysphere'], []),
    'Cognition': (['COGNITION AI INC'], [], []),
    'Replit': (['REPLIT INC'], [], []),
    'Writer': (['WRITER INC'], [], []),
    'Hebbia': (['HEBBIA INC'], [], []),
    'Abridge': (['ABRIDGE AI INC'], [], []),
    'Hippocratic AI': (['HIPPOCRATIC AI INC'], [], ['hippocraticai']),
    'Cresta': (['CRESTA INTELLIGENCE INC'], ['Cresta Intelligence'], []),
    'Moveworks': (['MOVEWORKS INC'], [], []),
    'Notion': (['NOTION LABS INC'], [], []),
    'Retool': (['RETOOL INC'], [], []),
    'Figma': (['FIGMA INC'], [], []),
    'Ramp': (['RAMP BUSINESS CORPORATION'], ['Ramp Business Corporation'], []),
    'Brex': (['BREX INC', 'BREX LLC'], [], []),
    'Databricks': (['DATABRICKS INC'], [], []),
    'Scale AI': (['SCALE AI INC'], [], ['scaleai']),
    'Together AI': (['TOGETHER COMPUTER INC'], ['Together Computer'], ['togetherai']),
    'Fireworks AI': (['FIREWORKSAI INC', 'FIREWORKS AI INC'], [], ['fireworksai']),
    'Baseten': (['BASETEN LABS INC'], [], []),
    'Modal': (['MODAL LABS INC'], [], []),
    'Anyscale': (['ANYSCALE INC'], [], []),
    'LangChain': (['LANGCHAIN INC'], [], []),
    'CoreWeave': (['COREWEAVE INC'], [], []),
    'Cerebras': (['CEREBRAS SYSTEMS INC'], ['Cerebras Systems'], []),
    'Groq': (['GROQ INC'], [], []),
    'Vercel': (['VERCEL INC'], [], []),
    'Snowflake': (['SNOWFLAKE INC'], ['Snowflake Computing'], []),
    'Google': (['GOOGLE LLC'], ['Google DeepMind', 'DeepMind'], []),
    'Meta': (['META PLATFORMS INC'], ['Meta Platforms', 'Facebook'], []),
    'Microsoft': (['MICROSOFT CORPORATION'], [], []),
    'Amazon': (['AMAZON.COM SERVICES LLC'], ['Amazon.com', 'Amazon.com Services', 'Amazon Development Center', 'Amazon Development Center U.S.'], []),
    'AWS': (['AMAZON WEB SERVICES INC'], ['Amazon Web Services'], []),
    'Apple': (['APPLE INC'], [], []),
    'NVIDIA': (['NVIDIA CORPORATION'], [], []),
    'Salesforce': (['SALESFORCE INC'], ['Salesforce.com'], []),
    'LinkedIn': (['LINKEDIN CORPORATION'], [], []),
    'Uber': (['UBER TECHNOLOGIES INC'], [], []),
    'Airbnb': (['AIRBNB INC'], [], []),
    'Stripe': (['STRIPE INC', 'STRIPE LLC'], [], []),
    'ServiceNow': (['SERVICENOW INC'], [], []),
    'Adobe': (['ADOBE INC'], ['Adobe Systems'], []),
    'Intuit': (['INTUIT INC'], [], []),
    'Pinterest': (['PINTEREST INC'], [], []),
    'DoorDash': (['DOORDASH INC'], [], ['doordashusa']),
    'Netflix': (['NETFLIX INC'], [], []),
    'Neuralink': (['NEURALINK CORP', 'NEURALINK CORPORATION'], [], []),
    'Precision Neuroscience': (['PRECISION NEUROSCIENCE CORPORATION'], [], []),
    'JPMorgan Chase': (['JPMORGAN CHASE & CO'], ['JPMorgan', 'JPMC'], []),
    'Capital One': (['CAPITAL ONE SERVICES LLC'], ['Capital One Services'], []),
    'Goldman Sachs': (['GOLDMAN SACHS & CO LLC'], [], []),
    'Toyota North America': (['TOYOTA MOTOR NORTH AMERICA INC'], ['Toyota Motor North America'], []),
    'AT&T': (['AT&T SERVICES INC'], ['AT&T Services', 'ATT'], []),
    'Charles Schwab': (['CHARLES SCHWAB & CO INC', 'CHARLES SCHWAB & COMPANY INC'], ['Schwab'], []),
    'Fidelity': (['FMR LLC'], ['FMR', 'Fidelity Investments'], []),
    'State Farm': (['STATE FARM MUTUAL AUTOMOBILE INSURANCE COMPANY'], ['State Farm Mutual Automobile Insurance Company'], []),
    'Texas Instruments': (['TEXAS INSTRUMENTS INC', 'TEXAS INSTRUMENTS INCORPORATED'], [], []),
    'American Airlines': (['AMERICAN AIRLINES INC'], [], []),
    'Wells Fargo': (['WELLS FARGO BANK NA', 'WELLS FARGO BANK N A'], ['Wells Fargo Bank'], []),
    'Bank of America': (['BANK OF AMERICA N A', 'BANK OF AMERICA NA'], [], []),
    'Match Group': (['MATCH GROUP LLC', 'MATCH GROUP INC', 'MATCH GROUP AMERICAS LLC'], [], []),
}
# employers whose stated policy rules out an H-1B transfer, whatever they file
no_transfer = {'GitLab': 'Policy: does not support H-1B transfers'}
# employers shown with their USCIS Employer Data Hub approvals (public domain; the USCIS employer names, punctuation aside),
# which stand in for filings when the LCAs have none. They carry no AI-role count, so earn 'strong' only at `strong_approvals`
approved = {'Amazon': 'AMAZON COM SERVICES LLC|AMAZON DEVELOPMENT CENTER US INC'}
strong_approvals = 1000
# amazon.jobs lists every posting under Amazon; one that names an AWS team in its title or opening sentence is hired by AWS
teams = {'amazon': ('aws', re.compile(r"\bAWS\b|Amazon Web Services|SageMaker|Bedrock|\bNeuron\b|Annapurna"))}


def normalize(company):
    # a name in another script is compared by its own letters
    if any(char.isalpha() and 'LATIN' not in unicodedata.name(char, '') for char in company):
        return user.bare(re.sub(r'\([^)]*\)', ' ', company)) or user.bare(company)
    text = unicodedata.normalize('NFKD', company).encode('ascii', 'ignore').decode().lower()
    words = re.sub(r'[^a-z0-9]+', ' ', re.sub(r'\([^)]*\)', ' ', text).replace('&', ' and ')).split()
    while len(words) > 1 and words[-1] in suffixes:
        words.pop()
    return ''.join(words)


def words(employer):
    return ' '.join(re.findall('[A-Z0-9&]+', employer.upper())).split(' D B A ')[0]


def tier(filings, ai):
    if not filings:
        return 'unknown'
    if ai >= 20:
        return 'strong'
    if filings >= 50 or (ai >= 5 and filings >= 10):
        return 'some'
    return 'thin'


def approvals(employers):
    counts = Counter()
    with uscis.open(newline='') as file:
        for row in csv.DictReader(file):
            name = words(row['Employer'])
            if re.fullmatch(employers, name):
                counts[name] += int(row['Initial Approval']) + int(row['Continuing Approval'])
    return dict(period='FY2023', total=sum(counts.values()), entities=dict(counts.most_common()))


def blank(name):
    return dict(name=name, aliases=[], slugs=[], filings=0, aiFilings=0, medianWage=None, regions=dict.fromkeys(regions, 0),
                period=period)


def build(rows):
    found = {words(entity): name for name, (entities, _, _) in companies.items() for entity in entities}
    table = {name: dict(blank(name), aliases=aliases, slugs=slugs) for name, (_, aliases, slugs) in companies.items()}
    wages = {name: [] for name in companies}
    for row in rows:
        name = found.get(words(row['EMPLOYER_NAME']))
        if (not name or row['VISA_CLASS'] != 'H-1B' or row['CASE_STATUS'].strip().lower() not in dol.certified
                or int(float(row['RECEIVED_DATE'] or 0)) < received):
            continue
        record = table[name]
        record['filings'] += 1
        city = row['WORKSITE_CITY'].strip().upper()
        record['regions'][next((region for region, cities in metros.items() if city in cities), 'Oth')] += 1
        if ai.search(row['JOB_TITLE'].upper()):
            record['aiFilings'] += 1
            wages[name] += filter(None, [dol.wage(row['WAGE_RATE_OF_PAY_FROM'], row['WAGE_UNIT_OF_PAY'])])
    for name, pays in wages.items():
        table[name]['medianWage'] = int(statistics.median(pays)) if pays else None
    for name, employers in approved.items():
        table[name]['approvals'] = approvals(employers)
    for row in table.values():
        total = (row.get('approvals') or {}).get('total') or 0
        row['tier'] = (tier(row['filings'], row['aiFilings']) if row['filings']
                       else 'strong' if total >= strong_approvals else tier(total, 0))
        if not row['filings']:
            row.update(filings=None, aiFilings=None, regions=None)
    for name, note in no_transfer.items():
        table[name] = dict(name=name, aliases=[], slugs=[], filings=None, aiFilings=None, medianWage=None,
                           regions=None, period=period, tier='none', note=note)
    return sorted(table.values(), key=lambda row: (-(row['aiFilings'] or 0), -(row['filings'] or 0), row['name']))


def index(rows=None):
    return {normalize(key): row for row in rows or json.loads(output().read_text())
            for key in [row['name'], *row['aliases'], *row['slugs']]}


def output():
    return paths.config('sponsors.json')


def employer(job):
    name = normalize(job.get('company') or '')
    team, pattern = teams.get(name, (None, None))
    opening = re.split(r'(?<=[.!?])\s', job.get('description') or '', maxsplit=1)[0]
    return team if team and pattern.search((job.get('title') or '') + ' ' + opening) else name


def record(name, lookup, shown=None):
    """The one sponsor answer for an employer, and its DOL evidence. An employer outside the sponsor table takes its tier
    from its own DOL H-1B LCAs, which carry no AI-role count."""
    row, found = lookup.get(normalize(name)), dol.evidence(name, lookup)
    return (dict(name=row['name'], tier=row['tier'], filings=row['filings'], aiFilings=row['aiFilings'],
                 medianWage=row['medianWage'], period=row['period'], approvals=row.get('approvals')) if row
            else found and found['h1b'] and dict(name=shown or name, tier=tier(found['h1b'], 0), filings=None,
                                                 aiFilings=None, medianWage=None, period=found['year'], approvals=None)
            or None), found


def attach(jobs):
    lookup = index()
    for job in jobs:
        job['sponsor'], job['dol'] = record(employer(job), lookup, job.get('company'))
    return jobs


def visa_text(body):
    return eligibility.sponsorship(body)[1]


if __name__ == '__main__':
    # each file holds one quarter's determinations; FY2025 Q1 was decided before 2025
    files = [f'LCA_Disclosure_Data_FY2025_Q{quarter}.xlsx' for quarter in (2, 3, 4)] + dol.files['lca']
    built = build(row for name in files for row in dol.rows(dol.fetch(name)))
    (paths.defaults / 'sponsors.json').write_text(json.dumps(built, ensure_ascii=False, indent=1)+'\n')
    print('[sponsors] wrote', len(built), 'employers', {t: sum(r['tier'] == t for r in built) for t in ['strong', 'some', 'thin', 'none', 'unknown']})
