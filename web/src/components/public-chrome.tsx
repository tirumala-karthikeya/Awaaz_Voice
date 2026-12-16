import Link from 'next/link'
import { ButtonLink } from '@/shared/ui/button'
import { Wordmark } from './wordmark'

/** Header for public pages: the white band; the demo link is the one chalk action. */
export function PublicHeader({ home = false }: { home?: boolean }) {
  const anchor = (id: string) => (home ? `#${id}` : `/#${id}`)
  return (
    <header className="on-board sticky top-0 z-30 border-b border-board-line bg-board text-board-ink">
      <div className="mx-auto flex max-w-page flex-wrap items-center gap-x-6 gap-y-3 px-4 py-4 sm:px-6">
        <Link href="/" aria-label="Awaaz home" className="rounded-sm"><Wordmark /></Link>
        <nav aria-label="Site" className="order-3 w-full sm:order-none sm:w-auto">
          <ul className="flex gap-5 text-sm">
            <li><Link className="text-board-muted hover:text-board-ink" href={anchor('how')}>How it works</Link></li>
            <li><Link className="text-board-muted hover:text-board-ink" href={anchor('programmes')}>Programmes</Link></li>
            <li><Link className="text-board-muted hover:text-board-ink" href="/privacy">Privacy</Link></li>
          </ul>
        </nav>
        <ButtonLink href="/login" variant="chalk" size="sm" className="ml-auto">Open the demo</ButtonLink>
      </div>
    </header>
  )
}

export function PublicFooter() {
  return (
    <footer className="border-t border-line bg-surface">
      <div className="mx-auto grid max-w-page gap-8 px-4 py-12 text-sm sm:px-6 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-3">
          <Wordmark />
          <p className="max-w-prose text-muted">
            Awaaz is being built by the Mantra4Change tech team for its school programmes. The demo runs on made-up schools and people.
          </p>
        </div>
        <nav aria-label="About Awaaz">
          <p className="font-semibold text-board-ink">Awaaz</p>
          <ul className="mt-3 space-y-2">
            <li><Link className="text-muted hover:text-action hover:underline" href="/#how">How it works</Link></li>
            <li><Link className="text-muted hover:text-action hover:underline" href="/#programmes">Programmes</Link></li>
          </ul>
        </nav>
        <nav aria-label="Demo">
          <p className="font-semibold text-board-ink">The demo</p>
          <ul className="mt-3 space-y-2">
            <li><Link className="font-semibold text-action hover:underline" href="/login">Open the demo</Link></li>
            <li><Link className="text-muted hover:text-action hover:underline" href="/privacy">Privacy</Link></li>
          </ul>
        </nav>
      </div>
    </footer>
  )
}
