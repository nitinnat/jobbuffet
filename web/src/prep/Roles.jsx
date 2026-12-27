import { useEffect, useRef, useState } from 'react'
import AddResume from '../AddResume'
import { post, useResource, useSponsored } from '../api'
import Confirm from '../Confirm'
import { moment, upcoming } from '../Interviews'
import { Notice, input, quiet } from '../Modal'
import { dayOf, outcomes, rounds, short, tiers } from '../stages'
import { Card, Failure } from '../ui'
import { useDraft } from '../useUnsaved'
import { Empty, heading, href, lead, link, pill, poll, settings } from './shared'

const marks = { gap: 'bg-amber-400', partial: 'bg-amber-200', covered: 'bg-lime', unchecked: 'bg-white shadow-[inset_0_0_0_1.5px_#9aa1ad]' }
const count = (value) => value.toLocaleString('en-US')

function Requirements({ role, stories }) {
  const { items, source, cut } = role.coverage
  const groups = [
    ['gap', 'Prepare an answer for', 'Not on your résumé. Have an honest line ready: the closest thing you have done.'],
    ['partial', 'You can evidence part of', null],
    ['covered', 'You can evidence', null],
    ['unchecked', 'Check yourself', null],
  ]
    .map(([status, title, note]) => [status, title, note, items.filter((item) => item.status === status)])
    .filter(([, , , rows]) => rows.length)
  const used = stories
    .map((story) => [story, items.filter((item) => item.story === story.id).length])
    .filter(([, uses]) => uses)
    .sort(([, a], [, b]) => b - a)
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="text-[14px] font-semibold">What the posting asks for</h3>
        {items.length > 0 && (
          <span className="text-[12px] text-muted">
            {groups.map(([status, , , rows]) => `${rows.length} ${status === 'gap' ? (rows.length === 1 ? 'gap' : 'gaps') : { covered: 'covered', partial: 'partly covered' }[status] ?? 'to check'}`).join(' · ')}
          </span>
        )}
      </div>
      {items.length === 0 ? (
        <Empty title={source === 'absent' ? 'No posting text saved for this role' : 'No requirement lines found in the posting'}>
          There is nothing to check the résumé against. Open the posting and keep what it asks for in the notes.
        </Empty>
      ) : (
        groups.map(([status, title, note, rows]) => (
          <section key={status} className="mt-5 border-t border-line pt-4">
            <h4 className={heading}>{title}</h4>
            {note && <p className="mt-1 text-[12.5px] text-muted">{note}</p>}
            <ul className="mt-3 flex flex-col gap-3.5">
              {rows.map((item) => (
                <li key={item.text} className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3">
                  <i className={`mt-[5px] size-2 rounded-full ${marks[status]}`} />
                  <div>
                    <p className="leading-[1.45] font-medium">
                      {item.text}
                      {item.kind === 'preferred' && <span className="ml-2 text-[11.5px] font-normal text-muted">Preferred</span>}
                    </p>
                    {item.missing.length > 0 && <p className="mt-1 text-[12.5px] text-amber-900">Not on the résumé: {item.missing.join(', ')}</p>}
                    {item.note && <p className="mt-1 text-[12.5px] text-muted">{item.note}</p>}
                    {item.evidence && (
                      <p className="mt-1.5 border-l-2 border-line pl-3 text-[12.5px] text-muted">
                        <span className="line-clamp-2">{item.evidence}</span>
                        {item.story && (
                          <a href={href({ story: item.story })} className={`mt-1 inline-block text-ink print:hidden ${link}`}>
                            Open the story
                          </a>
                        )}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
      {cut && <p className="mt-4 text-[12px] text-muted">The saved posting text is cut short, so later requirements may be missing.</p>}
      {used.length > 0 && (
        <section className="mt-5 border-t border-line pt-4">
          <h4 className={heading}>Stories to lead with</h4>
          <ul className="mt-2.5 flex flex-col gap-1.5">
            {used.slice(0, 3).map(([story, uses]) => (
              <li key={story.id}>
                <a href={href({ story: story.id })} className="flex flex-wrap items-center gap-x-2.5 rounded-xl bg-page px-3 py-2.5 transition-colors hover:bg-pill">
                  <i className={`size-1.5 flex-none rounded-full ${story.ready ? 'bg-lime' : 'bg-amber-400'}`} />
                  <b className="min-w-0 flex-1 truncate font-semibold">{lead(story.bullet)}</b>
                  <span className="w-full pl-4 text-[12px] text-muted sm:w-auto sm:pl-0">
                    backs {uses} {uses === 1 ? 'requirement' : 'requirements'} · {story.ready ? 'written' : 'to write'}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Card>
  )
}

function Checklist({ role, items, onSave }) {
  const [pending, setPending] = useState(null)
  const checklist = { ...role.checklist, ...pending }
  const done = items.filter((item) => checklist[item.key]).length
  return (
    <Card>
      <h3 className="flex items-baseline justify-between text-[14px] font-semibold">
        Before the call
        <span className="text-[12px] font-medium text-muted tabular-nums">
          {done} of {items.length}
        </span>
      </h3>
      <span aria-hidden="true" className="mt-2.5 block h-1.5 rounded-full bg-line">
        <i className="warm-gradient block h-1.5 rounded-full transition-[width] duration-300" style={{ width: `${(100 * done) / items.length}%` }} />
      </span>
      <ul className="mt-2">
        {items.map((item) => (
          <li key={item.key} className="border-b border-line last:border-0">
            <label className="flex cursor-pointer gap-3 py-3 print:py-1.5">
              <input
                type="checkbox"
                checked={Boolean(checklist[item.key])}
                disabled={Boolean(pending)}
                onChange={(event) => {
                  const change = { [item.key]: event.target.checked }
                  setPending(change)
                  onSave({ checklist: change }).then(() => setPending(null))
                }}
                className="mt-0.5 size-4 flex-none accent-ink"
              />
              <span>
                <b className={`block font-semibold ${checklist[item.key] ? 'text-muted line-through decoration-[#9aa1ad]' : ''}`}>{item.label}</b>
                <span className="mt-0.5 block text-[12.5px] text-muted print:hidden">{item.hint}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
    </Card>
  )
}

// the role's notes are the lead's own, the same text as in its Applications drawer; the company notes cover every role there
function Notes({ title, note, draftKey, text, onSave }) {
  const draft = useDraft(draftKey, text)
  return (
    <Card className={text ? '' : 'print:hidden'}>
      <h3 className="text-[14px] font-semibold">{title}</h3>
      {note && <p className="mt-1 text-[12.5px] text-muted print:hidden">{note}</p>}
      <p className="mt-2 hidden whitespace-pre-wrap print:block">{text}</p>
      <form
        className="mt-3 print:hidden"
        onSubmit={(event) => {
          event.preventDefault()
          onSave(draft.value)
        }}
      >
        <textarea
          aria-label={title}
          rows={6}
          maxLength={8000}
          value={draft.value}
          onChange={(event) => draft.set(event.target.value)}
          placeholder="What the recruiter said, the interview stages, who you will meet, your “why this company”…"
          className={`${input} min-h-[120px] resize-y leading-[1.5] [field-sizing:content]`}
        />
        <div className="mt-2 flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
          <span role="status" className="mr-auto text-[12px] text-muted">
            {draft.restored ? 'Unsaved draft restored' : draft.dirty ? 'Unsaved, kept in this browser' : 'Kept on this computer only.'}
          </span>
          {draft.dirty && (
            <Confirm question="Discard these changes?" action="Discard" onConfirm={draft.discard} className="text-[12px] font-medium text-muted hover:text-ink">
              Discard
            </Confirm>
          )}
          <button disabled={!draft.dirty} className={`${quiet} disabled:cursor-default disabled:opacity-50 disabled:hover:bg-page`}>
            Save notes
          </button>
        </div>
      </form>
    </Card>
  )
}

function Rounds({ lead }) {
  const next = upcoming([lead])[0]?.round
  const interviews = lead.interviews ?? []
  // an interview recorded in the timeline by hand; a logged round leaves an entry of its own there
  const recorded = (lead.events ?? []).filter(
    (event) => event.type === 'interview' && event.at && !event.request?.startsWith('round-') && !interviews.some((round) => round.at.slice(0, 10) === dayOf(event.at)),
  )
  return (
    <Card>
      <h3 className="flex flex-wrap items-baseline justify-between gap-x-3 text-[14px] font-semibold">
        Interviews
        <a href={`#applications?lead=${encodeURIComponent(lead.id)}`} className={`text-[12px] font-medium print:hidden ${link}`}>
          {interviews.length ? 'Edit in Applications' : 'Log a round in Applications'}
        </a>
      </h3>
      {interviews.length + recorded.length > 0 ? (
        <ol className="mt-3 flex flex-col gap-2.5">
          {interviews.map((round) => (
            <li key={round.id} className={`rounded-xl px-3.5 py-2.5 ${round === next ? 'bg-ink text-white' : 'bg-page'}`}>
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <b className="font-semibold">
                  {rounds[round.kind]}
                  {round === next && <span className="ml-2 text-[11px] font-medium tracking-[0.1em] text-warm uppercase">Next</span>}
                </b>
                <span className={`text-[12px] ${round === next ? 'text-deck-muted' : 'text-muted'}`}>{outcomes[round.outcome]}</span>
              </p>
              <p className={`mt-0.5 text-[12.5px] ${round === next ? 'text-deck-muted' : 'text-muted'}`}>
                {moment(round.at)}
                {round.interviewers.length > 0 && ` · ${round.interviewers.join(', ')}`}
              </p>
              {round.notes && <p className="mt-1 text-[12.5px] break-words whitespace-pre-wrap">{round.notes}</p>}
            </li>
          ))}
          {recorded.map((event, index) => (
            <li key={index} className="rounded-xl bg-page px-3.5 py-2.5">
              <p className="flex flex-wrap items-baseline justify-between gap-x-3">
                <b className="font-semibold">Interview</b>
                <span className="text-[12px] text-muted">{short(event.at)}</span>
              </p>
              {event.note && <p className="mt-1 text-[12.5px] break-words whitespace-pre-wrap">{event.note}</p>}
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-muted">No rounds logged yet. Add them on the role in Applications and they show here.</p>
      )}
    </Card>
  )
}

function Visa({ role, line }) {
  const sponsored = useSponsored()
  if (!sponsored) return null
  const sponsor = role.sponsor
  const stated = role.visaText || (role.visa && role.visa !== 'Unknown' ? role.visa : null)
  return (
    <Card>
      <h3 className="text-[14px] font-semibold">Sponsorship</h3>
      {sponsor?.filings ? (
        <>
          <p className="mt-3 flex items-center gap-2 font-medium">
            <i className={`size-2 rounded-full ${tiers[sponsor.tier]?.[1] ?? 'bg-[#c5c9d1]'}`} />
            {tiers[sponsor.tier]?.[0] ?? 'H-1B record'}
          </p>
          <dl className="mt-3 grid grid-cols-3 gap-2">
            {[
              ['Filings', count(sponsor.filings)],
              ['AI roles', count(sponsor.aiFilings ?? 0)],
              ['Median AI pay', sponsor.medianWage ? `$${Math.round(sponsor.medianWage / 1000)}k` : '–'],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-page px-3 py-2.5">
                <dt className="text-[11.5px] text-muted">{label}</dt>
                <dd className="mt-px text-[15px] font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : (
        <p className="mt-3 text-muted">
          {sponsor?.tier === 'none' ? 'Their stated policy rules out H-1B transfers.' : 'Not in the filings on record. That is a gap in the data, not a sign that they do not sponsor. Ask the recruiter early.'}
        </p>
      )}
      {stated && (
        <p className="mt-3 text-[12.5px] text-muted">
          <span className="font-medium text-ink">Stated: </span>
          {stated}
        </p>
      )}
      <h4 className={`mt-4 border-t border-line pt-4 ${heading}`}>If they ask about work authorization</h4>
      <blockquote className="mt-2 rounded-xl bg-page px-3.5 py-3 leading-[1.5] font-medium">{line}</blockquote>
    </Card>
  )
}

function Likely({ likely, prep }) {
  const labels = Object.fromEntries(prep.themes.map((theme) => [theme.key, theme.label]))
  return (
    <div className="mt-4 rounded-xl bg-page px-3.5 py-3">
      <h3 className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
        <span className={heading}>Likely questions from the posting</span>
        <span className="text-[11.5px] text-muted">Drafted by {likely.model}</span>
      </h3>
      <ol className="mt-2 space-y-3">
        {likely.questions.map((question, index) => {
          const practice = question.theme && prep.prompts.find((prompt) => prompt.tags.includes(question.theme))
          return (
            <li key={question.question} className="grid grid-cols-[16px_minmax(0,1fr)] gap-x-2">
              <span className="pt-px text-[12px] text-muted tabular-nums">{index + 1}</span>
              <div className="min-w-0">
                <p className="leading-[1.45] font-medium">{question.question}</p>
                {(question.theme || question.basis) && (
                  <p className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] text-muted">
                    {question.theme &&
                      (practice ? (
                        <a href={href({ view: 'questions', prompt: practice.id })} className={`${pill} bg-white text-ink hover:bg-pill print:bg-transparent`}>
                          {labels[question.theme]}
                        </a>
                      ) : (
                        <span className={`${pill} bg-white`}>{labels[question.theme]}</span>
                      ))}
                    {question.basis && <span className="min-w-0 break-words">“{question.basis}”</span>}
                  </p>
                )}
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

function Expected({ role, prep, reload }) {
  const [draft, setDraft] = useState(null)
  const path = `/prep/likely/${encodeURIComponent(role.id)}`
  const [asked, setAsked] = useState(null)
  const open = prep.llm && role.text && !role.likely
  // on its own only while the fit read's switch is on; otherwise once per press
  const wanted = open && (prep.auto || asked === path)
  useEffect(() => {
    if (!wanted) return
    let live = true
    setDraft({ state: 'running' })
    post(path, {})
      .then(() => poll(path))
      .then(
        (found) => live && (found.state === 'done' ? reload() : setDraft(found)),
        (error) => live && setDraft({ state: 'failed', error: error.body?.error ?? 'Couldn’t reach the server.' }),
      )
    return () => {
      live = false
    }
  }, [path, wanted, reload])
  if (role.likely) return <Likely likely={role.likely} prep={prep} />
  const expect = prep.prompts.filter((prompt) => role.expect.includes(prompt.id)).sort((a, b) => role.expect.indexOf(a.id) - role.expect.indexOf(b.id))
  const note = !prep.llm
    ? <>AI questions from the posting are off. Turn them on in {settings}.</>
    : draft?.state === 'running'
      ? 'Drafting five likely questions from the posting…'
      : draft?.state === 'failed' && <>Couldn’t draft questions from the posting: {draft.error} Check the provider in {settings}.</>
  return (
    <div className="mt-4 rounded-xl bg-page px-3.5 py-3">
      <h3 className={heading}>{expect.length ? 'Questions the posting points to' : role.opener && role.text ? `A question for ${role.target} roles` : 'Questions'}</h3>
      {expect.length ? (
        <ol className="mt-1.5 space-y-1.5">
          {expect.map((prompt) => (
            <li key={prompt.id}>
              <a href={href({ view: 'questions', prompt: prompt.id })} className="leading-[1.45] font-medium underline-offset-2 hover:underline">
                {prompt.prompt}
              </a>
            </li>
          ))}
        </ol>
      ) : role.text ? (
        <p className="mt-1 leading-[1.45] font-medium">{role.opener ?? 'None found in the posting'}</p>
      ) : (
        <p className="mt-1 text-muted">No posting text is saved for this role, so there is nothing to draw questions from.</p>
      )}
      {open && !wanted && (
        <button type="button" onClick={() => setAsked(path)} className={`${quiet} mt-2.5 bg-white py-1.5 text-[12.5px] print:hidden`}>
          Draft likely questions
        </button>
      )}
      {note && (
        <p role="status" className={`mt-2.5 border-t border-line pt-2 text-[12px] print:hidden ${draft?.state === 'failed' ? 'text-amber-900' : 'text-muted'}`}>
          {note}
        </p>
      )}
    </div>
  )
}

function Role({ id, prep, lead, onLead }) {
  const role = useResource(`/prep/roles/${encodeURIComponent(id)}`)
  const [notice, setNotice] = useState(null)
  const data = role.data
  const version = useRef(0)
  const queue = useRef(Promise.resolve())
  useEffect(() => {
    if (data) version.current = data.version
  }, [data])
  // one save at a time, each carrying the version the last one returned
  const save = (changes) =>
    (queue.current = queue.current.then(() =>
      post(`/prep/roles/${encodeURIComponent(id)}`, { ...changes, version: version.current }).then(
        (saved) => {
          version.current = saved.version
          setNotice(null)
          return role.reload()
        },
        (error) => setNotice(error.status === 409 ? 'These notes were changed in another tab. Reload to see the latest.' : 'Couldn’t save. Try again.'),
      ),
    ))
  if (role.error)
    return (
      <Card>
        <Failure what="this role" retry={role.retry} />
      </Card>
    )
  if (!data)
    return (
      <Card aria-busy="true" aria-label="Loading company prep">
        <div className="skeleton h-11 w-3/5" />
        {[...Array(6).keys()].map((row) => (
          <div key={row} className="skeleton mt-3 h-10" />
        ))}
      </Card>
    )
  const facts = [
    ['Level', data.level],
    ['Location', data.location],
    ['Pay', data.pay],
    ['Résumé target', data.target],
  ].filter(([, value]) => value)

  return (
    <div className="flex animate-rise flex-col gap-4">
      <Card>
        <dl className="grid grid-cols-2 gap-x-5 gap-y-3 md:grid-cols-4">
          {facts.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="text-[11.5px] text-muted">{label}</dt>
              <dd className="mt-px font-medium break-words">{value}</dd>
            </div>
          ))}
        </dl>
        <Expected role={data} prep={prep} reload={role.reload} />
      </Card>
      <Notice>{notice}</Notice>
      {lead && <Rounds lead={lead} />}
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        {prep.master === null ? (
          <Card>
            <AddResume title="Add your résumé to check it against this posting" />
          </Card>
        ) : (
          <Requirements role={data} stories={prep.stories} />
        )}
        <div className="flex flex-col gap-4 print:grid print:grid-cols-2 print:items-start">
          <Checklist role={data} items={prep.checklist} onSave={save} />
          <Visa role={data} line={prep.visa} />
        </div>
      </div>
      {lead && (
        <Notes
          title="Notes"
          draftKey={`lead:${lead.id}:notes`}
          text={lead.notes ?? ''}
          onSave={(notes) =>
            post('/leads', { id: lead.id, version: lead.version ?? 0, notes }).then(onLead, (error) =>
              setNotice(error.status === 409 ? 'This role changed elsewhere. The latest version is loaded, so check the notes and save again.' : 'Couldn’t save. Try again.'),
            )
          }
        />
      )}
      {(!lead || data.notes) && (
        <Notes
          title={`Notes for all ${data.company} roles`}
          note={lead && 'Company notes from before Prep shared notes with Applications.'}
          draftKey={`prep:${data.id}:notes`}
          text={data.notes}
          onSave={(notes) => save({ notes })}
        />
      )}
    </div>
  )
}

// a role's prep in its workspace: interviews, the questions it is likely to ask, the checklist and notes
export default function RolePrep({ id }) {
  const prep = useResource('/prep')
  const leads = useResource('/leads')
  if (prep.error)
    return (
      <Card>
        <Failure what="prep" retry={prep.retry} />
      </Card>
    )
  if (!prep.data || !leads.data) return <Card aria-busy="true" aria-label="Loading prep" className="skeleton h-64" />
  return <Role id={id} prep={prep.data} lead={leads.data.find((lead) => lead.id === id)} onLead={leads.reload} />
}
