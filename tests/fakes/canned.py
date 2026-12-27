"""Deterministic stand-in answers for the fake providers. Nothing here is a model's judgement."""
import json
import re


def change(op, line, text='', lines=(), after='', for_space=False):
    return dict(op=op, line=line, text=text, lines=list(lines), after=after, for_space=for_space)


def edit(prompt):
    """Brackets a phone area code when asked; for "stronger", rewords the first bullet naming the instruction's acronym and
    pads the next bullet with a number the résumé does not have, so the invented-fact check has something to catch. Asked for
    a page, it takes out bullets from the last one up until enough rows are free, never a role's only one; asked about
    suggestions, it takes the refused words out of the lines named."""
    rows = re.findall(r'^(\S+)\t([^\t\n]+)\t(.*)$', prompt, re.M)
    instruction = prompt.split('Instruction:\n')[-1].split('\n\nYour last answer')[0]
    changes = []
    if re.search(r'bracket|parenthes', instruction, re.I):
        for line, kind, text in rows:
            phone = re.sub(r'\b(\d{3})[ .-](\d{3})[ .-](\d{4})\b', r'(\1) \2-\3', text)
            if kind == 'contact' and phone != text:
                changes.append(change('rewrite', line, phone))
    bullets = [(line, text) for line, kind, text in rows if kind.endswith('bullet')]
    named = re.findall(r'\b[A-Z]{2,}\b', instruction)
    found = next((i for i, (_, text) in enumerate(bullets) if named and named[0] in text), None)
    if re.search(r'stronger', instruction, re.I) and found is not None:
        line, text = bullets[found]
        changes.append(change('rewrite', line, 'Designed and ' + text[0].lower() + text[1:]))
        if found + 1 < len(bullets):
            line, text = bullets[found + 1]
            changes.append(change('rewrite', line, text.rstrip('.') + ' across 12 regions.'))
    pages = 0
    if re.search(r'page|fit|shorter', instruction, re.I):
        pages = 2 if re.search(r'two|2 page', instruction, re.I) else 1
    fact = re.search(rf'past {("", "one page", "two pages")[pages]}\. To fit it there, free at least (\d+) rows(.*)', prompt) if pages else None
    if fact:
        free, takes = int(fact[1]), dict(re.findall(r'(\d+\.\d+)=(\d+)', fact[2]))
        for line, _ in reversed(bullets):
            s, b = map(int, line.split('.'))
            if free > 0 and any(other == f'{s}.{b - 1}' for other, _ in bullets):
                changes.append(change('remove', line, for_space='shorter' not in instruction.lower()))
                free -= int(takes.get(line, 1))
    fix = bool(re.search(r'suggestion|problem', instruction, re.I))
    if fix:
        gone = {found['line'] for found in changes}
        texts = dict((line, text) for line, _, text in rows)
        for line, phrase in re.findall(r'^(\S+)\tBanned phrase "([^"]+)"', prompt, re.M):
            if line in texts and line not in gone:
                texts[line] = re.sub(rf'\s*{re.escape(phrase)}\s*', ' ', texts[line]).strip()
        changes += [change('rewrite', line, texts[line][:1].upper() + texts[line][1:]) for line, _, text in rows if texts[line] != text]
    return dict(changes=changes, note=f'[fake provider] {len(changes)} deterministic edits, not a model\'s.', pages=('any', 'one', 'two')[pages], fix_wording=fix)


def outline(prompt):
    line = re.search(r'<line>\n(.*?)\n</line>', prompt, re.S)[1].splitlines()[-1]
    # FAKE-CLAIM in the owner's notes makes the draft name a figure and an employer the sources do not
    invented = ' The move to Globex cut costs by 73%.' if 'FAKE-CLAIM' in prompt else ''
    return dict(situation=f'[fake provider] The work behind this line: {line}',
                task='[fake provider] I was responsible for [the part that was yours].',
                action='[fake provider] I chose [the first decision] over [the option you rejected].' + invented,
                result='[fake provider] [What changed, with the figure from the line, and how it was measured.]')


def questions(schema, prompt):
    themes = schema['properties']['questions']['items']['properties']['theme']['enum']
    posting = re.search(r'<posting>\n(.*?)\n</posting>', prompt, re.S)[1]
    lines = [line.strip(' -•*') for line in re.split(r'\n|(?<=[.;])\s+', posting.split('\n\n', 1)[-1]) if len(line.split()) >= 5][:5]
    rows = [dict(question=f'[fake provider] Tell me about a time you did this: {line[:120]}',
                 theme=next((key for key in themes if key != 'none' and key in line.lower()), 'none'), basis=line[:120])
            for line in lines]
    return dict(questions=rows + [dict(question='[fake provider] Walk me through a system you owned end to end.',
                                       theme='ownership', basis='')] * (5 - len(rows)))


