import { useState } from 'react'
import { plural } from '../terms'
import { Arrow } from '../ui'
import { button, Tile } from '../ui/bento'

const first = 6

export default function Community({ notes }) {
  const [all, setAll] = useState(false)
  return (
    <>
      <ul className="grid gap-3 md:grid-cols-2">
        {(all ? notes : notes.slice(0, first)).map((note, index) => (
          <Tile as="li" key={index} className="flex flex-col">
            <p className="flex flex-wrap items-baseline justify-between gap-x-3 text-[12px] text-muted">
              <span className="min-w-0 break-words">
                {note.source || 'Source not given'} · {note.date || 'no date'}
              </span>
              <b className="font-semibold text-ink">{note.age}</b>
            </p>
            <h3 className="mt-2 text-[15px] leading-snug font-bold break-words">{note.title}</h3>
            <p className="mt-1.5 break-words">{note.insight}</p>
            {note.action && (
              <p className="mt-2 rounded-[10px] bg-page px-3 py-2 break-words">
                <b className="font-semibold">Try:</b> {note.action}
              </p>
            )}
            {note.url && (
              <a href={note.url} target="_blank" rel="noopener noreferrer" className="tap mt-3 inline-flex items-center gap-1 self-start text-[12px] font-semibold underline underline-offset-2">
                Read the source
                <Arrow />
                <span className="sr-only"> of {note.title} (opens in a new tab)</span>
              </a>
            )}
          </Tile>
        ))}
      </ul>
      {notes.length > first && !all && (
        <button onClick={() => setAll(true)} className={`${button('quiet')} mt-3`}>
          Show all {plural(notes.length, 'note')}
        </button>
      )}
    </>
  )
}
