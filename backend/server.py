import gzip
import json
import mimetypes
import os
import re
import sqlite3
from collections import Counter
from functools import cache
from hashlib import sha256
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from socketserver import TCPServer
from pathlib import Path
from datetime import date, datetime, timezone
from threading import Thread, Lock
from time import monotonic, sleep
from urllib.parse import parse_qs, quote, unquote, urlsplit
import discover
from discover import refresh, start_scheduler
import sponsors
import kit
import base64
import quality
import resume
import resume_json
import score
import pipeline
import companies
import metrics
import referrals
import research
import visa
import immigration
import prep
import triage
import capture
import judge
import llm
import paths
import editor
import answers
import links
import scored
import searches
import store
import application
import insights
import offers
import people
import studio
import vet
import user
import setup
import demo
import desktop
import voice
import backup
import db
import importer
import voice_commands
import websearch
import gmail
import sources

scan_lock = Lock()
tests = {}
started = datetime.now(timezone.utc).isoformat()
limits = dict(body=2 << 20, seconds=10)


def code_hash():
    digest = sha256()
    for path in sorted(paths.backend.rglob('*.py')):
        digest.update(f'{path.relative_to(paths.backend)}:{path.stat().st_mtime_ns}:'.encode() + path.read_bytes())
    return digest.hexdigest()[:12]


loaded_code = code_hash()


def watch_code(httpd):
    while code_hash() == loaded_code:
        sleep(2)
    print('[health] code changed, finishing the requests in flight before restart', loaded_code)
    httpd.shutdown()


def init():
    """Startup work kept out of imports, so a clean clone with none of the private files starts with an empty state."""
    resume.bootstrap()
    kit.reload()
    pipeline.migrate()
    migrate_preferences()
    links.run(scored.openings()['jobs'])
    people.migrate()
    llm.codex_status(fresh=False)


def warm():
    """The judge's pool already builds the scored snapshot at start; the résumé previews and the skills survey take
    seconds more, so they are built before anyone opens Résumé or Insights."""
    library()
    insights.overview()


def housekeeping():
    """Hourly: the research files a daily task rewrote, the day's backup and the day's web search."""
    while True:
        try:
            importer.refresh()
            backup.daily()
            websearch.start(due=True)
        except (OSError, ValueError, sqlite3.Error) as error:
            print('[backup] failed, trying again in an hour:', type(error).__name__, error)
        sleep(3600)


def start_scan(whole=True):
    """Starts the hourly scan, or without `whole` only reads the boards added or turned on since. One runs at a time."""
    if demo.active() or not scan_lock.acquire(blocking=False):
        return False
    Thread(target=run_scan, args=(whole,), daemon=True).start()
    return True


def run_scan(whole=True):
    try:
        if whole:
            refresh()
        if read := discover.catch_up() or whole:
            links.run(scored.openings()['jobs'])
    finally:
        scan_lock.release()
    if read:
        judge.start(judge_pool, judge_feed)
    # a board added while the lock was held found it taken
    if discover.unread():
        start_scan(whole=False)


def judge_feed():
    """Every live role, for the pre-screen."""
    return scored.current()['live']


def judge_pool():
    """What can reach Today first, leaving out roles the pre-screen is sure are poor. With the feed screened, only the roles
    it rates good or better, Today's first, then in rank order; otherwise Today's roles, then the rest by rule score up to
    the pool size. Unjudged before judged, and the unjudged in rank order, which the pre-screen moves."""
    found = scored.current()
    today = {job['id'] for job in score.pick(found['queue'], found['feed']['jobs'], datetime.now(timezone.utc))['jobs']}
    leaders = [job for job in found['queue'] if not job['similarTo'] and not job.get('screen', {}).get('skip')]
    if judge.screening(llm.load()):
        checks = judge.load('screens')
        shortlist = sorted((job for job in leaders if judge.promising(job, checks)), key=lambda job: (job['id'] not in today, -job['rank']))
    else:
        shortlist = sorted(leaders, key=lambda job: (job['id'] not in today, -job.get('ruleScore', job['score'])))
    shortlist = shortlist[:judge.config['pool']]
    return sorted(shortlist, key=lambda job: ('judge' in job, job['id'] not in today, -job['score']))


