import { currentProfile } from './api'

export const stages = ['Saved', 'Applied', 'Recruiter', 'Interview', 'Offer', 'Closed']
export const eventOf = { Saved: 'saved', Applied: 'applied', Recruiter: 'recruiter_reply', Interview: 'interview', Offer: 'offer', Closed: 'closed' }
export const stageOf = { ...Object.fromEntries(Object.entries(eventOf).map(([stage, type]) => [type, stage])), rejected: 'Closed', ghosted: 'Closed', inbound: 'Recruiter' }
export const labels = {
  applied: 'Applied',
  follow_up_sent: 'Follow-up sent',
  recruiter_reply: 'Recruiter reply',
  inbound: 'Inbound message',
  interview: 'Interview',
  offer: 'Offer',
  rejected: 'Rejected',
  closed: 'Closed',
  ghosted: 'Ghosted',
  note: 'Note',
  saved: 'Saved',
}
export const rounds = {
  recruiter_screen: 'Recruiter screen',
  technical: 'Technical',
  system_design: 'System design',
  behavioral: 'Behavioral',
  onsite: 'Onsite',
  hiring_manager: 'Hiring manager',
}
export const outcomes = { pending: 'Pending', passed: 'Passed', rejected: 'Rejected', cancelled: 'Cancelled' }
export { disclosed, lcas, tierChips, tierLabel, tiers, unknown } from './Sponsor'

const iso = (date) => date.toLocaleDateString('en-CA')
// the server dates events in the timezone from Settings, so "today" is read there rather than from this browser's clock
export const zone = () => currentProfile()?.profile?.timezone
export const today = () => new Date().toLocaleDateString('en-CA', { timeZone: zone() })
export const when = (at) => new Date(at.length === 10 ? at + 'T00:00' : at)
export const short = (at) =>
  when(at).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: when(at).getFullYear() === new Date().getFullYear() ? undefined : 'numeric',
  })
export const dayOf = (at) => iso(when(at))
export const daysSince = (at) => Math.max(0, Math.round((when(today()) - when(dayOf(at))) / 864e5))
export const ago = (days) => (days === 0 ? 'today' : days === 1 ? 'yesterday' : `${days}d ago`)

export function entered(lead) {
  return (lead.events ?? [])
    .filter((event) => event.at && (event.stage ?? stageOf[event.type]) === lead.stage)
    .map((event) => event.at)
    .sort((a, b) => when(a) - when(b))
    .at(-1)
}

// the server replays history, so only these moves land on the stage through their own event
export const direct = (lead, stage) =>
  ({
    Recruiter: lead.stage === 'Saved',
    Applied: ['Saved', 'Closed'].includes(lead.stage) || (lead.stage === 'Recruiter' && !lead.appliedAt),
    Interview: lead.stage !== 'Offer',
  })[stage] ?? true
