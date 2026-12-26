import { lazy, Suspense, useEffect, useState } from 'react'
import Info from './Info'
import { undoWindow, useVerdicts } from './actions'
import { post, useResource, useSponsored } from './api'
import { useForm } from './Apply'
import Connections from './Connections'
import { EventForm, TextForm, Timeline } from './LeadDrawer'
import Modal, { Close, input } from './Modal'
import { ReferralChip, warm } from './Referrals'
import { Badge, Breakdown, explained } from './Score'
import Sponsor, { disclosed, tierChips, tierOf } from './Sponsor'
import { short, today } from './stages'
import Tailor from './Tailor'
import Unpublished from './editor/Unpublished'
import useSentResume from './SentResume'
import { number, plural } from './terms'
import Toasts from './Toast'
import { Arrow, Failure, Researched } from './ui'
import { BigNumber, Button, Chip, Label, Segmented, Tile } from './ui/bento'
import useWide from './useWide'
import { trust, vetOf } from './vet/match'

const WhoToAsk = lazy(() => import('./People').then((module) => ({ default: module.WhoToAsk })))
const Summary = lazy(() => import('./People').then((module) => ({ default: module.Summary })))
const RolePrep = lazy(() => import('./prep/Roles'))

const sections = { overview: 'Overview', tailor: 'Tailor', who: 'Who to ask', prep: 'Prep', notes: 'Notes and timeline' }
const sectionOf = () => {
  const asked = new URLSearchParams(location.hash.split('?')[1] ?? '').get('tab')
  return asked in sections ? asked : 'overview'
}
const link = 'tap font-semibold underline decoration-current/30 underline-offset-2 hover:decoration-current'
const loading = <Tile aria-busy="true" aria-label="Loading" className="skeleton h-48" />

function Research({ job }) {
  const facts = [
    ['Visa wording', job.researchVisa || 'Nothing recorded'],
    ['Suggested next step', job.researchNext],
    ['Found through', job.researchSource],
  ].filter(([, value]) => value)
  return (
    <Tile className="lg:col-span-2">
      <Label as="h2">Found by research</Label>
      {job.researchClosed && (
        <p className="mt-3 rounded-[10px] bg-amber-50 px-3 py-2 text-meta text-amber-900 ring-1 ring-amber-200">
          The board scan dropped this posting ({job.researchClosed}). Check that it is still open.
        </p>
      )}
      {job.researchNotes && <p className="mt-3 max-w-[72ch] leading-[1.6] break-words">{job.researchNotes}</p>}
      <dl className="mt-3 grid gap-3 sm:grid-cols-3">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="text-meta text-muted">{label}</dt>
            <dd className="mt-0.5 break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </Tile>
  )
}

function Overview({ job }) {
  const sponsored = useSponsored()
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      {job.gone && job.posting === 'closed' && (
        <p role="status" className="rounded-[10px] bg-white px-4 py-3 ring-1 ring-tile-line ring-inset lg:col-span-2">
          This posting has left the job boards.
        </p>
      )}
      {job.researchId && <Research job={job} />}
      {(job.judge || job.reasons.length > 0) && <Tile>
        <Label as="h2">Why this one</Label>
        <ul className="mt-3 space-y-1.5">
          {job.judge && (
            <li className="rounded-[10px] bg-page px-3 py-2.5">
              <Badge read={job.judge} />
              <p className="mt-1">{job.judge.reason}</p>
            </li>
          )}
          {job.reasons.map((reason) => (
            <li key={reason} className={reason === job.caveat ? 'font-semibold text-amber-800' : ''}>
              {reason === job.caveat ? 'Caution: ' : '· '}
              {reason}
            </li>
          ))}
        </ul>
      </Tile>}
      <Tile>
        <Label as="h2" className="mb-3">
          Score breakdown
          <Info label="the match score">{explained}</Info>
        </Label>
        <Breakdown job={job} columns="grid-cols-1 sm:grid-cols-2" />
      </Tile>
      {sponsored && (
        <Tile className="lg:col-span-2">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <Label as="h2">H-1B sponsor</Label>
            {job.dol && <span className="text-meta text-muted">{disclosed(job.dol)}</span>}
          </div>
          <div className="relative mt-3">
            <Sponsor sponsor={job.sponsor} dol={job.dol} company={job.company} count />
          </div>
          {job.dol?.roles?.length > 0 && (
            <ul className="mt-3 grid gap-1 text-meta text-muted sm:grid-cols-3">
              {job.dol.roles.map((item) => (
                <li key={item.title}>
                  <b className="font-semibold text-ink">{number(item.count)}</b> {item.title.toLowerCase()}, median ${number(item.wage)}
                </li>
              ))}
            </ul>
          )}
        </Tile>
      )}
      <Tile className="lg:col-span-2">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <Label as="h2">Posting</Label>
          <span className="text-meta text-muted">{job.source}</span>
        </div>
        {job.descriptionCut && (
          <p className="mt-3 rounded-[10px] bg-amber-50 px-3 py-2 text-meta text-amber-900 ring-1 ring-amber-200">The stored text was cut short. Open the posting for the rest.</p>
        )}
        <p className="mt-3 max-w-[72ch] leading-[1.6] whitespace-pre-line">{job.description || 'No posting text stored for this role.'}</p>
      </Tile>
    </div>
  )
}

