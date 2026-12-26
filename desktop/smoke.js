// Checks an installed app: node smoke.js <executable> [--voice <16 kHz mono wav>] [--sandbox off]. On a Mac it is opened as
// Finder would open it, so Gatekeeper has its say. Never run it on a computer you use: it works on the app's real data.
const { execFileSync, spawn } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { parseArgs } = require('node:util')
const { chromium } = require('playwright-core')
const forms = require('./smoke-forms')

const { values, positionals } = parseArgs({ allowPositionals: true, options: { voice: { type: 'string' }, sandbox: { type: 'string' } } })
const executable = path.resolve(positionals[0])
const windows = process.platform === 'win32'
const mac = process.platform === 'darwin'
const folder = mac ? path.resolve(executable, '../../..') : path.dirname(executable)
const profile = windows ? process.env.LOCALAPPDATA : path.join(os.homedir(), mac ? 'Library/Application Support' : '.config')
const database = path.join(profile, 'Jobbuffet', 'data', 'jobbasaur.db')
const shots = path.join(__dirname, 'dist', 'smoke')
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
const report = (...line) => console.log('[smoke]', ...line)

async function until(what, check, seconds = 60) {
  for (const deadline = Date.now() + seconds * 1000; Date.now() < deadline; await wait(100)) {
    const found = await Promise.resolve(check()).catch(() => null)
    if (found) return found
  }
  throw Error(`${what} did not happen in ${seconds} seconds`)
}

// every process started from the app's folder: the shell, its helpers, the server and the server's children
function processes() {
  const listed = windows
    ? execFileSync('powershell', ['-NoProfile', '-Command', 'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ExecutablePath)" }'])
    : execFileSync('ps', ['-axww', '-o', 'pid=,command='])
  return listed
    .toString()
    .split('\n')
    .filter((line) => line.replace(/^\s*\d+\s+/, '').startsWith(folder))
}

const gone = (what) =>
  until(what, () => !processes().length, 20).catch((error) => {
    throw Error(`${error.message}; left behind:\n${processes().join('\n')}`)
  })

const own = (page) => page.waitForURL(/^http:\/\/127\.0\.0\.1:/, { timeout: 120_000 })
const shared = (page) => page.waitForURL('http://localhost:8741/**', { timeout: 60_000 })
const running = () => fetch('http://127.0.0.1:8741/health').then((response) => response.ok, () => false)

// a second Jobbuffet where Docker's would be, from the build's server folder, with data of its own
async function another() {
  const files = path.join(__dirname, 'dist', 'server')
  const python = path.join(files, 'python', windows ? 'python.exe' : 'bin/python3.12')
  const child = spawn(python, ['-E', '-s', '-B', '-X', 'utf8', path.join(files, 'backend', 'server.py')], {
    cwd: fs.mkdtempSync(path.join(os.tmpdir(), 'jobbuffet-')),
    env: { ...process.env, DESKTOP: '1', PORT: '8741', ALLOWED_HOSTS: 'localhost:8741,127.0.0.1:8741', WEB_ROOT: path.join(files, 'web') },
    stdio: ['pipe', 'ignore', 'ignore'],
  })
  await until('another Jobbuffet', running)
  return child
}

function quit(pid) {
  if (windows) execFileSync('taskkill', ['/PID', String(pid)])
  else process.kill(pid, 'SIGTERM')
}

async function launch(ready = own) {
  const began = Date.now()
  const flags = ['--remote-debugging-port=9333', '--use-fake-device-for-media-stream', ...forms.flags, ...(values.sandbox === 'off' ? ['--no-sandbox'] : [])]
  const app = mac ? spawn('open', ['-n', '-a', folder, '--args', ...flags], { stdio: 'inherit' }) : spawn(executable, flags, { stdio: 'inherit' })
  const browser = await until('the window', () => chromium.connectOverCDP('http://127.0.0.1:9333'))
  const page = await until('a page', () => browser.contexts()[0].pages()[0])
  report('window shown after', Date.now() - began, 'ms')
  await ready(page)
  await page.getByRole('link', { name: 'Jobbuffet' }).waitFor()
  report('page ready after', Date.now() - began, 'ms')
  const pid = mac ? Number.parseInt(processes().find((line) => line.includes(`${executable} --`))) : app.pid
  return { pid, page, browser, origin: new URL(page.url()).origin }
}

