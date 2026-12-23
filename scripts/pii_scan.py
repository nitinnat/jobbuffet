"""Reports where denylisted identifiers occur, as path:line only, never the matched text.
    pii_scan.py DENYLIST --diff < unified diff    added lines only (path:line in the new file)
    pii_scan.py DENYLIST PATH...                  whole files
Paths matching a pattern in .pii-scan-ignore are skipped. A line is exempt when .pii-scan-allow lists its path and the
sha256 of its stripped text, so an allowed line names no identifier. Exits 1 when anything matches."""
import re
from hashlib import sha256
import sys
from fnmatch import fnmatch
from pathlib import Path


def matcher(denylist):
    index = {}
    for term in {t.strip().lower() for t in Path(denylist).read_text().splitlines() if t.strip() and not t.startswith('#')}:
        first = re.search(r'\w+', term)
        index.setdefault(first.group(), []).append((term, first.start()))

    def match(text):
        text = text.lower()
        for word in re.finditer(r'\w+', text):
            for term, offset in index.get(word.group(), []):
                start, end = word.start() - offset, word.start() - offset + len(term)
                if start >= 0 and text.startswith(term, start) and not (start and (text[start - 1].isalnum() or text[start - 1] == '_')) \
                        and not (end < len(text) and (text[end].isalnum() or text[end] == '_')):
                    return True
        return False
    return match


def ignore():
    rules = Path('.pii-scan-ignore')
    rules = rules.read_text().split() if rules.exists() else []
    return lambda path: any(fnmatch(path, p) for p in rules)


def allow():
    rules = Path('.pii-scan-allow')
    rules = {tuple(line.split()) for line in rules.read_text().splitlines() if line and not line.startswith('#')} if rules.exists() else set()
    return lambda path, text: (path, sha256(text.strip().encode()).hexdigest()) in rules


def diff_lines(stream):
    path, n, left = None, 0, 0
    for line in stream:
        if left and line[:1] in '+ ':
            if line[0] == '+' and path:
                yield path, n, line[1:]
            n, left = n + 1, left - 1
        elif line.startswith('+++ '):
            path = None if line.startswith('+++ /dev/null') else line[6:].rstrip('\n')
        elif line.startswith('@@'):
            start, count = re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))?', line).groups()
            n, left = int(start), int(count or 1)


def file_lines(paths):
    for path in paths:
        data = Path(path).read_bytes()
        if b'\0' not in data[:8192]:
            yield from ((path, n, line) for n, line in enumerate(data.decode('utf-8', 'replace').splitlines(), 1))


def main(denylist, *args):
    match, ignored, allowed = matcher(denylist), ignore(), allow()
    lines = diff_lines(sys.stdin) if args == ('--diff',) else file_lines(args)
    hits, seen = [], set()
    for path, n, text in lines:
        if path not in seen:
            seen.add(path)
            if not ignored(path) and match(path):
                hits.append(f'{path}:0')
        if not ignored(path) and match(text) and not allowed(path, text):
            hits.append(f'{path}:{n}')
    if hits:
        print('\n'.join(hits))
    print(f'[pii-scan] {len(hits)} denylisted identifier(s) in {len(seen)} file(s)', file=sys.stderr)
    return 1 if hits else 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
