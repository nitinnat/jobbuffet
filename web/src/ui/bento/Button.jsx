const variants = {
  primary: 'bg-progress text-ink hover:brightness-95',
  decide: 'bg-decide text-page hover:bg-decide/85',
  urgent: 'bg-urgent text-ink hover:brightness-95',
  interview: 'bg-warm text-ink hover:brightness-95',
  quiet: 'bg-neutral text-ink ring-1 ring-tile-line ring-inset hover:bg-page',
  ghost: 'text-ink hover:bg-ink/[0.06]',
}

export const button = (variant = 'primary') =>
  `inline-flex min-h-10 items-center justify-center gap-1.5 rounded-[10px] px-4 font-bold whitespace-nowrap transition-[background-color,filter,transform] active:scale-[0.98] disabled:pointer-events-none disabled:opacity-40 pointer-coarse:min-h-11 ${variants[variant]}`

export default function Button({ variant, as: Tag = 'button', className = '', ...props }) {
  return <Tag {...(Tag === 'button' && { type: 'button' })} className={`${button(variant)} ${className}`} {...props} />
}
