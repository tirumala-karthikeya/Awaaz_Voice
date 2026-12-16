'use client'

import Link from 'next/link'
import { useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { CHANNEL_LABEL, REVIEWER_ROLES, dayHeading, reportByline } from '@/lib/format'
import type { ReportRow } from '@/lib/types'
import { useAreaReports, useMe, useNav } from '@/lib/queries'
import { ButtonLink } from '@/shared/ui/button'
import { Notice, Skeleton } from '@/shared/ui/feedback'
import { SelectField } from '@/shared/ui/field'
import { CHANNEL_ICON, ChevronIcon } from '@/shared/ui/icons'

function groupByDay(rows: ReportRow[]): [string, ReportRow[]][] {
  const out = new Map<string, ReportRow[]>()
  for (const r of rows)
    out.set(r.report_date, [...(out.get(r.report_date) ?? []), r])
  return [...out]
}

export default function ReviewPage() {
  const { data: me } = useMe()
  const nav = useNav()
  const programmes = (nav.data?.programmes ?? []).filter(p => p.code !== 'all')
  const [programme, setProgramme] = useState('')
  const isReviewer = !!me && REVIEWER_ROLES.includes(me.role)
  const waiting = useAreaReports({ status: 'needs_review', programme: programme || undefined }, isReviewer)
  const [channel, setChannel] = useState('')
  const all = waiting.data ?? []
  const rows = channel ? all.filter(r => r.channel === channel) : all
  const days = groupByDay(rows)

  const board = (
    <div className="max-w-prose">
      <h1 className="stretch-semi text-2xl font-bold">Reports to check</h1>
      <p className="mt-2 text-base text-board-muted">
        These came in by voice note, call or photo, so AI filled the answers. Read what was said, correct anything wrong, then approve or send back.
      </p>
    </div>
  )

  if (me && !isReviewer) {
    return (
      <AppShell board={board}>
        <Notice title="Reports from your school are checked by your CRP or BRP">
          You can see your own reports on the dashboard.
        </Notice>
      </AppShell>
    )
  }

  return (
    <AppShell board={board}>
      <div className="max-w-4xl space-y-5">
        <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
          {programmes.length > 1 && (
            <SelectField label="Programme" value={programme} onChange={e => setProgramme(e.target.value)} className="w-52">
              <option value="">All my programmes</option>
              {programmes.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}
            </SelectField>
          )}
          <SelectField label="Came in by" value={channel} onChange={e => setChannel(e.target.value)} className="w-40">
            <option value="">Any way</option>
            <option value="voice">Voice note</option>
            <option value="call">AI call</option>
            <option value="photo">Photo</option>
          </SelectField>
          {waiting.data && (
            <p className="pb-3 text-sm text-muted sm:ml-auto" aria-live="polite">
              {rows.length === 0 ? 'Nothing waiting' : `${rows.length >= 100 ? '100 or more' : rows.length} waiting, newest first`}
            </p>
          )}
        </div>

        {waiting.isLoading && <Skeleton className="h-96" />}
        {waiting.error && <Notice tone="bad" title="The list could not load">{(waiting.error as Error).message}</Notice>}

        {waiting.data && rows.length === 0 && !channel && (
          <Notice tone="good" title="Nothing to check right now">
            Reports sent by voice note, call or photo from your area appear here.
          </Notice>
        )}

        {waiting.data && rows.length === 0 && channel && (
          <Notice title={`No ${CHANNEL_LABEL[channel as ReportRow['channel']].toLowerCase()} reports waiting`}>
            Choose “Any way” to see the rest.
          </Notice>
        )}

        {days.map(([day, list]) => (
          <section key={day} aria-labelledby={`day-${day}`}>
            <h2 id={`day-${day}`} className="mb-2 flex items-baseline gap-2 text-base">
              {dayHeading(day)}
              <span className="text-sm font-normal text-muted">{list.length}</span>
            </h2>
            <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
              {list.map((r) => {
                const Icon = CHANNEL_ICON[r.channel]
                return (
                  <li key={r.id} className="relative flex items-center gap-4 px-4 py-3 hover:bg-paper has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-focus">
                    <span className="shrink-0 rounded bg-paper p-2 text-action" title={CHANNEL_LABEL[r.channel]}><Icon /></span>
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold">
                        <Link href={`/reports/${r.id}`} className="after:absolute after:inset-0 focus-visible:outline-none">{r.school}</Link>
                      </p>
                      <p className="text-sm text-muted">{`${r.template}. ${reportByline({ channel: r.channel, role: r.role, block: r.block })}.`}</p>
                    </div>
                    <ChevronIcon className="-rotate-90 shrink-0 text-muted" />
                  </li>
                )
              })}
            </ul>
          </section>
        ))}

        <ButtonLink href="/dashboard" variant="quiet" className="px-0">Back to dashboards</ButtonLink>
      </div>
    </AppShell>
  )
}
