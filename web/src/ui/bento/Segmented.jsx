// on a phone the choices take a second line rather than run off the screen
export default function Segmented({ options, value, onChange, label, className = '' }) {
  const item = (on) =>
    `flex min-h-9 flex-1 items-center justify-center rounded-[8px] px-3.5 font-semibold whitespace-nowrap transition-colors pointer-coarse:min-h-11 ${
      on ? 'bg-decide text-progress' : 'text-muted hover:text-ink'
    }`
  return (
    <div role="group" aria-label={label} className={`flex flex-wrap gap-1 rounded-[12px] bg-neutral p-1 ring-1 ring-tile-line ring-inset sm:flex-nowrap sm:overflow-x-auto ${className}`}>
      {options.map((option) =>
        option.href ? (
          <a key={option.value} href={option.href} aria-current={option.value === value ? 'page' : undefined} className={item(option.value === value)}>
            {option.label}
          </a>
        ) : (
          <button key={option.value} type="button" aria-pressed={option.value === value} onClick={() => onChange(option.value)} className={item(option.value === value)}>
            {option.label}
          </button>
        ),
      )}
    </div>
  )
}
