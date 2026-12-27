"""Presses every kind of button, and everything in every kind of "⋯" menu, on every screen of the demo, which refuses all writes, and fails when one
breaks its screen. The same button on another row counts once. Several browsers share the screens."""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

from playwright.sync_api import Error, sync_playwright

base = os.environ.get('APP', 'http://dashboard:8000')
buttons = 'button:visible:not([disabled]), summary:visible, [role=button]:visible'
choices = '[role^=menuitem]:visible:not([disabled])'
# a button behind an open window can't be pressed by a person either, so it has no name here;
# a list's rows differ by the names in them, so a button is known by its first word, its look and where it is
kind = """(all) => all.map((element) => {
    const front = [...document.querySelectorAll('dialog[open]')].at(-1)
    if (front && !front.contains(element)) return [null, null]
    const name = (element.getAttribute('aria-label') || element.innerText || element.title).trim()
    const row = element.closest('li, tr, article')
    return [name, [row ? name.split(/\\s/)[0] : name, element.className, element.closest('section, aside, header, nav, dialog')?.className ?? ''].join('\\n').replace(/\\d+/g, 'n')]
})"""
# these leave the demo, or start it again
leaving = ('Leave the demo', 'Leave demo', 'Try with demo data')
least = 200


def edit(page, check, failures):
    """The controls of the résumé editor that take more than one press: moving by keys and by dragging, sections, contacts and undo."""
    titles = lambda: page.locator('section[data-id]').evaluate_all('(all) => all.map((element) => element.ariaLabel)')
    rows = lambda: page.locator('section[aria-label=EXPERIENCE] li [role=textbox]').all_inner_texts()
    contacts = page.get_by_role('group', name='Contact', exact=True).get_by_role('textbox')

    def expect(what, found):
        check(what)
        for _ in range(50):
            if found():
                return
            page.wait_for_timeout(100)
        failures.append(f'editor: {what} did nothing')

    was = rows()
    handle = page.locator('section[aria-label=EXPERIENCE] li').first.get_by_role('button', name='Move')
    handle.press('ArrowDown')
    expect('moving a line by keys', lambda: rows()[:2] == was[1::-1])
    page.keyboard.press('ArrowUp')
    expect('moving it back', lambda: rows() == was)
    line, last = (page.locator('section[aria-label=EXPERIENCE] li').nth(n) for n in (0, 2))
    line.hover()
    start, end = handle.bounding_box(), last.bounding_box()
    page.mouse.move(start['x'] + 8, start['y'] + 8)
    page.mouse.down()
    page.mouse.move(start['x'] + 8, end['y'] + end['height'] - 2, steps=8)
    page.mouse.up()
    expect('dragging a line over two others', lambda: rows()[2] == was[0] and not page.locator('[data-dragging]').count())
    page.get_by_role('button', name='Add section', exact=True).click()
    kinds = page.get_by_role('group', name='Add a section').get_by_role('button').all_inner_texts()[1:]
    for n, name in enumerate(kinds):
        if n:
            page.get_by_role('button', name='Add section', exact=True).click()
        before = titles()
        page.get_by_role('group', name='Add a section').get_by_role('button', name=name, exact=True).click()
        expect(f'adding the section {name}', lambda: len(titles()) == len(before) + 1)
    page.locator('section[data-id]').last.get_by_role('textbox', name='Section name').fill('Patents')
    expect('naming a section', lambda: titles()[-1] == 'PATENTS')
    page.get_by_role('button', name='Move the patents section').press('ArrowUp')
    expect('moving a section', lambda: titles()[-2] == 'PATENTS')
    page.get_by_role('button', name='Delete the patents section').click()
    page.get_by_role('button', name='Delete section and').click()
    expect('deleting a section', lambda: 'PATENTS' not in titles())
    page.keyboard.press('Control+z')
    expect('undoing it by keys', lambda: titles()[-2] == 'PATENTS')
    before = contacts.count()
    page.get_by_role('button', name='Add contact').click()
    page.keyboard.type('example.com/work')
    expect('adding a contact', lambda: contacts.count() == before + 1 and page.get_by_title('https://example.com/work').count())
    page.get_by_role('button', name='Delete example.com/work').click(force=True)
    expect('deleting a contact', lambda: contacts.count() == before)
    page.get_by_role('button', name='Discard').click()
    page.get_by_role('button', name='Discard all?').click()
    expect('discarding it all', lambda: rows() == was and 'PATENTS' not in titles())


