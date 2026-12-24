import { useState } from 'react'
import { input, primary, quiet } from './Modal'
import { outcomes, rounds } from './stages'
import { link } from './ui'

export const moment = (at) =>
  new Date(at).toLocaleString('en-US', { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const local = (date) => new Date(date - date.getTimezoneOffset() * 6e4).toISOString().slice(0, 16)

export function upcoming(leads) {
  const start = local(new Date(new Date().setHours(0, 0, 0, 0)))
  return (leads ?? [])
    .flatMap((lead) => (lead.interviews ?? []).filter((round) => round.at >= start && round.outcome !== 'cancelled').map((round) => ({ lead, round })))
    .sort((a, b) => a.round.at.localeCompare(b.round.at))
}

// rounds held in the last two weeks whose outcome nobody has logged
export function unlogged(leads) {
  const now = new Date()
  const [from, to] = [local(new Date(now - 14 * 864e5)), local(new Date(new Date().setHours(0, 0, 0, 0)))]
  return (leads ?? [])
    .filter((lead) => lead.stage !== 'Closed')
    .flatMap((lead) => (lead.interviews ?? []).filter((round) => round.at >= from && round.at < to && round.outcome === 'pending').map((round) => ({ lead, round })))
}

function RoundForm({ round, onSave, onCancel }) {
  return (
    <form
      className="grid grid-cols-2 gap-3 rounded-xl bg-page p-3"
      onSubmit={(event) => {
        event.preventDefault()
        const fields = Object.fromEntries(new FormData(event.target))
        onSave({
          ...fields,
          notes: fields.notes.trim(),
          interviewers: fields.interviewers.split(',').map((name) => name.trim()).filter(Boolean),
        })
      }}
    >
      <label className="col-span-2 text-[11.5px] text-muted sm:col-span-1">
        Date and time
        <input type="datetime-local" name="at" required defaultValue={round?.at ?? local(new Date()).slice(0, 11) + '10:00'} className={`mt-1 ${input} bg-white`} />
      </label>
      <label className="col-span-2 text-[11.5px] text-muted sm:col-span-1">
        Round
        <select name="kind" defaultValue={round?.kind ?? 'recruiter_screen'} className={`mt-1 ${input} bg-white`}>
          {Object.entries(rounds).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="col-span-2 text-[11.5px] text-muted sm:col-span-1">
        Interviewers
        <input name="interviewers" maxLength={600} defaultValue={round?.interviewers.join(', ')} placeholder="Names, separated by commas" className={`mt-1 ${input} bg-white`} />
      </label>
      <label className="col-span-2 text-[11.5px] text-muted sm:col-span-1">
        Outcome
        <select name="outcome" defaultValue={round?.outcome ?? 'pending'} className={`mt-1 ${input} bg-white`}>
          {Object.entries(outcomes).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label className="col-span-2 text-[11.5px] text-muted">
        Notes
        <textarea name="notes" rows={3} maxLength={8000} defaultValue={round?.notes} placeholder="Topics, questions asked, what to follow up on" className={`mt-1 ${input} resize-y bg-white leading-[1.5]`} />
      </label>
      <div className="col-span-2 flex justify-end gap-2">
        <button type="button" onClick={onCancel} className={`${quiet} bg-white`}>
          Cancel
        </button>
        <button className={primary}>{round ? 'Save round' : 'Add round'}</button>
      </div>
    </form>
  )
}

export function RoundLog({ lead, onRound }) {
  const [editing, setEditing] = useState(null)
  const [deleting, setDeleting] = useState(null)
  const save = (body) => onRound(lead, body).then((saved) => saved && setEditing(null))
  return (
    <div className="flex flex-col gap-3">
      {(lead.interviews ?? []).map((round) =>
        editing === round.id ? (
          <RoundForm key={round.id} round={round} onCancel={() => setEditing(null)} onSave={(fields) => save({ action: 'edit', id: round.id, ...fields })} />
        ) : (
          <article key={round.id} className="border-t border-line pt-3 first:border-t-0 first:pt-0">
            <div className="flex items-baseline justify-between gap-3">
              <b className="font-semibold">{rounds[round.kind]}</b>
              <span className="flex-none rounded-full bg-page px-2 py-0.5 text-[11px] font-medium">{outcomes[round.outcome]}</span>
            </div>
            <p className="mt-0.5 text-[12px] text-muted">
              {moment(round.at)}
              {round.interviewers.length > 0 && ` · ${round.interviewers.join(', ')}`}
            </p>
            {round.notes && <p className="mt-1 text-[12.5px] break-words whitespace-pre-wrap">{round.notes}</p>}
            <div className="mt-1.5 flex gap-3 text-[12px]">
              {deleting === round.id ? (
                <>
                  <span className="text-muted">Delete this round?</span>
                  <button onClick={() => setDeleting(null)} className={link}>
                    Keep
                  </button>
                  <button onClick={() => onRound(lead, { action: 'delete', id: round.id })} className={`${link} text-red-700`}>
                    Delete
                  </button>
                </>
              ) : (
                <>
                  <button onClick={() => setEditing(round.id)} className={link}>
                    Edit
                  </button>
                  <button onClick={() => setDeleting(round.id)} className={link}>
                    Delete
                  </button>
                </>
              )}
            </div>
          </article>
        ),
      )}
      {editing === 'new' ? (
        <RoundForm onCancel={() => setEditing(null)} onSave={(fields) => save({ action: 'add', ...fields })} />
      ) : (
        <button onClick={() => setEditing('new')} className={`${quiet} self-start`}>
          Add round
        </button>
      )}
    </div>
  )
}
