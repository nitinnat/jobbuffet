import mascot from './brand/mascot.svg'
import Connections from './Connections'
import { ReferralChip, warm } from './Referrals'
import Score from './Score'
import { counted, terms } from './terms'
import { Failure, Researched } from './ui'
import { Chip, Label, Tile } from './ui/bento'

const link = 'font-medium text-ink underline decoration-pill underline-offset-2 hover:decoration-ink'

export default function Queue({ today, done, current, onSelect, onTailor, className = '' }) {
  const jobs = today.data?.jobs ?? []
  const reviewed = jobs.filter((job) => done[job.id]).length
  const position = jobs.findIndex((job) => job.id === current?.id)

  return (
    <Tile className={`flex flex-col ${className}`}>
      <div className="flex items-baseline justify-between">
        <Label as="h2" title={terms.queue[1]}>
          Queue
        </Label>
        {jobs.length > 0 && (
          <span className="text-meta text-muted tabular-nums">
            {position >= 0 ? `Role ${position + 1} of ${jobs.length}` : reviewed < jobs.length ? `${reviewed} reviewed · ${jobs.length - reviewed} left` : `All ${jobs.length} reviewed`}
          </span>
        )}
      </div>
      <div className="mt-3 mb-2.5 h-1 rounded-full bg-line">
        <i
          className="block h-1 rounded-full bg-progress transition-[width] duration-500 ease-out"
          style={{ width: jobs.length ? `${(100 * reviewed) / jobs.length}%` : 0 }}
        />
      </div>
      {today.loading ? (
        <div aria-busy="true" aria-label="Loading queue">
          {[...Array(10).keys()].map((row) => (
            <div key={row} className="flex h-11 items-center gap-3">
              <div className="skeleton size-5" />
              <div className="flex-1">
                <div className="skeleton h-3.5 w-1/3" />
                <div className="skeleton mt-1.5 h-3 w-4/5" />
              </div>
            </div>
          ))}
        </div>
      ) : today.error ? (
        <Failure what="the queue" retry={today.retry} />
      ) : jobs.length === 0 ? (
        <p className="flex flex-1 flex-col items-center justify-center gap-3 py-8 text-center text-muted">
          <img src={mascot} alt="" className="w-32" />
          No roles in today’s queue.
        </p>
      ) : (
        <ol className="-mx-2 flex-1 lg:max-h-[440px] lg:overflow-y-auto">
          {jobs.map((job, index) => {
            const status = done[job.id]
            const active = job.id === current?.id
            const text = (
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                  <b className={`min-w-0 truncate font-bold ${status ? 'text-muted' : ''}`}>{job.company}</b>
                  {warm(job.referral) && <ReferralChip referral={job.referral} />}
                  {job.researchId && <Researched />}
                </span>
                <span className="block truncate text-meta text-muted">
                  {status === 'Applied' || status === 'Saved' ? (
                    <>
                      <a href={job.url} target="_blank" rel="noopener" className={link}>
                        Posting
                      </a>
                      {' · '}
                      <button onClick={() => onTailor(job)} className={link}>
                        {status === 'Saved' ? 'Tailor résumé' : 'Résumé'}
                      </button>
                    </>
                  ) : (
                    <>
                      {job.similar > 0 && <span className="font-medium text-ink/70">+{job.similar} similar · </span>}
                      {job.title}
                      {job.requisition && ` · ${job.requisition}`}
                    </>
                  )}
                </span>
              </span>
            )
            return (
              <li key={job.id} className="relative">
                {status ? (
                  <div className="flex min-h-12 items-center gap-3 px-2">
                    <span className="w-5 flex-none text-right text-meta font-bold text-muted tabular-nums">{index + 1}</span>
                    {text}
                    <Connections job={job} place="right-0" />
                    <span className="rounded-chip bg-page px-2 py-0.5 text-meta font-bold text-muted">{status}</span>
                  </div>
                ) : (
                  <div
                    className={`flex min-h-12 items-center gap-3 rounded-[10px] pr-2 transition-colors ${
                      active ? 'bg-page shadow-[inset_0_0_0_1px_#0000000f]' : 'hover:bg-page/70'
                    }`}
                  >
                    <button
                      onClick={() => onSelect(job.id)}
                      aria-current={active ? 'true' : undefined}
                      className="flex min-h-12 min-w-0 flex-1 items-center gap-3 rounded-[10px] pl-2 text-left"
                    >
                      <span className="w-5 flex-none text-right text-meta font-bold text-muted tabular-nums">{index + 1}</span>
                      {text}
                    </button>
                    <Connections job={job} place="right-0" />
                    <Score job={job} muted={!active} />
                  </div>
                )}
              </li>
            )
          })}
        </ol>
      )}
      {today.data && (
        <div className="mt-2 flex items-center gap-2 font-bold">
          <a href="#find" title={terms.feed[1]} className="-ml-2 flex flex-1 items-center justify-between rounded-[10px] px-2 py-2.5 text-muted transition-colors hover:bg-page/70 hover:text-ink pointer-coarse:min-h-11">
            All {counted(today.data.scanned, 'feed')}
            <span aria-hidden="true">→</span>
          </a>
          {today.data.fresh > 0 && (
            <a href={`#find?since=${encodeURIComponent(today.data.since)}`} aria-label={`${today.data.fresh} new roles`} className="flex items-center pointer-coarse:min-h-11">
              <Chip className="hover:brightness-95">{today.data.fresh} new</Chip>
            </a>
          )}
        </div>
      )}
    </Tile>
  )
}
