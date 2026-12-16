'use client'

import { useId } from 'react'
import { cn } from './cn'
import { ChevronIcon } from './icons'

/**
 * Accessible form building blocks. Every control has a real <label>, hints and
 * errors are linked with aria-describedby, and choice groups use real radio /
 * checkbox inputs, so keyboard and screen readers work without extra code.
 */

const control = 'w-full rounded border border-line-strong bg-surface px-3 text-base text-ink placeholder:text-muted hover:border-ink focus:border-focus focus:outline-none focus-visible:outline-2 focus-visible:outline-offset-0 aria-[invalid=true]:border-bad'

type FieldShell = { label: string, hint?: string, error?: string, required?: boolean, className?: string, lang?: string }

export function Field({ label, hint, error, required, className, lang, children }: FieldShell & { children: (ids: { id: string, describedBy?: string }) => React.ReactNode }) {
  const id = useId()
  const hintId = hint ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  return (
    <div className={cn('space-y-1.5', className)} lang={lang}>
      <label htmlFor={id} className="block text-sm font-semibold">
        {label}
        {required ? <span className="text-bad"> *</span> : <span className="font-normal text-muted"> (optional)</span>}
      </label>
      {hint && <p id={hintId} className="text-xs text-muted">{hint}</p>}
      {children({ id, describedBy: [hintId, errorId].filter(Boolean).join(' ') || undefined })}
      {error && <p id={errorId} className="text-xs font-semibold text-bad">{error}</p>}
    </div>
  )
}

export function TextInput({ className, ...props }: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input className={cn(control, 'h-11', className)} {...props} />
}

export function TextArea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cn(control, 'min-h-[5.5rem] py-2', className)} {...props} />
}

/** Native select (best on low-cost Android phones), with a visible label. */
export function SelectField({ label, className, children, ...props }: React.SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  const id = useId()
  return (
    <div className={cn('flex flex-col gap-1', className)}>
      <label htmlFor={id} className="text-xs font-semibold text-muted">{label}</label>
      <div className="relative">
        <select id={id} className={cn(control, 'h-10 appearance-none pr-9 text-sm font-semibold')} {...props}>{children}</select>
        <ChevronIcon className="pointer-events-none absolute right-2.5 top-2.5 text-muted" />
      </div>
    </div>
  )
}

type Option = { value: string | number | boolean, label: string }

/** Single choice as a row of segments. role=radiogroup via fieldset + real radios. */
export function ChoiceGroup({ legend, hint, error, required, options, value, onChange, lang }:
FieldShell & { legend: string, options: Option[], value: unknown, onChange: (v: Option['value']) => void }) {
  const name = useId()
  return (
    <fieldset className="space-y-1.5" lang={lang} aria-invalid={!!error || undefined}>
      <legend className="text-sm font-semibold">
        {legend}
        {required ? <span className="text-bad"> *</span> : <span className="font-normal text-muted"> (optional)</span>}
      </legend>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      <div className="flex flex-wrap gap-2 pt-0.5">
        {options.map(o => (
          <label
            key={String(o.value)}
            className={cn(
              'relative inline-flex h-11 min-w-[3rem] cursor-pointer items-center justify-center rounded border px-4 text-sm has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus',
              value === o.value ? 'border-action bg-action font-semibold text-white' : 'border-line-strong bg-surface hover:border-ink',
            )}
          >
            <input type="radio" name={name} className="sr-only" checked={value === o.value} onChange={() => onChange(o.value)} />
            {o.label}
          </label>
        ))}
      </div>
      {error && <p className="text-xs font-semibold text-bad">{error}</p>}
    </fieldset>
  )
}

export function CheckGroup({ legend, hint, error, required, options, value, onChange, lang }:
FieldShell & { legend: string, options: Option[], value: Option['value'][], onChange: (v: Option['value'][]) => void }) {
  return (
    <fieldset className="space-y-1.5" lang={lang}>
      <legend className="text-sm font-semibold">
        {legend}
        {required ? <span className="text-bad"> *</span> : <span className="font-normal text-muted"> (optional)</span>}
      </legend>
      {hint && <p className="text-xs text-muted">{hint}</p>}
      <div className="flex flex-wrap gap-2 pt-0.5">
        {options.map((o) => {
          const on = value.includes(o.value)
          return (
            <label
              key={String(o.value)}
              className={cn(
                'inline-flex h-11 cursor-pointer items-center gap-2 rounded border px-3.5 text-sm has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus',
                on ? 'border-board bg-good-wash font-semibold' : 'border-line-strong bg-surface hover:border-ink',
              )}
            >
              <input
                type="checkbox"
                className="h-4 w-4 accent-[var(--board)]"
                checked={on}
                onChange={() => onChange(on ? value.filter(x => x !== o.value) : [...value, o.value])}
              />
              {o.label}
            </label>
          )
        })}
      </div>
      {error && <p className="text-xs font-semibold text-bad">{error}</p>}
    </fieldset>
  )
}
