'use client'

import { useRouter } from 'next/navigation'
import { useEffect } from 'react'
import { AppShell } from '@/components/app-shell'
import { useNav } from '@/lib/queries'
import { Notice, Skeleton } from '@/shared/ui/feedback'

/** Opens the user's first programme (All programmes when they have several). */
export default function DashboardIndex() {
  const router = useRouter()
  const nav = useNav()
  const first = nav.data?.programmes[0]

  useEffect(() => {
    if (first)
      router.replace(`/dashboard/${first.code}/${first.views[0].code}`)
  }, [first, router])

  return (
    <AppShell board={<Skeleton className="h-16 w-72 bg-board-line" />}>
      {nav.data && !first && (
        <Notice title="You are not part of a programme yet">
          Ask your programme lead to add you to a programme in IMIS. It shows up here after the next sync.
        </Notice>
      )}
      {nav.error && <Notice tone="bad" title="Your dashboards could not load">{(nav.error as Error).message}</Notice>}
    </AppShell>
  )
}