def settings():
    shown = llm.public()
    return dict(shown, judge=judge.status(), web=websearch.status(), tests=tests, outbound=judge.profile(shown['profile'] == 'full'))


def run_test(name):
    tests[name] = llm.test(name)


def tailor(job, **options):
    pdf,info = kit.tailor(job, **options)
    if not info['gate']['passed']:
        raise quality.Rejected(info['gate']['violations'])
    return pdf,info


preference_fields = ('schools', 'answers', 'goal', 'followUpDays', 'extras', 'immigration', 'secContact', *visa.fields)
extras = {'goal', 'market'}


def preferences(item):
    """The fields something reads: schools for referrals, the daily application goal, the days before a follow-up, the
    extras switched on, the immigration status, the visa dates and the contact SEC lookups send. Markets and the pay floor live in the profile."""
    item = {key: value for key, value in item.items() if key in ('version', *preference_fields)}
    visa.clean(item, datetime.now(timezone.utc))
    if 'immigration' in item:
        item['immigration'] = immigration.clean(item['immigration'], datetime.now(timezone.utc), immigration.stored().get('immigration'))
    if 'schools' in item:
        item['schools'] = referrals.schools(item['schools'])
    if 'answers' in item:
        item['answers'] = application.clean(item['answers'])
    if 'goal' in item and not (type(item['goal']) is int and 1 <= item['goal'] <= 30):
        raise ValueError('goal must be a whole number from 1 to 30')
    if 'extras' in item and not (isinstance(item['extras'], list) and all(isinstance(name, str) for name in item['extras']) and set(item['extras']) <= extras):
        raise ValueError('extras must be from ' + ', '.join(sorted(extras)))
    if 'secContact' in item:
        if not (isinstance(item['secContact'], str) and re.fullmatch(r'(?:[ -~]{0,150}\S+@\S+\.\w+[ -~]{0,50})?', item['secContact'].strip())):
            raise ValueError('secContact must be a name and an email address')
        item['secContact'] = item['secContact'].strip()
    if 'followUpDays' in item and not (type(item['followUpDays']) is int and 1 <= item['followUpDays'] <= 30):
        raise ValueError('followUpDays must be a whole number from 1 to 30')
    return item


@store.locked
def migrate_preferences():
    """Markets and the pay floor moved to the profile: a floor typed in Preferences becomes the profile's, when it fits."""
    stored = importer.document('preferences', {})
    if not {'floor', 'locations'} & set(stored):
        return
    floor = next(iter(triage.amounts(str(stored.get('floor') or ''))), None)
    with db.transaction():
        if floor and importer.document('profile') is not None and floor < ((found := user.current())['pay']['target'] or floor + 1):
            db.put_document('profile', dict(found, pay=dict(found['pay'], floor=floor)))
        db.put_document('preferences', {key: value for key, value in stored.items() if key not in ('floor', 'locations')})
    print('[preferences] moved markets and pay floor to the profile', floor)


def profile():
    targets = importer.document('resume-targets', {})
    return dict(profile=user.current(), linkedin=user.linkedin(), searches=[target['name'] for key, target in targets.items() if key != 'general'],
                saved=importer.document('profile') is not None)


@store.locked
def save_profile(item):
    db.put_document('profile', user.validate(item))
    print('[profile] saved', len(item['markets']), 'markets', len(item['roles']['families']), 'role families')
    return profile()


def posting(posting_id, job):
    """The fields a new lead keeps: the feed row's, overlaid with the client's, without anything derived per request."""
    row = next((row for row in scored.openings()['jobs'] if row['id'] == posting_id), {})
    return {key: value for key, value in {**row, **job}.items() if key not in (*score.derived, *pipeline.owned)}


