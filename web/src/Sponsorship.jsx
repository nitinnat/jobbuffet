import { useState } from 'react'
import { input } from './Modal'
import { Segmented } from './ui'

const none = 'authorized'

// asks for the work authorization by what an employer would have to do. No is an answer by itself, Yes is one once it says which
export default function Sponsorship({ value, statuses, onChange, disabled }) {
  const [open, setOpen] = useState(false)
  const found = statuses.find((item) => item.key === value)
  const needed = open || Boolean(found?.needed)
  const options = statuses.filter((item) => item.needed === needed && item.key !== none)
  return (
    <div>
      <p className="font-medium">Will you need visa sponsorship to work in the US?</p>
      <div className="mt-2">
        <Segmented
          label="Will you need visa sponsorship to work in the US?"
          value={needed ? 'yes' : found && 'no'}
          options={[
            ['no', 'No'],
            ['yes', 'Yes'],
          ]}
          onChange={(answer) => {
            if (disabled) return
            setOpen(answer === 'yes')
            if (answer === 'no' && !(found && !found.needed)) onChange(none)
            // Yes takes a saved No back, even before it says which
            if (answer === 'yes' && found && !found.needed) onChange('')
          }}
        />
      </div>
      {(needed || found) && (
        <label className="mt-3 block">
          <span className="text-[12px] text-muted">{needed ? 'Status' : 'Status (optional)'}</span>
          <select
            value={found?.needed === needed ? value : ''}
            disabled={disabled}
            onChange={(event) => {
              setOpen(false)
              onChange(event.target.value)
            }}
            className={`${input} mt-1 block max-w-80 bg-white`}
          >
            {needed ? !found?.needed && <option value="">Choose a status</option> : <option value={none}>Not given</option>}
            {options.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
      )}
    </div>
  )
}
