import { useEffect, useRef, useState } from 'react'
import { undoWindow, useVerdicts } from './actions'
import { post, reasonOf, useResource } from './api'
import Info from './Info'
import Modal, { Close, Notice, input, primary, quiet } from './Modal'
import { short, today, when } from './stages'
import Toasts from './Toast'
import { Failure } from './ui'
import { Button, Chip, Tile } from './ui/bento'

const soon = 3
const unitNames = { year: 'a year', month: 'a month', day: 'a day', hour: 'an hour' }
const times = { payments: 'Payments a year', days: 'Days a week', hours: 'Hours a week', weeks: 'Weeks a year' }
const parts = { bonus: 'bonus', equity: 'equity' }
const daysTo = (day) => Math.round((when(day) - when(today())) / 864e5)
const link = 'font-semibold underline decoration-pill underline-offset-2 hover:decoration-ink'

// money in its own currency; without a known one, the bare figure
const money = (value, currency) =>
  value == null
    ? null
    : value
        .toLocaleString('en-US', {
          ...(currency && { style: 'currency', currency }),
          minimumFractionDigits: value % 1 && value < 1000 ? 2 : 0,
          maximumFractionDigits: value < 1000 ? 2 : 0,
        })
        .replace('\u00a0', ' ')
const signed = (value, currency) => (value < 0 ? '−' : value ? '+' : '') + money(Math.abs(value), currency)

function Missing({ offer, name, onEdit, children = 'Add' }) {
  return (
    <button
      type="button"
      onClick={() => onEdit(offer, name)}
      aria-label={`${children} for ${offer.company}: ${fieldNames[name]}`}
      className="rounded-[8px] border border-dashed border-ink/35 px-2 py-0.5 text-meta font-semibold text-muted transition-colors hover:border-ink hover:text-ink"
    >
      {children}
    </button>
  )
}

const fieldNames = { base: 'Base pay', bonus: 'Annual bonus', signOn: 'Sign-on', equity: 'Equity grant', years: 'Vesting years', place: 'Where you would live', due: 'Answer by', ...times }
const none = <span className="text-muted">—</span>

