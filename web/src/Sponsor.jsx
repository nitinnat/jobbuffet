import Tip from './Tip'
import { tierOf } from './search'
import { number } from './terms'

// one sponsor signal everywhere: a likelihood from the sponsor record, and one count, the employer's own H-1B LCAs in the DOL
// disclosures for the fiscal year. An LCA is the wage filing an employer makes before each H-1B petition
export const tiers = {
  strong: ['Likely sponsor', 'bg-lime', 'Likely: 20 or more H-1B filings for AI or ML roles since January 2025.'],
  some: ['Sometimes sponsors', 'bg-amber-400', 'Sometimes: 50 or more H-1B filings since January 2025, or 5 or more for AI or ML roles.'],
  thin: ['Rarely sponsors', 'bg-[#c5c9d1]', 'Rarely: a few H-1B filings, under the “sometimes” bar.'],
  none: ['No H-1B transfers', 'bg-red-500', 'Its stated policy rules out H-1B transfers.'],
}
export const unknown = ['No sponsor record', 'ring-1 ring-[#b6bbc6] ring-inset', 'Not found in the DOL disclosures under this name. A gap in the data, not a no.']
export const tierChips = { strong: 'Likely', some: 'Sometimes', thin: 'Rarely', none: 'No transfers', unknown: 'No record' }
export { tierOf }
// the label every screen shows for a sponsor tier
export const tierLabel = (tier) => (tiers[tier] ?? unknown)[0]
export const lcas = (dol) => `${number(dol.h1b)} H-1B LCAs`
export const disclosed = (dol) => `${lcas(dol)} · ${number(dol.perm)} PERM · DOL ${dol.year}`

export default function Sponsor({ sponsor, dol, company, count, dark, place }) {
  const [label, dot, rule] = tiers[tierOf(sponsor)] ?? unknown
  const basis = sponsor?.filings
    ? `${company}: ${number(sponsor.filings)} H-1B filings since January 2025${sponsor.aiFilings == null ? '' : `, ${number(sponsor.aiFilings)} for AI or ML roles`}.`
    : sponsor?.approvals
      ? `${company}: ${number(sponsor.approvals.total)} approved H-1B petitions in ${sponsor.approvals.period} (USCIS), with no LCAs in the data.`
      : sponsor?.tier && sponsor.tier !== 'none' && dol
        ? `${company} is outside the sponsor table, so this comes from its ${lcas(dol)} in DOL ${dol.year}.`
        : null
  return (
    <Tip
      label={`${label}${dol ? `, ${lcas(dol)} in DOL ${dol.year}` : ''}. How this is counted`}
      place={place}
      tone={dark ? 'bg-white text-ink' : undefined}
      className={`inline-flex items-center gap-1.5 rounded whitespace-nowrap underline decoration-dotted underline-offset-[3px] ${
        dark ? 'decoration-white/40' : 'decoration-[#b6bbc6]'
      }`}
      trigger={
        <>
          <i className={`size-1.5 flex-none rounded-full ${dot}`} />
          {label}
          {count && dol && <span className={`tabular-nums ${count === true ? '' : count}`}>· {number(dol.h1b)} LCAs</span>}
        </>
      }
    >
      {dol ? (
        <span className="block">
          <b className="font-semibold">{lcas(dol)}</b> and {number(dol.perm)} PERM in DOL {dol.year}
          {dol.entities?.length > 0 && <span className="opacity-75">, filed as {dol.entities.join(', ')}</span>}.
        </span>
      ) : (
        <span className="block">No H-1B LCAs under this name in the DOL {sponsor?.period?.startsWith('FY') ? sponsor.period : 'disclosures'}.</span>
      )}
      <span className="mt-1.5 block">{rule}</span>
      {basis && <span className="mt-1 block opacity-75">{basis}</span>}
      <span className="mt-1.5 block text-[11.5px] opacity-60">
        Source: U.S. Department of Labor LCA disclosures. An LCA is the wage filing an employer makes before each H-1B petition.
      </span>
    </Tip>
  )
}