function Who({ job, onChange }) {
  const overview = useResource('/people')
  return (
    <div className="flex flex-col gap-3">
      <Tile className="flex flex-col gap-3">
        <p className="relative flex flex-wrap items-center gap-x-4 gap-y-2">
          {warm(job.referral) && <ReferralChip referral={job.referral} />}
          <Connections job={job} />
          {job.referral?.search && (
            <a href={job.referral.search} target="_blank" rel="noopener" className={link}>
              Search LinkedIn
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
        </p>
        {overview.data && <Summary overview={overview.data} />}
      </Tile>
      <WhoToAsk
        id={job.id}
        onChange={() => {
          overview.reload()
          onChange()
        }}
      />
    </div>
  )
}

function Notes({ job, lead, onChange, onSave }) {
  const [notice, setNotice] = useState(null)
  const send = (path, body) =>
    post(path, { ...body, version: lead.version ?? 0 }).then(
      () => {
        setNotice(null)
        onChange()
        return true
      },
      (error) => {
        setNotice(error.status === 409 ? 'This role changed elsewhere. The latest version is loaded, so check it and save again.' : 'Couldn’t save that. Try again.')
        onChange()
        return false
      },
    )
  if (!lead)
    return (
      <Tile className="flex flex-col items-start gap-3">
        <p>Notes, a reply draft and the timeline are kept once the role is saved or applied to.</p>
        <Button variant="decide" onClick={() => onSave(job)}>
          Save this role
        </Button>
      </Tile>
    )
  const edit = (row, fields) => send('/leads', { id: row.id, ...fields })
  return (
    <div className="grid items-start gap-3 lg:grid-cols-2">
      {notice && (
        <p role="alert" className="rounded-[10px] bg-amber-50 px-3 py-2 text-meta text-amber-900 ring-1 ring-amber-200 lg:col-span-2">
          {notice}
        </p>
      )}
      <div className="flex flex-col gap-3">
        <Tile>
          <Label as="h2" className="mb-3">
            Notes
          </Label>
          <TextForm lead={lead} name="notes" label="Notes" rows={5} placeholder="Contacts, referral, what to mention…" onEdit={edit} />
        </Tile>
        <Tile>
          <Label as="h2" className="mb-3">
            Reply draft
          </Label>
          <TextForm lead={lead} name="draft" label="Draft" rows={6} placeholder="The message you plan to send" copy onEdit={edit} />
        </Tile>
      </div>
      <Tile>
        <Label as="h2" className="mb-3">
          Timeline
        </Label>
        <EventForm lead={lead} onRecord={(row, body) => send(`/leads/${encodeURIComponent(row.id)}/event`, body)} />
        <Timeline lead={lead} onWithdraw={(row, body) => send(`/leads/${encodeURIComponent(row.id)}/withdraw`, body)} />
      </Tile>
    </div>
  )
}

function Applied({ id, uploaded, fromForm, onRecord, onCancel }) {
  const [at, setAt] = useState(today)
  const [resume, picker] = useSentResume(`${input} w-auto max-w-[220px] text-ink`, uploaded, fromForm ? 'none' : 'tailored')
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        onRecord(at === today() ? undefined : at, resume)
      }}
      className="flex flex-wrap items-center gap-2"
    >
      <label className="flex items-center gap-2 font-semibold">
        Applied on
        <input type="date" required max={today()} value={at} onChange={(event) => setAt(event.target.value)} className={`${input} w-[150px] text-ink`} />
      </label>
      {picker && (
        <label className="flex flex-wrap items-center gap-2 font-semibold">
          Résumé you sent
          {picker}
        </label>
      )}
      <Unpublished id={id} className="order-last basis-full" />
      <Button type="submit">Record</Button>
      <Button variant="ghost" onClick={onCancel} className="text-page hover:bg-white/10">
        Cancel
      </Button>
    </form>
  )
}

