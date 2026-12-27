import { useImmigration, useResource } from './api'
import { shortDate } from './FollowUps'
import { Card, Tile } from './ui'
import content from './visaFacts.json'

const work = '#settings/work'
const pill = 'mt-2.5 rounded-full bg-ink px-3.5 py-1.5 text-[12px] font-semibold text-white transition-colors hover:bg-ink/85'

const graceLine = ({ state, day, of, ends }, last) =>
  ({
    upcoming: `Grace period: up to ${of} days after ${shortDate(last, true)}, to ${shortDate(ends, true)}`,
    running: `Grace period: day ${day} / ${of}, up to ${shortDate(ends, true)}`,
    over: `Grace period: the ${of} days ended ${shortDate(ends, true)}`,
  })[state]

function StatusTile({ className, visa, status }) {
  const { grace, lastDayEmployed } = visa.data ?? {}
  return (
    <Tile
      resource={visa}
      what="immigration status"
      tone="bg-[#dcebf3]"
      className={className}
      title={<span className="font-medium text-muted">Work authorization</span>}
      note={
        <a href={work} className="tap rounded-md font-medium transition-colors hover:text-ink">
          Change
        </a>
      }
    >
      <b className="mt-2 block text-[22px] leading-[1.25] font-bold tracking-[-0.02em]">{status.label}</b>
      <p className="mt-2 text-[12px] text-[#2f4c5c]">What an employer must do: {status.employer}</p>
      {status.optEndDate && <p className="mt-1.5 text-[12px] text-[#2f4c5c]">OPT ends {shortDate(status.optEndDate, true)}</p>}
      {grace && <p className="mt-2.5 border-t border-black/10 pt-2.5 text-[12px] text-[#2f4c5c]">{graceLine(grace, lastDayEmployed)}</p>}
    </Tile>
  )
}

export function AskTile({ className, onDone }) {
  return (
    <Card tone="bg-[#dcebf3]" className={`flex flex-col ${className}`}>
      <h2 className="text-[14px] font-medium text-muted">Work authorization</h2>
      <b className="mt-2 block text-[22px] leading-[1.25] font-bold tracking-[-0.02em]">Not set</b>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[12px] font-medium text-muted">
        <a href={work} className="tap rounded-md transition-colors hover:text-ink">
          Choose in Settings
        </a>
        <button onClick={onDone} className="rounded-md transition-colors hover:text-ink">
          I need no sponsorship
        </button>
      </div>
    </Card>
  )
}

export function VisaTile({ className, status }) {
  const visa = useResource('/visa')
  if (status && !(status.key === 'h1b_transfer' && status.i140Approved))
    return <StatusTile className={className} visa={visa} status={status} />
  return <I140Tile className={className} visa={visa} status={status} />
}

function I140Tile({ className, visa, status }) {
  const { protection, grace, lastDayEmployed } = visa.data ?? {}
  const date = protection && shortDate(protection.date, true)

  return (
    <Tile
      resource={visa}
      what="visa dates"
      tone="bg-[#dcebf3]"
      className={className}
      title={<span className="font-medium text-muted">I-140 protection</span>}
      note={
        <a href={work} className="tap rounded-md font-medium transition-colors hover:text-ink">
          Change
        </a>
      }
    >
      {protection ? (
        <>
          <b className="mt-2 block text-[40px] leading-[1.15] font-bold tracking-[-0.03em] tabular-nums">
            {protection.protected ? (
              <span className="text-[32px] leading-[46px]">Protected</span>
            ) : (
              <>
                Day {protection.day}
                <small className="text-[16px] font-medium tracking-normal text-muted"> / {protection.of}</small>
              </>
            )}
          </b>
          <div
            role="progressbar"
            aria-label="Days since I-140 approval"
            aria-valuemin={0}
            aria-valuemax={protection.of}
            aria-valuenow={Math.min(protection.day, protection.of)}
            className="mt-2 h-1.5 rounded-full bg-black/[0.08]"
          >
            <i className="block h-1.5 min-w-1.5 rounded-full bg-[#4d7c0f]" style={{ width: `${Math.min(100, (100 * protection.day) / protection.of)}%` }} />
          </div>
          <p className="mt-2.5 text-[12px] text-[#2f4c5c]">
            {protection.protected
              ? `Since ${date}. An employer withdrawal no longer revokes it for H-1B extensions.`
              : `From ${date}, an employer withdrawal no longer revokes it for H-1B extensions.`}
          </p>
        </>
      ) : (
        <div className="flex flex-1 flex-col items-start justify-center pt-2">
          <p className="text-[12px] text-[#2f4c5c]">Add your approval date to count the days to day 180.</p>
          <a href={work} className={pill}>
            Set approval date
          </a>
        </div>
      )}
      {status?.priorityDate && <p className="mt-1.5 text-[12px] text-[#2f4c5c]">Priority date {shortDate(status.priorityDate, true)}</p>}
      {grace && <p className="mt-2.5 border-t border-black/10 pt-2.5 text-[12px] text-[#2f4c5c]">{graceLine(grace, lastDayEmployed)}</p>}
    </Tile>
  )
}

export function VisaFacts({ className = '' }) {
  if (useImmigration()?.key !== 'h1b_transfer') return null
  return (
    <Card className={className}>
      <details className="group">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline justify-between gap-x-3 gap-y-1 rounded text-[14px] font-semibold [&::-webkit-details-marker]:hidden">
        <h2>
          Visa facts <span className="font-normal text-muted group-open:hidden">· H-1B transfer</span>
        </h2>
        <span className="text-[12px] font-medium text-muted">Last reviewed {shortDate(content.reviewed, true)}</span>
      </summary>
      <div className="mt-3.5 grid gap-x-6 gap-y-5 sm:grid-cols-2 lg:grid-cols-4">
        {content.rules.map((rule) => (
          <div key={rule.title}>
            <h3 className="font-semibold">{rule.title}</h3>
            <p className="mt-1 text-[12px] leading-[1.55] text-muted">{rule.body}</p>
            {rule.recheck && (
              <p className="mt-2 inline-block rounded-md bg-[#fef3c7] px-2 py-0.5 text-[12px] font-medium text-[#92400e]">{rule.recheck}</p>
            )}
          </div>
        ))}
        <div>
          <h3 className="font-semibold">{content.checklist.title}</h3>
          <ul className="mt-1 list-disc pl-4 text-[12px] leading-[1.55] text-muted marker:text-pill">
            {content.checklist.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>
      <p className="mt-4 border-t border-line pt-3 text-[12px] text-muted">{content.disclaimer}</p>
      </details>
    </Card>
  )
}
