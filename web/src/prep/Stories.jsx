import { useState } from 'react'
import { post } from '../api'
import Confirm from '../Confirm'
import { Notice, input } from '../Modal'
import { hasDraft, useDraft } from '../useUnsaved'
import { heading, href, kinds, lead, link, pill, poll, settings, star } from './shared'
import { Tile, button } from '../ui/bento'

const sources = { own: 'Your own story', retired: 'No longer in the master résumé' }
const fields = [...star.map(([field]) => field), 'numbers', 'followUps']
// themes are sent only when the owner changed them, so saving an outline never confirms a guess
const lists = ['tags', 'dismissed']
const area = `${input} mt-2 min-h-[76px] resize-y leading-[1.5] [field-sizing:content]`
const chip = 'rounded-full bg-page px-2.5 py-1 text-left text-[12px] font-medium text-muted transition-colors hover:bg-pill hover:text-ink'
const saved = (at) => new Date(at).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })

function Progress({ story }) {
  const written = star.filter(([field]) => story[field].trim()).length
  return (
    <span className="flex flex-none items-center gap-0.5" title={`${written} of 4 written`}>
      <span className="sr-only">{written} of 4 written</span>
      {star.map(([field]) => (
        <i key={field} className={`h-1 w-3.5 rounded-full ${story[field].trim() ? (story.ready ? 'bg-lime' : 'bg-ink') : 'bg-pill'}`} />
      ))}
    </span>
  )
}

