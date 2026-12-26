const { app, BrowserWindow, Menu, dialog, net: web, session, shell, systemPreferences } = require('electron')
const { execFile, spawn } = require('node:child_process')
const dns = require('node:dns')
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')
const { DatabaseSync } = require('node:sqlite')
const browser = require('./browser')

const mac = process.platform === 'darwin'
const windows = process.platform === 'win32'
// the exit codes in backend/desktop.py: start again in the demo, or on the user's own data
const restarts = { 85: 'try', 86: '' }
const html = (body) => `data:text/html;charset=utf-8,${encodeURIComponent(`<!doctype html><html lang="en"><title>Jobbuffet</title><style>
body{display:grid;place-content:center;gap:12px;box-sizing:border-box;height:100vh;margin:0;padding:24px;font:15px system-ui;color:#586168;background:#f1f1ee;text-align:center}
h1{margin:0;text-wrap:balance;font-size:20px;color:#26292b}p{margin:0}form{display:grid;gap:12px}nav{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:8px}
a,button{border:0;border-radius:99px;padding:9px 18px;font:inherit;color:#26292b;background:#e1e8ec;text-decoration:none;cursor:pointer}
.main{color:#fff;background:#323435}input{width:6em;margin-left:8px;padding:7px 10px;border:1px solid #586168;border-radius:8px;font:inherit}</style>${body}`)}`

// Local, not Roaming: the data can include a 670 MB speech model
if (windows) app.setPath('userData', path.join(process.env.LOCALAPPDATA, 'Jobbuffet'))
const home = app.getPath('userData')
const data = path.join(home, 'data')
const portFile = path.join(home, 'port')
const choiceFile = path.join(home, 'choice.json')
const logFile = path.join(app.getPath('logs'), 'server.log')
const files = path.join(process.resourcesPath, 'server')
const python = path.join(files, 'python', windows ? 'python.exe' : 'bin/python3.12')

let window
let server
let origin
let quitting = false
let crashes = 0
// how long a server may take to answer before it counts as gone
const patience = 45_000
// the port of a server this app did not start, most often Docker's, or null while it uses its own data
let shared = null
// changes when the window is pointed at another server, which ends whatever was still waiting for the last one
let turn = 0
// the app's own page in the window, or null when the server's page is there
let screen = 'loading'
// when the server behind the page started, or null until the first look after a load
let serving = null
let reloading = false
let stopping = null
// answers show(): whether its screen came
let leave = null
// the port is remembered while the app's own data is in use, so the menu can offer it
const choice = { port: 8741, ...(fs.existsSync(choiceFile) && JSON.parse(fs.readFileSync(choiceFile, 'utf8'))) }

// the page keeps the address the browser uses, and it can only lead to this computer's 127.0.0.1, where Docker publishes
app.commandLine.appendSwitch('host-resolver-rules', [app.commandLine.getSwitchValue('host-resolver-rules'), 'MAP localhost 127.0.0.1'].filter(Boolean).join(','))
dns.setDefaultResultOrder('ipv4first')

// an app opened from Finder or a Linux menu gets a bare PATH, so Codex is looked for where the user's own terminal would find it
const searchPath = new Promise((resolve) => {
  if (windows) return resolve(process.env.PATH)
  execFile(process.env.SHELL || '/bin/sh', ['-ilc', 'printf "<path>%s</path>" "$PATH"'], { timeout: 3000 }, (error, output) =>
    resolve(/<path>(.+)<\/path>/s.exec(output)?.[1] ?? `${process.env.PATH}:/opt/homebrew/bin:/usr/local/bin`),
  ).stdin.end()
})

const listen = (port) =>
  new Promise((resolve) => {
    const probe = net.createServer().once('error', () => resolve(null))
    probe.listen({ port, host: '127.0.0.1', exclusive: true }, () => {
      const { port } = probe.address()
      probe.close(() => resolve(port))
    })
  })

// a free port, the same one as last time when it can be: the page's saved settings and the Capture bookmark belong to its address
async function choosePort() {
  const last = fs.existsSync(portFile) ? Number(fs.readFileSync(portFile, 'utf8')) : 0
  const port = (last && (await listen(last))) || (await listen(0))
  fs.writeFileSync(portFile, String(port))
  return port
}

async function ready(child) {
  for (const deadline = Date.now() + 120_000; Date.now() < deadline; await new Promise((resolve) => setTimeout(resolve, 100))) {
    if (child.exitCode !== null || child.signalCode) return false
    if (await fetch(`${origin}/health`).then((response) => response.ok, () => false)) return true
  }
  child.kill('SIGKILL')
  return false
}

async function start(demo) {
  const mine = turn
  const PATH = await searchPath
  await stopping
  const port = await choosePort()
  if (mine !== turn || quitting) return
  const moved = origin !== `http://127.0.0.1:${port}`
  origin = `http://127.0.0.1:${port}`
  const log = fs.openSync(logFile, 'a')
  // -E and -s keep the user's own Python settings and packages out; -B writes nothing into the app's folder
  const child = spawn(python, ['-E', '-s', '-B', '-u', '-X', 'utf8', path.join(files, 'backend', 'server.py')], {
    cwd: data,
    env: { ...process.env, PATH, DESKTOP: '1', DEMO: demo ?? '', PORT: String(port), ALLOWED_HOSTS: `127.0.0.1:${port}`, WEB_ROOT: path.join(files, 'web') },
    stdio: ['pipe', log, log],
    windowsHide: true,
  })
  fs.closeSync(log)
  server = child
  child.once('error', fail)
  child.once('exit', (code) => {
    if (quitting || server !== child) return
    if (code in restarts) return start(restarts[code])
    crashes += 1
    crashes > 3 ? fail() : start()
  })
  if (!(await ready(child)) || quitting || mine !== turn) return
  setTimeout(() => (crashes = 0), 60_000)
  // the page reloads itself after a demo restart
  if (moved || demo === undefined) load()
}

function fail() {
  dialog.showErrorBox('Jobbuffet could not start', `Its log may say why:\n${logFile}`)
  app.quit()
}

const unsaved = () =>
  dialog.showMessageBoxSync(window, { message: 'Leave without saving?', detail: applying.saves() ? `${applying.saves()} already has what is in the form.` : 'Your changes will be lost.', buttons: ['Leave', 'Stay'], cancelId: 1 }) === 0
const applying = browser({ window: () => window, origin: () => origin, unsaved })

// closing stdin asks the server to finish what it is writing and stop
function stop() {
  const child = server
  server = undefined
  if (!child?.pid || child.exitCode !== null || child.signalCode) return
  stopping = new Promise((resolve) => child.once('exit', resolve)).then(() => (stopping = null))
  child.stdin.end()
  setTimeout(() => child.kill('SIGKILL'), 10_000)
}

const remember = (use, port = choice.port) => fs.writeFileSync(choiceFile, JSON.stringify(Object.assign(choice, { use, port })))

// what /health says when it is Jobbuffet that listens on the port, null for anything else, and undefined while it takes its
// time: one in the middle of a scan can need several seconds
async function health(port) {
  const signal = AbortSignal.timeout(4000)
  const answer = await web.fetch(`http://localhost:${port}/health`, { redirect: 'error', cache: 'no-store', signal }).then((response) => response.json()).catch(() => null)
  if (!answer && signal.aborted) return undefined
  return answer?.ok === true && /^[0-9a-f]{12}$/.test(answer.code) && Date.parse(answer.started) && typeof answer.llm?.ready === 'boolean' ? answer : null
}

// the same, patient with a slow one
async function known(port) {
  for (const deadline = Date.now() + patience; ; ) {
    const found = await health(port)
    if (found !== undefined || Date.now() > deadline) return found
  }
}

// whether the app's own data holds anything of the user's; a first start alone leaves an empty database
function begun() {
  const file = path.join(data, 'jobbasaur.db')
  if (!fs.existsSync(file)) return fs.readdirSync(data).length > 0
  try {
    const database = new DatabaseSync(file, { readOnly: true })
    const asked = ["documents WHERE name NOT IN ('feed', 'timezone')", 'resume_versions', 'leads', 'decisions', 'connections'].map((from) => `EXISTS (SELECT 1 FROM ${from})`)
    const { found } = database.prepare(`SELECT ${asked.join(' OR ')} AS found`).get()
    database.close()
    return found === 1 || fs.existsSync(path.join(data, 'llm-settings.json'))
  } catch {
    return true
  }
}

const button = (action, label, main) => `<a ${main ? 'class="main" ' : ''}href="jobbuffet:${action}">${label}</a>`
const screens = {
  loading: () => '<p>Starting Jobbuffet…</p>',
  connecting: () => '<p>Connecting to Jobbuffet…</p>',
  missing: () => `<h1>Jobbuffet isn’t running at localhost:${shared}</h1><p>If it runs in Docker, start Docker.</p><nav>${button('shared', 'Try again', true)}${button('own', 'Use this app’s own data')}</nav>`,
  which: () => `<h1>Which Jobbuffet do you want to use?</h1><p>The other one keeps its data.</p><nav>${button('shared', `The one running at localhost:${choice.port}`, true)}${button('own', 'This app’s own data')}</nav>`,
  port: () => `<form action="jobbuffet:port"><h1>Open a running Jobbuffet</h1><label>Port on this computer<input name="port" type="number" min="1" max="65535" required autofocus value="${choice.port}"></label><nav><button class="main">Open</button>${button('back', 'Cancel')}</nav></form>`,
}

// Electron can crash when one load replaces another, so each waits for the last to end
async function idle() {
  while (!window.isDestroyed() && window.webContents.isLoadingMainFrame()) await new Promise((resolve) => setTimeout(resolve, 50))
  return !window.isDestroyed()
}

async function load() {
  if (!(await idle())) return
  // a load that fails is answered by did-fail-load
  await window.loadURL(origin).catch(() => {})
}

// false when the user stays on the page because of unsaved changes
async function show(name) {
  // leaving the page closes the application form that is open over it
  if (applying.open() && !unsaved()) {
    menu()
    return false
  }
  screen = name
  reloading = false
  window.loadURL(`${html(screens[name]())}#${name}`).catch(() => {})
  return new Promise((resolve) => (leave = resolve))
}

async function useOwn() {
  if (server) return screen === 'port' ? load() : menu()
  if (!(await show('loading'))) return
  turn += 1
  shared = null
  remember('own')
  start()
}

// opens the Jobbuffet on this port once it answers, and follows it when it stops, restarts or comes back
async function join(port) {
  if (port === shared && !screen) return menu()
  if (!(await show('connecting'))) return
  const mine = (turn += 1)
  shared = port
  origin = new URL(`http://localhost:${port}`).origin
  stop()
  menu()
  let notice
  for (let down = Date.now(); ; await new Promise((resolve) => setTimeout(resolve, down ? 1000 : 5000))) {
    const found = await health(port)
    if (mine !== turn || window.isDestroyed()) return
    if (found) {
      down = 0
      if (notice) window.webContents.removeInsertedCSS(await notice)
      notice = null
      if (screen === 'connecting' || screen === 'missing') {
        remember('shared', port)
        await load()
      } else if (!screen && !window.webContents.isLoadingMainFrame()) {
        reloading = serving !== null && serving !== found.started && !applying.open()
        serving = found.started
        if (reloading) window.reload()
      }
      continue
    }
    down ||= Date.now()
    const slow = found === undefined && patience
    if (screen === 'connecting' && Date.now() - down > (slow || 10_000)) await show('missing')
    // a notice over the page and not a screen in its place, so nothing typed there is lost
    if (!screen && !notice && Date.now() - down > (slow || 5000))
      notice = window.webContents.insertCSS(
        `body::after{content:"Jobbuffet at localhost:${port} stopped. Waiting for it…";position:fixed;inset:0 0 auto;z-index:2147483647;padding:10px;text-align:center;font:14px system-ui;color:#26292b;background:#e2939f;pointer-events:none}`,
      )
  }
}

// the one used last; without one, a Jobbuffet that already runs here comes before an empty one of this app's own
async function connect() {
  await show('loading')
  if (choice.use === 'shared') return join(choice.port)
  const running = choice.use !== 'own' && (await known(choice.port))
  // the menu was quicker
  if (turn || screen !== 'loading') return
  if (!running) return start()
  begun() ? show('which') : join(choice.port)
}

const actions = {
  own: useOwn,
  shared: () => join(shared ?? choice.port),
  remembered: () => join(choice.port),
  port: (url) => join(Number(new URL(url).searchParams.get('port'))),
  back: () => (origin ? load() : connect()),
  ask: () => show('port'),
}

// the last thing chosen in the menu or on a screen, once the window is free
let chosen
async function pick(action, url) {
  const mine = (chosen = {})
  if ((await idle()) && chosen === mine) actions[action](url)
}

function menu() {
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      ...(mac ? [{ role: 'appMenu' }] : []),
      { role: 'fileMenu' },
      { role: 'editMenu' },
      { role: 'viewMenu' },
      {
        label: 'Data',
        submenu: [
          { label: 'This App’s Own Data', type: 'checkbox', checked: !shared && screen !== 'which', click: () => pick('own') },
          { label: `Jobbuffet at localhost:${choice.port}`, type: 'checkbox', checked: shared === choice.port, click: () => pick('remembered') },
          { label: 'Another Port…', click: () => pick('ask') },
          { type: 'separator' },
          { label: 'Open in Browser', enabled: !screen, click: () => shell.openExternal(origin) },
        ],
      },
      { role: 'windowMenu' },
    ]),
  )
}

const outside = (url) => /^(https?|mailto):/.test(url) && shell.openExternal(url)

function open() {
  window = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 390,
    minHeight: 500,
    backgroundColor: '#f1f1ee',
    autoHideMenuBar: true,
    // elsewhere Chromium downloads its spelling dictionaries from Google
    webPreferences: { spellcheck: mac, preload: path.join(__dirname, 'preload.js') },
  })
  window.webContents.setWindowOpenHandler(({ url }) => {
    outside(url)
    return { action: 'deny' }
  })
  window.webContents.on('will-navigate', (event) => {
    if (new URL(event.url).origin === origin) return
    event.preventDefault()
    if (screen && event.url.startsWith('jobbuffet:')) return setImmediate(pick, new URL(event.url).pathname, event.url)
    outside(event.url)
  })
  window.webContents.on('did-navigate', (_, url) => {
    const { protocol, hash } = new URL(url)
    screen = protocol === 'data:' ? hash.slice(1) : null
    serving = null
    reloading = false
    menu()
  })
  window.webContents.on('did-stop-loading', () => screen && leave?.(true))
  window.webContents.on('did-fail-load', (_, code, __, url, main) => {
    if (!shared || !main || code === -3 || new URL(url).origin !== origin) return
    window.webContents.once('did-stop-loading', () => setImmediate(show, 'missing'))
  })
  // the page asks to stay while it has unsaved changes; without this the window would silently refuse to close
  window.webContents.on('will-prevent-unload', (event) => {
    // a server that came back never costs the user what they typed
    if (reloading) return (reloading = false)
    if (unsaved()) return event.preventDefault()
    screen = null
    menu()
    leave?.(false)
  })
  window.on('closed', () => applying.close())
  window.webContents.on('did-start-navigation', ({ isMainFrame, isSameDocument }) => isMainFrame && !isSameDocument && applying.close())
}

