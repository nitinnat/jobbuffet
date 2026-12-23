#!/usr/bin/env python3
"""Proves a change to storage changes nothing the app shows: runs two checkouts of the code on two copies of one data folder,
with no network, and compares the response of every GET route. Lists must match in order; a timestamp from after the start of
the run is ignored. Prints routes and field names, never values. The data folder itself is only read.

    scripts/compare-data.py DATA_FOLDER BASE_CHECKOUT NEW_CHECKOUT [--image IMAGE] [--routes PREFIX]"""
import argparse
import base64
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

left_out = ('models', 'backups', 'research', '.git', 'llm-settings.json', '.env', '*.key', '.codex', 'codex-home', 'auth.json', '.*-hook')
# runs in the container: one path per line in, one JSON line out
client = '''
import base64, json, sys, urllib.error, urllib.request
for path in sys.stdin.read().splitlines():
    try:
        found = urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000' + path, headers={'Host': 'localhost:8741'}), timeout=300)
    except urllib.error.HTTPError as error:
        found = error
    except OSError as error:
        print(json.dumps([path, 0, '', base64.b64encode(type(error).__name__.encode()).decode()]))
        continue
    print(json.dumps([path, found.status, found.headers.get('Content-Type') or '', base64.b64encode(found.read()).decode()]))
'''
moment = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:\+00:00|Z)')
stamped = re.compile(rb'/(?:CreationDate|ModDate) ?\([^)]*\)|/ID\s*\[[^\]]*\]|% ReportLab[^\n]*')


def copied(data, folder):
    shutil.copytree(data, folder, ignore=shutil.ignore_patterns(*left_out))
    # on without a provider: stored AI reads count toward the scores and no call is made
    (folder / 'llm-settings.json').write_text(json.dumps(dict(enabled=True, order=[], allowed={}, keys={})))
    # a scan is due an hour after the last one; with no network it would mark every source failed
    feed, database, now = folder / 'openings.json', folder / 'jobbasaur.db', datetime.now(timezone.utc).isoformat()
    if feed.exists():
        feed.write_text(json.dumps(json.loads(feed.read_text()) | dict(checked=now), ensure_ascii=False))
    if database.exists():
        connection = sqlite3.connect(database)
        with connection:
            connection.execute("UPDATE documents SET value = json_set(value, '$.checked', ?) WHERE name = 'feed'", (now,))
        connection.close()
    for path in (folder, *folder.rglob('*')):
        path.chmod(0o777 if path.is_dir() else 0o666)


class App:
    def __init__(self, name, image, code, data):
        self.name = name
        subprocess.run(['docker', 'run', '-d', '--name', name, '--network', 'none', '-e', 'PYTHONHASHSEED=0', '--read-only', '--tmpfs', '/tmp', '-v', f'{code}:/app:ro',
                        '-v', f'{data}:/data', '-w', '/data', image, 'python', '-u', '/app/backend/server.py'], check=True, stdout=subprocess.DEVNULL)

    def get(self, paths):
        done = subprocess.run(['docker', 'exec', '-i', self.name, 'python', '-c', client], input='\n'.join(paths), text=True, capture_output=True)
        if done.returncode:
            sys.exit(f'[compare] {self.name} stopped: {done.stderr[-500:]}')
        return {path: (status, kind, base64.b64decode(body)) for path, status, kind, body in map(json.loads, done.stdout.splitlines())}

    def json(self, path):
        return json.loads(self.get([path])[path][2])

    def ready(self):
        """Up, and past the AI judge's first pass, whose state /settings shows."""
        for _ in range(240):
            status, _, body = self.get(['/settings'])['/settings']
            if status == 200 and json.loads(body)['judge']['lastRun']:
                return
            time.sleep(1)
        sys.exit(f'[compare] {self.name} did not start')

    def stop(self):
        subprocess.run(['docker', 'rm', '-f', self.name], stdout=subprocess.DEVNULL)


