import { cn } from './cn'

/**
 * The Awaaz mark speaking: the five bars of the logo rise and fall like a voice.
 * It is the product's loader (pages, answers, busy buttons), so waiting looks
 * like Awaaz listening rather than a generic spinner.
 *
 * `brand` colours the bars along the ShikshaGraha sunburst (indigo to orange);
 * `current` uses the text colour, for buttons. With reduced motion the bars
 * stand still at the logo's shape.
 */

// The logo's resting shape, as a share of the mark's height.
const SHAPE = [0.42, 0.72, 1, 0.62, 0.3]

const SIZE = {
  sm: 'voice-mark-sm',
  md: 'voice-mark-md',
  lg: 'voice-mark-lg',
} as const

type MarkProps = {
  size?: keyof typeof SIZE
  tone?: 'brand' | 'current'
  /** false shows the still logo. */
  speaking?: boolean
  className?: string
}

export function VoiceMark({ size = 'md', tone = 'brand', speaking = true, className }: MarkProps) {
  return (
    <span aria-hidden className={cn('voice-mark', SIZE[size], tone === 'brand' && 'voice-mark-brand', speaking && 'is-speaking', className)}>
      {SHAPE.map((h, i) => <span key={i} style={{ height: `${h * 100}%` }} />)}
    </span>
  )
}

/** The speaking mark with a label that screen readers announce. */
export function VoiceLoader({ label = 'Loading', showLabel = false, size = 'md', tone = 'brand', className }:
MarkProps & { label?: string, showLabel?: boolean }) {
  return (
    <span role="status" className={cn('inline-flex items-center gap-2', className)}>
      <VoiceMark size={size} tone={tone} />
      <span className={showLabel ? 'text-sm text-muted' : 'sr-only'}>{label}</span>
    </span>
  )
}

/**
 * Full-page loader, shown while a signed-in page loads. It fades in only after
 * a short wait, so fast pages never flash it.
 */
export function PageLoader({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="page-loader grid min-h-dvh place-items-center bg-paper px-4">
      <div className="flex flex-col items-center gap-5">
        <VoiceMark size="lg" />
        <p className="stretch-wide text-base font-semibold text-board-ink" role="status">{label}</p>
      </div>
    </div>
  )
}
