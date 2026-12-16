'use client'

import { Button, ButtonLink } from '@/shared/ui/button'

/** Shown when a page fails to render. The details go to the server log, not the screen. */
export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }, reset: () => void }) {
  return (
    <main id="main" className="mx-auto max-w-prose px-4 py-16">
      <h1 className="stretch-semi text-2xl font-bold">This page did not load</h1>
      <p className="mt-3 text-muted">Something went wrong on our side. Try again; if it keeps happening, tell the tech team{error.digest ? ` and quote reference ${error.digest}` : ''}.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <Button onClick={reset}>Try again</Button>
        <ButtonLink href="/" variant="secondary">Go to the home page</ButtonLink>
      </div>
    </main>
  )
}
