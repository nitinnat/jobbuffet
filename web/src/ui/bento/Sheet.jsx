import Modal, { Close } from '../../Modal'

export default function Sheet({ label, title = label, onClose, children }) {
  return (
    <Modal label={label} onClose={onClose} size="mx-0 mt-auto mb-0 w-full max-w-none sm:m-auto sm:w-[calc(100%-2rem)] sm:max-w-[480px]">
      <div className="max-h-[85dvh] overflow-y-auto rounded-t-[20px] bg-neutral p-4 pb-[max(1rem,env(safe-area-inset-bottom))] shadow-deck sm:rounded-tile sm:p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-title font-black tracking-[-0.02em]">{title}</h2>
          <Close onClick={onClose} />
        </div>
        {children}
      </div>
    </Modal>
  )
}
