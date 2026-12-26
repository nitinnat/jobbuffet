// The browser an employer's application page opens in. The page is untrusted: it has its own session and sandbox, no way
// to this computer's own addresses, and no bridge to the shell or the app.
const { WebContentsView, ipcMain, session, shell } = require('electron')
const net = require('node:net')
const { match, script } = require('./fill')

const world = 1001
// what each system's own page sends on its own, seen in its public scripts: all three upload a résumé when it is chosen,
// all three look a typed place up, and Ashby saves every answer as it is entered
const systems = {
  Greenhouse: { hosts: ['job-boards.greenhouse.io', 'job-boards.eu.greenhouse.io', 'boards.greenhouse.io'] },
  Lever: { hosts: ['jobs.lever.co', 'jobs.eu.lever.co'] },
  Ashby: { hosts: ['jobs.ashbyhq.com'], saves: true },
}
const inside = new net.BlockList()
for (const [address, bits] of [['0.0.0.0', 8], ['10.0.0.0', 8], ['100.64.0.0', 10], ['127.0.0.0', 8], ['169.254.0.0', 16], ['172.16.0.0', 12], ['192.168.0.0', 16], ['224.0.0.0', 3]])
  inside.addSubnet(address, bits, 'ipv4')
for (const [address, bits] of [['::', 127], ['fc00::', 7], ['fe80::', 10], ['ff00::', 8]]) inside.addSubnet(address, bits, 'ipv6')

const web = (url) => URL.canParse(url) && /^https?:$/.test(new URL(url).protocol)
const near = (address) => inside.check(address, net.isIPv6(address) ? 'ipv6' : 'ipv4')

// whether a host is this computer or its network, by name or by where the name leads
async function local(ses, hostname) {
  const host = hostname.replace(/^\[|\]$|\.$/g, '')
  if (net.isIP(host)) return near(host)
  if (!host.includes('.') || /\.(localhost|local|internal|lan|home\.arpa)$/.test(host)) return true
  const { endpoints } = await ses.resolveHost(host).catch(() => ({ endpoints: [] }))
  return endpoints.some(({ address }) => near(address))
}

// the system and the employer's board an address belongs to; answers go to no other page
function boardOf(url) {
  if (!web(url)) return null
  const { protocol, hostname, pathname, searchParams } = new URL(url)
  const system = Object.keys(systems).find((name) => systems[name].hosts.includes(hostname))
  return system && protocol === 'https:' ? { system, board: `${system}/${searchParams.get('for') ?? pathname.split('/')[1]}`.toLowerCase() } : null
}

// what is known about a page before it is read
const blank = { tried: false, attached: null, started: false, filled: [], check: [], left: [], resume: null, place: false }