async function main() {
  if (await running()) throw Error('a Jobbuffet already runs at localhost:8741')
  fs.mkdirSync(shots, { recursive: true })
  const { pid, page, browser, origin } = await launch()
  const get = (url) => fetch(origin + url).then((response) => response.json())
  const post = (url, item, type = 'application/json') =>
    fetch(origin + url, { method: 'POST', headers: { Origin: origin, 'Content-Type': type }, body: type === 'application/json' ? JSON.stringify(item) : item }).then((response) => response.json())

  const health = await get('/health')
  if (!health.ok || !(await get('/setup')).needed) throw Error('/health or /setup is wrong')
  if ((await fetch(origin.replace('127.0.0.1', 'localhost') + '/health').catch(() => ({ status: 404 }))).status !== 404) throw Error('a foreign Host was answered')
  report('health', JSON.stringify(health), 'codex', (await get('/settings')).providers.find((provider) => provider.name === 'codex').status)
  const migrations = fs.readdirSync(folder, { recursive: true }).filter((name) => /migrations.*\.sql$/.test(name))
  if (!migrations.length || fs.readFileSync(database).subarray(0, 15).toString() !== 'SQLite format 3') throw Error('no migrations or no database')
  report('database created', fs.statSync(database).size, 'bytes, from', migrations.length, 'migration')
  await page.screenshot({ path: path.join(shots, 'setup.png') })

  // first, because a request waits behind the microphone's prompt where nobody answers it
  report('camera:', await page.evaluate(() => navigator.mediaDevices.getUserMedia({ video: true }).then(() => 'allowed', (error) => error.name)))
  const microphone = page.evaluate(() => navigator.mediaDevices.getUserMedia({ audio: true }).then((stream) => stream.getAudioTracks()[0].label, (error) => error.name))
  report('microphone:', await Promise.race([microphone, wait(20_000).then(() => 'no answer in 20 s (the system is asking)')]))
  if (await page.evaluate(() => window.open('https://example.com/')?.location.href)) throw Error('an outside link opened in the app')

  const second = spawn(executable, values.sandbox === 'off' ? ['--no-sandbox'] : [], { stdio: 'inherit' })
  await until('the second instance leaving', () => second.exitCode !== null, 20)
  report('a second instance left at once')

  if (values.voice) {
    await post('/voice/settings', { model: 'whisper-base-en' })
    await post('/voice/download', {})
    await until('the speech model', async () => (await get('/voice/status')).state === 'ready', 300)
    const heard = await post('/voice/transcribe', fs.readFileSync(values.voice), 'audio/wav')
    report('transcribed', JSON.stringify(heard))
    if (!/remote/i.test(heard.text)) throw Error('the recording was not transcribed')
  }

  await page.getByRole('button', { name: 'Try with demo data' }).click()
  const switched = Date.now()
  await until('the demo', async () => (await get('/setup')).demo.on)
  const today = await get('/today')
  await page.getByText('Jobbuffet demo').waitFor()
  await page.getByText(today.jobs[0].company).first().waitFor()
  report('demo on after', Date.now() - switched, 'ms with', today.jobs.length, 'roles today')
  await page.screenshot({ path: path.join(shots, 'demo.png') })
  await page.getByRole('button', { name: 'Leave the demo' }).click()
  await until('leaving the demo', async () => !(await get('/setup')).demo.on)
  await page.getByRole('button', { name: 'Try with demo data' }).waitFor()
  report('demo left')

  const press = (name) => page.getByRole('button', { name }).click()
  const step = (name) => page.getByRole('heading', { name }).waitFor()
  await press('Start')
  await page.getByLabel('Full name').fill('Sam Example')
  for (const name of ['Work authorization', 'The roles you want', 'AI provider', 'Your résumé']) {
    await press('Continue')
    await step(name)
    if (name === 'The roles you want') await press('Entry')
  }
  await press('Skip for now')
  await step('Your LinkedIn network')
  await press('Skip')
  await press('Go to Today')
  await until('the wizard ending', async () => !(await get('/setup')).needed && (await get('/profile')).profile.name === 'Sam Example')
  await page.screenshot({ path: path.join(shots, 'wizard.png') })
  report('wizard finished')

  await forms.check({ page, browser, origin, get, post, until, report, shots, data: path.dirname(database) })

  const asked = Date.now()
  quit(pid)
  await gone('a clean quit')
  report('quit in', Date.now() - asked, 'ms, no process left')

  const again = await launch()
  if (again.origin !== origin) throw Error('the address changed')
  if ((await get('/profile')).profile.name !== 'Sam Example') throw Error('the profile was not kept')
  process.kill(again.pid, 'SIGKILL')
  await gone('the server stopping after the app was killed')
  report('killed the app, and its server stopped by itself')

  const other = await another()
  // one too busy to answer for a while is still found, not passed over for an empty Jobbuffet
  if (!windows) {
    other.kill('SIGSTOP')
    setTimeout(() => other.kill('SIGCONT'), 8000)
  }
  const joined = await launch(async (page) => {
    await page.getByRole('link', { name: 'The one running at localhost:8741' }).waitFor({ timeout: 60_000 })
    await page.screenshot({ path: path.join(shots, 'which.png') })
    await page.getByRole('link', { name: 'The one running at localhost:8741' }).click({ noWaitAfter: true })
    await shared(page)
  })
  await joined.page.getByRole('button', { name: 'Try with demo data' }).waitFor()
  if (processes().some((line) => line.includes('server.py'))) throw Error('the app started a server beside the running one')
  quit(joined.pid)
  await gone('quitting beside another Jobbuffet')
  if (!(await running())) throw Error('quitting stopped the other Jobbuffet')
  report('asked once, joined the running Jobbuffet and left it running')
  const rejoined = await launch(shared)
  other.kill('SIGKILL')
  await until('the notice that it stopped', () => rejoined.page.evaluate(() => getComputedStyle(document.body, '::after').content.includes('stopped')), 30)
  const back = await another()
  await until('the notice going', () => rejoined.page.evaluate(() => !getComputedStyle(document.body, '::after').content.includes('stopped')), 30)
  quit(rejoined.pid)
  await gone('quitting after it came back')
  back.kill('SIGKILL')
  // the next check starts without a choice
  fs.rmSync(path.join(profile, 'Jobbuffet', 'choice.json'))
  report('joined it again without asking, and it was missed and found again')
}

main().then(
  () => process.exit(0),
  (error) => {
    console.error('[smoke] failed:', error)
    process.exit(1)
  },
)