// each line: its name, what a cell shows, the result its highest value is marked by, and whether an offer has it, for a line that goes while none does
function lines({ pay, places, baseline, offers }, onEdit) {
  const cash = (name) => (offer) => money(offer.result[name], offer.currency) ?? none
  const typed = (name) => (offer) => (offer[name] == null ? <Missing offer={offer} name={name} onEdit={onEdit} /> : money(offer[name], offer.currency))
  const tax = (...kinds) => (offer) => (offer.result.taxes ? money(kinds.reduce((sum, kind) => sum + offer.result.taxes[kind], 0), 'USD') : none)
  const estimated = (offer) => offer.result.taxes
  const dollars = offers.some((offer) => offer.currency === 'USD' || !offer.currency)
  return [
    {
      name: 'Base pay',
      best: 'base',
      cell: (offer) =>
        offer.base == null ? (
          <>
            <Missing offer={offer} name="base" onEdit={onEdit} />
            {offer.recorded && <small className="mt-1 block text-[11px] break-words text-muted">Posted: {offer.recorded}</small>}
          </>
        ) : (
          <>
            {money(offer.base, offer.currency)}
            {offer.per && offer.per !== 'year' && <span className="font-normal text-muted"> {unitNames[offer.per]}</span>}
            {(!offer.currency || !offer.per) && (
              <span className="mt-1 block">
                <Missing offer={offer} name="base" onEdit={onEdit}>
                  {offer.currency ? 'Per year?' : 'Currency?'}
                </Missing>
              </span>
            )}
          </>
        ),
    },
    offers.some((offer) => offer.per && offer.per !== 'year') && {
      name: 'Paid for',
      cell: (offer, units) =>
        units[offer.per]?.length ? (
          offer.needs.length ? (
            <Missing offer={offer} name={offer.needs[0]} onEdit={onEdit} />
          ) : (
            <span className="font-normal">{units[offer.per].map((name) => `${offer[name]} ${times[name].toLowerCase()}`).join(', ')}</span>
          )
        ) : (
          none
        ),
    },
    { name: 'Annual bonus', best: 'bonus', cell: typed('bonus') },
    { name: 'Sign-on', best: 'signOn', cell: typed('signOn') },
    {
      name: 'Equity grant',
      cell: (offer) => (
        <>
          {typed('equity')(offer)}
          {offer.equity > 0 &&
            (offer.years ? (
              <small className="block text-[11px] font-normal text-muted">over {offer.years} years</small>
            ) : (
              <span className="mt-1 block">
                <Missing offer={offer} name="years" onEdit={onEdit}>
                  Vesting?
                </Missing>
              </span>
            ))}
        </>
      ),
    },
    { name: 'Equity a year', best: 'equity', has: (offer) => offer.result.equity, cell: cash('equity') },
    {
      name: 'Yearly pay',
      strong: true,
      best: 'recurring',
      has: (offer) => offer.result.recurring != null,
      info: 'Base, bonus and the grant spread over its vesting years. The sign-on counts in the first year only.',
      cell: (offer) => (
        <>
          {cash('recurring')(offer)}
          {offer.result.recurring != null && offer.without.length > 0 && (
            <small className="block text-[11px] font-normal text-muted">without {offer.without.map((name) => parts[name]).join(', ')}</small>
          )}
        </>
      ),
    },
    { name: 'First year', best: 'first', has: (offer) => offer.result.first != null, cell: cash('first') },
    ...['target', 'floor'].map(
      (name) =>
        pay[name] && dollars && {
          name: `Base pay against your ${name}`,
          info: name === 'target' || !pay.target ? 'US dollars only.' : undefined,
          note: money(pay[name], 'USD'),
          cell: (offer) => (offer.against[name] == null ? none : signed(offer.against[name], 'USD')),
        },
    ),
    dollars && {
      name: 'Where you would live',
      cell: (offer) =>
        offer.currency && offer.currency !== 'USD' ? none : offer.place ? <span className="font-normal">{places[offer.place]}</span> : <Missing offer={offer} name="place" onEdit={onEdit} />,
    },
    ...(dollars
      ? [
          { name: 'Federal and payroll tax', has: estimated, cell: tax('federal', 'payroll') },
          { name: 'State and city tax', has: estimated, cell: tax('state', 'city') },
          {
            name: 'Take-home, yearly',
            best: 'net',
            has: estimated,
            info: 'An estimate for a single filer paid as an employee, in US dollars, in the places listed. A contractor’s tax is higher.',
            cell: cash('net'),
          },
          baseline && { name: `In ${baseline} prices`, strong: true, best: 'adjusted', has: estimated, cell: cash('adjusted') },
        ]
      : []),
  ].filter((line) => line && (!line.has || offers.some(line.has)))
}

function Labelled({ label, className = '', children }) {
  return (
    <label className={`block text-[12px] font-medium text-muted ${className}`}>
      {label}
      {children}
    </label>
  )
}

const shown = (value) => (value == null ? '' : typeof value === 'number' ? value.toLocaleString('en-US', { maximumFractionDigits: 2 }) : value)

