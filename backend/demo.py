import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from time import sleep

import application
import db
import desktop
import fixtures
import kit
import paths
import pipeline
import research
import vet

# fictional companies and roles for the demo feed; the persona in backend/fixtures/persona is the person searching
companies = ('Contoso', 'Fabrikam', 'Litware', 'Proseware', 'Woodgrove Bank', 'Alpine Ski House', 'Coho Winery', 'Lucerne Publishing',
             'Trey Research', 'Wingtip Toys', 'Fourth Coffee', 'Humongous Insurance')
roles = (
    ('Senior Software Engineer, Search Relevance', 'New York, NY', ['NYC'], '$190,000 - $230,000',
     'Own ranking for product search across 2 million listings.\nRequirements\n- 5+ years building search or ranking systems\n'
     '- Python and SQL\n- OpenSearch or Elasticsearch\nNice to have\n- Learning-to-rank models'),
    ('Senior Applied AI Engineer, Assistants', 'Remote - US', ['Remote'], '$185,000 - $225,000',
     'Build an assistant that answers questions from internal documents with citations.\nRequirements\n- LLM application experience\n'
     '- Retrieval and evaluation sets\n- Python'),
    ('Staff Machine Learning Engineer, Forecasting', 'Seattle, WA', ['Seattle'], '$210,000 - $260,000',
     'Lead demand forecasting for 900 stores.\nRequirements\n- Time-series forecasting in production\n- LightGBM or PyTorch\n- Airflow'),
    ('Senior ML Platform Engineer', 'San Francisco, CA', ['Bay Area'], '$200,000 - $250,000',
     'Run the feature store and training pipelines.\nRequirements\n- Kubernetes and Airflow\n- Python or Go\n- On-call for data services'),
    ('Senior Software Engineer, Retrieval', 'Remote - US', ['Remote'], '$180,000 - $215,000',
     'Build hybrid retrieval with embeddings and a reranker.\nRequirements\n- Search or retrieval systems\n- Python\n- Offline evaluation'),
    ('Machine Learning Engineer, Ranking', 'New York, NY', ['NYC'], '$170,000 - $205,000',
     'Train ranking models for the home page.\nRequirements\n- Ranking models in production\n- Python, SQL\n- A/B testing'),
    ('Senior Data Engineer, Pipelines', 'Austin, TX', ['Austin'], '$165,000 - $195,000',
     'Own the pipelines that feed pricing and forecasting.\nRequirements\n- Airflow or Dagster\n- SQL and Python\n- Postgres'),
    ('Founding AI Engineer', 'New York, NY', ['NYC'], '$170,000 - $210,000',
     'First engineer on a contracts product.\nRequirements\n- Ship LLM features end to end\n- Python and TypeScript\n- Talk to customers'),
    ('Senior Software Engineer, Evals', 'Remote - US', ['Remote'], '$175,000 - $215,000',
     'Build the evaluation harness every model change runs through.\nRequirements\n- Evaluation sets and metrics\n- Python\n- CI pipelines'),
    ('Software Engineer, Search Infrastructure', 'Seattle, WA', ['Seattle'], '$160,000 - $195,000',
     'Keep the search cluster fast and up.\nRequirements\n- OpenSearch or Solr operations\n- Java or Python\n- On-call'),
    ('Senior Machine Learning Engineer, Pricing', 'San Jose, CA', ['Bay Area'], '$195,000 - $240,000',
     'Model price elasticity for 40,000 products.\nRequirements\n- Regression and forecasting\n- Python, SQL\n- Experiment design'),
    ('Staff Software Engineer, AI Agents', 'Remote - US', ['Remote'], '$220,000 - $270,000',
     'Lead the agent runtime: tools, memory and evaluation.\nRequirements\n- LLM agents in production\n- Python or Go\n- Distributed systems'),
)
researched = dict(
    boardsearch=[dict(id='research-northwind-1', company='Northwind Traders', title='Senior Machine Learning Engineer, Search', location='Remote (United States)',
                      pay='$185,000 - $225,000', visa='Posting says nothing about sponsorship.', source='Job board search → employer site',
                      notes='Small search team. The posting names its evaluation sets and an on-call rota of one week in six.',
                      next='Ask who reviews ranking changes.', url='https://careers.example.com/northwind/ml-search',
                      description='Own ranking and retrieval for a wholesale catalogue. Requires 5+ years with search or ranking systems, Python and SQL.'),
                 dict(id='research-tailspin-101', company='Tailspin Toys', title='Senior Software Engineer, Search', location='New York, NY', pay='', visa='Unknown',
                      source='Job board search → employer board', notes='Also on the employer board the scan reads. The team lead spoke about this rebuild at a meetup.',
                      next='Mention the search rebuild.', url='https://boards.example.com/tailspin/jobs/101?utm_source=board', description='')],
    marketsearch=[dict(id='research-adatum-1', company='Adatum', title='Staff AI Engineer, Agents', location='New York, NY', pay='$210,000 - $250,000',
                       visa='Employer offers visa sponsorship.', source='Investor job board → employer site', notes='Series B company. Agents run in production for claims handling.',
                       next='Confirm the office days.', url='https://careers.example.com/adatum/staff-ai',
                       description='Build tool-using agents and the evaluation that gates each release. Requires production LLM experience and Python.'),
                  dict(id='research-adatum-2', company='Adatum', title='Engineering Manager, AI Platform', location='New York, NY', pay='', visa='Unknown',
                       source='Investor job board → employer site', notes='Manages eight engineers.', next='', url='https://careers.example.com/adatum/em-platform',
                       description='Lead the platform team.')],
    startupsearch=[dict(id='research-vanarsdel-1', company='Van Arsdel', title='Founding Engineer, AI', location='San Francisco, CA', pay='$160,000 - $200,000 plus equity',
                        visa='The listing offers visa sponsorship.', source='Startup directory', notes='Two founders, first hire. The process includes a paid trial day.',
                        next='Ask about runway.', url='https://careers.example.com/vanarsdel/founding', tags=['Startup leadership'],
                        description='Ship an AI product for interior designers end to end. Python and TypeScript.')])