function Side({ job, people, vetted, onPick }) {
  const sponsored = useSponsored()
  const found = people?.people ?? []
  const key = job.referral?.key ?? job.company
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-1">
      <Tile tone="progress">
        <Label>Match</Label>
        <BigNumber value={job.score ?? '–'} className="mt-2" />
        <p className="mt-2 font-bold">{job.judge ? `AI fit: ${job.judge.fit}` : 'No AI read yet'}</p>
        <button onClick={() => onPick('overview')} className={`mt-1 text-meta ${link}`}>
          Why this score
        </button>
      </Tile>
      <Tile className="lg:order-last">
        <Label>Company</Label>
        <p className="mt-2 text-title font-black tracking-[-0.02em]">{vetted ? `Trust: ${trust[vetted.level] ?? 'not enough to check'}` : 'Background not checked'}</p>
        {sponsored && <p className="mt-1">H-1B: {tierChips[tierOf(job.sponsor)]}</p>}
        <a href={`#companies/${encodeURIComponent(key)}`} className={`mt-1 inline-block text-meta ${link}`}>
          Full company page
        </a>
      </Tile>
      <Tile tone="people" className="col-span-2 lg:col-span-1">
        <Label>Who to ask</Label>
        {people ? (
          found.length ? (
            <ul className="mt-2">
              {found.slice(0, 2).map((person) => (
                <li key={person.id} className="truncate">
                  <b className="font-extrabold">{person.name}</b>
                  {person.headline && <span className="opacity-85"> · {person.headline}</span>}
                </li>
              ))}
              {found.length > 2 && <li className="opacity-85">+{found.length - 2} more</li>}
            </ul>
          ) : (
            <p className="mt-2">{people.nearby.length ? `You already know ${plural(people.nearby.length, 'person', 'people')} at ${job.company}` : 'Nobody found yet'}</p>
          )
        ) : (
          <div className="mt-2 h-10 animate-pulse rounded-[8px] bg-white/15" />
        )}
        <button onClick={() => onPick('who')} className={`mt-1 text-meta ${link}`}>
          Open who to ask
        </button>
      </Tile>
    </div>
  )
}

