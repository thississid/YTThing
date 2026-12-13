import { useEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { cva } from 'class-variance-authority'
import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'
import { Inbox, X } from 'lucide-react'

export function cn(...classes: ClassValue[]) {
  return twMerge(clsx(classes))
}

const button = cva('button', {
  variants: { variant: { default: 'primary', outline: 'outline', ghost: 'quiet', destructive: 'danger' }, icon: { true: 'icon' } },
  defaultVariants: { variant: 'outline' },
})

export function Button({ variant, icon, className, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'default' | 'outline' | 'ghost' | 'destructive'; icon?: boolean
}) {
  return <button type="button" className={cn(button({ variant, icon }), className)} {...props} />
}

export function Dialog({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = ref.current
    element?.showModal()
    return () => element?.close()
  }, [])
  return <dialog ref={ref} aria-label={title} onCancel={onClose} onClick={event => {
    if (event.target === event.currentTarget) {
      const { top, right, bottom, left } = event.currentTarget.getBoundingClientRect()
      if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) onClose()
    }
  }}>
    <header className="dialog-header"><h2>{title}</h2><Button icon variant="ghost" aria-label="Close dialog" onClick={onClose}><X size={19} /></Button></header>
    {children}
  </dialog>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Inbox size={24}/></div><strong>{title}</strong>{children}</div>
}

export function Badge({ value }: { value: string }) {
  const tone = ['Active', 'Keep', 'finished', 'removed', 'restored'].includes(value) ? 'green'
    : ['Potentially inactive', 'Review', 'quota', 'partial'].includes(value) ? 'amber'
    : ['Unavailable', 'Unsubscribe Candidate', 'failed'].includes(value) ? 'red' : 'neutral'
  return <span className={cn('badge', tone)}><i />{value.replaceAll('_', ' ')}</span>
}

export function Avatar({ name, image }: { name: string; image?: string | null }) {
  const hue = [...name].reduce((total, letter) => total + letter.charCodeAt(0) * 13, 0) % 360
  return <span className="avatar" style={{ backgroundColor: `hsl(${hue} 55% 91%)`, color: `hsl(${hue} 48% 31%)` }}>
    {name.trim().split(/\s+/).slice(0, 2).map(word => word[0]).join('')}
    {image && <img src={image} alt="" loading="lazy" referrerPolicy="no-referrer" onError={event => { event.currentTarget.hidden = true }} />}
  </span>
}
