"""Job messages from the user's Gmail, read-only, through a Google client of their own. Gmail is searched for likely job mail
and only what matches is downloaded; triage.read sorts it here. What needs the user waits in the mail table, and nothing
reaches an application until they act on it."""
import json
import re
import secrets
import sqlite3
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from email.message import Message
from hashlib import sha256
from html import escape
from http.client import HTTPException
from pathlib import Path
from threading import Lock, Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

import db
import demo
import llm
import messages
import pipeline
import store
import triage

route = re.compile(r'/gmail/(?:client|check|disconnect|dismiss|restore)')
# the client and the sign-in; every data folder's .gitignore already covers *.key, and backups leave it out
file = Path('gmail.key')
scope = 'https://www.googleapis.com/auth/gmail.readonly'
urls = dict(sign_in='https://accounts.google.com/o/oauth2/v2/auth', token='https://oauth2.googleapis.com/token',
            revoke='https://oauth2.googleapis.com/revoke', mail='https://gmail.googleapis.com/gmail/v1/users/me')
# pace keeps the reads, 60 units each, under Google's 6,000 units a minute
config = dict(seconds=30, minutes=10, first=30, overlap=1, names=20, most=300, seen=5000, keep=60, pace=0.6, tries=5, sign_in=15, undo=20, label='Jobs')
offline = 'Google could not be reached.'

senders = ('greenhouse.io', 'greenhouse-mail.io', 'lever.co', 'ashbyhq.com', 'myworkday.com', 'myworkdayjobs.com', 'smartrecruiters.com', 'icims.com',
           'workable.com', 'workablemail.com', 'jobvite.com', 'bamboohr.com', 'recruitee.com', 'teamtailor-mail.com', 'successfactors.com',
           'taleo.net', 'eightfold.ai', 'gem.com', 'rippling.com', 'breezy.hr', 'goodtime.io', 'hackerrank.com', 'codesignal.com', 'codility.com',
           'hit-reply@linkedin.com', 'inmail-hit-reply@linkedin.com', 'jobs-noreply@linkedin.com')
phrases = ('your application', 'your candidacy', 'thank you for applying', 'thanks for applying', 'thank you for your interest in', 'came across your profile',
           'came across your background', 'hiring manager', 'phone screen', 'interview with', 'schedule an interview', 'next steps in the interview',
           'take-home', 'coding challenge', 'offer letter', 'talent acquisition', 'technical recruiter')
alerts = ('jobalerts-noreply@linkedin.com', 'jobs-listings@linkedin.com', 'alert@indeed.com', 'indeedapply@indeed.com', 'noreply@glassdoor.com', 'ziprecruiter.com')
bulk = '-category:promotions -category:social'

checking = Lock()
pending = {}
access = {}
# dismissed messages, only in memory, for an undo
removed = []


class SignedOut(Exception):
    pass


class Failed(Exception):
    pass


# Google

def load():
    with store.lock:
        return json.loads(file.read_text()) if file.exists() else {}


def call(url, form=None, token=None):
    """The JSON a Google address answers with. Raises Failed with Google's own reason, or OSError when it cannot be reached."""
    request = Request(url, urlencode(form).encode() if form is not None else None, {'Authorization': f'Bearer {token}'} if token else {})
    try:
        with urlopen(request, timeout=config['seconds']) as response:
            return json.loads(response.read() or b'{}')
    except HTTPError as error:
        try:
            body = json.loads(error.read() or b'{}')
        except ValueError:
            body = {}
        detail = body.get('error')
        reason = detail if isinstance(detail, str) else next((row.get('reason') for row in (detail or {}).get('errors', [])), '')
        said = body.get('error_description') if isinstance(detail, str) else (detail or {}).get('message')
        raise Failed(error.code, reason or '', said or f'HTTP {error.code}') from None
    except HTTPException as error:
        raise ConnectionError(str(error)) from None


