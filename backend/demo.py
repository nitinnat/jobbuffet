import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Thread
from time import sleep

import fixtures
import kit
import paths
import resume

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
pipeline = (('Interview', 'Final round on Friday', 4), ('Offer', 'Answer by next Wednesday', 6), ('Closed', '', 12))
# DEMO=1 runs the demo for good; DEMO=try is a demo started from the app, which can go back to the user's data
mode = os.environ.get('DEMO', '')
home = Path.cwd()


def active():
    return bool(mode)


def state():
    return dict(on=active(), leave=mode == 'try')


def enter():
    """A fresh copy of the demo data in a temporary directory, which becomes the working directory."""
    os.chdir(tempfile.mkdtemp(prefix='job-hunt-demo-'))
    build(datetime.now(timezone.utc))
    kit.reload()
    print('[demo] on in', Path.cwd())


def build(now):
    """The persona's data files and résumé in the working directory, with a fresh feed of fictional openings and leads."""
    resume.folder.mkdir(exist_ok=True)
    fixtures.install(Path.cwd())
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
    Path('openings.json').write_text(json.dumps(feed, indent=2))
    leads = fixtures.load('leads.json')
    for job, (stage, step, back) in zip(jobs[-len(pipeline):], pipeline):
        leads.append(dict(id=job['id'], company=job['company'], title=job['title'], location=job['location'], pay=job['pay'], visa='Unknown',
                          url=job['url'], next=step, notes='', draft='', stage=stage, source='Employer site', due='', version=1, interviews=[],
                          events=[dict(at=day(back + 7), type='stage', note='Applied', stage='Applied'),
                                  dict(at=day(back), type='stage', note=stage, stage=stage)]))
    Path('leads.json').write_text(json.dumps(leads, indent=2))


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
            folder = Path.cwd()
            os.chdir(home)
            shutil.rmtree(folder)
        print('[demo] restarting', 'into the demo' if on else 'into', home)
        os.execve(sys.executable, [sys.executable, '-u', str(paths.backend / 'server.py')], env)

    Thread(target=restart, daemon=True).start()
    return dict(on=on, leave=on, restarting=True), 202
