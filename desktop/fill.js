// Fills an application form and never submits it. `match` runs outside the page and decides which answer goes in which
// field; `page` runs inside it, in a world its scripts can't see, and is given only the answers for the fields it fills.
// Nothing here depends on Electron.

const plain = (text) => text.toLowerCase().replace(/\([^)]*\)/g, ' ').replace(/[^a-z0-9+]+/g, ' ').trim()
const words = (text) => new Set(text.split(' '))

// never answered, whatever is saved
const personal =
  /\b(gender|sex|sexual|transgender|lgbt\w*|pronouns?|race|racial|ethnic\w*|hispanic|latin[oax]|veterans?|military|disab\w*|religio\w*|marital|pregnan\w*|age|birth\w*|citizen\w*|nationality|self identif\w*|eeo\w*|equal (employment )?opportunity|demographics?|diversity|captcha)\b|how do you identify|decline to|(don t|do not) (wish|want) to (answer|disclose)|prefer not to/
const legal =
  /\b(consent\w*|agree\w*|acknowledg\w*|certif\w*|attest\w*|terms|privacy|policy|signature|sign|confirm|understand|accurate|truthful|background check|criminal|convict\w*|non ?compete|gdpr)\b/

const usa = 'the united states of america u s us usa'
const small = 'a an and any are at be by do for if in is of on or our please this to what will would you your with from'
const exactly = (allowed) => (question) => [...words(question)].every((word) => words(`${allowed} ${small} ${usa}`).has(word))
const sponsor = exactly('require need now future time visa immigration employment employer work working status sponsorship company role position job h 1b h1b continue legally obtain')
const authorize = exactly('authorized authorised eligible permitted allowed legally lawfully currently work working right authorization authorisation legal have status employment role position')
const pay = exactly('salary compensation pay base annual yearly total expected desired target expectation expectations requirement requirements range usd role position have')

const wanted = /\b(interested|interests?|excite[sd]?|draws?|like|want|join|apply|applying)\b/
const leaving = /\b(leav\w*|left|gap|chang\w*)\b/

const rules = {
  first: (q) => /^(legal )?(first|given) name$/.test(q),
  last: (q) => /^(legal )?((last|family) name|surname)$/.test(q),
  name: (q) => /^(your )?(full |legal |full legal )?name$/.test(q),
  email: (q) => /^(your |contact |personal )?e ?mail( address)?$/.test(q),
  phone: (q) => /^(your |contact )?(phone|mobile|cell)( phone)?( number)?$/.test(q),
  location: (q) => /^(your )?((current )?location( city)?|city and state|city state)$|^where are you (currently )?(based|located)$/.test(q),
  linkedin: (q) => /^(your )?linked ?in( profile)?( url| link)?$/.test(q),
  github: (q) => /^(your )?github( profile)?( url| link)?$/.test(q),
  website: (q) => /^(your )?(personal )?(website|portfolio|site)( or portfolio)?( url| link)?$/.test(q),
  start: (q) => /\b(earliest|available|preferred|desired) start date\b|^when (can|could) you start\b/.test(q),
  notice: (q) => /\bnotice period\b/.test(q),
  relocation: (q) => /^(are you )?(willing|able|open) to relocat/.test(q),
  // these three only when the question asks what the saved answer answers, and nothing else
  sponsorship: (q) => /^(will|would|do) you .*(require|need) .*sponsorship/.test(q) && /\bfuture\b/.test(q) && sponsor(q),
  authorization: (q) => /^((are you )?(currently )?(legally )?(authori[sz]ed|eligible|permitted|allowed) to work|work authori[sz]ation)\b/.test(q) && authorize(q),
  salary: (q) => /\b(salary|compensation|pay)\b/.test(q) && /\b(expect\w*|desired|target|requirements?)\b/.test(q) && pay(q),
  why_role: (q) => /^(why|what)\b/.test(q) && wanted.test(q) && !leaving.test(q) && /\b(role|position|job)\b/.test(q),
  why_company: (q, company) =>
    /^(why|what)\b/.test(q) && wanted.test(q) && !leaving.test(q) && (/\b(us|here|this company|our (company|team|mission))\b/.test(q) || (company && ` ${q} `.includes(` ${company} `))),
  project: (q) => /\bproject\b/.test(q) && /\b(proud\w*|tell us|describe)\b/.test(q) && !/\b(link|url)\b/.test(q),
  cover_note: (q) => /^cover (letter|note)$/.test(q),
}
const written = new Set(['why_role', 'why_company', 'project', 'cover_note'])
const checked = new Set(['sponsorship', 'authorization', 'salary', 'relocation'])

