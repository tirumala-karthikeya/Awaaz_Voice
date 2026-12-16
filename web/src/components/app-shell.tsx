'use client'

import { useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { REVIEWER_ROLES, ROLE_LABEL } from '@/lib/format'
import { useAreaReports, useMe } from '@/lib/queries'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Wordmark } from './wordmark'

/**
 * Signed-in layout. The blackboard band carries the header and whatever the
 * page puts on the board (programme switcher, headline, page title).
 */
export function AppShell({ board, children }: { board?: React.ReactNode, children: React.ReactNode }) {
  const { data: me } = useMe()
  const pathname = usePathname()
  const router = useRouter()
  const qc = useQueryClient()

  // Switch user goes back to the demo sign-in list; Sign out ends the session and goes to the home page.
  const signOut = async (to: '/login' | '/') => {
    await fetch('/api/v1/auth/logout', { method: 'POST' })
    qc.clear()
    router.push(to)
  }

  const reviewer = !!me && REVIEWER_ROLES.includes(me.role)
  const waiting = useAreaReports({ status: 'needs_review' }, reviewer).data?.length ?? 0
  const nav = [
    { href: '/dashboard', label: 'Dashboards' },
    { href: '/report', label: 'New report' },
    ...(reviewer ? [{ href: '/review', label: 'Review', count: waiting }] : []),
    { href: '/ask', label: 'Ask' },
    // Summaries are for the people who look after an area (the same roles that review).
    ...(reviewer ? [{ href: '/summaries', label: 'Summaries' }] : []),
    // Admins and programme leads invite and look after their teams.
    ...(me?.can_manage_team ? [{ href: '/team', label: 'Team' }] : []),
  ]

  return (
    <>
      <header className="on-board border-b border-board-line bg-board text-board-ink">
        <div className="mx-auto flex max-w-page flex-wrap items-center gap-x-6 gap-y-2 px-4 pt-3 sm:px-8 print:hidden">
          <Link href="/dashboard" className="-ml-1 rounded px-1 py-1" aria-label="Awaaz dashboards">
            <Wordmark />
          </Link>
          <nav aria-label="Main" className="tabs-scroll order-3 -mx-1 flex w-[calc(100%+0.5rem)] gap-1 overflow-x-auto px-1 sm:order-none sm:mx-0 sm:w-auto sm:px-0">
            {nav.map((n) => {
              const current = pathname.startsWith(n.href) && !(n.href === '/report' && pathname.startsWith('/reports'))
              return (
                <Link
                  key={n.href}
                  href={n.href}
                  aria-current={current ? 'page' : undefined}
                  className={cn('inline-flex shrink-0 items-center gap-2 rounded px-3 py-2 text-sm font-semibold', current ? 'bg-board-deep text-board-ink' : 'text-board-muted hover:text-board-ink')}
                >
                  {n.label}
                  {'count' in n && !!n.count && (
                    <span className="rounded-sm bg-chalk px-1.5 text-xs font-bold leading-5 text-chalk-ink">
                      {n.count >= 100 ? '99+' : n.count}
                      <span className="sr-only"> waiting</span>
                    </span>
                  )}
                </Link>
              )
            })}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {me && (
              <p className="text-right text-xs leading-tight" title={me.demo_label}>
                <span className="block font-semibold text-board-ink">{ROLE_LABEL[me.role] ?? me.role}</span>
                <span className="block max-w-[9rem] truncate text-board-muted sm:max-w-none">{me.scope_label}</span>
              </p>
            )}
            <Button variant="boardGhost" size="sm" onClick={() => void signOut('/login')}>Switch user</Button>
            <Button variant="boardGhost" size="sm" onClick={() => void signOut('/')}>Sign out</Button>
          </div>
        </div>
        <div className="mx-auto max-w-page px-4 pb-6 pt-5 sm:px-8">{board}</div>
      </header>
      <main id="main" className="mx-auto max-w-page px-4 pb-16 pt-6 sm:px-8">{children}</main>
      <footer className="border-t border-line print:hidden">
        <nav aria-label="About Awaaz" className="mx-auto flex max-w-page gap-6 px-4 py-6 text-sm sm:px-8">
          <Link href="/" className="font-semibold text-action hover:underline">Awaaz home page</Link>
          <Link href="/privacy" className="font-semibold text-action hover:underline">Privacy</Link>
        </nav>
      </footer>
    </>
  )
}