community = (
    (2, 'Example Forum', 'Interviewers ask how you measured it', 'Several candidates were asked to defend one metric in depth instead of listing projects.',
     'Pick one evaluation you ran and prepare its baseline, result and limits.'),
    (24, 'Example Engineering Blog', 'Short take-homes are back', 'A hiring manager describes replacing a long take-home with a one-hour review of existing code.',
     'Practise explaining code you did not write.'),
    (200, 'Example Forum', 'Referrals sent before applying', 'Commenters report faster replies when the referral came first.', 'Ask a contact before you submit the form.'))
# name, the days since it was last looked at, and the filters
saved = (('Remote over $180K', 2.5, dict(market='Remote', pay=180)), ('Search in New York', 2.5, dict(q='search', market='NYC')))
# stage, next step, the events after `applied` with the days back each happened, and for an offer what it says and the days left to answer
moved = (('Interview', 'Final round on Friday', dict(interview=4)), ('Offer', 'Answer the offer', dict(interview=9, offer=6)),
         ('Closed', '', dict(rejected=12)))
offered = dict(pay='$212,000', edits=['pay'], offer=dict(bonus=20_000, equity=160_000, years=4))
answering = 3
# one with no application, typed into the comparison
typed = dict(id='demo-offer', company='Wingtip Toys', title='Senior Software Engineer, Search', currency='USD', per='year', base=198_000, bonus=15_000,
             signOn=25_000, equity=240_000, years=4, place='nyc')
# DEMO=1 runs the demo for good; DEMO=try is a demo started from the app, which can go back to the user's data
mode = os.environ.get('DEMO', '')
home = Path.cwd()


def active():
    return bool(mode)


def state():
    return dict(on=active(), leave=mode == 'try')


