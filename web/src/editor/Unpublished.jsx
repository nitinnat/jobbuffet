import { useUnpublished } from './unpublished'

// shown wherever a role's résumé is about to be used without the edits made to it
export default function Unpublished({ id, onOpen, className = '' }) {
  if (!useUnpublished(id)) return null
  return (
    <p role="alert" className={`flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-amber-50 px-3 py-2 text-[12.5px] text-amber-900 ring-1 ring-amber-200 ${className}`}>
      <span>This role’s résumé has unpublished edits. They are left out.</span>
      <a href={`#role/${encodeURIComponent(id)}?tab=tailor&edit=1`} onClick={onOpen} className="font-semibold underline underline-offset-2 pointer-coarse:py-2">
        Review and publish
      </a>
    </p>
  )
}