module.exports = function browser({ window, origin, unsaved }) {
  let form = null
  // while answers go in, nothing leaves the page: false, or the resource types that still may
  let holding = false

  function shield() {
    const ses = session.fromPartition('persist:apply')
    ses.setPermissionRequestHandler((_, permission, answer) => answer(false))
    ses.setPermissionCheckHandler(() => false)
    ses.setDevicePermissionHandler(() => false)
    ses.on('will-download', (event) => event.preventDefault())
    ses.webRequest.onBeforeRequest(async ({ url, method, resourceType }, answer) => {
      const { protocol, hostname } = new URL(url)
      if (protocol === 'data:' || protocol === 'blob:') return answer({ cancel: resourceType === 'mainFrame' })
      const held = holding && !holding.includes(resourceType) && (method !== 'GET' || !['script', 'stylesheet', 'image', 'font', 'media'].includes(resourceType))
      answer({ cancel: !/^(https?|wss?):$/.test(protocol) || held || (await local(ses, hostname)) })
    })
    return ses
  }
  let ses

  async function external(url) {
    if (web(url) && !(await local(ses, new URL(url).hostname))) shell.openExternal(url)
  }
  const run = (task, items) => form.view.webContents.executeJavaScriptInIsolatedWorld(world, [{ code: script(task, items) }])

  // the page is free to report anything, so only the expected shape gets through
  async function look(patience) {
    const text = (value, most = 300) => (typeof value === 'string' ? value.slice(0, most) : '')
    const found = await run('look', patience)
    return (Array.isArray(found) ? found.slice(0, 300) : []).map((field) => ({
      id: Number(field.id),
      kind: text(field.kind),
      question: text(field.question),
      section: text(field.section),
      hint: text(field.hint),
      options: Array.isArray(field.options) ? field.options.slice(0, 60).map((option) => text(option)) : [],
      most: Number(field.most) || 0,
      required: field.required === true,
      state: text(field.state),
    }))
  }

  const fillable = () => boardOf(form.view.webContents.getURL())?.board === form.board
  function show(change) {
    if (!form) return
    Object.assign(form.state, change)
    const { webContents } = form.view
    form.view.setVisible(!form.state.failed && !form.covered)
    window().webContents.send('applying', { ...form.state, url: webContents.getURL() || form.url, back: webContents.navigationHistory.canGoBack(), fillable: fillable() })
  }
  const ask = (id, path = '') => fetch(`${origin()}/application-form/${encodeURIComponent(id)}${path}`).then((response) => (response.ok ? response.json() : null))
  // once its form is used the role is saved, with the very file the site was given; tried again until the server has it
  async function keep(shown) {
    const owed = shown.owed
    const kept = await fetch(`${origin()}/leads/${encodeURIComponent(shown.id)}/form`, { method: 'POST', headers: { Origin: origin(), 'Content-Type': 'application/json' }, body: JSON.stringify(owed) }).then(({ ok }) => ok, () => false)
    if (kept && shown.owed === owed) shown.owed = null
    if (form === shown) show({ unkept: Boolean(shown.owed) })
  }

  // F6 goes from the form to the bar and back, and Tab past either end of one enters the other
  const f6 = ({ type, key, alt, control, meta }) => type === 'keyDown' && key === 'F6' && !alt && !control && !meta
  function toBar(from) {
    window().webContents.focus()
    show({ focus: { from, at: Date.now() } })
  }
  async function toForm() {
    if (!form || form.state.failed || form.covered) return false
    const { webContents } = form.view
    webContents.focus()
    if (!(await run('focused').catch(() => true))) for (const type of ['keyDown', 'keyUp']) webContents.sendInputEvent({ type, keyCode: 'Tab' })
    return true
  }
  const fromBar = (event, input) => {
    if (!f6(input)) return
    event.preventDefault()
    toForm()
  }
  async function ends(shown) {
    for (let end; (end = await run('end').catch(() => null)) && form === shown; ) toBar(end)
  }

  function summarize(fields) {
    const name = (field) => ({ question: field.question || 'Unnamed field', required: field.required })
    const ours = fields.filter((field) => field.state === 'ours' && field.kind !== 'file')
    const { resume } = form
    // anything filled here or typed there makes it an application to ask about on closing
    form.state.worked ||= ours.length > 0 || Boolean(form.state.attached) || (form.touched > 0 && fields.some((field) => field.state === 'theirs'))
    const waiting = new Set(match(fields, form.facts, form.company).filter(({ name, kind }) => (name === 'resume' ? resume : kind === 'lookup')).map(({ id }) => id))
    show({
      started: fields.some((field) => field.state !== 'empty') || form.state.attached,
      filled: ours.filter((field) => !form.check.has(field.id)).map(name),
      check: ours.filter((field) => form.check.has(field.id)).map(name),
      left: fields.filter((field) => field.state === 'empty' && !waiting.has(field.id)).sort((one, other) => other.required - one.required).map(name),
      resume: resume && !form.state.attached && fields.some((field) => waiting.has(field.id) && field.kind === 'file') ? { ...resume, content: undefined } : null,
      place: fields.some((field) => waiting.has(field.id) && field.kind === 'lookup'),
    })
  }
  async function watch(shown) {
    while (form === shown) {
      if (shown.owed && !holding) await keep(shown)
      if (!holding && !shown.state.loading && fillable()) await look().then((fields) => form === shown && !holding && summarize(fields), () => {})
      await new Promise((resolve) => setTimeout(resolve, 1000))
    }
  }

  async function working(allowed, work) {
    const shown = form
    holding = allowed
    show({ busy: true })
    try {
      await work()
    } finally {
      holding = false
      if (form === shown) {
        await look().then(summarize, () => {})
        show({ busy: false })
      }
    }
  }

  const actions = {
    async open(id) {
      if (typeof id !== 'string' || id.length > 2048) return false
      const found = await ask(id)
      const at = found && boardOf(found.url)
      if (!at) return false
      actions.close(true)
      ses ??= shield()
      const view = new WebContentsView({ webPreferences: { partition: 'persist:apply', sandbox: true, contextIsolation: true, nodeIntegration: false, spellcheck: process.platform === 'darwin', safeDialogs: true, focusOnNavigation: false } })
      const shown = { id, view, ...at, url: found.url, facts: found.facts, company: found.company, resume: null, check: new Set(), touched: 0, owed: null, covered: false, state: { open: true, loading: true, saves: systems[at.system].saves ? at.system : null } }
      form = shown
      const { webContents } = view
      webContents.setWebRTCIPHandlingPolicy('disable_non_proxied_udp')
      webContents.on('input-event', (_, { type }) => /^(mouseDown|rawKeyDown|keyDown)$/.test(type) && (shown.touched = Date.now()))
      webContents.on('before-input-event', (event, input) => {
        if (!f6(input)) return
        event.preventDefault()
        toBar('form')
      })
      webContents.on('dom-ready', () => form === shown && ends(shown))
      // a window the person asked for opens in their own browser; one the page opens by itself doesn't open
      webContents.setWindowOpenHandler(({ url }) => {
        if (Date.now() - shown.touched < 1000) external(url)
        return { action: 'deny' }
      })
      webContents.on('will-frame-navigate', (event) => {
        if (holding || !(web(event.url) || (!event.isMainFrame && /^(about|blob|data):/.test(event.url)))) event.preventDefault()
      })
      // on arrival, not on departure: a page can start a navigation that never lands
      webContents.on('did-navigate', () => {
        if (form !== shown) return
        shown.sure = false
        shown.check.clear()
        show({ ...blank, loading: true, failed: false })
      })
      webContents.on('will-prevent-unload', (event) => (shown.sure || unsaved()) && event.preventDefault())
      for (const name of ['dom-ready', 'did-stop-loading']) webContents.on(name, () => form === shown && show({ loading: false }))
      webContents.on('did-navigate-in-page', () => form === shown && show())
      webContents.on('did-fail-load', (_, code, __, ___, main) => main && code !== -3 && form === shown && show({ ...blank, failed: true, loading: false }))
      webContents.on('render-process-gone', () => form === shown && show({ failed: true, loading: false }))
      window().contentView.addChildView(view)
      window().webContents.on('before-input-event', fromBar)
      webContents.loadURL(found.url).catch(() => {})
      ask(id, '/resume').then((resume) => (shown.resume = resume), () => {})
      watch(shown)
      return true
    },
    place(box) {
      const [x, y, width, height] = ['x', 'y', 'width', 'height'].map((name) => Math.round(Number(box?.[name]) * window().webContents.getZoomFactor()))
      // the bar with the address is never covered
      if ([x, y, width, height].every(Number.isFinite) && x >= 0 && y >= 40 && width >= 0 && height >= 0) form?.view.setBounds({ x, y, width, height })
    },
    // everything the answers cover, or on its own click the résumé or the place, which the site is sent at once
    async fill(part) {
      if (!form || holding || !fillable() || !['answers', 'resume', 'place'].includes(part)) return
      const shown = form
      const { saves } = systems[form.system]
      if (part === 'resume') {
        // what goes is what the button named, or nothing: the résumé can have been edited or picked anew elsewhere
        const named = shown.resume
        const now = await ask(shown.id, '/resume').catch(() => named)
        if (form !== shown || holding) return
        shown.resume = now
        if (!now?.content || now.changed || now.held !== named?.held) return actions.look(false)
      }
      await working(part === 'answers' && !saves ? [] : ['xhr', ...(part === 'answers' ? [] : ['other'])], async () => {
        const fields = await look(part === 'answers' ? 5000 : 0)
        const found = match(fields, form.facts, form.company)
        const items = found.filter(({ name, kind }) => (part === 'resume' ? name === 'resume' : name !== 'resume' && (kind === 'lookup') === (part === 'place')))
        if (part === 'resume') items.splice(1)
        if (form !== shown || !fillable() || (part === 'resume' && !form.resume)) return
        if (part !== 'place' && fields.length) shown.owed ??= {}
        const done = await run('put', items.map(({ id, text, options, check }) => (part === 'resume' ? { id, text: form.resume.name, content: form.resume.content } : { id, text, options, check })))
        for (const { id, check } of items) if (Array.isArray(done) && done.includes(id) && (check || part === 'place')) form.check.add(id)
        show({ tried: true })
        if (part === 'resume' && Array.isArray(done) && done.length) {
          const { name, held, changed, ...resume } = form.resume
          shown.owed = { resume: { ...resume, fileName: name } }
          show({ attached: name, uploaded: { ...resume, content: undefined, fileName: name } })
        }
        if (shown.owed) await keep(shown)
      })
    },
    async clear() {
      if (!form || holding || !fillable()) return
      const shown = form
      await working([], () => run('clear'))
      if (form === shown && !shown.state.started && !shown.state.uploaded) show({ worked: false })
    },
    focus: toForm,
    // the app's page shows the résumé where the form is; it may have picked another
    async look(on) {
      if (!form) return
      const shown = form
      shown.covered = on === true
      show()
      if (on === true) return
      shown.resume = await ask(shown.id, '/resume').catch(() => shown.resume)
      if (form === shown && !holding && fillable()) await look().then(summarize, () => {})
      return shown.resume?.held
    },
    back: (sure) => leaving(sure, () => ((form.sure = true), form.view.webContents.navigationHistory.goBack())),
    reload: (sure) => leaving(sure, () => ((form.sure = true), form.view.webContents.reload())),
    external: () => form && external(form.view.webContents.getURL() || form.url),
    close: (sure) =>
      leaving(sure, () => {
        const { view } = form
        form = null
        if (!window().isDestroyed()) {
          window().contentView.removeChildView(view)
          window().webContents.off('before-input-event', fromBar)
          window().webContents.focus()
        }
        view.webContents.close()
      }),
  }
  // false when the form holds something and the person hasn't said to leave it
  async function leaving(sure, go) {
    if (!form) return true
    if (sure !== true) {
      const fields = fillable() ? await look().catch(() => []) : []
      if (form?.state.attached || fields.some((field) => field.state !== 'empty')) return false
    }
    if (form) go()
    return true
  }

  ipcMain.handle('apply', (event, action, value) => {
    const { senderFrame } = event
    if (!senderFrame || senderFrame !== window().webContents.mainFrame || senderFrame.origin !== origin() || !Object.hasOwn(actions, action)) throw Error('refused')
    return actions[action](value)
  })
  return { close: () => actions.close(true), open: () => form !== null, saves: () => form?.state.saves }
}