function Editor({ story, prep, save, ai, setAi }) {
  const edit = useDraft(`story:${story.id}`, Object.fromEntries([...fields, ...lists].map((field) => [field, story[field]])))
  const draft = edit.value
  const [state, setState] = useState({})
  const changed = [...fields, ...lists].filter((field) => String(draft[field]) !== String(story[field]))
  const dirty = changed.length > 0
  const suggestions = prep.themes.filter((theme) => story.suggestions.includes(theme.key) && ![...draft.tags, ...draft.dismissed].includes(theme.key))
  const retired = prep.stories.find((item) => item.id === story.reworded)
  const answers = prep.prompts.filter((prompt) => prompt.tags.some((tag) => draft.tags.includes(tag)))
  const followUps = prep.themes
    .filter((theme) => draft.tags.includes(theme.key))
    .flatMap((theme) => theme.followUps)
    .filter((question) => !draft.followUps.includes(question))
  const set = (field, value) => edit.set((current) => ({ ...current, [field]: value }))
  const append = (field, line) => set(field, [draft[field].trimEnd(), line].filter(Boolean).join('\n'))
  const outline = () => {
    setAi({ state: 'running', basis: Object.fromEntries(fields.map((field) => [field, story[field]])) })
    post(`/prep/drafts/${story.id}`, {})
      .then(() => poll(`/prep/drafts/${story.id}`))
      .then(
        (found) =>
          setAi((previous) => ({
            ...found,
            basis: previous.basis,
            ...(found.state === 'done' && { fields: Object.fromEntries(Object.entries(found.fields).filter(([field, text]) => text !== story[field])), offered: found.fields }),
          })),
        (error) => setAi((previous) => ({ state: 'failed', error: error.body?.error ?? 'Couldn’t reach the server.', basis: previous.basis })),
      )
  }
  const drop = (field) => setAi((current) => ({ ...current, fields: Object.fromEntries(Object.entries(current.fields).filter(([name]) => name !== field)) }))
  const run = (body) => {
    setState({ saving: true })
    return save(`/prep/stories/${story.id}`, { ...body, version: story.version }).then(
      () => true,
      (error) => setState({ error: error.status === 409 ? 'This story was changed in another tab. Reload to see the latest.' : 'Couldn’t save the story. Try again.' }),
    )
  }

  return (
    <Tile className="animate-rise">
      <form
        onSubmit={(event) => {
          event.preventDefault()
          run(Object.fromEntries(changed.map((field) => [field, draft[field]])))
        }}
      >
        <p className="text-[12px] text-muted">{story.where || sources[story.source]}</p>
        <h2 className="mt-1.5 text-[16px] leading-[1.4] font-semibold tracking-[-0.01em] text-pretty">{story.bullet}</h2>
        {story.source === 'retired' && <p className="mt-2 text-[12.5px] text-muted">The outline is kept. Remove it once you no longer tell this story.</p>}
        {retired && (
          <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-page px-3.5 py-3 text-[12.5px]">
            <span className="min-w-0 flex-1 basis-[240px]">
              This looks like a reworded version of a line that left the master: <b className="font-semibold">{lead(retired.bullet)}</b>. Its outline is still saved.
            </span>
            <button type="button" onClick={() => run({ moveFrom: retired.id })} className="flex-none rounded-full bg-white px-4 py-2 font-semibold shadow-card transition-colors hover:bg-pill">
              Move outline here
            </button>
          </p>
        )}

        <div className="mt-5 border-t border-line pt-4">
          <h3 className={`mb-3 ${heading}`}>Themes this story answers</h3>
          {suggestions.length > 0 && (
            <div className="mb-3 rounded-xl bg-amber-50/60 px-3 py-2.5 ring-1 ring-amber-200/70">
              <p className="text-[12px] text-amber-900">Guessed from the wording. A guess counts for nothing until you accept it.</p>
              <ul aria-label="Suggested themes" className="mt-2 flex flex-wrap gap-1.5">
                {suggestions.map((theme) => (
                  <li key={theme.key} className="flex items-center rounded-full border border-dashed border-amber-400 bg-white text-[12px] font-medium">
                    <button type="button" onClick={() => set('tags', [...draft.tags, theme.key])} aria-label={`Accept ${theme.label}`} className="rounded-l-full py-1.5 pr-1.5 pl-3 hover:underline">
                      {theme.label}
                    </button>
                    <button type="button" onClick={() => set('dismissed', [...draft.dismissed, theme.key])} aria-label={`Dismiss ${theme.label}`} className="flex size-7 items-center justify-center rounded-full text-muted hover:bg-page hover:text-ink">
                      <svg width="9" height="9" viewBox="0 0 12 12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                        <path d="m2 2 8 8m0-8-8 8" />
                      </svg>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {['behavioural', 'design'].map((kind) => (
            <div key={kind} role="group" aria-label={`${kinds[kind]} themes`} className="mb-2 flex flex-wrap gap-1.5">
              {prep.themes
                .filter((theme) => theme.kind === kind)
                .map((theme) => (
                  <button
                    key={theme.key}
                    type="button"
                    aria-pressed={draft.tags.includes(theme.key)}
                    onClick={() => set('tags', draft.tags.includes(theme.key) ? draft.tags.filter((tag) => tag !== theme.key) : [...draft.tags, theme.key])}
                    className={`rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors ${
                      draft.tags.includes(theme.key) ? 'bg-ink text-white' : 'bg-page text-muted hover:bg-pill hover:text-ink'
                    }`}
                  >
                    {theme.label}
                  </button>
                ))}
            </div>
          ))}
          <details className="mt-3 text-[12.5px]">
            <summary className="w-fit cursor-pointer rounded font-semibold">
              Answers {answers.length} {answers.length === 1 ? 'prompt' : 'prompts'}
            </summary>
            <ul className="mt-2 space-y-1.5 border-l border-line pl-3">
              {answers.map((prompt) => (
                <li key={prompt.id}>
                  <a href={href({ view: 'questions', prompt: prompt.id })} className="text-muted hover:text-ink hover:underline">
                    {prompt.prompt}
                  </a>
                </li>
              ))}
            </ul>
          </details>
        </div>

        <div className="mt-5 flex flex-col gap-4 border-t border-line pt-5">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <h3 className={heading}>Outline</h3>
            {prep.llm ? (
              <span className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1">
                {dirty && <span className="text-[12px] text-muted">Save first: a draft reads only this line and your saved notes.</span>}
                <button type="button" onClick={outline} disabled={dirty || ai?.state === 'running'} className={`${button('quiet')} disabled:cursor-default disabled:opacity-40 disabled:hover:bg-page`}>
                  {ai?.state === 'running' ? 'Drafting…' : 'Draft with AI'}
                </button>
              </span>
            ) : (
              <span className="text-[12px] text-muted">AI drafts are off. Turn them on in {settings}.</span>
            )}
          </div>
          {ai?.state === 'rejected' && (
            <p role="alert" className="rounded-xl bg-red-50 px-3.5 py-3 text-[12.5px] leading-[1.5] text-red-900 ring-1 ring-red-200">
              <b className="font-semibold">Draft rejected.</b> It named things that are in neither the résumé line nor your notes:{' '}
              <b className="font-semibold">{[...new Set(ai.claims.flatMap((claim) => claim.terms))].join(', ')}</b>. Nothing was filled in. If they are true, add them to your notes, save, and draft again.
            </p>
          )}
          {ai?.state === 'failed' && (
            <p role="alert" className="rounded-xl bg-amber-50 px-3 py-2 text-[12.5px] text-amber-900 ring-1 ring-amber-200">
              Couldn’t draft: {ai.error} Check the provider in {settings}.
            </p>
          )}
          {ai?.state === 'done' && Object.keys(ai.fields).length === 0 && <p className="text-[12.5px] text-muted">The draft had nothing to add to what you wrote.</p>}
          {star.map(([field, label, hint]) => (
            <div key={field} className="grid grid-cols-[28px_minmax(0,1fr)] gap-x-3">
              <i
                aria-hidden="true"
                className={`flex size-7 items-center justify-center rounded-full text-[12px] font-bold not-italic transition-colors ${
                  draft[field].trim() ? 'bg-ink text-white' : 'bg-pill text-muted'
                }`}
              >
                {label[0]}
              </i>
              <label className="block">
                <span className="flex flex-wrap items-baseline gap-x-2 pt-1">
                  <b className="font-semibold">{label}</b>
                  <span className="text-[12px] text-muted">{hint}</span>
                </span>
                <textarea rows={3} maxLength={4000} value={draft[field]} onChange={(event) => set(field, event.target.value)} className={area} />
              </label>
              {ai?.state === 'done' && ai.fields[field] && (
                <div className="col-start-2 mt-2 rounded-xl border border-dashed border-amber-400 bg-amber-50/50 px-3.5 py-3">
                  <p className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 text-[12px] text-amber-900">
                    <span>
                      Suggested by <b className="font-semibold">{ai.model}</b>
                      {draft[field].trim() ? ' · replaces your text' : ''}
                    </span>
                    <span className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => {
                          set(field, ai.fields[field])
                          drop(field)
                        }}
                        aria-label={`Accept the suggested ${label.toLowerCase()}`}
                        className="rounded-full bg-ink px-3 py-1 font-semibold text-white transition-colors hover:bg-ink/85 disabled:opacity-40"
                      >
                        Accept
                      </button>
                      <button type="button" onClick={() => drop(field)} aria-label={`Reject the suggested ${label.toLowerCase()}`} className="rounded-full bg-white px-3 py-1 font-semibold text-ink shadow-card transition-colors hover:bg-pill">
                        Reject
                      </button>
                    </span>
                  </p>
                  <p className="mt-1.5 leading-[1.5] whitespace-pre-wrap">{ai.fields[field]}</p>
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="mt-5 grid gap-x-5 gap-y-4 border-t border-line pt-5 md:grid-cols-2">
          <div>
            <label>
              <b className="font-semibold">Numbers to remember</b>
              <span className="block text-[12px] text-muted">Each with its unit and its baseline. Only ones you can defend.</span>
              <textarea rows={3} maxLength={4000} value={draft.numbers} onChange={(event) => set('numbers', event.target.value)} className={area} />
            </label>
            {story.figures.length > 0 && (
              <p className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px] text-muted">
                In the bullet
                {story.figures.map((figure) => (
                  <button key={figure} type="button" onClick={() => append('numbers', figure + ': ')} aria-label={`Add ${figure} to the numbers`} className={`${chip} tabular-nums`}>
                    {figure}
                  </button>
                ))}
              </p>
            )}
          </div>
          <div>
            <label>
              <b className="font-semibold">Likely follow-up questions</b>
              <span className="block text-[12px] text-muted">The two an interviewer asks next, and your answer in a line.</span>
              <textarea rows={3} maxLength={4000} value={draft.followUps} onChange={(event) => set('followUps', event.target.value)} className={area} />
            </label>
            {followUps.length > 0 && (
              <ul aria-label="Suggested follow-ups" className="mt-2 flex flex-col items-start gap-1.5">
                {followUps.slice(0, 4).map((question) => (
                  <li key={question}>
                    <button type="button" onClick={() => append('followUps', question)} className={chip}>
                      + {question}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        <div className="sticky bottom-0 z-[1] -mx-[22px] mt-5 -mb-[22px] flex flex-wrap items-center justify-end gap-x-4 gap-y-2 rounded-b-[20px] border-t border-line bg-white/90 px-[22px] py-3 backdrop-blur">
          {story.source !== 'resume' && story.version > 0 && (
            <span className="mr-auto flex items-center text-[12px]">
              <Confirm question="Remove this story?" action="Remove" onConfirm={() => run({ deleted: true }).then((removed) => removed && (location.hash = '#prep'))}>
                Remove story
              </Confirm>
            </span>
          )}
          {state.error ? (
            <Notice>{state.error}</Notice>
          ) : (
            <span role="status" className="text-[12px] text-muted">
              {edit.restored ? 'Unsaved draft restored' : dirty ? 'Unsaved, kept in this browser' : story.updated ? `Saved ${saved(story.updated)}` : 'Kept on this computer only'}
            </span>
          )}
          {dirty && (
            <Confirm question="Discard the unsaved changes?" action="Discard" onConfirm={edit.discard} className="text-[12px] font-medium text-muted hover:text-ink">
              Discard
            </Confirm>
          )}
          <button disabled={!dirty || state.saving} className={`${button('primary')} disabled:cursor-default disabled:opacity-40 disabled:hover:bg-ink`}>
            Save story
          </button>
        </div>
      </form>
    </Tile>
  )
}

function Add({ save }) {
  const [title, setTitle] = useState('')
  const [failed, setFailed] = useState(false)
  return (
    <form
      className="mx-1 mt-2 border-t border-line pt-3"
      onSubmit={(event) => {
        event.preventDefault()
        save('/prep/stories/new', { bullet: title }).then(
          (story) => {
            setTitle('')
            location.hash = href({ story: story.id })
          },
          () => setFailed(true),
        )
      }}
    >
      <label className="block text-[12px] text-muted" htmlFor="own-story">
        A conflict, a failure or a mentoring story is rarely on the résumé. Add it here.
      </label>
      <div className="mt-2 flex gap-2">
        <input id="own-story" required maxLength={400} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="One line that names the story" className={input} />
        <button className={`${button('quiet')} flex-none`}>Add</button>
      </div>
      {failed && <p className="mt-2"><Notice>Couldn’t add the story. Try again.</Notice></p>}
    </form>
  )
}

// a draft was checked against the notes saved when it was asked for; once they change, other than to a suggestion it
// offered, its suggestions no longer hold
const current = (ai, story) => ai && fields.every((field) => story[field] === ai.basis[field] || story[field] === ai.offered?.[field]) ? ai : undefined

export default function Stories({ prep, selected, save }) {
  const [drafts, setDrafts] = useState({})
  const story = prep.stories.find((item) => item.id === selected)
  const shown = story ?? prep.stories[0]
  const labels = Object.fromEntries(prep.themes.map((theme) => [theme.key, theme.label]))
  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] xl:grid-cols-[420px_minmax(0,1fr)]">
      <Tile className={`min-w-0 p-3 ${story ? 'hidden lg:block' : ''}`}>
        <h2 className={`px-2 pt-2 pb-1 ${heading}`}>Story bank</h2>
        <ol>
          {prep.stories.map((item) => (
            <li key={item.id}>
              <a
                href={href({ story: item.id })}
                aria-current={item === shown ? 'true' : undefined}
                className={`block rounded-[14px] px-3 py-3 transition-colors ${
                  item === shown ? 'lg:bg-page lg:shadow-[inset_0_0_0_1px_#0000000f]' : 'hover:bg-page/70'
                }`}
              >
                <span className="flex items-center justify-between gap-3">
                  <span className="truncate text-[11.5px] text-muted">{item.where || sources[item.source]}</span>
                  {hasDraft(`story:${item.id}`) && <span className={`${pill} ml-auto bg-amber-50 text-amber-900`}>Unsaved draft</span>}
                  <Progress story={item} />
                </span>
                <b className="mt-1 line-clamp-2 leading-[1.4] font-semibold">{item.bullet}</b>
                <span className="mt-2 flex flex-wrap gap-1">
                  {item.tags.slice(0, 3).map((tag) => (
                    <span key={tag} className={`${pill} ${item === shown ? 'lg:bg-white' : ''}`}>
                      {labels[tag]}
                    </span>
                  ))}
                  {item.tags.length > 3 && <span className="px-1 py-0.5 text-[11px] text-muted">+{item.tags.length - 3}</span>}
                  {item.tags.length === 0 && (
                    <span className="py-0.5 text-[11px] text-muted">
                      {item.suggestions.length ? `${item.suggestions.length} suggested ${item.suggestions.length === 1 ? 'theme' : 'themes'} to review` : 'No themes yet'}
                    </span>
                  )}
                </span>
              </a>
            </li>
          ))}
        </ol>
        <Add save={save} />
      </Tile>
      {shown && (
        <div className={`min-w-0 ${story ? '' : 'hidden lg:block'}`}>
          <a href="#prep" className={`mb-3 inline-block text-[12.5px] lg:hidden ${link}`}>
            All stories
          </a>
          <Editor
            key={`${shown.id}:${shown.version}`}
            story={shown}
            prep={prep}
            save={save}
            ai={current(drafts[shown.id], shown)}
            setAi={(change) => setDrafts((all) => ({ ...all, [shown.id]: typeof change === 'function' ? change(all[shown.id]) : change }))}
          />
        </div>
      )}
    </div>
  )
}
