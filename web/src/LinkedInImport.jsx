import { useState } from 'react'
import { importNetwork } from './api'
import { Notice, quiet } from './Modal'

// how to get LinkedIn's file of connections, and the import; setup and Settings both show it
export default function LinkedInImport({ onImported }) {
  const [state, setState] = useState(null)
  async function upload(files) {
    setState({ busy: true })
    try {
      setState({ done: await importNetwork(files) })
      onImported?.()
    } catch (error) {
      setState({ error: typeof error === 'string' ? error : 'Couldn’t import that file.' })
    }
  }
  return (
    <>
      <ol className="mt-4 max-w-[60ch] list-decimal space-y-2 pl-5">
        <li>
          Open{' '}
          <a href="https://www.linkedin.com/mypreferences/d/download-my-data" target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-2">
            Get a copy of your data
          </a>{' '}
          on LinkedIn. It’s also under Settings &amp; Privacy, Data privacy.
        </li>
        <li>Pick Connections and Messages, then choose Request archive.</li>
        <li>LinkedIn emails you a download link. It can take from a few minutes to a day, and you can import the file any time in Settings, Data &amp; privacy.</li>
        <li>Download the zip and choose it here. You don’t need to unzip it.</li>
      </ol>
      <p className="mt-4 max-w-[60ch] text-muted">
        Files made since December 20, 2026 don’t say where people work. For each role, Who to ask has links that search LinkedIn for people you know
        at that company. If you have an older file, it still has the companies.
      </p>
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
