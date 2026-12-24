"""Google's sign-in and Gmail as far as gmail.py uses them, with invented mail. Queries are kept, not understood: each message
says which searches find it."""
import json
import re
from base64 import urlsafe_b64encode
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlencode, urlsplit

SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
CLIENT = json.dumps(dict(installed=dict(client_id='1-test.apps.googleusercontent.com', client_secret='test')))


def encoded(text, charset='utf-8'):
    return urlsafe_b64encode(text.encode(charset)).decode().rstrip('=')


def message(id, text, sender='', subject='', at=None, found='senders', html=None, charset='utf-8', **headers):
    top = [dict(name=name, value=value) for name, value in (('From', sender), ('Subject', subject), *((name.replace('_', '-'), value) for name, value in headers.items()))]
    kinds = [(kind, value) for kind, value in (('text/plain', text), ('text/html', html)) if value is not None]
    inner = [dict(mimeType=kind, filename='', headers=[dict(name='Content-Type', value=f'{kind}; charset={charset}')], body=dict(data=encoded(value, charset))) for kind, value in kinds]
    inner.append(dict(mimeType='application/pdf', filename='role.pdf', headers=[], body=dict(attachmentId='a1', size=10)))
    at = at or datetime.now(timezone.utc)
    return dict(id=id, found=found, internalDate=str(int(at.timestamp() * 1000)), payload=dict(mimeType='multipart/mixed', filename='', headers=top, body=dict(size=0), parts=inner))


class Google:
    def __init__(self, mail=(), port=0, address='ada@example.com'):
        self.mail, self.address, self.scope = list(mail), address, SCOPE
        self.queries, self.read, self.revoked, self.failures, self.codes = [], [], [], [], {}
        self.refused = False
        google = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def send(self, value, status=200):
                body = json.dumps(value).encode()
                self.send_response(status)
                self.send_header('Content-Length', len(body))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                form = {name: values[0] for name, values in parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode()).items()}
                self.send(*google.token(form)) if self.path == '/token' else (google.revoked.append(form['token']), self.send({}))

            def do_GET(self):
                url = urlsplit(self.path)
                query = {name: values[0] for name, values in parse_qs(url.query).items()}
                if url.path == '/auth':
                    self.send_response(302)
                    self.send_header('Location', google.agree(query))
                    return self.end_headers()
                self.send(*google.gmail(url.path.removeprefix('/me'), query, self.headers['Authorization']))

        self.server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        Thread(target=self.server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{self.server.server_port}'
        self.urls = dict(sign_in=base + '/auth', token=base + '/token', revoke=base + '/revoke', mail=base + '/me')

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def agree(self, query):
        """The user pressing Allow: where Google sends the browser."""
        code = f'code-{len(self.codes)}'
        self.codes[code] = query
        return f"{query['redirect_uri']}/?" + urlencode(dict(state=query['state'], code=code, scope=self.scope))

    def token(self, form):
        if form['grant_type'] == 'refresh_token':
            return (dict(error='invalid_grant', error_description='Token has been expired or revoked.'), 400) if self.refused else (dict(access_token='access', expires_in=3600), 200)
        asked = self.codes.pop(form['code'], None)
        challenge = urlsafe_b64encode(sha256(form['code_verifier'].encode()).digest()).decode().rstrip('=')
        if not asked or asked['code_challenge'] != challenge or asked['redirect_uri'] != form['redirect_uri']:
            return dict(error='invalid_grant', error_description='Bad Request'), 400
        return dict(access_token='access', refresh_token='refresh', expires_in=3600, scope=self.scope), 200

    def gmail(self, path, query, authorization):
        if authorization != 'Bearer access':
            return dict(error=dict(message='Invalid Credentials', errors=[dict(reason='authError')])), 401
        if self.failures:
            status, reason = self.failures.pop(0)
            return dict(error=dict(message=reason, errors=[dict(reason=reason)])), status
        if path == '/profile':
            return dict(emailAddress=self.address), 200
        if path == '/messages':
            self.queries.append(query['q'])
            kind = 'label' if query['q'].startswith('label:') else 'senders' if 'greenhouse.io' in query['q'] else 'phrases' if '"your application"' in query['q'] else 'companies'
            since = int(re.search(r'after:(\d+)', query['q'])[1]) * 1000
            rows = [row for row in self.mail if kind in row['found'].split() and int(row['internalDate']) >= since]
            at = int(query.get('pageToken', 0))
            return dict(messages=[dict(id=row['id']) for row in rows[at:at + 2]], **(dict(nextPageToken=str(at + 2)) if rows[at + 2:] else {})), 200
        self.read.append(path.rsplit('/', 1)[1])
        found = next((row for row in self.mail if row['id'] == self.read[-1]), None)
        return ({name: value for name, value in found.items() if name != 'found'}, 200) if found else (dict(error=dict(message='Not Found')), 404)