def drafts(prompt):
    """Application answers stitched from quotes of the posting and the profile's experience lines."""
    company = (re.search(r'^Company: (.*)$', prompt, re.M) or ['', 'the company'])[1]
    body = prompt.split('<posting>\n')[-1].split('</posting>')[0].split('\n\n', 1)[-1]
    said = [line.replace('"', "'") for line in re.split(r'(?<=[.!?])\s+|\n+', body)
            if 8 <= len(line.split()) <= 30 and 'http' not in line][:3] or ['The posting is short.']
    section = prompt.split('\nEXPERIENCE\n')[-1].split('\n')
    section = section[:next((i for i, line in enumerate(section) if line.isupper()), None)]
    lines = [line for line in section if ' · ' not in line and len(line.split()) > 5] or [line.split(' · ')[0] for line in section]
    lines = [re.sub('</?b>', '', line).rstrip('.') + '.' for line in lines or ['My résumé has no experience lines']] * 3

    def cut(text, words=110):
        return ' '.join(text.split(' ')[:words])

    return dict(
        why_company=cut(f'(fake provider) {company} describes the work like this: "{said[0]}" It goes on: "{said[1 % len(said)]}" '
                        f'The closest line on my résumé is this one: {lines[0]} The next closest: {lines[1]}'),
        why_role=cut(f'(fake provider) The posting asks for this: "{said[-1]}" And for this: "{said[0]}" My résumé shows it here: '
                     f'{lines[0]} And here: {lines[1]}'),
        project=cut(f'(fake provider) The project: {lines[0]} The same résumé lists this beside it: {lines[1]} The posting asks '
                    f'for this: "{said[0]}" It also says: "{said[-1]}"'),
        cover_note='\n\n'.join(cut(part, 58) for part in [
            f'(fake provider) The posting describes the role like this: "{said[0]}" It also says: "{said[-1]}"',
            f'From my résumé: {lines[0]} {lines[1]} {lines[2]}',
            f'The posting says: "{said[len(said) // 2]}" It also says: "{said[0]}" The closest of my résumé lines to that: {lines[0]}']))


def team(prompt):
    title = (re.search(r'^Title: (.*)$', prompt, re.M) or ['', ''])[1]
    part = title.rpartition(', ')[2] if ', ' in title else ''
    return dict(team=part, org='', product=part, manager=f'Engineering Manager, {part}' if part else 'Engineering Manager',
                seniority='senior', keywords=[part, 'fake keyword'] if part else ['fake keyword'], evidence='')


def answer(schema, prompt):
    properties = schema.get('properties', {})
    if 'manager' in properties:
        return team(prompt)
    if 'situation' in properties:
        return outline(prompt)
    if 'questions' in properties:
        return questions(schema, prompt)
    if 'changes' in properties:
        return edit(prompt)
    if 'cover_note' in properties:
        return drafts(prompt)
    if 'fit' not in properties:
        return dict(ok=True)
    title = (re.search(r'^Title: (.*)$', prompt, re.M) or ['', ''])[1]
    # each flag quotes the sentence of the posting that states it; through Codex the prompt also holds the instructions
    posting = prompt.rpartition('<posting>')[2]
    flags = [dict(flag=flag, excerpt=found[0].strip()) for flag, pattern in [
        ('citizenship', r'u\.?s\.? citizen'), ('clearance', r'security clearance'),
        ('no_sponsorship', r'(?:not|unable to) (?:provide |offer )?sponsor')]
             for found in [re.search(rf'[^.\n]*{pattern}[^.\n]*', posting, re.I)] if found]
    if re.search(r'creative|delivery|\bads\b|relations|advocate|solutions', title, re.I):
        return dict(fit='poor', score=22, reason='[fake provider] The title names work outside agent and LLM platform engineering.',
                    gaps=['Domain experience the title names'], seniority='senior', hands_on=False, red_flags=flags)
    if re.search(r'agent|llm|retrieval|\brag\b|evals?', title, re.I):
        return dict(fit='strong', score=88, reason='[fake provider] The title names agent or LLM platform work the profile covers.',
                    gaps=[], seniority='senior', hands_on=True, red_flags=flags)
    return dict(fit='stretch', score=52, reason='[fake provider] The title does not name agent or LLM work.',
                gaps=['Evidence of the stack the title names', 'Level the posting asks for'], seniority='unclear',
                hands_on=True, red_flags=flags)


def text(schema, prompt):
    return json.dumps(answer(schema, prompt))
