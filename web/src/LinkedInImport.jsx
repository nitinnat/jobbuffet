import { useState } from 'react'
import { importNetwork } from './api'
import Info from './Info'
import { Notice, quiet } from './Modal'

// how to get LinkedIn's file of connections, and the import
export default function LinkedInImport() {
  const [state, setState] = useState(null)
  async function upload(files) {
    setState({ busy: true })
    try {
      setState({ done: await importNetwork(files) })
    } catch (error) {
      setState({ error: typeof error === 'string' ? error : 'Couldn’t import that file.' })
    }
  }
  return (
    <>
      <ol className="mt-4 list-decimal space-y-2 pl-5">
        <li>
          <a href="https://www.linkedin.com/mypreferences/d/download-my-data" target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-2">
            Ask LinkedIn for your data
          </a>
          <Info label="asking LinkedIn">Pick Connections and Messages, then Request archive. It’s also under Settings &amp; Privacy, Data privacy.</Info>
        </li>
        <li>Choose the zip from its email, up to a day later</li>
      </ol>
      <label className={`${quiet} mt-5 inline-flex cursor-pointer items-center has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ink`}>
        {state?.busy ? 'Importing…' : state?.done ? 'Import another file' : 'Choose the file'}
        <input
          type="file"
          multiple
          accept=".zip,.csv"
          disabled={state?.busy}
          onChange={(event) => event.target.files.length && upload([...event.target.files])}
          className="sr-only"
        />
      </label>
      {state?.done && (
        <p role="status" className="mt-3">
          Imported {state.done.connections.toLocaleString('en-US')} connections and {state.done.messages.toLocaleString('en-US')} conversations.
        </p>
      )}
      <div className="mt-3 empty:hidden">
        <Notice>{state?.error}</Notice>
      </div>
    </>
  )
}
