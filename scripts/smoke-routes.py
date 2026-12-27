import json
import os
import sys

from playwright.sync_api import sync_playwright

base = os.environ.get('APP', 'http://dashboard:8000')
# old address -> (address it lands on, destination, view under it); a destination with one view has no switch. Settings opens
# over the view it was followed from, or over Today
cases = [
    ('#today', '#today', 'Today', None),
    ('#roles', '#find', 'Find', 'Roles'),
    ('#roles?q=engineer', '#find?q=engineer', 'Find', 'Roles'),
    ('#find', '#find', 'Find', 'Roles'),
    ('#companies', '#companies', 'Find', 'Companies'),
    ('#people', '#find', 'Find', 'Roles'),
    ('#vet', '#vet', 'Find', 'Vet a company'),
    ('#prep?view=companies', '#applications', 'Applications', None),
    ('#pipeline', '#applications', 'Applications', None),
    ('#pipeline?lead=missing', '#applications?lead=missing', 'Applications', None),
    ('#applications', '#applications', 'Applications', None),
    ('#offers', '#offers', 'Applications', None),
    ('#resume', '#resume', 'Résumé', 'Résumé'),
    ('#prep', '#prep', 'Résumé', 'Stories'),
    ('#insights', '#market', 'Market', None),
    ('#market', '#market', 'Market', None),
]
settings = {'#settings': 'Profile & targets', '#settings/ai': 'AI', '#settings/preferences': 'Profile & targets'}
docked = {'Applications': 'Apps'}

failures = []
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for width, height in ((1440, 900), (390, 844)):
        page = browser.new_page(viewport={'width': width, 'height': height})
        page.goto(base + '/#today')
        page.wait_for_selector('main#content')
        role = page.evaluate("fetch('/feed').then((response) => response.json()).then((feed) => feed.jobs[0].id)")
        # a fresh load of the old address, then the same address followed from inside the app
        roles = [('#role/' + role, '#role/' + role, 'Find', None), ('#people?job=' + role, f'#role/{role}?tab=who', 'Find', None),
                 ('#prep?job=' + role, f'#role/{role}?tab=prep', 'Find', None)]
        checks = [('load', *case) for case in cases + roles] + [('link', *case) for case in cases]
        for how, old, landed, destination, view in checks:
            page.goto('about:blank')
            page.goto(base + '/' + (old if how == 'load' else '#today'))
            if how == 'link':
                page.wait_for_selector('main#content')
                page.evaluate('(old) => (location.hash = old)', old)
            page.wait_for_load_state('networkidle')
            got = {'hash': page.evaluate('location.hash'), 'title': page.title()}
            if width >= 640:
                current = page.locator('header nav [aria-current=page]').inner_text()
            else:
                current = page.locator('nav.fixed [aria-current=page]').first.inner_text()
            got['current'] = current
            got['view'] = view and page.locator('main [role=group] [aria-current=page]').first.inner_text()
            got['error'] = page.locator('main [role=alert]', has_text='hit an error').count()
            expected = destination if width >= 640 else docked.get(destination, destination)
            if landed.startswith('#role/'):
                # the role workspace is a page from 640px and a sheet on a phone
                got['role'] = page.locator('dialog[open] [aria-label=Sections]' if width < 640 else 'main [aria-label=Sections]').count()
            ok = (got['hash'] == landed and got['current'] == expected and got['view'] == view and not got['error']
                  and got['title'].endswith('· Jobbuffet') and got.get('role', 1))
            print(f"[routes] {width} {how} {old} -> {got['hash']} {got['current']}/{got['view']} {'ok' if ok else 'FAIL ' + json.dumps(got)}")
            if not ok:
                failures.append((width, how, old))
        for how in ('load', 'link'):
            for old, section in settings.items():
                under = '#today' if how == 'load' else '#find?q=engineer'
                page.goto('about:blank')
                page.goto(base + '/' + (old if how == 'load' else under))
                if how == 'link':
                    page.wait_for_selector('main#content')
                    page.evaluate('(old) => (location.hash = old)', old)
                dialog = page.locator('dialog[open][aria-label=Settings]')
                dialog.wait_for()
                got = [page.evaluate('location.hash'), dialog.locator('nav [aria-current=page]').inner_text()]
                page.keyboard.press('Escape')
                dialog.wait_for(state='detached')
                got.append(page.evaluate('location.hash'))
                ok = got == [under, section, under]
                print(f"[routes] {width} {how} {old} -> {got} {'ok' if ok else 'FAIL'}")
                if not ok:
                    failures.append((width, how, old))
        page.close()
    browser.close()
print(f'[routes] {len(failures)} failure(s)')
sys.exit(1 if failures else 0)