// one role in full at #role/<id>?tab=…: a page from 640px and a sheet on a phone. Overview, Tailor, Who to ask, Prep, and
// Notes and timeline are its sections; Pass, Save and Record applied keep the undo toast Today and Find use
export default function Role({ id, onClose, onApply, recording = false }) {
  const wide = useWide()
  const role = useResource(`/role/${encodeURIComponent(id)}`)
  const leads = useResource('/leads')
  const people = useResource(`/people/role/${encodeURIComponent(id)}`)
  const vetted = vetOf(useResource('/vet').data?.history, role.data?.company ?? '')
  const [section, setSection] = useState(sectionOf)
  // a second link to the same section, to open the role's copy in it, starts the section again
  const [visit, setVisit] = useState(0)
  const [applying, setApplying] = useState(recording)
  const form = useForm(id)
  const refresh = () => {
    role.reload()
    leads.reload()
    people.reload()
  }
  const { done, toasts, act, undo, dismiss, reason, reopen } = useVerdicts({ where: 'this role', onChange: refresh })
  useEffect(() => {
    const sync = () => {
      setSection(sectionOf())
      setVisit((count) => count + 1)
    }
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [])
  useEffect(() => void (role.data && (document.title = `${role.data.title} · ${role.data.company} · Jobbuffet`)), [role.data])
  const pick = (name) => {
    history.replaceState(history.state, '', `#role/${encodeURIComponent(id)}${name === 'overview' ? '' : '?tab=' + name}`)
    setSection(name)
  }
  const lead = leads.data?.find((row) => row.id === id)
  // a role in Applications that isn't in the feed, because its posting left or it was added by hand, opens from its lead
  const job = role.data ?? (role.error?.status === 404 && lead ? { reasons: [], factors: [], ...lead, gone: true } : null)
  const status = job && (id in done ? done[id] : job.status)
  const applied = Boolean(lead?.appliedAt) || status === 'Applied'
  const stage = lead?.stage ?? status
  const count = people.data?.people.length

  const body = !job && role.error && (leads.data || leads.error) ? (
    <Tile className="py-10">
      <h1 className="mb-3 text-title font-black">This role isn’t in the feed any more</h1>
      <Failure what="this role" retry={role.retry} />
    </Tile>
  ) : !job ? (
    <div aria-busy="true" aria-label="Loading the role" className="grid gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Tile tone="decide" className="h-64 animate-pulse" />
      <Tile className="skeleton h-64" />
    </div>
  ) : (
    <div className="flex flex-col gap-3">
      <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,2fr)_minmax(260px,1fr)]">
        <Tile tone="decide" className="flex flex-col gap-4">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <Label>
                <a href={`#companies/${encodeURIComponent(job.referral?.key ?? job.company)}`} className="hover:underline">
                  {job.company}
                </a>{' '}
                · Role workspace
              </Label>
              <h1 className="mt-1.5 text-heading leading-[1.1] font-black tracking-[-0.03em] text-balance sm:text-[length:var(--text-page)]">{job.title}</h1>
              <p className="mt-1.5 text-[#c8c8c2]">
                {job.location || 'Location not listed'}
                {job.pay && ` · ${job.pay}`}
                {job.posted && ` · posted ${short(job.posted)}`}
              </p>
              {job.researchId && (
                <p className="mt-2 flex">
                  <Researched dark />
                </p>
              )}
            </div>
            {stage && (
              <Chip tone="progress" className="mt-0.5 uppercase">
                {stage}
                {job.reason && status === 'Passed' && `: ${job.reason}`}
              </Chip>
            )}
            <span className="rounded-full bg-white">
              <Close onClick={onClose} />
            </span>
          </div>
          <Segmented
            label="Sections"
            value={section}
            onChange={pick}
            options={Object.entries(sections).map(([value, label]) => ({ value, label: value === 'who' && count ? `${label} · ${count}` : label }))}
          />
          {applying && (leads.data || leads.error) ? (
            <Applied
              id={id}
              uploaded={lead?.uploaded}
              fromForm={recording}
              onCancel={() => setApplying(false)}
              onRecord={(at, resume) => {
                setApplying(false)
                act('apply', job, { at, lead, resume })
              }}
            />
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              {status === 'Passed' ? (
                <Button variant="quiet" onClick={() => reopen(job)}>
                  Restore
                </Button>
              ) : (
                !lead &&
                !status && (
                  <>
                    <Button variant="quiet" onClick={() => act('pass', job)}>
                      Pass
                    </Button>
                    <Button variant="quiet" onClick={() => act('save', job)}>
                      Save
                    </Button>
                  </>
                )
              )}
              {applied ? (
                <span className="font-semibold text-[#c8c8c2]">Applied{lead?.appliedAt && ` ${short(lead.appliedAt)}`}</span>
              ) : (
                status !== 'Passed' && (
                  <>
                    {form && <Button onClick={() => onApply(job)}>Apply</Button>}
                    <Button variant={form ? 'quiet' : 'primary'} onClick={() => setApplying(true)}>
                      Record applied
                    </Button>
                  </>
                )
              )}
              {stage === 'Offer' && (
                <Button as="a" href="#offers">
                  Decide
                </Button>
              )}
              {job.url && (
                <Button as="a" variant="quiet" href={job.url} target="_blank" rel="noopener">
                  Posting
                  <Arrow />
                  <span className="sr-only"> (opens in a new tab)</span>
                </Button>
              )}
            </div>
          )}
        </Tile>
        <Side job={job} people={people.data} vetted={vetted} onPick={pick} />
      </div>
      <Suspense fallback={loading}>
        {section === 'overview' && <Overview job={job} />}
        {section === 'tailor' && <Tailor key={visit} inline id={id} job={job} status={applied ? 'Applied' : stage} onRecord={(kind, options) => act(kind, job, options)} />}
        {section === 'who' && <Who job={job} onChange={people.reload} />}
        {section === 'prep' && <RolePrep id={id} />}
        {section === 'notes' && <Notes job={job} lead={lead} onChange={leads.reload} onSave={(row) => act('save', row)} />}
      </Suspense>
      <Toasts toasts={toasts} undoWindow={undoWindow} onUndo={undo} onClose={dismiss} onReason={reason} />
    </div>
  )

  if (wide) return <div className="animate-rise">{body}</div>
  return (
    <Modal label={job ? `${job.title} at ${job.company}` : 'Role'} onClose={onClose} size="mx-0 mt-auto mb-0 h-[94dvh] max-h-none w-full max-w-none">
      <div className="h-full overflow-y-auto overscroll-contain rounded-t-[20px] bg-page p-3 pb-[max(1rem,env(safe-area-inset-bottom))]">{body}</div>
    </Modal>
  )
}
