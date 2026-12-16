import { cn } from './cn'
import { AlertIcon, CheckIcon, InfoIcon, WatchIcon } from './icons'

export type Tone = 'good' | 'warn' | 'bad' | 'neutral'

const TONE_TEXT: Record<Tone, string> = { good: 'text-good', warn: 'text-warn', bad: 'text-bad', neutral: 'text-muted' }
const TONE_ICON = { good: CheckIcon, warn: WatchIcon, bad: AlertIcon, neutral: InfoIcon }

/** Status is never colour alone: an icon and a word always come with it. */
export function StatusText({ tone, children, className }: { tone: Tone, children: React.ReactNode, className?: string }) {
  const Icon = TONE_ICON[tone]
  return (
    <span className={cn('inline-flex items-center gap-1.5', TONE_TEXT[tone], className)}>
      <Icon width={16} height={16} className="shrink-0" />
      <span>{children}</span>
    </span>
  )
}

const NOTICE: Record<Tone, string> = {
  good: 'border-good bg-good-wash',
  warn: 'border-warn bg-warn-wash',
  bad: 'border-bad bg-bad-wash',
  neutral: 'border-line-strong bg-surface',
}

/** Inline message. Errors are announced (role=alert); other notices politely (role=status). */
export function Notice({ tone = 'neutral', title, children, action, className }:
{ tone?: Tone, title?: string, children?: React.ReactNode, action?: React.ReactNode, className?: string }) {
  const Icon = TONE_ICON[tone]
  return (
    <div role={tone === 'bad' ? 'alert' : 'status'} className={cn('flex gap-3 rounded-lg border-l-4 px-4 py-3', NOTICE[tone], className)}>
      <Icon className={cn('mt-0.5 shrink-0', TONE_TEXT[tone])} />
      <div className="min-w-0 flex-1 space-y-1 text-sm">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="text-ink">{children}</div>}
        {action && <div className="pt-1">{action}</div>}
      </div>
    </div>
  )
}

export function Tag({ children, tone = 'neutral', className }: { children: React.ReactNode, tone?: Tone | 'sample', className?: string }) {
  const styles = {
    sample: 'border-warn text-warn',
    good: 'border-good text-good',
    warn: 'border-warn text-warn',
    bad: 'border-bad text-bad',
    neutral: 'border-line-strong text-muted',
  }[tone]
  return <span className={cn('inline-flex h-6 items-center rounded-sm border px-2 text-xs font-semibold', styles, className)}>{children}</span>
}

/** Placeholder that keeps the final layout's size, so nothing jumps when data arrives. */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded bg-line', className)} aria-hidden />
}