def bearer(fresh=False):
    held = load()
    if not held.get('refresh'):
        raise SignedOut
    if fresh or access.get('for') != held['refresh'] or access['until'] < monotonic():
        try:
            found = call(urls['token'], dict(client_id=held['id'], client_secret=held['secret'], refresh_token=held['refresh'], grant_type='refresh_token'))
        except Failed as error:
            if error.args[1] in ('invalid_grant', 'invalid_client', 'deleted_client', 'unauthorized_client'):
                signed_out(held['refresh'])
                raise SignedOut from None
            raise
        access.update({'for': held['refresh'], 'token': found['access_token'], 'until': monotonic() + found.get('expires_in', 3600) - 60})
    return access['token']


def gmail(path, **query):
    """One Gmail read, waiting when Google asks for fewer."""
    for tried in range(config['tries']):
        try:
            return call(f"{urls['mail']}/{path}" + (f'?{urlencode(query)}' if query else ''), token=bearer())
        except Failed as error:
            status, reason, _ = error.args
            if status == 401 and not tried:
                bearer(fresh=True)
            elif tried == config['tries'] - 1 or not (status == 429 or status >= 500 or reason in ('rateLimitExceeded', 'userRateLimitExceeded')):
                raise
            else:
                sleep(config['pace'] * 5 * 2 ** tried)


# signing in: the browser goes to Google and comes back to this app with a code (RFC 8252, PKCE)

def client(text):
    """The client in the file Google Cloud downloads, or a ValueError that says what is wrong with it."""
    try:
        found = json.loads(text)
    except (TypeError, ValueError):
        raise ValueError('This isn’t the file Google downloads.') from None
    if isinstance(found, dict) and 'web' in found:
        raise ValueError('This client is for a web application. Create one of the type Desktop app.')
    found = found.get('installed') if isinstance(found, dict) else None
    if not isinstance(found, dict) or not str(found.get('client_id', '')).endswith('.apps.googleusercontent.com') or not isinstance(found.get('client_secret'), str):
        raise ValueError('This isn’t the file Google downloads for a Desktop app client.')
    return dict(id=found['client_id'], secret=found['client_secret'])


def begin(home):
    """The Google page to send the browser to, or None before a client is added. `home` is where Google sends it back."""
    held = load()
    if not held.get('id'):
        return None
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    pending.clear()
    pending.update(state=state, verifier=verifier, home=home, until=monotonic() + config['sign_in'] * 60)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return urls['sign_in'] + '?' + urlencode(dict(client_id=held['id'], redirect_uri=home, response_type='code', scope=scope, state=state,
                                                  code_challenge=challenge, code_challenge_method='S256'))


def returned(path):
    """Whether a request is Google sending the browser back."""
    query = parse_qs(urlsplit(path).query) if path.startswith('/?') else {}
    return 'state' in query and ('code' in query or 'error' in query)


def finish(path):
    """Ends the sign-in with what Google sent back. Returns what went wrong, or None."""
    query = {name: values[0] for name, values in parse_qs(urlsplit(path).query).items()}
    with store.lock:
        asked = dict(pending)
        if not asked or asked['until'] < monotonic() or not secrets.compare_digest(asked['state'].encode(), query['state'].encode()):
            return 'This sign-in expired.'
        pending.clear()
    if 'code' not in query:
        return 'Google did not give access.'
    held = load()
    try:
        found = call(urls['token'], dict(client_id=held['id'], client_secret=held['secret'], code=query['code'], code_verifier=asked['verifier'],
                                         grant_type='authorization_code', redirect_uri=asked['home']))
        if scope not in found.get('scope', '').split() or not found.get('refresh_token'):
            return 'Access to read Gmail was left unticked.'
        address = call(urls['mail'] + '/profile', token=found['access_token'])['emailAddress']
    except Failed as error:
        print('[gmail] sign-in failed:', *error.args[:2])
        return f'Google said: {error.args[2]}'
    except (OSError, KeyError, ValueError):
        return offline
    with db.transaction() as connection:
        if load().get('id') != held['id']:
            return 'The Google file changed meanwhile.'
        before = db.document('gmail', {})
        if before.get('address') != address:
            connection.execute('DELETE FROM mail')
            before = {}
        db.put_document('gmail', dict(before, address=address, error=None))
        llm.save_private(file, dict(id=held['id'], secret=held['secret'], refresh=found['refresh_token']))
    print('[gmail] connected')
    start()
    return None


