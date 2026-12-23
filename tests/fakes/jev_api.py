"""A local stand-in for POST /v1/systemone, for tests. It is not Jev: every answer is fixed by question type unless a test
sets `server.answer`, and nothing here is a model's judgement."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def default(question):
    if question['type'] == 'noul':
        return dict(type='noul', noul=0.9)
    if question['type'] == 'choice':
        first = next(iter(question['criteria']))
        return dict(type='choice', choice=first, confidence=1.0, probabilities={key: float(key == first) for key in question['criteria']})
    return level(2, 1.0, len(question['criteria']))


def level(chosen, sure, count=4):
    """A score answer whose probability `sure` sits on level `chosen` and the rest on the level above it (or below the top)."""
    other = chosen + 1 if chosen + 1 < count else chosen - 1
    probabilities = {str(index): sure if index == chosen else 1 - sure if index == other else 0.0 for index in range(count)}
    return dict(type='score', score=sum(index * share for index, share in enumerate(probabilities.values())), confidence=sure,
                legend={str(index): str(index) for index in range(count)}, probabilities=probabilities)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, value):
        content = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('x-typesafe-request-id', f'req_fake_{len(self.server.seen)}')
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        server = self.server
        server.seen.append(dict(path=self.path, key=(self.headers.get('Authorization') or '').removeprefix('Bearer '), body=body))
        step = server.script.pop(0) if server.script else 'ok'
        if step != 'ok':
            return self.reply(step, dict(detail='fake error'))
        answers = {name: server.answer(body['state'], name, question) or default(question) for name, question in body['questions'].items()}
        self.reply(200, dict(model='jev-1.14.0', answers=answers, usage=dict(input_tokens=len(json.dumps(body)) // 4, output_tokens=0)))


def serve():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.seen, server.script, server.answer = [], [], lambda state, name, question: None
    return server
