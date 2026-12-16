import { cva, type VariantProps } from 'class-variance-authority'
import Link from 'next/link'
import { cn } from './cn'
import { VoiceMark } from './voice-loader'

/**
 * One button system. primary = the single main action on a screen;
 * secondary = everything else; quiet = low-emphasis text action.
 * `chalk` is the primary action when it sits on the band (the header or a hero).
 */
export const buttonStyles = cva(
  'inline-flex select-none items-center justify-center gap-2 rounded font-semibold transition-colors disabled:cursor-not-allowed aria-disabled:cursor-not-allowed',
  {
    variants: {
      variant: {
        primary: 'bg-action text-white hover:bg-action-deep active:bg-action-deep disabled:bg-line disabled:text-muted',
        secondary: 'border border-line-strong bg-surface text-ink hover:border-ink active:bg-paper disabled:border-line disabled:text-muted',
        quiet: 'text-action underline-offset-4 hover:underline disabled:text-muted disabled:no-underline',
        chalk: 'bg-chalk text-chalk-ink hover:bg-action-deep active:bg-action-deep',
        boardGhost: 'border border-line-strong text-board-ink hover:border-board-ink',
      },
      size: { sm: 'h-9 px-3 text-sm', md: 'h-11 px-4 text-sm', lg: 'h-12 px-5 text-base' },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

type Variants = VariantProps<typeof buttonStyles>

export function Button({ className, variant, size, busy, children, disabled, ...props }:
React.ButtonHTMLAttributes<HTMLButtonElement> & Variants & { busy?: boolean }) {
  return (
    <button className={cn(buttonStyles({ variant, size }), className)} disabled={disabled || busy} aria-busy={busy || undefined} {...props}>
      {busy && <VoiceMark size="sm" tone="current" />}
      {children}
    </button>
  )
}

export function ButtonLink({ className, variant, size, ...props }: React.ComponentProps<typeof Link> & Variants) {
  return <Link className={cn(buttonStyles({ variant, size }), className)} {...props} />
}
