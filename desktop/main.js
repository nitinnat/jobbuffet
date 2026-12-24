const { app, BrowserWindow, Menu, dialog, session, shell, systemPreferences } = require('electron')
const { execFile, spawn } = require('node:child_process')
const fs = require('node:fs')
const net = require('node:net')
const path = require('node:path')
const browser = require('./browser')

const mac = process.platform === 'darwin'
const windows = process.platform === 'win32'
// the exit codes in backend/desktop.py: start again in the demo, or on the user's own data
const restarts = { 85: 'try', 86: '' }
const loading = `data:text/html;charset=utf-8,${encodeURIComponent('<title>Jobbuffet</title><body style="display:grid;place-items:center;height:90vh;font:15px system-ui;color:#666;background:#f1f1ee">Starting Jobbuffet…')}`

// Local, not Roaming: the data can include a 670 MB speech model
if (windows) app.setPath('userData', path.join(process.env.LOCALAPPDATA, 'Jobbuffet'))
const home = app.getPath('userData')
const data = path.join(home, 'data')
const portFile = path.join(home, 'port')
const logFile = path.join(app.getPath('logs'), 'server.log')
const files = path.join(process.resourcesPath, 'server')
const python = path.join(files, 'python', windows ? 'python.exe' : 'bin/python3.12')

let window
let server
let origin
let quitting = false
let crashes = 0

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
  const PATH = await searchPath
  const port = await choosePort()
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
    if (quitting) return
    if (code in restarts) return start(restarts[code])
    crashes += 1
    crashes > 3 ? fail() : start()
  })
  if (!(await ready(child)) || quitting) return
  setTimeout(() => (crashes = 0), 60_000)
  // the page reloads itself after a demo restart
  if (moved || demo === undefined) window.loadURL(origin)
}

function fail() {
  dialog.showErrorBox('Jobbuffet could not start', `Its log may say why:\n${logFile}`)
  app.quit()
}

const unsaved = () =>
  dialog.showMessageBoxSync(window, { message: 'Leave without saving?', detail: 'Your changes will be lost.', buttons: ['Leave', 'Stay'], cancelId: 1 }) === 0
const applying = browser({ window: () => window, origin: () => origin, unsaved })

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
    outside(event.url)
  })
  // the page asks to stay while it has unsaved changes; without this the window would silently refuse to close
  window.webContents.on('will-prevent-unload', (event) => unsaved() && event.preventDefault())
  window.on('closed', () => applying.close())
  window.webContents.on('did-start-navigation', ({ isMainFrame, isSameDocument }) => isMainFrame && !isSameDocument && applying.close())
  window.loadURL(loading)
}

function permissions() {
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
  // closing stdin asks the server to finish what it is writing and stop
  app.on('will-quit', (event) => {
    if (!server?.pid || server.exitCode !== null || server.signalCode) return
    event.preventDefault()
    if (quitting) return
    quitting = true
    server.once('exit', () => app.quit())
    server.stdin.end()
    setTimeout(() => server.kill('SIGKILL'), 10_000)
  })
  app.whenReady().then(() => {
    fs.mkdirSync(data, { recursive: true, mode: 0o700 })
    fs.mkdirSync(path.dirname(logFile), { recursive: true })
    fs.writeFileSync(logFile, '')
    Menu.setApplicationMenu(Menu.buildFromTemplate([...(mac ? [{ role: 'appMenu' }] : []), { role: 'fileMenu' }, { role: 'editMenu' }, { role: 'viewMenu' }, { role: 'windowMenu' }]))
    permissions()
    open()
    start()
  })
} else {
  app.quit()
}