def enter():
    """A fresh copy of the demo data in a temporary directory, which becomes the working directory."""
    os.chdir(tempfile.mkdtemp(prefix='jobbuffet-demo-'))
    build(datetime.now(timezone.utc))
    print('[demo] on in', Path.cwd())


def discard():
    folder = Path.cwd()
    os.chdir(home)
    shutil.rmtree(folder, ignore_errors=True)


def build(now):
    """The persona's data files and résumé in the working directory, with a fresh feed of fictional openings and leads."""
    day = lambda back: (now - timedelta(days=back)).isoformat()
    feed = fixtures.load('openings.json')
    jobs, sources = [], []
    for n, (title, location, cities, pay, description) in enumerate(roles):
        company = companies[n % len(companies)]
        slug = company.lower().replace(' ', '-')
        jobs.append(dict(feed['jobs'][0], id=f'demo-{slug}-{n}', postingId=str(n), company=company, title=title, location=location,
                         locations=[location], cities=cities, pay=pay, description=description, tags=[],
                         url=f'https://boards.example.com/{slug}/jobs/{n}', source=f'Greenhouse · {company}',
                         posted=day(n % 6)[:10], updated=day(n % 3)[:10], firstSeen=day(n % 6), lastSeen=now.isoformat()))
        sources.append(dict(feed['sources'][0], name=f'Greenhouse · {company}', key=f'demo-{slug}-', ids=[str(n)],
                            url=f'https://boards.example.com/{slug}/jobs', checked=now.isoformat(), result='1 potential match'))
    feed.update(checked=now.isoformat(), nextScan=(now + timedelta(hours=6)).isoformat(), jobs=feed['jobs'] + jobs, sources=feed['sources'] + sources)
    for path in (path for path in research.job_files if path.stem in researched):
        path.write_text(json.dumps(dict(sources=[], jobs=[dict(job, stage='Saved', posted=day(3)[:10]) for job in researched[path.stem]]), indent=2))
    research.notes_file.write_text(json.dumps([dict(source=source, date=day(back)[:10], title=title, insight=insight, action=action, url='https://forum.example.com/notes')
                                               for back, source, title, insight, action in community], indent=2))
    leads = fixtures.load('leads.json')
    for job, (stage, step, steps) in zip(jobs[-len(moved):], moved):
        leads.append(dict(id=job['id'], company=job['company'], title=job['title'], location=job['location'], pay=job['pay'], visa='Unknown',
                          url=job['url'], next=step, notes='', draft='', stage=stage, source='Employer site', due='', version=1, interviews=[],
                          events=[dict(at=day(max(steps.values()) + 7), type='applied', note=''),
                                  *(dict(at=day(back), type=kind, note='') for kind, back in steps.items())])
                     | (dict(offered, due=day(-answering)[:10]) if stage == 'Offer' else {}))
    fixtures.install(Path.cwd(), openings=feed, leads=leads)
    db.put_document('searches', [dict(id=f'{n:016x}', name=name, filters=filters, seen=day(back)) for n, (name, back, filters) in enumerate(saved)])
    db.put_document('insights-inputs', dict(offers=[dict(typed, due=day(-8)[:10])], move={}))
    kit.reload()
    vetted(now)
    sent = jobs[-len(moved) - 1]
    pipeline.post(f'/leads/{sent["id"]}/apply', dict(requestId='demo', job=sent, at=day(2)[:10], resume='auto'), now, sent=application)


