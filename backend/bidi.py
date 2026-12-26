"""The order of mixed right-to-left and left-to-right text on a row: the Unicode Bidirectional Algorithm (UAX #9), without
the explicit embedding, override and isolate controls, which are ignored."""
from unicodedata import bidirectional, normalize

pairs = {a: b for a, b in ('()', '[]', '{}', '«»', '‹›', '<>', '（）', '「」', '『』', '【】', '《》', '〈〉', '≤≥', '⟨⟩')}
mirrored = pairs | {b: a for a, b in pairs.items()}
brackets = {a: b for a, b in ('()', '[]', '{}', '（）', '「」', '『』', '【】', '《》', '〈〉', '⟨⟩')}
strong = {'L': 'L', 'R': 'R', 'EN': 'R', 'AN': 'R'}
neutral = {'B', 'S', 'WS', 'ON'}
ignored = {'BN', 'LRE', 'RLE', 'LRO', 'RLO', 'PDF', 'LRI', 'RLI', 'FSI', 'PDI'}


def kind(char):
    # a character newer than Python's tables reads as a letter of its direction's default
    return bidirectional(char) or 'L'


def right_to_left(text):
    """Whether the first letter with a direction reads from the right; None when no letter has one."""
    return next((found != 'L' for found in map(kind, text) if found in ('L', 'R', 'AL')), None)


def levels(text, base):
    """The embedding level of each character in a paragraph whose base level is 0 or 1: odd levels run from the right."""
    kinds = [kind(char) for char in text]
    at = [i for i, found in enumerate(kinds) if found not in ignored]
    seen = [kinds[i] for i in at]
    chars = [text[i] for i in at]
    original = list(seen)
    edge = 'R' if base else 'L'

    # W1 to W7: marks take the kind of what they sit on, and the separators and signs of a number go with it
    before = letter = edge
    for i, found in enumerate(seen):
        if found == 'NSM':
            seen[i] = found = before
        if found in ('L', 'R', 'AL'):
            letter = found
        elif found == 'EN' and letter == 'AL':
            seen[i] = 'AN'
        before = found
    seen = ['R' if found == 'AL' else found for found in seen]
    for i in range(1, len(seen) - 1):
        a, b = seen[i - 1], seen[i + 1]
        if a == b and (seen[i] == 'ES' and a == 'EN' or seen[i] == 'CS' and a in ('EN', 'AN')):
            seen[i] = a
    for start, end in runs(seen, {'ET'}):
        if 'EN' in (seen[start - 1:start] + seen[end:end + 1]):
            seen[start:end] = ['EN'] * (end - start)
    seen = ['ON' if found in ('ES', 'ET', 'CS') else found for found in seen]
    letter = edge
    for i, found in enumerate(seen):
        if found in ('L', 'R'):
            letter = found
        elif found == 'EN' and letter == 'L':
            seen[i] = 'L'

    # N0: a pair of brackets follows the text inside it, or else the text before it
    for start, end in matched(chars, seen):
        inside = {strong[found] for found in seen[start + 1:end] if found in strong}
        if not inside:
            continue
        side = edge
        if edge not in inside:
            context = next((strong[found] for found in reversed(seen[:start]) if found in strong), edge)
            side = context if context != edge else edge
        for i in (start, end):
            seen[i] = side
            for j in range(i + 1, len(seen)):
                if original[j] != 'NSM':
                    break
                seen[j] = side

    # N1 and N2: what is between two runs of one direction joins them
    for start, end in runs(seen, neutral):
        a = strong[seen[start - 1]] if start else edge
        b = strong[seen[end]] if end < len(seen) else edge
        seen[start:end] = [a if a == b else edge] * (end - start)

    found = [base] * len(text)
    for i, one in zip(at, seen):
        found[i] = base + dict(L=base, R=1 - base).get(one, 2 - base)
    for i in range(1, len(text)):
        if kinds[i] in ignored:
            found[i] = found[i - 1]
    return found


def runs(seen, wanted):
    start = None
    for i, found in enumerate([*seen, None]):
        if found in wanted and start is None:
            start = i
        elif found not in wanted and start is not None:
            yield start, i
            start = None


def matched(chars, seen):
    opened, found = [], []
    for i, char in enumerate(chars):
        if seen[i] != 'ON':
            continue
        char = normalize('NFC', char)
        if char in brackets:
            if len(opened) == 63:
                break
            opened.append((brackets[char], i))
        elif (at := next((n for n in range(len(opened) - 1, -1, -1) if opened[n][0] == char), None)) is not None:
            found.append((opened[at][1], i))
            del opened[at:]
    return sorted(found)


def order(levels):
    """The places of a row's parts from left to right, given each part's level (rule L2)."""
    places = list(range(len(levels)))
    for level in range(max(levels, default=0), 0, -1):
        for start, end in runs([levels[place] >= level for place in places], {True}):
            places[start:end] = reversed(places[start:end])
    return places
