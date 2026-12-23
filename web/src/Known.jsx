// the 1st-degree connections at a company, one count from people.known on every tab
export const connections = (count) => `${count.toLocaleString('en-US')} connection${count === 1 ? '' : 's'}`

export default function Known({ count, title }) {
  return (
    <span title={title} className="inline-flex items-center gap-1 rounded-full bg-[#eef4ff] px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-[#1d4ed8] ring-1 ring-[#bfd3fe] ring-inset">
      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="9" cy="8" r="3.5" />
        <path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18.5 14a6.5 6.5 0 0 1 3 6" />
      </svg>
      {connections(count)}
    </span>
  )
}
