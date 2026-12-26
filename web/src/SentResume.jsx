import { useState } from 'react'
import { useResource } from './api'

export const targetLabel = (name) => name.replace(/ Engineering$/, '')
export const resumeName = ({ target, targetName, length }) => (target === 'master' ? 'master résumé' : `${targetLabel(targetName)} résumé${length === 'long' ? ' with projects' : ''}`)

// asks which résumé an application was sent with while it is recorded; its exact PDF is then kept with the application. The
// one uploaded to the role's form comes first, unless the tailored one was downloaded since. Returns the choice for /leads/<id>/apply and the field, which is absent until
// there is a master résumé
export default function useSentResume(className, uploaded, otherwise = 'tailored', downloaded = false) {
  const library = useResource('/resume/library')
  const [picked, setChoice] = useState(null)
  const choice = picked ?? (downloaded ? 'tailored' : uploaded ? 'uploaded' : otherwise)
  if (library.data?.length === 0) return [null, null]
  const targets = library.data?.slice(1) ?? []
  // until the list is here there may be no résumé at all, and `auto` records the application either way
  const resume = !library.data && ['uploaded', 'tailored'].includes(choice) ? 'auto' : choice === 'none' ? null : ['uploaded', 'tailored', 'master'].includes(choice) ? { kind: choice } : { kind: 'target', target: choice }
  return [
    resume,
    <select aria-label="Résumé you sent" value={choice} onChange={(event) => setChoice(event.target.value)} className={className}>
      {uploaded && <option value="uploaded">Uploaded: {resumeName(uploaded)}</option>}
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