def signed_out(token):
    """Forgets a sign-in Google no longer takes, and keeps what was found."""
    with store.lock:
        held = load()
        if held.get('refresh') != token:
            return
        llm.save_private(file, dict(id=held['id'], secret=held['secret']))
        db.put_document('gmail', dict(db.document('gmail', {}), error='Google ended the sign-in.'))
    print('[gmail] signed out by Google')


def disconnect():
    with db.transaction() as connection:
        held = load()
        connection.execute('DELETE FROM mail')
        connection.execute("DELETE FROM documents WHERE name = 'gmail'")
        removed.clear()
        if held.get('refresh'):
            llm.save_private(file, dict(id=held['id'], secret=held['secret']))
    pending.clear()
    access.clear()
    if held.get('refresh'):
        try:
            call(urls['revoke'], dict(token=held['refresh']))
        except (Failed, OSError, ValueError) as error:
            print('[gmail] disconnected here; Google was not told:', type(error).__name__)


# finding and reading

def queries(since):
    """The Gmail searches, each with whether the user picked its messages themselves with the label."""
    base = f"after:{int(since.timestamp())} -from:me -in:chats -from:({' OR '.join(alerts)})"
    quoted = lambda names: ' OR '.join(f'"{name}"' for name in names)
    found = [(f"label:{config['label']} after:{int(since.timestamp())}", True), (f"{base} from:({' OR '.join(senders)})", False),
             (f'{base} {bulk} ({quoted(phrases)})', False)]
    names = sorted({' '.join(re.findall(r"[\w&.'-]+", lead.get('company') or '')) for lead in pipeline.load() if lead.get('stage') != 'Saved'} - {''})
    for at in range(0, len(names), config['names']):
        some = quoted(names[at:at + config['names']])
        found.append((f'{base} {bulk} {{from:({some}) subject:({some})}}', False))
    return found


def listed(query):
    found, page = [], None
    while len(found) < config['most']:
        answer = gmail('messages', q=query, maxResults=100, **(dict(pageToken=page) if page else {}))
        found += [row['id'] for row in answer.get('messages', [])]
        if not (page := answer.get('nextPageToken')):
            break
    return found


def parts(part):
    yield part
    for inner in part.get('parts', []):
        yield from parts(inner)


def decoded(part):
    """A part's text. Gmail mostly hands it over as UTF-8 whatever its header says."""
    data = urlsafe_b64decode(part['body']['data'] + '===')
    try:
        return data.decode()
    except UnicodeDecodeError:
        declared = Message()
        declared['Content-Type'] = next((row['value'] for row in part.get('headers', []) if row['name'].lower() == 'content-type'), 'text/plain')
        try:
            return data.decode(declared.get_content_charset('latin-1'), 'replace')
        except LookupError:
            return data.decode('latin-1')


def header(value):
    try:
        return ' '.join(str(make_header(decode_header(value))).split())
    except (LookupError, UnicodeError, ValueError):
        return ' '.join(value.split())


def opened(item):
    """A Gmail message as the text the reader takes, without attachments."""
    top = {row['name'].lower(): row['value'] for row in item['payload'].get('headers', [])}
    texts = {}
    for part in parts(item['payload']):
        if not part.get('filename') and part.get('body', {}).get('data') and part.get('mimeType') in ('text/plain', 'text/html'):
            texts.setdefault(part['mimeType'], messages.plain(decoded(part)))
    text = texts.get('text/plain', '')
    # some senders put only "open this in a browser" in the plain copy
    if len(text.split()) < 20:
        text = max(text, texts.get('text/html', ''), key=lambda value: len(value.split()))
    text = re.sub(r'\n\s*\n\s*', '\n\n', re.sub(r'[ \t]+', ' ', text)).strip()[:pipeline.config['note_limit']].strip()
    return dict(id=item['id'], received=datetime.fromtimestamp(int(item['internalDate']) / 1000, timezone.utc).isoformat(timespec='seconds'),
                sender=header(top.get('from', ''))[:triage.config['field_limit']], subject=header(top.get('subject', ''))[:triage.config['field_limit']],
                text=text, bulk='list-unsubscribe' in top or top.get('precedence', '').lower() in ('bulk', 'list'))


