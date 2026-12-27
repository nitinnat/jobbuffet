import { useState } from 'react'
import { useImmigration } from './api'
import Info from './Info'
import { number } from './terms'
import { Failure } from './ui'
import { Label, Tile } from './ui/bento'
import { AskTile, VisaFacts, VisaTile } from './Visa'

// work authorization on Today: the status tile, the sponsor filings of today's companies and the visa facts
export default function Tiles({ today }) {
  const status = useImmigration()
  const [asked, setAsked] = useState(() => localStorage.getItem('workAuthorizationAsked'))
  const ask = status && !status.set && !asked
  const visa = !status || status.sponsored
  const companies = [...new Map(today.data?.jobs.map((job) => [job.company, job])).values()].sort((a, b) => (b.dol?.h1b ?? -1) - (a.dol?.h1b ?? -1))
  const most = Math.max(1, ...companies.map((job) => job.dol?.h1b ?? 0))
  const year = companies.find((job) => job.dol)?.dol.year
  if (!visa && !ask) return null

  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
      {visa && <VisaTile className="lg:col-span-4" status={status} />}
      {ask && (
        <AskTile
          className="lg:col-span-4"
          onDone={() => {
            localStorage.setItem('workAuthorizationAsked', '1')
            setAsked('1')
          }}
        />
      )}
      {visa && (
        <Tile className="flex flex-col lg:col-span-8">
          <div className="flex items-baseline justify-between gap-3">
            <Label as="h2">
              H-1B filings at today’s companies
              <Info label="these filings">From the US Labor Department’s public data. The bars are compressed: twice as long is far more than twice as many.</Info>
            </Label>
            {year && <span className="text-meta text-muted">{year}</span>}
          </div>
          {today.loading ? (
            <div aria-busy="true" aria-label="Loading sponsor filings" className="skeleton mt-3 h-40" />
          ) : today.error ? (
            <Failure what="sponsor filings" retry={today.retry} />
          ) : companies.length ? (
            <ol className="mt-2.5 grid flex-1 grid-cols-[auto_1fr_auto] content-center items-center gap-x-3 text-meta">
              {companies.map((job) => (
                <li key={job.company} className="contents">
                  <a href={`#companies/${encodeURIComponent(job.referral?.key ?? job.company)}`} className="tap max-w-40 py-[6px] font-semibold underline-offset-2 hover:underline">
                    {job.company}
                  </a>
                  {job.dol?.h1b ? (
                    <>
                      <span className="h-2 rounded-full bg-page">
                        <i className="block h-2 min-w-1 rounded-full bg-ink" style={{ width: `${(100 * Math.log1p(job.dol.h1b)) / Math.log1p(most)}%` }} />
                      </span>
                      <span className="text-right text-muted tabular-nums">{number(job.dol.h1b)}</span>
                    </>
                  ) : (
                    <span className="col-span-2 text-muted">No H-1B filings on record</span>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <p className="flex flex-1 items-center justify-center py-6 text-muted">No companies in today’s queue.</p>
          )}
        </Tile>
      )}
      <VisaFacts className="lg:col-span-12" />
    </div>
  )
}
