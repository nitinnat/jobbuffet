import { useEffect, useState } from 'react'
import { post, reloadProfile, useProfile } from './api'
import Info from './Info'
import { input, Notice } from './Modal'
import { useLeaveGuard } from './Saved'
import { Tile, button } from './ui/bento'

const shown = (profile) => JSON.stringify(profile, null, 2)

export default function Profile() {
  const found = useProfile()
  const [text, setText] = useState(null)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState(null)
  useEffect(() => void (found && setText(shown(found.profile))), [found])
  useLeaveGuard(Boolean(found && text !== null && text !== shown(found.profile)))

  if (!found || text === null) return <div aria-busy="true" aria-label="Loading profile" className="skeleton h-72 rounded-[20px]" />

  function save(event) {
    event.preventDefault()
    let profile
    try {
      profile = JSON.parse(text)
    } catch (error) {
      return setNotice({ error: `Not valid JSON: ${error.message}` })
    }
    setSaving(true)
    post('/profile', profile)
      .then(
        () => {
          setNotice({ text: 'Saved. Scores use it now; AI reads refresh over the next runs.' })
          return reloadProfile()
        },
        (error) => setNotice({ error: error.body?.error ?? 'Couldn’t save. Try again.' }),
      )
      .finally(() => setSaving(false))
  }

  return (
    <Tile aria-labelledby="profile-title">
      <h2 id="profile-title" className="text-heading font-black tracking-[-0.03em]">
        Settings file
        <Info label="the settings file">Your answers from Profile &amp; targets, with the word patterns that sort job titles and places. A wrong pattern can hide roles.</Info>
      </h2>
      <details className="mt-3">
        <summary className="cursor-pointer font-medium">Edit as text (JSON)</summary>
        <form onSubmit={save} className="mt-3">
          <textarea
            value={text}
            onChange={(event) => {
              setNotice(null)
              setText(event.target.value)
            }}
            aria-label="Settings file, as JSON"
            spellCheck={false}
            rows={18}
            className={`${input} w-full font-mono text-[12px] leading-relaxed`}
          />
          <div className="mt-3 flex flex-wrap items-center justify-end gap-3">
            {notice?.text && (
              <p role="status" className="mr-auto text-[12px] font-medium">
                {notice.text}
              </p>
            )}
            <button disabled={saving || text === shown(found.profile)} className={`${button('primary')} disabled:opacity-40`}>
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
          {notice?.error && (
            <div className="mt-3">
              <Notice>{notice.error}</Notice>
            </div>
          )}
        </form>
      </details>
    </Tile>
  )
}
