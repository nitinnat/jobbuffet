const tones = {
  neutral: 'bg-neutral text-ink ring-1 ring-tile-line ring-inset [--label:var(--color-muted)]',
  decide: 'bg-decide text-page [--label:#c8c8c2]',
  progress: 'bg-progress text-ink [--label:var(--color-ink)]',
  urgent: 'bg-urgent text-ink [--label:var(--color-ink)]',
  interview: 'bg-warm text-ink [--label:var(--color-ink)]',
  people: 'bg-people text-white [--label:#fff]',
}
const chips = {
  neutral: 'bg-ink/[0.07] text-ink',
  inverse: 'bg-white/15 text-inherit',
  decide: 'bg-decide text-page',
  progress: 'bg-progress text-ink',
  urgent: 'bg-urgent text-ink',
  people: 'bg-people text-white',
}

export function Tile({ tone = 'neutral', as: Tag = 'section', className = '', ...props }) {
  return <Tag className={`relative overflow-hidden rounded-tile p-4 sm:p-5 ${tones[tone]} ${className}`} {...props} />
}

export function Label({ as: Tag = 'p', className = '', ...props }) {
  return <Tag className={`text-meta font-bold tracking-[0.08em] text-[var(--label,var(--color-muted))] uppercase ${className}`} {...props} />
}

export function BigNumber({ value, unit, size = 'lg', className = '' }) {
  return (
    <p className={`leading-none font-black tracking-[-0.05em] tabular-nums ${size === 'lg' ? 'text-[44px] sm:text-[52px]' : 'text-display'} ${className}`}>
      {value}
      {unit && <span className="ml-1 text-title font-bold tracking-normal">{unit}</span>}
    </p>
  )
}

export function Chip({ tone = 'neutral', className = '', ...props }) {
  return <span className={`inline-flex items-center gap-1 rounded-chip px-2 py-0.5 text-meta font-bold whitespace-nowrap ${chips[tone]} ${className}`} {...props} />
}