// the yes or no a saved sentence states for its own question; nothing when it depends on something or says neither
const hedged = /\b(but|unless|until|except|however|only|if|once|though|while)\b/
const states = {
  authorization(said, question) {
    if (/^i (am|m) an? (us|u s|american) (citizen|permanent resident)\b/.test(said)) return 'yes'
    const [, not, rest] = /^i (?:am|m) (not )?(?:(?:currently|legally|fully|already) )*(?:authori[sz]ed|eligible|permitted|allowed) to (?:legally )?work\b(.*)$/.exec(said) ?? []
    if (rest === undefined || (/^ (in|outside)\b/.test(rest) && !/^ in (the )?(us|usa|u s|united states)\b/.test(rest))) return
    if (/\bany employer\b/.test(question) && !/\bany employer\b/.test(rest)) return
    return not ? 'no' : 'yes'
  },
  sponsorship(said) {
    if (/^i ((do|will|would) not|(don|won|wouldn) t|never) (\w+ )*(need|require)\b.*\bsponsor|^i (will |would )?(need|require) no\b.*\bsponsor/.test(said))
      return /\b(now|currently|today|yet|at present)\b/.test(said) && !/\bfuture\b/.test(said) ? undefined : 'no'
    if (/^i ((will|ll|would|do|currently|now) )*(need|require)\b.*\b(sponsor\w*|transfer|petition)\b/.test(said)) return 'yes'
  },
}
const stated = (name, text, question) => /^(yes|no)\b/i.exec(text)?.[1] ?? (hedged.test(plain(text)) ? undefined : states[name]?.(plain(text), question))

