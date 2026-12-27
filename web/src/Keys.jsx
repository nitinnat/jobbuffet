import Info from './Info'

// the keys of a list, for people with a keyboard
export default function Keys({ keys }) {
  return (
    <span className="hidden sm:pointer-fine:inline-flex">
      <Info label="Keyboard shortcuts" trigger="Keys">
        <span className="grid grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1.5">
          {keys.map(([key, does]) => (
            <span key={key} className="contents">
              <kbd className="inline-flex min-w-6 justify-center rounded-md bg-white/15 px-1.5 py-0.5 font-mono text-[11.5px]">{key}</kbd>
              <span>{does}</span>
            </span>
          ))}
        </span>
      </Info>
    </span>
  )
}