// one offer's figures. An application's go to it; only what changed is sent
function Form({ offer, focus, data, onSaved, onClose, onRemove }) {
  const names = ['base', 'currency', 'per', ...Object.keys(times), 'bonus', 'signOn', 'equity', 'years', 'place', 'due', ...(offer.lead ? [] : ['company', 'title'])]
  const [first] = useState(() => Object.fromEntries(names.map((name) => [name, shown(offer[name])])))
  const [values, setValues] = useState(first)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  const form = useRef(null)
  // after the dialog has opened, which puts the focus on its first button
  useEffect(() => form.current.elements[focus]?.focus(), [])
  const changed = Object.fromEntries(names.filter((name) => values[name] !== first[name]).map((name) => [name, values[name]]))
  const set = (fields) => setValues((all) => ({ ...all, ...fields }))
  const props = (name) => ({ name, value: values[name], onChange: (event) => set({ [name]: event.target.value }), className: `mt-1 ${input}` })
  const amount = (name, className) => (
    <Labelled key={name} label={fieldNames[name]} className={className}>
      <input data-no-dictation inputMode="decimal" maxLength={20} {...props(name)} />
    </Labelled>
  )

  function save(event) {
    event.preventDefault()
    if (offer.id && !Object.keys(changed).length) return onClose()
    setSaving(true)
    post(`/offers/${offer.id ? 'edit' : 'add'}`, { ...changed, ...(offer.id && { id: offer.id, version: offer.version }) }).then(onSaved, (error) => {
      setSaving(false)
      if (error.body?.error !== 'demo')
        setNotice(error.status === 409 ? 'This application changed elsewhere, so nothing was saved. Close this and open it again.' : (reasonOf(error) ?? 'Couldn’t save that. Try again.'))
    })
  }

  return (
    <Modal
      label={offer.id ? `Offer from ${offer.company}` : 'Add an offer'}
      onClose={onClose}
      mayClose={() => !Object.keys(changed).length || confirm('Close without saving?')}
      size="mx-0 mt-auto mb-0 w-full max-w-none sm:m-auto sm:w-[calc(100%-2rem)] sm:max-w-[520px]"
    >
      <form ref={form} onSubmit={save} className="flex max-h-[92dvh] flex-col overflow-hidden rounded-t-[20px] bg-white shadow-deck sm:rounded-[20px]">
        <header className="flex items-center justify-between gap-3 border-b border-line px-5 py-3.5">
          <h2 className="min-w-0 truncate text-[16px] font-semibold">{offer.id ? offer.company : 'Add an offer'}</h2>
          <Close onClick={(event) => event.target.closest('dialog').requestClose()} />
        </header>
        <div className="grid grid-cols-2 gap-3 overflow-y-auto px-5 py-4">
          {!offer.lead && (
            <>
              <Labelled label="Company">
                <input required maxLength={300} {...props('company')} />
              </Labelled>
              <Labelled label="Role title">
                <input maxLength={300} {...props('title')} />
              </Labelled>
            </>
          )}
          {offer.message && (
            <details className="col-span-2 text-[12.5px]">
              <summary className="cursor-pointer font-medium text-muted hover:text-ink">Offer message</summary>
              <p className="mt-2 max-h-40 overflow-y-auto rounded-xl bg-page px-3 py-2.5 leading-[1.5] wrap-anywhere whitespace-pre-wrap">{offer.message}</p>
            </details>
          )}
          <div className="col-span-2 grid grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)] items-end gap-2">
            {amount('base')}
            <Labelled label="Currency">
              <select required={Boolean(values.base)} {...props('currency')}>
                <option value="">Choose…</option>
                {data.currencies.map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </Labelled>
            <Labelled label="Per">
              <select required={Boolean(values.base)} {...props('per')}>
                <option value="">Choose…</option>
                {Object.keys(unitNames).map((name) => (
                  <option key={name}>{name}</option>
                ))}
              </select>
            </Labelled>
          </div>
          {offer.recorded && !values.base && (
            <p className="col-span-2 -mt-1 text-[12px] text-muted">
              Posted: {offer.recorded}{' '}
              {offer.single && (
                <button type="button" onClick={() => set({ base: shown(offer.single.base), currency: offer.single.currency ?? '', per: offer.single.per ?? '' })} className={`text-ink ${link}`}>
                  Use it
                </button>
              )}
            </p>
          )}
          {(data.units[values.per] ?? []).map((name) => amount(name, data.units[values.per].length === 1 ? 'col-span-2' : ''))}
          {amount('bonus')}
          {amount('signOn')}
          {amount('equity')}
          {amount('years')}
          {(!values.currency || values.currency === 'USD') && (
            <Labelled label="Where you would live">
              <select {...props('place')}>
                <option value="">Not listed</option>
                {Object.entries(data.places).map(([key, name]) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </select>
            </Labelled>
          )}
          <Labelled label="Answer by">
            <input type="date" {...props('due')} />
          </Labelled>
        </div>
        <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          {notice && (
            <div className="w-full">
              <Notice>{notice}</Notice>
            </div>
          )}
          {offer.id && !offer.lead && (
            <button type="button" onClick={onRemove} className="mr-auto text-[12px] font-medium text-muted hover:text-ink">
              Remove
            </button>
          )}
          <button type="button" onClick={(event) => event.target.closest('dialog').requestClose()} className={quiet}>
            Cancel
          </button>
          <button disabled={saving} className={`${primary} disabled:opacity-50`}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </footer>
      </form>
    </Modal>
  )
}

function Deadline({ offer, nearest, onEdit }) {
  if (!offer.due) return <Missing offer={offer} name="due" onEdit={onEdit} />
  const left = daysTo(offer.due)
  const text = left < 0 ? `${short(offer.due)}, ${-left}d late` : left === 0 ? 'Today' : short(offer.due)
  return offer.due === nearest && left <= soon ? <Chip tone="urgent">{text}</Chip> : <span className="font-normal">{text}</span>
}

function Comparison({ data, onEdit, onDecide }) {
  const { offers, highest } = data
  const nearest = offers.find((offer) => offer.due)?.due
  const best = Object.values(highest).some((ids) => ids.length)
  const row = 'grid grid-cols-[repeat(var(--offers),minmax(4.75rem,1fr))] border-t border-line sm:grid-cols-[11.5rem_repeat(var(--offers),minmax(9rem,1fr))]'
  const mark = '-mx-1 inline-block rounded-[5px] bg-progress/40 px-1'
  const name = 'col-span-full flex items-center px-1.5 pt-2 text-left text-meta sm:px-2 sm:sticky sm:left-0 sm:z-[1] sm:col-span-1 sm:bg-neutral sm:py-2.5'
  const value = 'min-w-0 px-1.5 pt-1 pb-2.5 text-[12.5px] leading-snug tabular-nums sm:px-3 sm:py-2.5 sm:text-[14px]'
  return (
    <Tile style={{ '--offers': offers.length }} className="mt-3 overflow-x-auto p-2! sm:max-w-[calc(13rem+var(--offers)*18rem)] sm:p-3!">
      <div role="table" aria-label="Offers compared" className="min-w-[calc(var(--offers)*4.75rem)] sm:min-w-[calc(11.5rem+var(--offers)*9rem)]">
        <div role="row" className={`${row} border-t-0`}>
          <span role="columnheader" className={`${name} text-muted ${best ? '' : 'max-sm:sr-only'}`}>
            {best && (
              <>
                <span className={mark}>Highest</span>
                <Info label="the highest">Marked among offers in the same currency, with salaries apart from hourly and daily pay. Totals are marked only when they count the same parts.</Info>
              </>
            )}
          </span>
          {offers.map((offer) => (
            <span key={offer.id} role="columnheader" className="min-w-0 px-1.5 pt-1 pb-3 text-left sm:px-3">
              {offer.lead ? (
                <a href={`#applications?lead=${encodeURIComponent(offer.id)}`} className="block text-[13px] leading-tight font-black break-words hyphens-auto hover:underline sm:text-title">
                  {offer.company}
                </a>
              ) : (
                <b className="block text-[13px] leading-tight font-black break-words hyphens-auto sm:text-title">{offer.company}</b>
              )}
              <span className="mt-0.5 line-clamp-3 text-[11px] leading-tight break-words text-muted sm:text-meta">{offer.title}</span>
              <button type="button" onClick={() => onEdit(offer)} aria-label={`Edit the ${offer.company} offer`} className={`mt-1 text-meta ${link}`}>
                Edit
              </button>
            </span>
          ))}
        </div>
        {[{ name: 'Answer by', cell: (offer) => <Deadline offer={offer} nearest={nearest} onEdit={onEdit} /> }, ...lines(data, onEdit)].map((line) => (
          <div key={line.name} role="row" className={row}>
            <span role="rowheader" className={`${name} ${line.strong ? 'font-bold' : 'font-medium text-muted'}`}>
              <span>
                {line.name}
                {line.note && <span className="font-normal whitespace-nowrap"> {line.note}</span>}
                {line.info && <Info label={line.name.toLowerCase()}>{line.info}</Info>}
              </span>
            </span>
            {offers.map((offer) => {
              const top = line.best && highest[line.best].includes(offer.id)
              return (
                <span key={offer.id} role="cell" className={`${value} ${line.strong || top ? 'font-bold' : 'font-medium'}`}>
                  {top ? <span className={mark}>{line.cell(offer, data.units)}</span> : line.cell(offer, data.units)}
                  {top && <span className="sr-only"> (highest)</span>}
                </span>
              )
            })}
          </div>
        ))}
        {offers.some((offer) => offer.lead) && (
          <div role="row" className={row}>
            <span role="rowheader" className={`${name} font-medium text-muted`}>
              Record your answer
            </span>
            {offers.map((offer) => (
              <span key={offer.id} role="cell" className="flex min-w-0 flex-wrap gap-1.5 px-1.5 pt-1 pb-2 sm:px-3 sm:py-2.5">
                {offer.lead &&
                  ['Accepted', 'Declined'].map((answer) => (
                    <button
                      key={answer}
                      type="button"
                      onClick={() => onDecide(offer, answer)}
                      aria-label={`${answer} the ${offer.company} offer`}
                      className={`rounded-[8px] px-1.5 py-1.5 text-meta font-bold sm:px-2.5 transition-colors pointer-coarse:min-h-11 ${answer === 'Accepted' ? 'bg-decide text-page hover:bg-decide/85' : 'bg-page hover:bg-pill'}`}
                    >
                      {answer}
                    </button>
                  ))}
              </span>
            ))}
          </div>
        )}
      </div>
    </Tile>
  )
}

export default function Offers() {
  const offers = useResource('/offers')
  const [editing, setEditing] = useState(null)
  const [busy, setBusy] = useState(false)
  const { toasts, undo, offer: undoable, dismiss, notify } = useVerdicts({})
  const data = offers.data

  useEffect(() => {
    const onKey = (event) => {
      if (event.key.toLowerCase() !== 'u' || event.metaKey || event.ctrlKey || event.altKey || event.repeat || event.target.closest('input, textarea, select, dialog')) return
      undo()
    }
    addEventListener('keydown', onKey)
    return () => removeEventListener('keydown', onKey)
  })

  const failed = (text) => (error) => error.body?.error !== 'demo' && notify(text)
  const saved = (view) => {
    setEditing(null)
    offers.show(view)
  }

  function decide(offer, answer) {
    if (busy) return
    setBusy(true)
    const path = `/leads/${encodeURIComponent(offer.id)}`
    const requestId = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
    post(`${path}/event`, { type: 'closed', note: `${answer} the offer`, requestId, version: offer.version })
      .then((lead) => {
        undoable(`${answer}: ${offer.company}`, () => post(`${path}/undo`, { requestId, version: lead.version }).then(offers.reload))
        return offers.reload()
      }, (error) => {
        failed(`Couldn’t record that for ${offer.company}.`)(error)
        return offers.reload()
      })
      .finally(() => setBusy(false))
  }

  const remove = (offer) =>
    post('/offers/remove', { id: offer.id }).then((view) => {
      saved(view)
      undoable(`Removed ${offer.company}`, () => post('/offers/add', offer).then(offers.show))
    }, failed(`Couldn’t remove ${offer.company}.`))

  return (
    <div className="animate-rise">
      <a href="#applications" className={`text-meta ${link}`}>
        Applications
      </a>
      <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-[24px] leading-tight font-black tracking-[-0.03em]">Offers</h1>
        {data && (
          <Button onClick={() => setEditing({ offer: {}, focus: 'company' })} variant="quiet">
            Add an offer
          </Button>
        )}
      </div>
      {offers.loading ? (
        <Tile aria-busy="true" aria-label="Loading offers" className="skeleton mt-3 h-72" />
      ) : offers.error ? (
        <Tile className="mt-3">
          <Failure what="your offers" retry={offers.retry} />
        </Tile>
      ) : data.offers.length ? (
        <Comparison data={data} onEdit={(offer, focus) => setEditing({ offer, focus })} onDecide={decide} />
      ) : (
        <Tile className="mt-3">
          <p>No offers yet. Move an application to Offer and it appears here.</p>
        </Tile>
      )}
      {data?.offers.length > 0 && !data.pay.target && !data.pay.floor && (
        <a href="#settings/profile" className={`mt-3 inline-block text-meta ${link}`}>
          Set your pay target
        </a>
      )}
      {editing && <Form offer={editing.offer} focus={editing.focus} data={data} onSaved={saved} onClose={() => setEditing(null)} onRemove={() => remove(editing.offer)} />}
      <Toasts toasts={toasts} undoWindow={undoWindow} onUndo={undo} onClose={dismiss} />
    </div>
  )
}
