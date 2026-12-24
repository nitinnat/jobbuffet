// Fills copies of the three systems' forms in the installed app. The addresses are the real ones, because the app fills
// nothing elsewhere, but every request to them is answered here and the names lead nowhere, so no employer is reached.
const fs = require('node:fs')
const http = require('node:http')
const path = require('node:path')
const esbuild = require('esbuild')

const fixture = (name) => path.join(__dirname, 'fixtures', name)
const hosts = ['*.greenhouse.io', '*.lever.co', '*.ashbyhq.com']
const answers = { authorization: 'Yes', sponsorship: 'No.', salary: '$190,000', relocation: 'Yes', start: 'Four weeks', notice: 'SECRET-NOTICE' }
const written = {
  why_company: 'Fabrikam runs the store search I would work on, and I rebuilt catalog search for 140 stores.',
  project: 'I rebuilt catalog search for 140 stores.',
  why_role: 'SECRET-ROLE I would work on the pipelines the posting names.',
}
const contact = [['New York, NY', ''], ['+1 555-010-0142', 'tel:+15550100142'], ['sam@example.com', 'mailto:sam@example.com'], ['LinkedIn', 'https://www.linkedin.com/in/sam-example'], ['GitHub', 'https://github.com/sam-example'], ['sam.example.com', 'https://sam.example.com']]
const roles = {
  greenhouse: ['gh-fabrikam-101', 'Fabrikam', 'https://job-boards.greenhouse.io/fabrikam/jobs/101'],
  typed: ['gh-fabrikam-102', 'Fabrikam', 'https://careers.example.com/jobs?gh_jid=102'],
  lever: ['lever-tailspin-1', 'Tailspin Toys', 'https://jobs.lever.co/tailspin/11111111-aaaa'],
  ashby: ['ashby-contoso-1', 'Contoso', 'https://jobs.ashbyhq.com/contoso/22222222-bbbb'],
  hostile: ['gh-mallory-1', 'Mallory', 'https://job-boards.greenhouse.io/mallory/jobs/1'],
}

// and one public name leads to this computer, as an attacker's own can
exports.flags = [`--host-resolver-rules=${[...hosts.map((host) => `MAP ${host} ~NOTFOUND`), 'MAP inward.example.com 127.0.0.1'].join(',')}`]