libraries = {}


def library():
    """The targets' previews change only with the résumé history and, through "present" in a role's dates, the day."""
    key = (tuple(row for row in importer.stamp('resumes') if row[0] != 'pdfs'), repr(importer.stamp('resume-targets')), tuple(quality.dismissed()), date.today())
    if (found := libraries.get(key)) is None:
        found = kit.library() if resume.versions() else []
        libraries.clear()
        libraries[key] = found
    return found


def master():
    return resume.pdf(resume.latest()) if resume.versions() else None


def stored(posting_id):
    """A posting named by id: the feed row with the lead's fields over it, and the lead's state when it is one."""
    leads = pipeline.load()
    rows = [row for row in scored.openings()['jobs'] + leads if row['id'] == posting_id]
    if not rows:
        raise KeyError(posting_id)
    job = {key: value for row in rows for key, value in row.items() if key not in (*score.derived, *pipeline.owned)}
    return dict(job, lead={key: rows[-1].get(key) for key in ('stage', 'appliedAt', 'version')} | {key: rows[-1][key] for key in ('uploaded',) if key in rows[-1]} if rows[-1] in leads else None)



@store.locked
def decide(key, action, reason):
    copies = next((sorted(score.copies(job)) for job in scored.openings()['jobs'] if score.key(job) == key), [])
    with db.transaction() as connection:
        if action == 'pass':
            db.put('decisions', dict(reason=reason, date=datetime.now(timezone.utc).isoformat(), keys=copies), _id=key)
        else:
            connection.executemany('DELETE FROM decisions WHERE _id = ?', [(name,) for name, decision in db.keyed('decisions').items()
                                                                           if {key, *copies} & {name, *(decision.get('keys') or [])}])
        return db.keyed('decisions')


@store.locked
def publish(item):
    """A retried request gets back the version it made; any other publishes on top of the base it names."""
    if item.get('requestId'):
        for n in resume.versions():
            if (previous := resume.read(n)).get('requestId') == item['requestId']:
                return previous
    entry = resume.publish(item)
    return dict(entry, aligned=[found['target'] for key in kit.profiles if (found := editor.align(key))]) if item.get('align') else entry


# the URL and file names of the two lengths; tailor and the stored applications call them short and long
lengths = (('one-page', 'short'), ('with-projects', 'long'))


port = os.environ.get('PORT') or '8741'
hosts = os.environ.get('ALLOWED_HOSTS', f'localhost:{port},127.0.0.1:{port},dashboard:8000').split(',')
no_master = dict(error='no_master', reason='There is no résumé yet. Add one on the Résumé tab.')
demo_reads = ('/kit', '/document/draft', '/document/copy/draft', '/document/fit', '/studio/layout', '/setup/demo', '/triage', '/triage/gate', voice.transcribe_path, voice_commands.path)
web = Path(os.environ.get('WEB_ROOT','/srv/web'))
web_files = {'/'+path.relative_to(web).as_posix(): path for path in web.rglob('*') if path.is_file()}
web_files['/'] = web/'index.html'
# the built-in table only: the Windows registry can give .js a type the browser refuses to run
types = mimetypes.MimeTypes()
compressible = ('application/json', 'application/javascript', 'text/', 'image/svg+xml')


@cache
def web_file(path):
    body = path.read_bytes()
    kind = types.guess_type(path.name)[0] or 'application/octet-stream'
    return body, kind, gzip.compress(body, 9) if kind.startswith(compressible) else None


