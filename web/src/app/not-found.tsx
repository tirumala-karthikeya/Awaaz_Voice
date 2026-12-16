import type { Metadata } from 'next'
import { PublicHeader } from '@/components/public-chrome'
import { ButtonLink } from '@/shared/ui/button'

export const metadata: Metadata = { title: 'Page not found', robots: { index: false } }

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col bg-board-deep">
      <PublicHeader />
      <main id="main" className="on-board mx-auto w-full max-w-page flex-1 px-4 py-16 text-board-ink sm:px-6">
        <h1 className="stretch-condensed text-2xl font-bold sm:text-[3rem] sm:leading-none">This page does not exist</h1>
        <p className="mt-4 max-w-prose text-lg text-board-muted">The link may be old, or the address may have a typo. Dashboards and reports are inside the demo.</p>
        <div className="mt-8 flex flex-wrap gap-3">
          <ButtonLink href="/login" variant="chalk">Open the demo</ButtonLink>
          <ButtonLink href="/" variant="boardGhost">Go to the home page</ButtonLink>
        </div>
      </main>
    </div>
  )
}