def visit(screen):
    """How many presses a screen took and what broke. `board` presses all that a card of each stage has in its menu,
    a move to every other stage among it, and `editor` uses the résumé editor."""
    with sync_playwright() as playwright:
        page = playwright.chromium.launch().new_page(viewport=dict(width=1440, height=900))
        page.set_default_timeout(60000)
        errors, failures, pressed = [], [], 0
        page.on('pageerror', lambda error: errors.append(str(error).splitlines()[0]))
        page.on('dialog', lambda dialog: dialog.dismiss())
        page.context.on('page', lambda other: other != page and other.close())

        def fresh(address):
            # on a busy computer the network rests before the page is drawn, and a request can fail, which the page offers to repeat
            for _ in range(3):
                page.goto('about:blank')
                page.goto(f'{base}/{address}')
                page.wait_for_load_state('networkidle')
                page.locator('main h1').first.wait_for(state='attached')
                try:
                    page.locator('[aria-busy=true]').first.wait_for(state='detached', timeout=10000)
                except Error:  # a part of it is still loading, which a person can press past
                    pass
                if not page.get_by_role('button', name='Try again').count():
                    return

        def check(what):
            nonlocal pressed
            pressed += 1
            page.wait_for_timeout(200)
            if errors or page.locator('[role=alert]', has_text='hit an error').count():
                failures.append(f'{screen}: {what}: {errors[:1]}')
                errors.clear()

        def menu(address, trigger, what):
            """Presses each choice of the menu `trigger` finds, and the answer to one that asks."""
            fresh(address)
            trigger().click()
            page.locator(choices).first.wait_for()
            names = page.locator(choices).all_inner_texts()
            for n, name in enumerate(names):
                fresh(address)
                trigger().click()
                page.locator(choices).nth(n).click()
                check(f'{what}, {name!r}')
                if page.locator('[role=menu]:visible').count():
                    page.locator(choices).last.click()
                    check(f'{what}, {name!r} and yes')

        if screen == 'board':
            leads = page.request.get(base + '/leads').json()
            for lead in {lead['stage']: lead for lead in leads}.values():
                def trigger(lead=lead):
                    if lead['stage'] == 'Closed':
                        page.locator('[aria-label^="Closed,"] button').click()
                    return page.locator(f'[id="menu-{lead["id"]}"]')
                try:
                    menu('#applications', trigger, f'the menu of a card in {lead["stage"]}')
                except Error as error:
                    failures.append(f'{screen}: the menu of a card in {lead["stage"]}: {str(error).splitlines()[0]} on {page.locator("main").inner_text()[:200]!r}')
            return screen, pressed, failures
        if screen == 'editor':
            fresh('#resume')
            page.locator('[id="field-name"]').wait_for()
            edit(page, check, failures)
            return screen, pressed, failures
        fresh(screen)
        check('opening it')
        first = {}
        for n, (name, same) in enumerate(page.locator(buttons).evaluate_all(kind)):
            first.setdefault(same, (n, name))
        for n, name in first.values():
            if name is None or name.startswith(leaving):
                continue
            fresh(screen)
            try:
                page.locator(buttons).nth(n).click(timeout=10000)
            except Error:  # covered by something else
                continue
            check('pressing ' + repr(name.partition('\n')[0][:60]))
            if page.locator('[role=menu]:visible').count():
                menu(screen, lambda n=n: page.locator(buttons).nth(n), repr(name[:60]))
        return screen, pressed, failures


def screens():
    with sync_playwright() as playwright:
        request = playwright.request.new_context()
        role, lead = request.get(base + '/feed').json()['jobs'][0]['id'], request.get(base + '/leads').json()[0]['id']
    # the longest first, so no browser is left alone with one at the end
    return ['#find', '#companies', 'board', 'editor', *(f'#settings/{section}' for section in ('sources', 'profile', 'ai', 'voice', 'work', 'email', 'data', 'advanced')),
            '#resume', '#prep', '#today', '#applications', '#offers', '#market', '#vet', f'#applications?lead={lead}', f'#role/{role}',
            *(f'#role/{role}?tab={tab}' for tab in ('tailor', 'who', 'prep', 'notes'))]


if __name__ == '__main__':
    total, broken = 0, []
    with ProcessPoolExecutor(6) as pool:
        for screen, pressed, failures in pool.map(visit, screens()):
            print(f'[clicks] {screen} {pressed}')
            total += pressed
            broken += failures
    for failure in broken:
        print('[clicks] BROKE', failure)
    print(f'[clicks] {total} presses, {len(broken)} broke a screen')
    sys.exit(1 if broken or total < least else 0)
