import { useState } from 'react'
import { useResource } from './api'

// asks which résumé an application was sent with while it is recorded; its exact PDF is then kept with the application.
// Returns the choice for /leads/<id>/apply and the field, which is absent until there is a master résumé
export default function useSentResume(className) {
  const library = useResource('/resume/library')
  const [choice, setChoice] = useState('tailored')
  if (library.data?.length === 0) return [null, null]
  const targets = library.data?.slice(1) ?? []
  // until the list is here there may be no résumé at all, and `auto` records the application either way
  const resume = !library.data && choice === 'tailored' ? 'auto' : choice === 'none' ? null : choice === 'tailored' || choice === 'master' ? { kind: choice } : { kind: 'target', target: choice }
  return [
    resume,
    <select aria-label="Résumé you sent" value={choice} onChange={(event) => setChoice(event.target.value)} className={className}>
      <option value="tailored">Tailored for this role</option>
      <option value="master">Master résumé</option>
      {targets.map((target) => (
        <option key={target.key} value={target.key}>
          {target.name} target
        </option>
      ))}
      <option value="none">Don’t keep one</option>
    </select>,
  ]
}
