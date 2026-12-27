"""Goes through setup in an empty app as a new person and then again as someone with a résumé, giving it files that can and
cannot be read, and fails when a step shows anything but the person's own answers or the file last given."""
import json
import os
import sys

from playwright.sync_api import expect, sync_playwright

base = os.environ.get('APP', 'http://dashboard:8000')
page_of = """<meta charset="utf-8"><h1>Maya Sample</h1><p>Lakeview Heights, IL | maya@example.com</p><h3>Experience</h3>
<p><b>Software Engineer, Contoso</b> <span style="float:right">May 2023 – Aug 2025</span></p>
<ul><li>Built a page that let 40 warehouse staff look up shipments without calling the front desk.</li></ul>
<h3>Skills</h3><p>Languages: Python, Java, JavaScript, SQL</p>"""
other = json.dumps(dict(basics=dict(name='Tomás Sample', label='Data Engineer', email='tomas@example.com'), work=[
    dict(name='Fabrikam', position='Data Engineer', startDate='2021-02', endDate='2025-06', highlights=['Built dbt models used by 60 analysts.'])])).encode()
expect.set_options(timeout=30_000)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page()
    page.set_content(page_of)
    first = page.pdf()
    page.set_viewport_size(dict(width=390, height=844) if 'phone' in sys.argv else dict(width=1440, height=900))
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    press = lambda name: page.get_by_role('button', name=name, exact=True).click()
    choose = lambda name: page.locator('button', has_text=name).click()
    give = lambda name, content: page.locator('input[type=file]').set_input_files(dict(name=name, mimeType='application/octet-stream', buffer=content))
    title = lambda text: expect(page.get_by_role('heading', name=text, exact=True)).to_be_visible()
    text, name, headline = page.get_by_label('Your résumé’s text'), page.locator('[id="field-name"]'), page.locator('[id="field-headline"]')

    def discard(question):
        press('Discard')
        press(question)

    def save():
        press('Save')
        if page.get_by_label('What changed').count():
            page.get_by_label('What changed').press('Enter')

    def finish():
        press('Go to Today')
        page.wait_for_url('**/#today')

    page.goto(f'{base}/#setup')
    press('Start')
    page.get_by_label('Full name').fill('Maya Sample')
    press('Continue')
    title('Work authorization')
    press('Continue')
    page.get_by_role('radio', name='Frontend').click()
    for family in ('Full-Stack', 'Mobile'):
        page.get_by_label(family).uncheck()
    page.get_by_label('Level').get_by_text('Entry', exact=True).click()
    # nothing is chosen for a new person, and a place or Remote is needed
    page.get_by_text('Choose Remote or a place to continue.').wait_for()
    press('Remote (US)')
    press('Continue')
    title('AI provider')
    press('Continue')
    title('Your résumé')

    for file, content, reason in (('big.pdf', first + b'0' * 2_000_000, 'The limit is 1.5 MB'), ('broken.pdf', b'not a pdf', 'That PDF is damaged'),
                                  ('broken.docx', b'not a zip', 'That Word file is damaged'), ('notes.txt', b'notes', 'That is a .txt file')):
        give(file, content)
        expect(page.get_by_role('alert')).to_contain_text(reason)

    give('maya.pdf', first)
    expect(text).to_contain_text('maya@example.com')
    expect(page.locator('[data-id]').first).to_be_visible()
    before = page.locator('[data-id]').all_inner_texts()
    headline.fill('Frontend Engineer')
    discard('Discard edits?')
    expect(headline).to_have_text('')
    assert page.locator('[data-id]').all_inner_texts() == before, 'Discard lost what was read from the file'
    expect(page.get_by_role('button', name='Discard')).to_have_count(0)

    press('Choose another way')
    give('tomas.json', other)
    expect(text).to_contain_text('tomas@example.com')
    expect(text).not_to_contain_text('maya@example.com')
    expect(name).to_have_text('Tomás Sample')
    page.reload()
    expect(name).to_have_text('Tomás Sample')
    expect(text).to_contain_text('tomas@example.com')
    press('Choose another way')
    choose('Fill in a form')
    expect(name).to_have_text('Maya Sample')
    expect(text).to_have_count(0)
    press('Choose another way')
    choose('Paste the text')
    page.get_by_label('Résumé text').fill('Riley Sample\n\nEXPERIENCE\nEngineer, Contoso, 2020 – 2023')
    press('Continue')
    expect(text).to_contain_text('Riley Sample')
    press('Choose another way')
    expect(page.locator('b', has_text='Upload a file')).to_be_visible()
    give('maya.pdf', first)
    expect(text).to_contain_text('maya@example.com')
    save()
    finish()

    page.goto(f'{base}/#setup')
    title('Run setup again')
    press('Start')
    expect(page.get_by_label('Full name')).to_have_value('Maya Sample')
    press('Continue')
    title('Work authorization')
    press('Continue')
    expect(page.locator('[role=radio][aria-checked=true]')).to_contain_text(['Frontend'])
    assert [page.get_by_label(family).is_checked() for family in ('Frontend Engineering', 'Full-Stack', 'Mobile')] == [True, False, False], 'other targets were chosen'
    page.get_by_role('radio', name='AI and ML').click()
    page.get_by_role('radio', name='Frontend').click()
    press('Continue')
    title('AI provider')
    assert list(page.request.get(f'{base}/resume-targets.json').json()) == ['frontend'], 'the targets were replaced'
    press('Continue')
    expect(page.locator('b', has_text='Keep v1')).to_be_visible()
    give('tomas.json', other)
    expect(name).to_have_text('Tomás Sample')
    save()
    title('You’re set')
    assert page.request.get(f'{base}/document').json()['document']['name'] == 'Tomás Sample', 'the new résumé was not saved'
    finish()

    page.goto(f'{base}/#resume')
    page.get_by_role('link', name='Upload new').click()
    give('maya.pdf', first)
    expect(name).to_have_text('Maya Sample')
    page.goto(f'{base}/#resume')
    expect(page.get_by_text('It is not saved yet')).to_be_visible()
    expect(name).to_have_text('Maya Sample')
    discard('Back to v2?')
    expect(name).to_have_text('Tomás Sample')
    assert not errors, errors
print('setup works')