def sorted_out(item, labelled):
    """The row to keep for a message, or None when it is not about a job. A provider is only asked about one that shows signs
    of being one and that the rules could not settle."""
    if not item['text']:
        return None
    ask = lambda **options: triage.read(item['text'], item['sender'], item['subject'], item['received'], **options)
    found = ask(ask=False)
    known = labelled or bool(found['candidates']) or any(sender in item['sender'].lower() for sender in senders)
    if not labelled and (found['kind'] == 'other' or item['bulk'] and not known):
        return None
    if not found['kind']:
        named = found['candidates'] and messages.decision.search(item['text'])
        # signs are looked for in English: from a sender known for job mail, another language is no reason to drop it
        if not labelled and not named and not set(found['guesses']) - {'other'} and not (known and not messages.english(item['text'])):
            return None
        found = ask()
        if found['kind'] == 'other' and not labelled:
            return None
    row = {name: item[name] for name in ('id', 'received', 'sender', 'subject', 'text')}
    return row | {name: value for name, value in dict(kind=found['kind'], by=found['by'], lead=found['match'], company=found['company'], title=found['title'],
                                                      recruiter=found['recruiter']).items() if value}


def run():
    """Looks for messages since the last check, or a month back the first time, and keeps the ones about a job."""
    token, now, state = load().get('refresh'), datetime.now(timezone.utc), db.document('gmail', {})
    last = state.get('checked')
    since = datetime.fromisoformat(last) - timedelta(days=config['overlap']) if last else now - timedelta(days=config['first'])
    seen, picked, new = dict.fromkeys(state.get('seen', [])), {}, 0

    def keep(row=None, **changes):
        # a sign-in that ended or changed while this ran takes its results with it
        with db.transaction():
            if load().get('refresh') != token:
                raise SignedOut
            if row:
                db.put('mail', row)
            db.put_document('gmail', dict(db.document('gmail', {}), seen=list(seen)[-config['seen']:], **changes))

    for query, labelled in queries(since):
        for found in listed(query):
            picked[found] = picked.get(found) or labelled
    waiting = [found for found in picked if found not in seen]
    for at, found in enumerate(waiting):
        if at:
            sleep(config['pace'])
        try:
            row = sorted_out(opened(gmail(f'messages/{found}', format='full')), picked[found])
        except Failed as error:
            if error.args[0] != 404:
                raise
            row = None
        seen[found] = None
        if row:
            new += 1
            keep(row)
    keep(checked=now.isoformat(), error=None)
    with db.transaction() as connection:
        connection.execute('DELETE FROM mail WHERE received < ?', ((now - timedelta(days=config['keep'])).isoformat(),))
    print('[gmail]', len(picked), 'matched,', len(waiting), 'read,', new, 'kept')


def start():
    """Checks in the background, unless Gmail is not connected or a check is running."""
    if demo.active() or not load().get('refresh') or not checking.acquire(blocking=False):
        return False

    def work():
        error = None
        try:
            run()
        except SignedOut:
            return
        except Failed as failure:
            error = f'Google said: {failure.args[2]}'
        except OSError:
            error = offline
        except Exception as failure:
            error = 'It stopped unexpectedly. See the server log.'
            print('[gmail] stopped:', type(failure).__name__, failure)
        finally:
            if error:
                with store.lock:
                    if load().get('refresh'):
                        db.put_document('gmail', dict(db.document('gmail', {}), error=error))
            checking.release()
    Thread(target=work, daemon=True, name='gmail').start()
    return True