def routes(app):
    yield from ('/today', '/feed', '/leads', '/followups', '/pipeline/summary', '/metrics', '/metrics.csv', '/contacts.csv', '/companies', '/people',
                '/prep', '/insights', '/visa', '/immigration', '/preferences', '/profile', '/settings', '/setup', '/health', '/form-answers', '/vet',
                '/resume', '/resume/library', '/resume-targets.json', '/document', '/document/copies', '/studio/history', '/voice/settings',
                '/voice/status', '/nothing-here')
    leads, feed, companies = app.json('/leads'), app.json('/feed')['jobs'], app.json('/companies')
    for lead in leads:
        yield f"/leads/{quote(lead['id'], safe='')}/events"
        for sent in lead.get('sent', []):
            yield f"/applications/{sent['file']}.pdf"
    for job in feed:
        yield f"/role/{quote(job['id'], safe='')}"
    jobs = {row['id'] for row in [*leads, *feed[::max(1, len(feed) // 40)]]}
    for job in sorted(jobs):
        yield from (f"/{route}/{quote(job, safe='')}" for route in ('prep/roles', 'prep/likely', 'people/role', 'people/network', 'people/read'))
    for company in companies:
        for contact in company['contacts']:
            for role in (company['openRoles']['roles'] + company['leads'])[:1]:
                yield f"/companies/{quote(company['key'], safe='')}/drafts?contact={contact['id']}&role={quote(role['id'], safe='')}"
                yield f"/people/drafts/{quote(role['id'], safe='')}?contact={contact['id']}"
    for row in app.json('/vet')['history']:
        yield f"/vet/{row['key']}"
    for entry in app.json('/document')['history']:
        yield from (f"/document?{entry['number']}", f"/document/impact?version={entry['number']}")
    copies = [f'target={target}' for target in app.json('/resume-targets.json')]
    for target in copies:
        yield from (f"/resume-target/{target.removeprefix('target=')}.pdf?length={length}{shown}" for length in ('one-page', 'with-projects')
                    for shown in ('', '&preview=1'))
    copies += [f"target={row['target']}&posting={quote(row['posting'], safe='')}" for row in app.json('/document/copies')]
    for copy in copies:
        yield f'/document/copy?{copy}'
        found = app.json(f'/document/copy?{copy}')
        yield from (f"/document/copy?{copy}&version={entry['number']}" for entry in found.get('history', []))


def differences(old, new, at=''):
    if isinstance(old, dict) and isinstance(new, dict):
        for key in old.keys() | new.keys():
            name = f'{at}.{key}' if re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,30}', key) else f'{at}.*'
            if (key in old) != (key in new):
                yield f'{name} only in {"base" if key in old else "new"}'
            else:
                yield from differences(old[key], new[key], name)
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            yield f'{at} has {len(old)} and {len(new)} items'
        else:
            for one, other in zip(old, new):
                yield from differences(one, other, at + '[]')
    elif type(old) is not type(new) or old != new:
        yield at or 'the body'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('data', type=Path)
    parser.add_argument('base', type=Path)
    parser.add_argument('new', type=Path)
    parser.add_argument('--image', help='an image already built from the Dockerfile; built from NEW_CHECKOUT without it')
    parser.add_argument('--routes', default='/', help='compare only the paths starting with this')
    options = parser.parse_args()
    started, run, apps = datetime.now(timezone.utc).isoformat(), f'jb-compare-{int(time.time())}', []
    image = options.image or run
    if not options.image:
        subprocess.run(['docker', 'build', '-q', '--build-arg', 'CODEX=0', '-t', image, options.new], check=True, stdout=subprocess.DEVNULL)
    folder = Path(tempfile.mkdtemp(prefix='jb-compare-')).resolve()

    def clean(kind, body):
        if kind.startswith('application/pdf'):
            return stamped.sub(b'', body)
        text = moment.sub(lambda found: '<now>' if found[0] >= started else found[0], body.decode())
        found = json.loads(text) if kind == 'application/json' else text
        if isinstance(found, dict) and 'stale' in found and 'code' in found:
            del found['code']
        return found

    try:
        copied(options.data, folder / 'base')
        shutil.copytree(folder / 'base', folder / 'new')
        for name, code in (('base', options.base), ('new', options.new)):
            apps.append(App(f'{run}-{name}', image, code.resolve(), folder / name))
        for app in apps:
            app.ready()
        paths = [path for path in dict.fromkeys(routes(apps[0])) if path.startswith(options.routes)]
        found, failed = [app.get(paths) for app in apps], 0
        for path in paths:
            (old, kind, body), (new, other, replaced) = (answers[path] for answers in found)
            wrong = [f'status {old} and {new}'] if (old, kind) != (new, other) else sorted(set(differences(clean(kind, body), clean(kind, replaced))))
            if wrong:
                failed += 1
                print('[compare] differs', path, '; '.join(wrong[:8]))
        answered = sum(status == 200 for status, _, _ in found[0].values())
        print(f'[compare] {len(paths)} routes, {answered} answered 200, {failed} differ')
        return failed > 0
    finally:
        for app in apps:
            app.stop()
        if not options.image:
            subprocess.run(['docker', 'rmi', image], stdout=subprocess.DEVNULL)
        shutil.rmtree(folder)


if __name__ == '__main__':
    sys.exit(main())
