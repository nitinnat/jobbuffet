import { Button } from './ui/bento'

// the one next step where a view needs the résumé and there is none yet
export default function AddResume({ title = 'Add your résumé first', onClick }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
      <h3 className="text-[15px] font-semibold">{title}</h3>
      <Button as="a" href="#resume?start=blank" onClick={onClick}>
        Start a blank résumé
      </Button>
    </div>
  )
}