headers = {'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer',
           'Content-Security-Policy': "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                      "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"}


class Refused(Exception):
    pass


def document_request(item):
    return (type(item.get('base')) is int and isinstance(item.get('requestId', ''), (str, type(None)))
            and (type(item.get('restore')) is int and type(item.get('align', False)) is bool if 'restore' in item
                 else isinstance(item.get('document'), dict) and isinstance(item.get('label'), str)))


class Server(ThreadingHTTPServer):
    daemon_threads = False  # server_close waits for the requests in flight, so a reload never cuts one off
    request_queue_size = 64  # a screen opens several requests at once; the default backlog of 5 resets the rest
    allow_reuse_address = os.name != 'nt'  # on Windows it lets two programs listen on one port

    def server_bind(self):
        """Without HTTPServer's lookup of this machine's name, which nothing uses and which can take seconds on macOS."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def inline(name):
    """The header that names a PDF shown in the browser; a header holds only Latin letters as they are."""
    return f'inline; filename="{name}"' if name.isascii() else f"inline; filename*=UTF-8''{quote(name)}"


class Dashboard(BaseHTTPRequestHandler):
    timeout = 5  # each connection has its own thread; this only frees the threads of idle ones

    def allowed(self):
        return self.headers['Host'] in hosts

    def end_headers(self):
        for name, value in headers.items():
            self.send_header(name, value)
        super().end_headers()

    def send_body(self, body, kind, caching='no-cache', status=200, packed=None):
        """Text over a kilobyte goes gzipped to a client that takes it, and a GET for a body the client holds is a 304."""
        zipped = len(body) > 1024 and kind.startswith(compressible) and 'gzip' in (self.headers['Accept-Encoding'] or '')
        tag = f'"{sha256(body).hexdigest()[:20]}{"-gzip" if zipped else ""}"'
        held = self.command == 'GET' and status == 200 and self.headers['If-None-Match'] == tag
        self.send_response(304 if held else status)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', caching)
        self.send_header('ETag', tag)
        self.send_header('Vary', 'Accept-Encoding')
        if held:
            return self.end_headers()
        if zipped:
            body = packed or gzip.compress(body, 5)
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def send_web(self):
        body, kind, packed = web_file(web_files[self.path])
        self.send_body(body, kind, 'public, max-age=31536000, immutable' if self.path.startswith('/assets/') else 'no-cache', packed=packed)

    def send_json(self, value, status=200):
        self.send_body(json.dumps(value).encode(), 'application/json', status=status)

    def send_resume(self, document, name):
        body = json.dumps(resume_json.write(document), ensure_ascii=False, indent=2).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{quote(name)}.json")
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            self.answer()
        except resume.Damaged as error:
            self.send_json(dict(error='damaged_pdf', reason=str(error)), 500)

    def log_request(self, code='-', size='-'):
        if gmail.returned(self.path):
            self.requestline = 'GET (back from Google)'  # it holds the sign-in code
        super().log_request(code, size)

    def answer(self):
        if self.allowed() and (found := people.get(self.path) or pipeline.get(self.path) or prep.get(self.path) or companies.fetch(self.path) or application.get(self.path, stored) or immigration.get(self.path)
                                  or insights.get(self.path) or offers.get(self.path) or editor.get(self.path, stored) or studio.get(self.path) or vet.get(self.path) or setup.get(self.path) or voice.get(self.path) or research.get(self.path) or searches.get(self.path) or gmail.get(self.path) or sources.get(self.path)):
            return self.send_json(*found)
        if self.allowed() and self.path.startswith('/resume-target/'):
            url=urlsplit(self.path)
            target=url.path.removeprefix('/resume-target/').removesuffix('.pdf').removesuffix('.json')
            options=parse_qs(url.query)
            length=options.get('length',['one-page'])[0]
            length=dict(lengths).get(length,length)
            if target not in kit.profiles:
                return self.send_error(404)
            try:
                pdf,info=tailor({'title':kit.profiles[target]['name'],'target':target,'length':length})
            except resume.Missing:
                return self.send_json(no_master,422)
            except quality.Rejected as error:
                return self.send_json(dict(violations=error.args[0]),422)
            except (KeyError,ValueError):
                return self.send_error(422)
            if url.path.endswith('.json'):
                return self.send_resume(info['document'], user.file_stem(target))
            if options.get('preview')==['1']:
                return self.send_json(resume.page_images(pdf))
            self.send_response(200)
            self.send_header('Content-Type','application/pdf')
            self.send_header('Content-Disposition',inline(user.file_stem(target, {v: k for k, v in lengths}[length])+'.pdf'))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(pdf)
            return
        if self.allowed() and self.path.split('?')[0]=='/document':
            if not resume.versions():
                return self.send_json(dict(latest=None, history=[]))
            try:
                number=int(self.path.partition('?')[2] or 0)
                return self.send_json(resume.preview(number))
            except (ValueError,FileNotFoundError,IndexError):
                return self.send_error(404)
        if self.allowed() and (sent := application.pdf(self.path)):
            self.send_response(200)
            self.send_header('Content-Type', 'application/pdf')
            self.send_header('Content-Disposition', inline(sent[1]))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(sent[0])
            return
        if self.allowed() and self.path == '/resume':
            return self.send_body(pdf, 'application/pdf') if (pdf := master()) else self.send_error(404)
        if self.allowed() and self.path == '/resume.json':
            return self.send_resume(resume.read(resume.latest())['document'], user.file_stem('Resume')) if resume.versions() else self.send_error(404)
        if self.allowed() and self.path == '/resume/library':
            counts = Counter(kit.target_for(job['title'].lower())[0] for job in scored.current()['queue'])
            return self.send_json([item if item['key'] == 'master' else dict(item, roles=counts[item['key']]) for item in library()])
        if self.allowed() and self.path == '/health':
            return self.send_json(dict(ok=True, started=started, code=loaded_code, stale=code_hash()!=loaded_code,
                                       checked=(feed := scored.openings())['checked'], first=feed.get('first'), running=scan_lock.locked(), scan=discover.progress(), resume=bool(resume.versions()),
                                       llm=dict(enabled=llm.load()['enabled'], ready=llm.usable(), judging=judge.running.locked(),
                                                spentToday=round(llm.spent()['usd'], 4))))
        if self.allowed() and self.path == '/settings':
            return self.send_json(settings())
        if self.allowed() and self.path == '/profile':
            return self.send_json(profile())
        if self.allowed() and self.path == '/preferences':
            return self.send_json(importer.document('preferences', {}))
        if self.allowed() and self.path == '/resume-targets.json':
            return self.send_json(kit.profiles)
        if self.allowed() and self.path == '/feed':
            found = scored.current()
            feed, decisions, leads = found['feed'], found['decisions'], found['leads']
            shown = {job['id'] for job in found['live']}
            left_out = [row for row in feed.get('leftOut', []) if row['id'] not in shown]
            return self.send_json(dict(checked=feed['checked'], first=feed.get('first'), nextScan=feed.get('nextScan'), running=scan_lock.locked(),
                                       sources=[{key: value for key, value in source.items() if key != 'ids'} for source in feed['sources']],
                                       jobs=list(score.rows(score.ordered(found['queue'], found['live']), decisions, leads)), **(dict(leftOut=left_out) if left_out else {})))
        if self.allowed() and self.path == '/today':
            found = scored.current()
            today = score.pick(found['queue'], found['feed']['jobs'], datetime.now(timezone.utc), found['feed'].get('first'), found['decisions'],
                               score.ordered(found['queue'], found['live']))
            companies.attach(today['jobs'], named=False)
            return self.send_json(dict(today, checked=found['feed']['checked'], first=found['feed'].get('first'), resume=bool(resume.versions())))
        if self.allowed() and self.path.startswith('/role/'):
            found = scored.current()
            wanted = unquote(self.path.removeprefix('/role/'))
            job = next((job for name in ('id', 'researchId') for job in found['live'] if job.get(name) == wanted), None)
            if not job:
                return self.send_json(dict(error='not_found'), 404)
            row = next(score.rows([job], found['decisions'], found['leads']))
            role = dict(job, reasons=score.reasons(job), caveat=score.caveat(job), key=row['key'], status=row['status'], reason=row['reason'])
            return self.send_json(companies.attach([role], named=False)[0])
        if self.allowed() and self.path == '/leads':
            return self.send_json(companies.attach(links.scored(sponsors.attach(pipeline.load()), scored.openings()['jobs'])))
        if self.allowed() and self.path == '/companies':
            return self.send_json(companies.get())
        if self.allowed() and self.path == '/visa':
            return self.send_json(visa.get())
        if self.allowed() and self.path in ('/metrics', '/metrics.csv', '/contacts.csv'):
            now = datetime.now(timezone.utc)
            if self.path == '/metrics':
                return self.send_json(metrics.summary(pipeline.load(), now))
            body = metrics.applications_csv(pipeline.load(), now) if self.path == '/metrics.csv' else metrics.contacts_csv(companies.get(now))
            self.send_response(200)
            self.send_header('Content-Type', 'text/csv; charset=utf-8')
            self.send_header('Content-Disposition', f'attachment; filename="{self.path[1:]}"')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body.encode())
            return
        if self.allowed() and self.path == '/gmail/connect' and (location := gmail.begin(f'http://127.0.0.1:{port}')):
            self.send_response(302)
            self.send_header('Location', location)
            self.send_header('Cache-Control', 'no-store')
            return self.end_headers()
        if self.allowed() and gmail.returned(self.path):
            return self.send_body(gmail.page(gmail.finish(self.path)), 'text/html; charset=utf-8', 'no-store')
        if self.allowed() and self.path in web_files and web_files[self.path].is_file():
            return self.send_web()
        if self.allowed() and 'text/html' in (self.headers['Accept'] or ''):
            self.send_response(302)
            self.send_header('Location', '/')
            self.end_headers()
            return
        self.send_error(404)

    def raw(self, cap):
        """The bytes sent, read within a size cap and one deadline for the whole body, so a slow sender cannot hold a
        thread."""
        length = self.headers.get('Content-Length', '')
        if not (length.isascii() and length.isdigit()):
            raise Refused(411)
        if int(length) > cap:
            raise Refused(413)
        left, chunks, deadline = int(length), [], monotonic() + limits['seconds']
        try:
            while left:
                if (remaining := deadline - monotonic()) <= 0:
                    raise Refused(408)
                self.connection.settimeout(remaining)
                if not (chunk := self.rfile.read1(left)):
                    raise Refused(400)
                chunks.append(chunk)
                left -= len(chunk)
        except TimeoutError:
            raise Refused(408) from None
        finally:
            self.connection.settimeout(self.timeout)
        return b''.join(chunks)

    def body(self):
        try:
            item = json.loads(self.raw(limits['body']))
            json.dumps(item, ensure_ascii=False).encode()
        except ValueError:
            raise Refused(422) from None
        if not isinstance(item, dict):
            raise Refused(422)
        return item

    def do_POST(self):
        if demo.active() and self.path not in demo_reads:
            self.close_connection = True
            return self.send_json(dict(error='demo', reason='Demo data is read-only.'), 403)
        if self.path in capture.boxes and self.allowed():
            try:
                status, location = capture.receive(self.headers, lambda: self.raw(capture.config['body']), box=self.path)
            except Refused as error:
                status, location = error.args[0], None
            if not location:
                self.close_connection = True
                return self.send_error(status)
            self.send_response(status)
            self.send_header('Location', location)
            self.end_headers()
            return
        if self.path.startswith(people.upload + '?') and self.allowed() and self.headers.get('Origin') == 'http://' + self.headers['Host'] \
                and self.headers.get('Content-Type') in ('application/zip', 'text/csv', 'application/octet-stream'):
            try:
                return self.send_json(*people.imported(parse_qs(urlsplit(self.path).query).get('name', [''])[0], self.raw(people.config['upload'])))
            except Refused as error:
                self.close_connection = True
                return self.send_error(error.args[0])
        if self.path == voice.transcribe_path and self.allowed() and self.headers.get('Origin') == 'http://' + self.headers['Host']:
            if not (kind := voice.kind(self.headers.get('Content-Type'))):
                return self.send_error(415)
            try:
                return self.send_json(*voice.transcribe(kind, self.raw(voice.config['bytes'])))
            except Refused as error:
                self.close_connection = True
                return self.send_error(error.args[0])
        module = pipeline if pipeline.posts(self.path) else next((m for m in (application, companies, prep, triage, editor, capture, answers, links, insights, offers, people, studio, vet, setup, voice, voice_commands, searches, gmail, sources) if m.route.fullmatch(self.path)), None)
        if not self.allowed() or not (self.path in ('/leads','/preferences','/refresh','/document','/kit','/decision','/settings','/settings/test','/settings/codex-login','/settings/web-search','/profile') or module) or self.headers.get('Origin') != 'http://' + self.headers['Host'] or self.headers.get('Content-Type') != 'application/json':
            return self.send_error(403)
        try:
            item = self.body()
        except Refused as error:
            self.close_connection = True
            return self.send_error(error.args[0])
        if module:
            try:
                reply = (pipeline.post(self.path, item, posting=posting, sent=application) if module is pipeline
                         else module.post(self.path, item, stored) if module in (editor, application) else module.post(self.path, item))
                if module is setup and discover.outdated(db.document('feed', {})):
                    start_scan()
                if module is sources and reply[1] == 200 and self.path != '/sources/find':
                    start_scan(whole=False)
                return self.send_json(*reply)
            except resume.Missing:
                return self.send_json(no_master, 422)
            except resume.Damaged as error:
                return self.send_json(dict(error='damaged_pdf', reason=str(error)), 500)
            except (ValueError, TypeError):
                return self.send_error(422)
        if self.path in ('/settings', '/settings/test', '/settings/codex-login', '/settings/web-search'):
            try:
                if self.path == '/settings/codex-login':
                    llm.start_login() if item.get('action') == 'start' else llm.cancel_login()
                    return self.send_json(settings())
                if self.path == '/settings/web-search':
                    return self.send_json(settings(), 202 if websearch.start() else 200)
                if self.path == '/settings/test':
                    if item.get('provider') not in llm.providers:
                        return self.send_error(422)
                    if not tests.get(item['provider'], {}).get('running'):
                        tests[item['provider']] = dict(running=True)
                        Thread(target=run_test, args=(item['provider'],), daemon=True).start()
                    return self.send_json(settings(), 202)
                llm.update(item)
                for name in {*(item.get('keys') or {}), *(item.get('models') or {})}:
                    tests.pop(name, None)
                judge.start(judge_pool, judge_feed)
                if item.get('webSearch'):
                    websearch.start(due=True)
                return self.send_json(settings())
            except (ValueError, AttributeError, TypeError):
                return self.send_error(422)
        if self.path == '/profile':
            try:
                return self.send_json(save_profile(item))
            except ValueError as error:
                return self.send_json(dict(error=str(error)), 422)
        if self.path == '/decision':
            try:
                key, action = item['key'], item['action']
                if not isinstance(key,str) or not key or len(key)>2048 or action not in ('pass','restore'):
                    return self.send_error(422)
                return self.send_json(decide(key, action, str(item.get('reason',''))[:120]))
            except (ValueError,KeyError,TypeError):
                return self.send_error(422)
        if self.path == '/kit':
            try:
                job=item
                found=stored(job['id']) if 'title' not in job else None
                shown=found and job.get('preview') and not demo.active()
                if shown:
                    job=application.panel(job)
                pdf,info=kit.tailor({**found,**job} if found else job)
                info['chosen']=bool(job.get('target'))
                if shown:
                    application.showed(job['id'],job.get('target'),info['length'],application.held(info['document']) if info['gate']['passed'] else None)
                info['json']=resume_json.write(info.pop('document'))
                if found:
                    info['job']=found
                if job.get('preview'):
                    info['pages']=resume.page_images(pdf)
                print('[kit]',info['version'],info['target'],info['gate']['passed'],len(info['coverage']['items']),
                      sum(map(len,info['matches'].values())),sum(map(len,info['targets'].values())))
                if not info['gate']['passed']:
                    return self.send_json(dict(info,violations=info['gate']['violations']),422)
                return self.send_json(dict(info,pdf=base64.b64encode(pdf).decode()))
            except quality.Rejected as error:
                return self.send_json(dict(violations=error.args[0]),422)
            except resume.Missing:
                return self.send_json(no_master,422)
            except ValueError as error:
                return self.send_json(dict(error=str(error)),422)
            except (KeyError,TypeError,AttributeError,FileNotFoundError,IndexError):
                return self.send_error(422)
        if self.path == '/refresh':
            return self.send_json(dict(started=start_scan()), 202)
        if self.path == '/document':
            try:
                if not document_request(item):
                    return self.send_error(422)
                return self.send_json(publish(item))
            except FileExistsError:
                return self.send_error(409)
            except resume.Damaged as error:
                return self.send_json(dict(error='damaged_pdf', reason=str(error)), 500)
            except quality.Rejected as error:
                return self.send_json(dict(violations=error.args[0]),422)
            except (KeyError, ValueError, TypeError, FileNotFoundError, IndexError):
                return self.send_error(422)
        if (status := self.write(item)) != 204:
            return self.send_json(dict(error=status), 422) if isinstance(status, str) else self.send_error(status)
        self.send_response(204)
        self.end_headers()

    @store.locked
    def write(self, item):
        rows = importer.document('preferences', {}) if self.path == '/preferences' else pipeline.load()
        try:
            item = preferences(item) if self.path == '/preferences' else pipeline.validate(
                {key: value for key, value in item.items() if key not in score.derived})
        except ValueError as error:
            return str(error) if self.path == '/preferences' else 422
        except (AttributeError, TypeError):
            return 422
        existing = rows if self.path == '/preferences' else next((r for r in rows if r['id']==item['id']), None)
        if self.path == '/leads' and existing is None:
            item = {**posting(item['id'], {}), **item}
        if existing and existing.get('version',0) != item.get('version',0):
            return 409
        deleted = self.path == '/leads' and item.get('deleted')
        if self.path == '/leads' and not deleted:
            item = pipeline.edited(existing, item, datetime.now(timezone.utc))
        item['version'] = item.get('version',0)+1
        if deleted:
            rows[:] = [row for row in rows if row is not existing]
        elif existing is not None:
            existing.update(item)
        else:
            rows.insert(0,item)
        if self.path == '/preferences':
            rows = {key: value for key, value in rows.items() if key in ('version', *preference_fields)}
            db.put_document('preferences', rows)
        else:
            pipeline.save(rows)
        if deleted and existing:
            for record in (*existing.get('sent', []), *([existing['uploaded']] if 'uploaded' in existing else [])):
                application.drop(record)
        return 204

if __name__ == '__main__':
    if Path.cwd().resolve() in (paths.code, paths.backend):
        raise SystemExit('[health] run from the data directory (DATA_DIR), not the code checkout')
    print('[health] started', started, 'code', loaded_code)
    if demo.active():
        demo.enter()
    init()
    httpd = Server(('127.0.0.1', int(port)) if paths.desktop else ('', 8000), Dashboard)
    Thread(target=desktop.watch if paths.desktop else watch_code, args=(httpd,), daemon=True, name='watch').start()
    Thread(target=warm, daemon=True, name='warm').start()
    if not demo.active():
        Thread(target=housekeeping, daemon=True, name='housekeeping').start()
        Thread(target=gmail.watch, daemon=True, name='gmail-watch').start()
    start_scan(whole=False)
    start_scheduler(start_scan)
    judge.start(judge_pool, judge_feed)
    httpd.serve_forever()
    httpd.server_close()
    if paths.desktop:
        if demo.active():
            demo.discard()
        desktop.leave()
    print('[health] exiting for restart')
