import { panel } from './Plan'
import { rounds } from './stages'

const kinds = {
  interview: ['bg-[#ffe6dc] text-[#a3300f]', 'M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5 11a7 7 0 0 0 14 0M12 18v3'],
  reply: ['bg-[#ece4ff] text-card-from', 'M4 5h16v11H8l-4 4V5Z'],
  nudge: ['bg-[#dff4ff] text-[#0b5a8a]', 'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z'],
}
const shown = 5
const day = (at) => new Date(at).toLocaleDateString('en-US', { weekday: 'short' })

// what needs you next: interviews, recruiters waiting on a reply, and follow-ups to send
export default function ComingUp({ interviews, followups, className = '' }) {
  const due = followups.data?.due ?? []
  const items = [
    ...interviews.map(({ lead, round }) => ({
      key: round.id,
      kind: 'interview',
      title: `${lead.company} ${rounds[round.kind].toLowerCase()}`,
      note: `${day(round.at)} · prep`,
      href: `#prep?job=${encodeURIComponent(lead.id)}`,
    })),
    ...due.map((row) => ({
      key: `${row.lead.id}-${row.kind}-${row.person?.id}`,
      kind: row.reply ? 'reply' : 'nudge',
      title: row.reply ? `Reply to ${row.lead.company}` : row.person ? `Nudge ${row.person.name}` : `Follow up with ${row.lead.company}`,
      note: row.daysOverdue ? `${row.daysOverdue}d overdue` : 'due today',
      href: `#applications?lead=${encodeURIComponent(row.lead.id)}`,
    })),
  ]

  return (
    <section aria-labelledby="coming-up" className={`${panel} ${className}`}>
      <h2 id="coming-up" className="text-title font-black tracking-[-0.02em]">
        Coming up
      </h2>
      {followups.loading ? (
        <div aria-busy="true" aria-label="Loading what is coming up" className="mt-2 space-y-2">
          {[0, 1, 2].map((row) => (
            <div key={row} className="skeleton h-9" />
          ))}
        </div>
      ) : items.length ? (
        <ul className="mt-1">
          {items.slice(0, shown).map((item) => (
            <li key={item.key}>
              <a href={item.href} className="-mx-1.5 flex min-h-11 items-center gap-2.5 rounded-[12px] px-1.5 py-1.5 transition-colors hover:bg-page">
                <span aria-hidden="true" className={`flex size-[30px] flex-none items-center justify-center rounded-[10px] ${kinds[item.kind][0]}`}>
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                    <path d={kinds[item.kind][1]} />
                  </svg>
                </span>
                <span className="min-w-0">
                  <b className="block truncate font-bold">{item.title}</b>
                  <span className="block text-meta text-muted">{item.note}</span>
                </span>
              </a>
            </li>
          ))}
          {items.length > shown && <li className="pt-1 text-meta text-muted">+{items.length - shown} more in Due below</li>}
        </ul>
      ) : (
        <p className="mt-1 text-muted">Nothing due. Interviews you log and follow-ups show here.</p>
      )}
    </section>
  )
}