function permissions() {
  // whatever else listens on the port while the shared server is away is never loaded, not even by a reload
  session.defaultSession.webRequest.onBeforeRequest({ urls: ['http://localhost/*'], types: ['mainFrame'] }, async ({ url }, answer) =>
    answer({ cancel: Boolean(shared) && new URL(url).origin === origin && !(await known(shared)) }),
  )
  const own = (url) => URL.canParse(url) && new URL(url).origin === origin
  const allowed = (permission, media) => permission === 'clipboard-sanitized-write' || (permission === 'media' && !media.includes('video'))
  session.defaultSession.setPermissionCheckHandler((_, permission, from, details) => own(from) && allowed(permission, [details.mediaType]))
  session.defaultSession.setPermissionRequestHandler(async (_, permission, answer, details) => {
    if (!own(details.requestingUrl) || !allowed(permission, details.mediaTypes)) return answer(false)
    answer(permission !== 'media' || !mac || (await systemPreferences.askForMediaAccess('microphone')))
  })
}

if (app.requestSingleInstanceLock()) {
  app.on('second-instance', () => {
    if (window.isDestroyed()) return
    if (window.isMinimized()) window.restore()
    window.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('will-quit', (event) => {
    quitting = true
    stop()
    if (!stopping) return
    event.preventDefault()
    stopping.then(() => app.quit())
  })
  app.whenReady().then(() => {
    fs.mkdirSync(data, { recursive: true, mode: 0o700 })
    fs.mkdirSync(path.dirname(logFile), { recursive: true })
    fs.writeFileSync(logFile, '')
    permissions()
    open()
    connect()
  })
} else {
  app.quit()
}