def watch():
    while True:
        try:
            start()
        except (OSError, ValueError, sqlite3.Error) as error:
            print('[gmail] trying again later:', type(error).__name__, error)
        sleep(config['minutes'] * 60)


# what the app shows

def recorded(row, lead):
    """Whether the application already holds what a message says."""
    state, day = pipeline.replay(lead), pipeline.local(datetime.fromisoformat(row['received']))
    if row.get('kind') == 'confirmation':
        return bool(state['applications'])
    if row.get('kind') == 'rejection' and state['stage'] == 'Closed':
        return True
    return any(event['at'] and event['type'] in pipeline.clearing and pipeline.day(event['at']) > day for event in lead.get('events') or [])


def waiting():
    """The messages that need the user, newest first. One saved on an application is not among them, and is again after an undo."""
    leads = {lead['id']: lead for lead in pipeline.load()}
    held = {event.get('note') for lead in leads.values() for event in lead.get('events') or []}
    found = []
    for row in db.rows('mail', 'ORDER BY received DESC'):
        lead = leads.get(row.get('lead'))
        new = messages.fresh(messages.plain(row['text']))[0]
        # one kept as a plain confirmation by an earlier version, though it asks for something
        if row.get('kind') == 'confirmation' and messages.requests(new):
            row['kind'] = messages.classify(new, row.get('subject') or '', row.get('sender') or '')['kind']
        if row['text'] not in held and not (lead and recorded(row, lead)):
            found.append(row | dict(lead=lead and lead['id'], company=(lead or row).get('company', ''), title=(lead or row).get('title', '')))
    return found


def status():
    held, state = load(), db.document('gmail', {})
    return dict(client=bool(held.get('id')), connected=bool(held.get('refresh')), address=state.get('address'), checked=state.get('checked'),
                error=state.get('error'), checking=checking.locked(), waiting=len(waiting()), label=config['label'], reads=llm.automatic() or llm.decides())


def get(url):
    if url == '/gmail':
        return status(), 200
    if url == '/gmail/mail':
        state = status()
        return dict(ended=state['client'] and not state['connected'] and bool(state['error']), checking=state['checking'], mail=waiting()), 200


def post(url, item):
    if url == '/gmail/client':
        try:
            found = client(item.get('file'))
        except ValueError as error:
            return dict(error='client', reason=str(error)), 422
        with store.lock:
            if load().get('refresh'):
                return dict(error='connected', reason='Disconnect Gmail first.'), 409
            llm.save_private(file, found)
    elif url == '/gmail/check':
        start()
    elif url == '/gmail/disconnect':
        disconnect()
    elif url == '/gmail/dismiss':
        if not isinstance(item.get('id'), str):
            raise ValueError('id')
        with db.transaction() as connection:
            rows = [row for row in db.rows('mail') if row['id'] == item['id']]
            connection.execute('DELETE FROM mail WHERE id = ?', (item['id'],))
        removed[:] = [*removed, *rows][-config['undo']:]
    elif url == '/gmail/restore':
        row = next((row for row in removed if row['id'] == item.get('id')), None)
        if not row:
            return dict(error='gone'), 409
        with db.transaction():
            db.put('mail', row)
        removed.remove(row)
    return status(), 200


def page(problem):
    """What the browser shows when Google sends it back. It may not be the window the app is in, so it links nowhere."""
    title = 'Gmail isn’t connected' if problem else 'Gmail is connected'
    text = f'{escape(problem)} Go back to Jobbuffet and connect again.' if problem else 'You can close this tab and go back to Jobbuffet.'
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Jobbuffet</title>'
            '<body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#f1f1ee;color:#111318;font:16px/1.5 system-ui,sans-serif">'
            f'<main style="padding:24px;text-align:center"><h1 style="margin:0 0 6px;font-size:26px">{title}</h1><p style="margin:0">{text}</p></main>').encode()