// what to put where: fields as `page` reports them, facts as {name: {text, check}}
function match(fields, facts, company = '') {
  const names = Object.keys(rules).filter((name) => facts[name]?.text)
  const found = []
  for (const field of fields) {
    if (field.state !== 'empty') continue
    const question = plain(field.question)
    if (personal.test(plain([field.question, field.section, field.hint, ...field.options].join(' ').replace(/['’]/g, ' '))) || legal.test(question)) continue
    if (field.kind === 'file') {
      if (/\b(resume|r sum|cv)\b/.test(`${question} ${plain(field.hint)}`)) found.push({ id: field.id, name: 'resume' })
      continue
    }
    if (field.kind === 'other') continue
    const name = names.find((name) => rules[name](question, plain(company)))
    if (!name || (field.kind === 'lookup' && name !== 'location') || (written.has(name) && !['text', 'long'].includes(field.kind))) continue
    let { text, check } = facts[name]
    if (field.kind === 'number') text = /^\D*([\d,]+)\D*$/.exec(text)?.[1].replaceAll(',', '')
    if (!text || (field.most && text.length > field.most)) continue
    // a choice takes the answer word for word, or the Yes or No it states
    const options = [text, stated(name, text, question)].filter(Boolean).map(plain)
    if (field.kind === 'choice' && field.options.length && !field.options.some((option) => options.includes(plain(option)))) continue
    found.push({ id: field.id, name, kind: field.kind, text, options, check: Boolean(check) || checked.has(name) })
  }
  return found
}

// Runs inside the page, on its own: it can use nothing from above. `look` reports the fields, `put` fills the ones it is
// given, `clear` takes back what `put` wrote, `focused` and `end` follow the keyboard.
async function page(task, items) {
  const known = (globalThis.known ??= { ids: new WeakMap(), fields: new Map(), wrote: new Map(), next: 0 })
  if (task === 'focused') return document.activeElement !== document.body
  // answered once Tab goes past an end of the page, which starts it over at the other
  if (task === 'end')
    return new Promise((resolve) => {
      const heard = Boolean(known.end)
      known.end = resolve
      if (heard) return
      let from = null
      addEventListener('keydown', (event) => (from = event.isTrusted && event.key === 'Tab' && document.activeElement !== document.body ? { element: document.activeElement, back: event.shiftKey, at: Date.now() } : null), true)
      addEventListener(
        'focusin',
        ({ target }) => {
          if (!from || Date.now() - from.at > 500) return
          const { element, back } = from
          from = null
          if (Boolean(element.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING) === back) known.end(back ? 'start' : 'end')
        },
        true,
      )
    })
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
  const until = async (check, ms) => {
    for (const end = Date.now() + ms; Date.now() < end; await wait(50)) {
      const found = check()
      if (found) return found
    }
  }
  const tidy = (text) => (text ?? '').replace(/[*✱]|\((required|optional)\)/gi, ' ').replace(/\s+/g, ' ').trim().slice(0, 300)
  const plain = (text) => text.toLowerCase().replace(/\([^)]*\)/g, ' ').replace(/[^a-z0-9+]+/g, ' ').trim()
  const boxes = '[data-field-path], .application-question, .field-wrapper, fieldset, [role=radiogroup], [role=group]'
  const titles = '.ashby-application-form-question-title, .application-label, .upload-label, legend, .label'

  // seen by the person: a page could hide fields to collect answers nobody knows it asked for
  function shown(element) {
    if (!element.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false
    const box = element.getBoundingClientRect()
    if (box.width < 8 || box.height < 8 || box.right + scrollX <= 0 || box.bottom + scrollY <= 0 || box.left + scrollX >= Math.max(innerWidth, document.documentElement.scrollWidth)) return false
    for (let at = element; at; at = at.parentElement) if (/inset\((?!0)|circle\(0|rect\((0|1)px/.test(getComputedStyle(at).clipPath + getComputedStyle(at).clip)) return false
    return true
  }
  const place = (field) => (field.kind === 'choice' && field.how !== 'select' ? field.parts[0].closest('.select__control, [role=radiogroup], [role=group], .ashby-application-form-input-yesno, ul, fieldset') : null) ?? field.element

  function question(element, group) {
    const label = element.labels?.[0]
    const named = (element.getAttribute('aria-labelledby') ?? '').split(' ').map((id) => id && document.getElementById(id)?.innerText).filter(Boolean).join(' ')
    const own = group ? '' : tidy(named) || tidy((label?.querySelector('.application-label') ?? label)?.innerText)
    if (own && own !== 'Attach') return own
    for (let box = element.closest(boxes); box; box = box.parentElement?.closest(boxes)) {
      const title = [...box.querySelectorAll(titles)].find((found) => !found.contains(element) || !group)
      if (tidy(title?.innerText)) return tidy(title.innerText)
    }
    return tidy(element.getAttribute('aria-label') || element.placeholder)
  }
  function section(element) {
    const names = []
    for (let box = element.parentElement; box && box !== document.body; box = box.parentElement) {
      const heading = box.matches('form, fieldset, section, [class*=section], [class*=questions], [id]') && box.querySelector(':scope > :is(h1, h2, h3, h4, legend), :scope > * > :is(h2, h3, h4)')
      if (heading && heading.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING) names.push(heading.innerText)
      if (!box.matches('form')) names.push(box.id)
    }
    return tidy(names.filter(Boolean).join(' '))
  }

  // each question once: its element, what kind it is and how it is answered
  function read() {
    const found = []
    const groups = new Set()
    for (const element of document.querySelectorAll('input, textarea, select, button[data-option]')) {
      if (found.length >= 300) break
      if (element.disabled || element.readOnly || element.closest('.ashby-application-form-autofill-uploader, .ashby-application-form-autofill-pane')) continue
      const type = element.localName === 'input' ? element.type : ''
      if (/^(hidden|submit|button|image|reset|password|search)$/.test(type) || element.getAttribute('aria-hidden') === 'true') continue
      const add = (kind, how, more) => found.push({ element, kind, how, parts: [element], options: [], question: question(element, how === 'press'), ...more })
      if (type === 'file') add('file', 'file')
      else if (type === 'radio' || element.localName === 'button') {
        const box = element.localName === 'button' ? element.parentElement : element.form ?? document
        const key = element.localName === 'button' ? box : `${element.name}`
        if (groups.has(key)) continue
        groups.add(key)
        const parts = element.localName === 'button' ? [...box.querySelectorAll('button[data-option]')] : [...box.querySelectorAll('input[type=radio]')].filter((radio) => radio.name === element.name)
        add('choice', 'press', { parts, options: parts.map((part) => tidy(part.localName === 'button' ? part.innerText : part.labels[0]?.innerText || part.value)) })
      } else if (type === 'checkbox') {
        if (element.parentElement.querySelector('button[data-option]')) continue
        const key = element.name || element
        if (groups.has(key)) continue
        groups.add(key)
        add('other', 'none', { question: question(element, true) || question(element) })
      } else if (element.localName === 'select') add('choice', 'select', { options: [...element.options].filter((option) => option.value).map((option) => tidy(option.text)) })
      else if (element.getAttribute('role') === 'combobox' && element.matches('.select__input') && element.id !== 'candidate-location') add('choice', 'menu')
      else if (element.matches('.location-input, #candidate-location, [aria-autocomplete=list], [role=combobox]')) add('lookup', 'lookup')
      else if (element.localName === 'textarea') add('long', 'type')
      else if (/^(text|email|tel|url|number)$/.test(type)) add(type === 'number' ? 'number' : 'text', 'type')
      else add('other', 'none')
    }
    return found.filter((field) => (field.kind === 'file' ? shown(field.element.closest(boxes) ?? field.element.parentElement) : field.how === 'menu' || field.element.id === 'candidate-location' ? shown(field.element.closest('.select__control') ?? field.element) : field.parts.some((part) => shown(part.localName === 'input' && part.type === 'radio' ? (part.labels[0] ?? part) : part))))
  }
  const chosen = (field) => tidy(field.element.closest('.select__control')?.querySelector('.select__single-value, .select__multi-value')?.innerText)
  const value = (field) => {
    if (field.kind === 'file') return field.element.files.length ? 'file' : ''
    if (field.how === 'press') return field.options[field.parts.findIndex((part) => part.checked || part.getAttribute('aria-pressed') === 'true')] ?? ''
    if (field.element.closest('.select__control')) return chosen(field) || field.element.value
    if (field.how === 'select') return field.element.value && tidy(field.element.selectedOptions[0]?.text)
    if (field.how === 'none') return field.element.type === 'checkbox' ? (field.element.checked ? 'on' : '') : field.element.value ?? ''
    return field.element.value
  }

  const fire = (element, Kind, name, more) => element.dispatchEvent(new Kind(name, { bubbles: true, cancelable: true, composed: true, ...more }))
  function type(element, text) {
    // the browser's own setter from this world, so a form that watches its inputs, as React does, sees a change
    element.value = text
    fire(element, InputEvent, 'input', { inputType: 'insertText', data: text })
    fire(element, Event, 'change')
  }
  // only an answer is ever pressed, never a link or a button that sends, applies or moves on
  function press(element) {
    const button = element.closest('button, input')
    if (element.closest('a[href]') || (button && /^(submit|image|reset)$/.test(button.type)) || (button?.localName === 'button' && !button.dataset.option)) return
    fire(element, MouseEvent, 'mousedown', { button: 0 })
    fire(element, MouseEvent, 'mouseup', { button: 0 })
    element.click()
  }
  const listed = () => [...document.querySelectorAll('[role=option], .select__option, .dropdown-location')].filter((option) => option.checkVisibility())
  const mark = (field, colour) => {
    const element = place(field)
    colour ? element.style.setProperty('outline', `3px solid ${colour}`, 'important') : element.style.removeProperty('outline')
    colour ? element.style.setProperty('outline-offset', '2px') : element.style.removeProperty('outline-offset')
  }

  async function answer(field, item) {
    if (field.kind === 'file') {
      const files = new DataTransfer()
      files.items.add(new File([Uint8Array.from(atob(item.content), (char) => char.charCodeAt(0))], item.text, { type: 'application/pdf' }))
      field.element.files = files.files
      fire(field.element, Event, 'input')
      fire(field.element, Event, 'change')
      return true
    }
    if (field.how === 'type') {
      type(field.element, item.text)
      await wait(30)
      return field.element.value === item.text
    }
    if (field.how === 'select' || field.how === 'press') {
      const at = field.options.findIndex((option) => item.options.includes(plain(option)))
      if (at < 0) return false
      if (field.how === 'press') press(field.parts[at])
      else {
        field.element.value = [...field.element.options].filter((option) => option.value)[at].value
        fire(field.element, Event, 'input')
        fire(field.element, Event, 'change')
      }
      await wait(30)
      return value(field) === field.options[at]
    }
    if (field.how === 'menu') {
      const control = field.element.closest('.select__control')
      fire(control, MouseEvent, 'mousedown', { button: 0 })
      const options = (await until(() => listed().length && listed(), 500)) ?? []
      const option = options.find((option) => item.options.includes(plain(option.innerText)))
      option ? press(option) : options.length && fire(control.querySelector('.select__indicators, .select__indicator') ?? control, MouseEvent, 'mousedown', { button: 0 })
      await wait(50)
      return Boolean(option) && Boolean(chosen(field))
    }
    // the site suggests places: take one only when a single one is that city and state, otherwise leave the list open
    const [city, region = ''] = item.text.split(',').map((part) => plain(part))
    type(field.element, item.text.split(',')[0])
    fire(field.element, KeyboardEvent, 'keydown', { key: item.text.slice(-1) })
    const options = (await until(() => listed().length && listed(), 4000)) ?? []
    const near = options.filter((option) => {
      const [town, ...rest] = option.innerText.split(',').map((part) => plain(part))
      return town === city && rest.some((part) => part === region || (region.length === 2 && new RegExp(`^${region[0]}.*${region[1]}`).test(part)))
    })
    if (near.length !== 1) return false
    press(near[0])
    await wait(50)
    return Boolean(value(field))
  }

  if (task === 'look' && !known.fields.size) await until(() => read().length, items ?? 0)
  const fields = read()
  for (const field of fields) if (!known.ids.has(field.element)) known.ids.set(field.element, ++known.next)
  known.fields = new Map(fields.map((field) => [known.ids.get(field.element), field]))

  if (task === 'look')
    return [...known.fields].map(([id, field]) => {
      const now = value(field)
      const state = !now ? 'empty' : known.wrote.get(id)?.text === now ? 'ours' : 'theirs'
      const required = field.element.required || field.element.getAttribute('aria-required') === 'true' || Boolean(field.element.closest('.required-field'))
      const hint = [field.element.name, field.element.id, field.element.closest('[data-field-path]')?.dataset.fieldPath].filter(Boolean).join(' ').replace(/[_-]/g, ' ').slice(0, 200)
      return { id, kind: field.kind, question: field.question, section: section(field.element), hint, options: field.options.slice(0, 60), most: field.element.maxLength > 0 ? field.element.maxLength : 0, required, state }
    })

  if (task === 'put') {
    // the page can't send the form while it is being filled, whatever its own scripts do with the changes
    const refuse = (event) => (event.preventDefault(), event.stopImmediatePropagation())
    addEventListener('submit', refuse, true)
    const done = []
    try {
      for (const item of items) {
        const field = known.fields.get(item.id)
        if (!field?.element.isConnected || value(field)) continue
        if (!(await answer(field, item).catch(() => false))) continue
        known.wrote.set(item.id, { text: value(field), how: field.how })
        mark(field, item.check ? '#f0b03f' : '#2c6485')
        done.push(item.id)
      }
      await wait(300)
    } finally {
      removeEventListener('submit', refuse, true)
    }
    return done
  }

  // clear: only what still reads as it was written. A file the site has taken, and a choice it won't undo, stay
  const stuck = []
  for (const [id, wrote] of known.wrote) {
    const field = known.fields.get(id)
    if (!field || value(field) !== wrote.text) {
      known.wrote.delete(id)
      continue
    }
    if (wrote.how === 'type' || wrote.how === 'lookup' || wrote.how === 'menu') {
      const remove = field.element.closest('.select__control')?.querySelector('.select__clear-indicator')
      if (remove) fire(remove, MouseEvent, 'mousedown', { button: 0 })
      else if (wrote.how !== 'menu') {
        type(field.element, '')
        const place = field.element.parentElement.querySelector('input[type=hidden]#selected-location')
        if (place) place.value = ''
      }
    } else if (wrote.how === 'select') {
      field.element.selectedIndex = Math.max(0, [...field.element.options].findIndex((option) => !option.value))
      fire(field.element, Event, 'change')
    } else if (wrote.how === 'press') {
      const part = field.parts[field.options.indexOf(wrote.text)]
      if (part.localName === 'button') press(part)
      else {
        part.checked = false
        fire(part, Event, 'click')
        fire(part, Event, 'change')
      }
    }
    await wait(50)
    if (value(field)) stuck.push(id)
    else {
      mark(field)
      known.wrote.delete(id)
    }
  }
  return stuck
}

// the code to run in the page for one task
const script = (task, items) => `(${page})(${JSON.stringify(task)}, ${JSON.stringify(items)})`

module.exports = { match, page, script }