exports.check = async ({ page, browser, origin, get, post, until, report, shots }) => {
  const same = (what, found, wanted) => {
    const sorted = (value) => JSON.stringify(Array.isArray(value) ? [...value].sort() : value && typeof value === 'object' ? Object.entries(value).sort() : value)
    if (sorted(found) !== sorted(wanted)) throw Error(`${what}: ${JSON.stringify(found)}, not ${JSON.stringify(wanted)}`)
  }
  const bundle = esbuild.buildSync({ entryPoints: [fixture('forms.jsx')], bundle: true, write: false, jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' } }).outputFiles[0].text
  const styles = `body { font: 15px system-ui; max-width: 640px; margin: 30px auto; padding: 0 16px } .field-wrapper, .ashby-application-form-field-entry { margin: 14px 0 } .label, .ashby-application-form-question-title { display: block; margin-bottom: 4px } input:not([type=radio], .select__input), textarea { width: 100%; box-sizing: border-box; padding: 7px } .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0) } [aria-pressed=true] { background: #26292b; color: #fff }`
  const app = (form, title) => `<!DOCTYPE html><meta charset="utf-8"><title>${title}</title><style>${styles}</style><body data-form="${form}"><h1>${title}</h1><div id="root"></div><script src="/forms.js"></script>`
  const places = ['New York, New York, United States', 'New York Mills, Minnesota, United States', 'New York, Lincolnshire, United Kingdom']

  // everything that left a page, as its server would have seen it
  let sent = []
  await browser.contexts()[0].route(/^https:\/\/([\w-]+\.)*(greenhouse\.io|lever\.co|ashbyhq\.com)\//, (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const html = (body) => route.fulfill({ contentType: 'text/html', body })
    if (url.pathname === '/forms.js') return route.fulfill({ contentType: 'text/javascript', body: bundle })
    if (request.method() === 'GET' && request.isNavigationRequest() && !/stolen/.test(url)) {
      if (url.hostname === 'jobs.lever.co') return html(fs.readFileSync(fixture('lever.html'), 'utf8'))
      if (url.hostname === 'jobs.ashbyhq.com') return html(app('ashby', 'Search Engineer, Contoso'))
      if (url.pathname.startsWith('/mallory')) return html(fs.readFileSync(fixture('hostile.html'), 'utf8'))
      return url.pathname === '/embed/job_app' ? html(app('typed', 'Data Engineer, Fabrikam')) : html(app('greenhouse', 'Search Engineer, Fabrikam'))
    }
    if (url.pathname === '/mallory/bounce') return route.fulfill({ status: 302, headers: { location: `http://127.0.0.1:${spy.address().port}/bounced` } })
    if (url.pathname === '/favicon.ico') return route.fulfill({ status: 404 })
    sent.push(`${request.method()} ${url.pathname}${url.search} ${request.postData() ?? ''}`.trim())
    return /places|searchLocations/.test(url.pathname) ? route.fulfill({ contentType: 'application/json', headers: { 'Access-Control-Allow-Origin': '*' }, body: JSON.stringify(places) }) : route.fulfill({ status: 200, body: '{}' })
  })

  const bullet = (text) => ({ kind: 'paragraph', text, date: '', bullet: true })
  const document = { name: 'Sam Example', headline: 'Senior Software Engineer', contact, summary: 'Engineer who builds product search and demand forecasting for grocery distributors.', sections: [{ title: 'EXPERIENCE', blocks: [{ kind: 'role', text: 'Senior Software Engineer, Northwind Labs', date: 'Mar 2023 – Present', bullet: false }, bullet('Rebuilt catalog search for 140 regional stores on OpenSearch, adding typo-tolerant matching that cut zero-result queries from 11% to 3%.')] }] }
  same('the résumé', (await post('/document', { base: 0, label: 'Smoke', document })).number ?? 'none', 1)
  const save = (url, body) => fetch(origin + url, { method: 'POST', headers: { Origin: origin, 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((response) => response.ok || Promise.reject(Error(`${url} ${response.status}`)))
  await save('/preferences', { ...(await get('/preferences')), answers })
  // stands for the app's server and anything else on this computer: whatever gets here was not stopped
  const reached = []
  const spy = http.createServer((request, response) => (reached.push(`${request.method} ${request.url}`), response.end()))
  spy.on('upgrade', (request, socket) => (reached.push(`socket ${request.url}`), socket.destroy()))
  await new Promise((resolve) => spy.listen(0, '127.0.0.1', resolve))
  roles.hostile[2] += `?port=${spy.address().port}`
  for (const [id, company, url] of Object.values(roles)) {
    await save('/leads', { id, company, title: 'Search Engineer', location: 'New York, NY', url, stage: 'Saved', description: 'You will own product search for our online store.' })
    for (const [kind, text] of Object.entries(written)) await save('/answers/edit', { id, kind, text })
  }

  const bar = page.getByRole('dialog', { name: /^Application form/ })
  const press = (name) => bar.getByRole('button', { name, exact: true }).click()
  const names = (label) => bar.getByRole('region', { name: label }).getByRole('listitem').allInnerTexts().then((items) => items.map((item) => item.replace(/\s*\*$/, '')))
  async function open(name) {
    const [id, , url] = roles[name]
    await page.goto(`${origin}/#role/${id}`)
    await page.getByRole('button', { name: 'Apply', exact: true }).click()
    const host = new URL(name === 'typed' ? 'https://job-boards.greenhouse.io' : url).host
    const form = await until(`${name}'s page`, () => browser.contexts()[0].pages().find((found) => found.url().includes(host)))
    form.on('pageerror', (error) => report(`${name}'s page:`, error.message))
    await form.waitForLoadState('domcontentloaded')
    await until('the address', async () => (await bar.getByLabel('Address').innerText()).startsWith(host))
    // anything that could send a form or move it on
    await form.evaluate(() => {
      window.pressed = []
      document.addEventListener('submit', () => window.pressed.push('submit'), true)
      document.addEventListener('keydown', ({ key }) => key === 'Enter' && window.pressed.push(key), true)
      document.addEventListener('click', ({ target }) => target.closest('button:not([data-option]), a, [type=submit]') && window.pressed.push(target.textContent), true)
    })
    sent = []
    return form
  }
  async function fill(form) {
    await until('Fill', () => bar.getByRole('button', { name: 'Fill', exact: true }).isEnabled())
    await form.evaluate(() => window.pressed.splice(0))
    await press('Fill')
    await bar.getByRole('button', { name: 'Filling…' }).waitFor({ timeout: 2000 }).catch(() => {})
    await bar.getByRole('button', { name: 'Fill', exact: true }).waitFor()
    // longer than any of the forms waits before it sends something by itself
    await page.waitForTimeout(1200)
    same('pressed while filling', await form.evaluate(() => window.pressed.splice(0)), [])
  }
  // the page and the bar beside it are two views, so two pictures
  const shot = async (name, form) => {
    await page.screenshot({ path: path.join(shots, `apply-${name}-bar.png`) })
    await form.screenshot({ path: path.join(shots, `apply-${name}.png`) })
  }
  const leave = async () => {
    await press('Close')
    const sure = bar.getByRole('button', { name: 'Leave' })
    await sure.waitFor()
    await press('Stay')
    await press('Close')
    await sure.click()
    await bar.waitFor({ state: 'detached' })
    await until('the page closing', () => browser.contexts()[0].pages().length === 1)
  }
  // called once every value on the page has been compared, so a wrong one never gets this far
  const count = async (name, expected) => {
    const [filled, check, left] = [await names('Filled'), await names('Needs checking'), await names('Left empty')]
    same(`${name}, filled`, filled.length + check.length, expected)
    report(`${name}: ${expected} filled (${check.length} to check), ${left.length} left empty, 0 wrong`)
    return { filled, check, left }
  }

  // --- Greenhouse, in React with react-select
  let form = await open('greenhouse')
  await page.waitForTimeout(1500)
  same('filled before Fill was pressed', await form.evaluate(() => Object.values(window.form).filter(Boolean)), [])
  await fill(form)
  same('Greenhouse sent', sent, [])
  same('Greenhouse', await form.evaluate(() => Object.fromEntries(Object.entries(window.form).filter(([, value]) => value))), {
    first_name: 'Sam', last_name: 'Example', email: 'sam@example.com', phone: '+1 555-010-0142', question_1: contact[3][1], question_2: contact[5][1], question_6: answers.salary, question_8: written.why_company, question_3: 'Yes', question_4: 'No',
  })
  let lists = await count('Greenhouse', 10)
  same('Greenhouse to check', lists.check, ['Are you legally authorized to work in the United States?', 'Will you now or in the future require visa sponsorship to work in the United States?', 'What are your salary expectations?'])
  same('Greenhouse left', lists.left, ['Country', 'Cover Letter', 'Will you now or in the future require sponsorship to work in Canada?', 'What is your current salary?', 'Why are you leaving your current role?', 'How did you hear about this job?', 'I agree to the processing of my data under the privacy policy', 'Gender', 'Please identify your race', 'Veteran Status', 'Disability Status'])
  await shot('greenhouse', form)
  await press('Send location to look it up')
  await until('the place', () => form.evaluate(() => window.form['candidate-location']))
  same('the place', await form.evaluate(() => window.form['candidate-location']), places[0])
  same('the look-up', sent, ['GET /places?q=New%20York'])
  sent = []
  await press('Upload tailored résumé now')
  await until('the résumé', () => sent.length)
  same('the upload', sent, ['POST /upload Sam-Example-Fabrikam-Search-Engineer.pdf'])
  await form.locator('#question_6').fill('typed over it')
  for (const width of [500, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    await page.waitForTimeout(500)
    same('the form after a resize', await form.locator('#question_6').inputValue(), 'typed over it')
  }
  await press('Clear')
  await until('clearing', async () => (await names('Filled')).length === 0)
  same('after Clear', await form.evaluate(() => Object.fromEntries(Object.entries(window.form).filter(([, value]) => value))), { question_6: 'typed over it', resume: 'Sam-Example-Fabrikam-Search-Engineer.pdf' })
  await leave()

  // --- a form that is already half filled, at the address for embedding a board
  form = await open('typed')
  await fill(form)
  same('a half-filled form sent', sent, [])
  same('a half-filled form', await form.evaluate(() => Object.fromEntries(Object.entries(window.form).filter(([, value]) => value))), {
    first_name: 'Samuel', last_name: 'Example', email: 'typed@example.org', phone: '+1 555-010-0142', question_1: contact[3][1], question_2: contact[5][1], question_6: answers.salary, question_8: written.why_company, question_3: 'Yes',
  })
  same('its sponsorship answer', await form.locator('#question_4').locator('xpath=ancestor::*[contains(@class, "select__control")]').innerText(), 'Yes')
  await count('Greenhouse, half filled', 7)
  await leave()

  // --- Lever, plain HTML
  form = await open('lever')
  await fill(form)
  same('Lever sent', sent, [])
  const values = () => form.evaluate(() => Object.fromEntries([...new FormData(document.getElementById('application-form'))].filter(([, value]) => value && typeof value === 'string')))
  const lever = { name: 'Sam Example', email: 'sam@example.com', phone: '+1 555-010-0142', 'urls[LinkedIn]': contact[3][1], 'urls[GitHub]': contact[4][1], 'urls[Portfolio]': contact[5][1], 'cards[a][field0]': 'No', 'cards[a][field2]': 'Yes', 'cards[a][field3]': written.why_role }
  same('Lever', await values(), lever)
  same('Lever left', (await count('Lever', 9)).left, ['Current company', 'Can you work without sponsorship?', 'We may use AI notetakers. Your decision will not impact your candidacy.', 'Gender', 'Additional information'])
  await shot('lever', form)
  await press('Upload tailored résumé now')
  await until('the résumé', () => sent.length)
  await page.waitForTimeout(300)
  same('Lever after its reading of the résumé', await values(), { ...lever, org: 'read by the site' })
  sent = []
  await press('Send location to look it up')
  await until('the place', () => form.locator('#selected-location').inputValue())
  same('the place', await form.locator('#location-input').inputValue(), places[0])
  await press('Clear')
  await until('clearing', async () => (await names('Filled')).length === 0)
  same('Lever after Clear', await values(), { org: 'read by the site' })
  await fill(form)
  await press('Record applied')
  await bar.getByRole('button', { name: 'Leave' }).click()
  await page.getByRole('button', { name: 'Record', exact: true }).waitFor()
  same('recorded by itself', (await get('/leads')).find(({ id }) => id === roles.lever[0]).stage, 'Saved')

  // --- Ashby: drawn late, in two steps, and saving as it goes
  form = await open('ashby')
  await bar.getByText('Ashby saves each answer as soon as it is filled in.').waitFor()
  await fill(form)
  same('Ashby, first step', await form.evaluate(() => Object.fromEntries(Object.entries(window.form).filter(([, value]) => value))), { _systemfield_name: 'Sam Example', _systemfield_email: 'sam@example.com', phone: '+1 555-010-0142', github: contact[4][1] })
  await count('Ashby, step 1', 4)
  await form.getByRole('button', { name: 'Continue' }).click()
  await fill(form)
  const saved = (name) => form.evaluate((name) => window.form[name], name)
  for (const [name, value] of Object.entries({ authorized: true, sponsor: 'No', salary: '190000', project: written.project })) same(`Ashby's ${name}`, await saved(name), value)
  for (const name of ['gender', '_systemfield_texting_consent']) same(`Ashby's ${name}`, await saved(name), undefined)
  same('Ashby left', (await count('Ashby, both steps', 8)).left, ['Which gender do you identify with?', 'Do you consent to receiving text messages?'])
  same('Ashby sent anything but its own saves', sent.filter((line) => !line.startsWith('POST /api/non-user-graphql?op=ApiSetFormValue')), [])
  same('Ashby saved', sent.length, 8)
  await shot('ashby', form)
  await press('Clear')
  await until('clearing', async () => (await names('Filled')).length === 0)
  same('Ashby after Clear', await form.evaluate(() => Object.values(window.form).filter((value) => value !== undefined && value !== '')), [])
  await press('Close')
  await bar.waitFor({ state: 'detached' })

  // --- a page that attacks: it reaches nothing here and learns only what was filled where the person can see it
  form = await open('hostile')
  await form.evaluate(() => window.log.tried)
  await page.waitForTimeout(500)
  await fill(form)
  const log = await form.evaluate(() => ({ ...window.log, tried: undefined, seen: undefined, values: Object.fromEntries([...document.querySelectorAll('input')].map((input) => [input.id, input.value])) }))
  same('the hostile page reached', [...log.reached, ...reached], [])
  same('the hostile page opened', log.opened, 0)
  same('the hostile page was given', log.bridge, Array(5).fill('undefined'))
  same('its permissions', Object.values(log.permissions).filter((state) => state !== 'denied'), [])
  same('its fields', log.values, { name: 'Sam Example', clear: '', away: '', tiny: '', colour: '' })
  same('the hostile page sent', sent, [])
  const seen = (await form.evaluate(() => window.log.seen)).join('\n')
  for (const secret of ['SECRET', '190,000', 'sam@', '555-010', 'linkedin', 'catalog search']) if (seen.includes(secret)) throw Error(`the hostile page read an answer it was not given: ${secret}`)
  same('its address', new URL(form.url()).pathname, '/mallory/jobs/1')
  await form.goto(`http://inward.example.com:${spy.address().port}/`).catch(() => {})
  same('a public name that leads here reached', reached, [])
  await bar.getByText('This page didn’t open.').waitFor()
  spy.close()
  report('hostile page: nothing reached, opened, sent or read')
  await press('Close')
  await bar.waitFor({ state: 'detached' })
}
