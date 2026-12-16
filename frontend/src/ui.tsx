import { createContext, memo, useContext, useEffect, useRef, useState } from 'react'
import type { ButtonHTMLAttributes, PropsWithChildren, ReactNode, SelectHTMLAttributes } from 'react'
import { ChevronDown, X } from 'lucide-react'

import english from './locales/en'
import italian from './locales/it'

const catalog: Record<'it' | 'en', Record<string, string>> = { it: italian, en: english }

export const Language = createContext<'it' | 'en'>('en')

export function useText() {
  const language = useContext(Language)
  return (key: string, en?: string) => en === undefined ? catalog[language][key] ?? key : language === 'it' ? key : en
}

export function useStored<T>(key: string, initial: T) {
  const [value, set] = useState<T>(() => {
    try {
      return JSON.parse(localStorage.getItem('lv:' + key) || 'null') ?? initial
    } catch { return initial }
  })
  useEffect(() => {
    try { localStorage.setItem('lv:' + key, JSON.stringify(value)) } catch { /* Storage may be disabled */ }
  }, [value, key])
  return [value, set] as const
}

export const clock = (s: number) => [Math.floor(s / 60), Math.floor(s % 60)]
  .map(n => String(n).padStart(2, '0')).join(':')

export const fileSize = (n: number) => n > 1024 ** 3 ? (n / 1024 ** 3).toFixed(2) + ' GB'
  : n > 1024 ** 2 ? Math.round(n / 1024 ** 2) + ' MB' : Math.ceil(n / 1024) + ' KB'

export function IconButton({ label, className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return <button type="button" className={'icon ' + className} aria-label={label} title={label} {...props} />
}

export function Select({ className = '', icon, ...props }: SelectHTMLAttributes<HTMLSelectElement> & { icon?: ReactNode }) {
  return <span className={'select ' + (icon ? 'leading ' : '') + className}>
    {icon}
    <select {...props} />
    <ChevronDown size={15} />
  </span>
}

export function Modal({ title, onClose, children, className }: PropsWithChildren<{ title: string, onClose: () => void, className?: string }>) {
  const t = useText()
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { ref.current?.showModal() }, [])
  return <dialog ref={ref} className={className} aria-label={title} onCancel={e => { e.preventDefault(); onClose() }} onClick={e => {
    if (e.target === e.currentTarget) onClose()
  }}>
    <section className="stack">
      <div className="row spread"><h2>{title}</h2><IconButton label={t("close_3496b1fc")} onClick={onClose}><X /></IconButton></div>
      {children}
    </section>
  </dialog>
}

export function Avatar({ name }: { name: string }) {
  const hue = Array.from(name).reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 20)
  return <span className="avatar" aria-hidden style={{ background: 'radial-gradient(circle at 30% 15%, hsl(' + hue + ' 84% 82%), hsl(' + (hue + 36) + ' 55% 52%) 60%, hsl(' + (hue + 80) + ' 48% 28%))' }}>
    {name.trim().charAt(0).toUpperCase()}
  </span>
}

// Decorative line artwork for the engine card. Audio waveforms come only from the player.
export const Ribbons = memo(function Ribbons() {
  return <svg className="ribbons" aria-hidden viewBox="0 0 280 116" preserveAspectRatio="none">
    {Array.from({ length: 42 }, (_, i) => <path key={i} fill="none" stroke={i < 25 ? '#ff926b' : '#f64f63'}
      strokeWidth="0.84" opacity={0.28 + i * 0.012}
      d={`M -4 ${55 + i * 0.6} C 64 ${96 - i * 1.5} 93 ${-63 + i * 5} 145 ${48 + i * 0.65} S 205 ${163 - i * 5} 243 ${50 + i * 0.42} S 290 ${-17 + i * 3} 320 66`} />)}
  </svg>
})
