import { Label, Tile } from '../ui/bento'

function Status({ row }) {
  if (row.covered == null) return <span className="text-[11px] text-muted">Not catalogued</span>
  return row.covered ? (
    <span className="inline-flex items-center gap-1.5 text-[11px] text-muted">
      <i className="size-1.5 rounded-full bg-lime" />
      On your résumé
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink">
      <i className="size-1.5 rounded-full bg-warm" />
      Gap
    </span>
  )
}

export default function Skills({ skills }) {
  const most = Math.max(1, ...skills.rows.map((row) => row.postings))
  const half = Math.ceil(skills.rows.length / 2)
  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
      <Tile className="lg:col-span-8">
        <Label as="h3">Most asked for</Label>
        <p className="mt-0.5 text-[12px] text-muted">
          Requirement lines of your {skills.postings} top-scored postings, with{' '}
          {skills.source === 'resume' ? 'coverage checked against your master résumé' : 'the skills catalog standing in until there is a master résumé'}
        </p>
        <div className="mt-4 grid gap-x-8 sm:grid-cols-2">
          {[skills.rows.slice(0, half), skills.rows.slice(half)].map((rows, column) => (
            <ol key={column} start={column * half + 1} className="flex flex-col">
              {rows.map((row) => (
                <li key={row.name} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 border-b border-line py-2 last:border-0 sm:last:border-b">
                  <span className="truncate font-medium" title={`${row.postings} postings, e.g. ${row.companies.join(', ')}`}>
                    {row.name}
                  </span>
                  <Status row={row} />
                  <span className="col-span-2 mt-1.5 flex items-center gap-2">
                    <span className="h-1.5 flex-1 rounded-full bg-line">
                      <i className="block h-1.5 min-w-1 rounded-full bg-ink" style={{ width: `${(100 * row.postings) / most}%` }} />
                    </span>
                    <span className="w-16 text-right text-[11.5px] text-muted tabular-nums">{row.postings} postings</span>
                  </span>
                </li>
              ))}
            </ol>
          ))}
        </div>
      </Tile>
      <Tile className="flex flex-col lg:col-span-4">
        <Label as="h3">Learn next</Label>
        <p className="mt-0.5 text-[12px] text-muted">
          Asked often, missing from {skills.source === 'resume' ? 'your résumé' : 'your background in the catalog'}. If you have the skill, add it to your résumé; if not, practise it.
        </p>
        {skills.learn.length ? (
          <ol className="mt-3 flex flex-col gap-3">
            {skills.learn.map((row, index) => (
              <li key={row.name} className="flex gap-3">
                <span className="flex size-6 flex-none items-center justify-center rounded-full bg-page text-[11px] font-semibold tabular-nums">{index + 1}</span>
                <span>
                  <b className="font-semibold">{row.name}</b>
                  <span className="block text-[12px] text-muted">
                    {row.gap ?? row.postings} of {skills.postings} postings · {row.companies.join(', ')}
                  </span>
                  <span className="mt-1 flex flex-wrap gap-x-3 text-[12px] font-semibold">
                    <a href="#resume" className="underline decoration-pill underline-offset-2 hover:decoration-ink">
                      Add to résumé
                    </a>
                    <a href="#prep?view=practice" className="underline decoration-pill underline-offset-2 hover:decoration-ink">
                      Practice in Stories
                    </a>
                  </span>
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="flex flex-1 items-center justify-center py-6 text-muted">Your résumé covers what these postings ask for.</p>
        )}
      </Tile>
    </div>
  )
}
