import { useResource } from './api'
import { targetLabel } from './SentResume'

// a second length only where the target has projects of its own to add
export const lengths = (pages, projects) => [['short', pages > 1 ? 'Two pages' : 'One page'], ...(projects ? [['long', 'With projects']] : [])]

export function Targets({ value, onChange, master, className = '' }) {
  const profiles = useResource('/resume-targets.json')
  const choices = [...Object.entries(profiles.data ?? {}), ...(master ? [['master', { name: 'Master' }]] : [])]
  return (
    <div role="group" aria-label="Switch target" className={`flex flex-wrap gap-1.5 ${className}`}>
      {choices.map(([key, profile]) => (
        <button
          key={key}
          type="button"
          title={profile.detail}
          aria-pressed={value === key}
          onClick={() => onChange(key)}
          className={`rounded-full px-3 py-1.5 text-[12px] font-medium transition-colors ${value === key ? 'bg-ink text-white' : 'bg-page text-ink hover:bg-pill'}`}
        >
          {targetLabel(profile.name)}
        </button>
      ))}
    </div>
  )
}
