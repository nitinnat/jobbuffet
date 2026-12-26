"""A local stand-in for POST /v1/messages, for tests and offline verification. It is not the Claude API."""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import sleep

sys.path.insert(0, str(Path(__file__).parent))
import canned

# error bodies shaped like the API's; 'credit' is the 400 the API sends when the account has no credit
errors = {'401': (401, 'authentication_error', 'invalid x-api-key'), '403': (403, 'permission_error', 'fake provider error'),
          '404': (404, 'not_found_error', 'model: fake-model'), '409': (409, 'conflict_error', 'fake provider error'),
          '429': (429, 'rate_limit_error', 'fake provider error'), '500': (500, 'api_error', 'Internal server error'),
          '529': (529, 'overloaded_error', 'Overloaded'),
          'spend': (429, 'rate_limit_error', 'fake provider error', 'enforced_spend_limit_reached'),
          'regain': (400, 'invalid_request_error', 'You have reached your specified API usage limits. You will regain access on 2099-01-01 at 00:00 UTC.'),
          'credit': (400, 'invalid_request_error', 'Your credit balance is too low to access the Anthropic API. '
                                                   'Please go to Plans & Billing to upgrade or purchase credits.')}


def message(body, text, stop='end_turn', cached=False):
    system = ''.join(block['text'] for block in body.get('system') or [])
    prefix, rest = len(system) // 4, len(json.dumps(body['messages'])) // 4
    return dict(id='msg_fake', type='message', role='assistant', model=body['model'], stop_reason=stop, stop_sequence=None,
                content=[dict(type='text', text=text)] if text is not None else [],
                usage=dict(input_tokens=rest, cache_creation_input_tokens=0 if cached else prefix,
                           cache_read_input_tokens=prefix if cached else 0, output_tokens=len(text or '') // 4 + 40,
                           **(dict(server_tool_use=dict(web_search_requests=2)) if body.get('tools') else {})))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, value):
        content = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('retry-after-ms', '1')
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        key = self.headers.get('x-api-key') or (self.headers.get('Authorization') or '').removeprefix('Bearer ')
        server = self.server
        server.seen.append(dict(path=self.path, key=key, body=body, version=self.headers.get('anthropic-version')))
        step = server.script.pop(0) if server.script else next((code for code in errors if f'fake-{code}' in key), 'ok')
        if step == 'hang':
            return sleep(server.hang)
        if step in errors:
            status, kind, text, *code = errors[step]
            details = dict(details=dict(error_code=code[0])) if code else {}
            return self.reply(status, dict(type='error', error=dict(type=kind, message=text, **details)))
        if self.path != '/v1/messages' or 'output_config' not in body:
            return self.reply(400, dict(type='error', error=dict(type='invalid_request_error', message='fake: bad request')))
        system = json.dumps(body.get('system'))
        cached = system in server.prefixes
        server.prefixes.add(system)
        prompt = body['messages'][0]['content']
        if 'cover_note' in json.dumps(body['output_config']):
            prompt = ''.join(block['text'] for block in body.get('system') or []) + '\n\n' + prompt
        schema = body['output_config']['format']['schema']
        if step == 'refusal' or 'FAKE-REFUSE' in prompt:
            return self.reply(200, message(body, None, 'refusal', cached))
        if step == 'pause':
            return self.reply(200, message(body, 'Searching further.', 'pause_turn', cached))
        if step == 'cut':
            return self.reply(200, message(body, '{"fit": "str', 'max_tokens', cached))
        if step == 'invalid':
            return self.reply(200, message(body, '{"fit": "excellent"}', cached=cached))
        self.reply(200, message(body, step if step != 'ok' else canned.text(schema, prompt), cached=cached))


def serve(port=0):
    server = ThreadingHTTPServer(('', port), Handler)
    server.seen, server.script, server.prefixes, server.hang = [], [], set(), 5
    return server


if __name__ == '__main__':
    print('[fake-anthropic] listening on', sys.argv[1], flush=True)
    serve(int(sys.argv[1])).serve_forever()