def vetted(now):
    """A finished check of the first demo company, so the demo shows one. Every fact is invented and links to example.com."""
    name, site, ledger = companies[0], f'{companies[0].lower()}.example.com', vet.Ledger()
    day = lambda back: (now - timedelta(days=back)).date().isoformat()
    page = f'https://{site}/'
    fact = lambda source, label, path='': ledger.add(source, label, page + path)
    checks = [dict(level='good', text=text, id=fact('trust', text)) for text in (
        f'Domain {site} was registered {day(4200)} (11 years ago)', f'{site} receives mail (MX records)', f'{site} publishes SPF sender policy',
        f'{site} DMARC policy: reject', f'{site} is up over TLSv1.3, certificate from a public CA')]
    rounds = [dict(form='D', date=day(back), sold=sold, offered=sold, firstSale=day(back + 20), industry='Other Technology', url=page + f'filings/{n}',
                   id=fact('sec', f'Form D: ${sold // 10**6}M sold', f'filings/{n}')) for n, (back, sold) in enumerate(((240, 60_000_000), (980, 18_000_000)))]
    stories = [dict(title=title, url=page + f'news/{n}', source='news.example.com', date=day(back), tone=dict(label=tone, by='headline words'), via='Google News',
                    id=fact('gnews', f'Headline: {title}', f'news/{n}'))
               for n, (back, tone, title) in enumerate(((12, 'positive', f'{name} opens a search lab in New York'), (95, 'neutral', f'{name} names a new head of engineering'),
                                                        (240, 'positive', f'{name} raises $60M to rebuild product search')))]
    launch = dict(title=f'Show HN: {name} open-sources its ranking evaluation kit', url=page + 'blog/eval-kit', thread=page + 'hn/1', points=212, comments=64,
                  date=day(150), kind='launch', id=fact('hn', 'Hacker News launch: ranking evaluation kit', 'hn/1'))
    posts = [dict(title=title, url=page + f'blog/{n}', date=day(back), id=fact('blog', f'Company blog post: {title}', f'blog/{n}'))
             for n, (back, title) in enumerate(((9, 'How we measure ranking changes'), (40, 'Moving search to hybrid retrieval')))]
    sections = dict(
        wiki=dict(status='ok', id='Q0', url=page + 'about', label=name, ambiguous=False, description='maker of product search software',
                  founded=dict(value=str(now.year - 11), date=day(4200), id=fact('wiki', f'Founded {now.year - 11}', 'about')),
                  hq=dict(value='New York', id=fact('wiki', 'Headquarters: New York', 'about')),
                  employees=dict(value=420, date=str(now.year - 1), id=fact('wiki', 'Employees: 420', 'about'))),
        trust=dict(status='ok', level='green', score=100, checks=checks, note=None),
        sec=dict(status='ok', public=False, cik=0, name=f'{name} Inc.', formD=rounds, filings=[], series={}, sic=None, state='DE', website=None),
        news=dict(status='empty', articles=[], volume=[], spikes=[], note=None), gnews=dict(status='ok', articles=stories),
        hn=dict(status='ok', stories=[launch]), github=dict(status='empty'), blog=dict(status='ok', feed=page + 'blog/feed.xml', posts=posts))
    dossier = dict(key=vet.slug(site), input=name, resolved=dict(domain=site, origin='input'), status='done', started=now.isoformat(), finished=now.isoformat(),
                   identity=dict(name=name, named='input', site=site, sender=None, senderAddress=None, links=[], message='', domain=site, domainFrom='input',
                                 resolver=None, description=None, ambiguous=False),
                   sections=sections, evidence=ledger.rows, read=None)
    vet.save(dict(dossier, timeline=vet.timeline(dossier)))


def switch(on):
    """Restarts the server into the demo or back to the user's own data, after the reply is sent: one process serves one
    data directory, so a scan or a fit read in flight never writes into the other."""
    if not isinstance(on, bool):
        raise ValueError('on')
    if on == active() or not on and mode != 'try':
        return state(), 200
    env = {key: value for key, value in os.environ.items() if key != 'DEMO'} | ({'DEMO': 'try'} if on else {})

    def restart():
        sleep(0.5)
        if not on:
            discard()
        print('[demo] restarting', 'into the demo' if on else 'into', home)
        if paths.desktop:
            desktop.leave(desktop.restarts[on])
        os.execve(sys.executable, [sys.executable, '-u', str(paths.backend / 'server.py')], env)

    Thread(target=restart, daemon=True).start()
    return dict(on=on, leave=on, restarting=True), 202
