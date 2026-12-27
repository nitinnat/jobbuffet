"""Prints what /feed and /insights answer over the demo and over the persona's fixtures, with the markets, for web/src/search.test.js."""
import contextlib
import json
import sys
from datetime import datetime, timezone
from threading import Thread
from urllib.request import Request, urlopen

import demo
import fixtures
import server


def ask(httpd, path):
    with urlopen(Request(f'http://127.0.0.1:{httpd.server_port}{path}', headers=dict(Host=server.hosts[0]))) as response:
        return json.load(response)


def answers(build):
    with fixtures.workdir():
        build()
        httpd = server.Server(('127.0.0.1', 0), server.Dashboard)
        Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            profile = ask(httpd, '/profile')['profile']
            return dict(feed=ask(httpd, '/feed'), searches=ask(httpd, '/searches'), insights=ask(httpd, '/insights'),
                        markets=[*(['Remote'] if profile['remote'] else []), *(market['name'] for market in profile['markets'])])
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == '__main__':
    with contextlib.redirect_stdout(sys.stderr):
        found = dict(demo=answers(lambda: demo.build(datetime.now(timezone.utc))), fixtures=answers(lambda: fixtures.install('.')))
    print(json.dumps(found))
