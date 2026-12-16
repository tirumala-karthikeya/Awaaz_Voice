'use client'

import Link from 'next/link'
import { useParams, usePathname, useRouter, useSearchParams } from 'next/navigation'
import { useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { ChartPanel } from '@/components/charts'
import { AlertsList, AreaTable, FieldReports, FollowUpList, Headline, NotStarted, NotStartedHeadline, StatStrip } from '@/components/dashboard-sections'
import { shortDate } from '@/lib/format'
import { PERIODS, type PeriodKey, periodRange } from '@/lib/period'
import { useDashboard, useGeography, useNav } from '@/lib/queries'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice, Skeleton, Tag } from '@/shared/ui/feedback'
import { SelectField } from '@/shared/ui/field'

export default function DashboardPage() {
  const { programme, view } = useParams<{ programme: string, view: string }>()
  const router = useRouter()
  const pathname = usePathname()
  // Block and cluster live in the address, so Back climbs out of a drill-down and a view can be shared.
  const search = useSearchParams()
  const block = search.get('block') ?? ''
  const cluster = search.get('cluster') ?? ''
  const setArea = (next: { block?: string, cluster?: string }) => {
    const q = new URLSearchParams()
    if (next.block)
      q.set('block', next.block)
    if (next.cluster)
      q.set('cluster', next.cluster)
    router.push(q.size ? `${pathname}?${q}` : pathname, { scroll: false })
  }
  const [period, setPeriod] = useState<PeriodKey>('90d')
  const range = periodRange(period)

  const nav = useNav()
  const geo = useGeography(programme)
  const dash = useDashboard(programme, view, { block, cluster, ...range })

  const current = nav.data?.programmes.find(p => p.code === programme)
  const d = dash.data
  const stale = dash.isFetching && !!d
  // Nothing reported here ever (not just this period): show what will fill it, not a wall of zeros.
  const notStarted = !!d && !d.has_reports && d.report_types.length > 0
  const blocks = geo.data?.blocks ?? []
  const blockName = blocks.find(b => b.code === block)?.name
  const clusters = (geo.data?.clusters ?? []).filter(c => !block || c.block === block)
  const clusterName = clusters.find(c => c.code === cluster)?.name
  // Clusters are offered once the list is short: inside a chosen block, or for someone whose area is one block.
  const showClusters = clusters.length > 1 && (!!block || blocks.length <= 1)

  const goProgramme = (code: string) => {
    const p = nav.data?.programmes.find(x => x.code === code)
    router.push(`/dashboard/${code}/${p?.views[0].code ?? 'overview'}`)
  }

  const board = (
    <div className="space-y-6">
      {nav.isLoading && (
        // Holds the tab row's height while programmes load, so the page does not jump.
        <div aria-hidden className="border-b border-board-line">
          <span className="invisible block border-b-[3px] border-transparent py-2.5 text-sm font-semibold">Programmes</span>
        </div>
      )}
      {nav.data?.show_programme_tabs && (
        <nav aria-label="Programmes" className="tabs-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <ul className="flex min-w-max gap-6 border-b border-board-line">
            {nav.data.programmes.map(p => (
              <li key={p.code}>
                <Link
                  href={`/dashboard/${p.code}/${p.views[0].code}`}
                  aria-current={p.code === programme ? 'page' : undefined}
                  className={cn(
                    '-mb-px block border-b-[3px] py-2.5 text-sm font-semibold',
                    p.code === programme ? 'border-chalk text-board-ink' : 'border-transparent text-board-muted hover:text-board-ink',
                  )}
                >
                  {p.name}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
      {!nav.data?.show_programme_tabs && current && <p className="text-sm font-semibold text-board-muted">{current.name}</p>}
      <h1 className="sr-only">
        {current?.name ?? 'Dashboard'}
        {d ? `: ${d.view.name}` : ''}
      </h1>
      {notStarted
        ? <NotStartedHeadline d={d} />
        : d?.headline
          ? <Headline headline={d.headline} />
          : dash.isLoading
            ? (
                // Same shape as the headline (figure, sentence, note), so nothing moves when it arrives.
                <div className="flex flex-col gap-x-6 gap-y-2 md:flex-row md:items-end" aria-hidden>
                  <Skeleton className="h-16 w-44 bg-board-line" />
                  <div className="space-y-2 pb-1">
                    <Skeleton className="h-7 w-full max-w-md bg-board-line md:w-[28rem]" />
                    <Skeleton className="h-7 w-2/3 bg-board-line md:hidden" />
                    <Skeleton className="h-4 w-56 bg-board-line" />
                  </div>
                </div>
              )
            : d && <p className="stretch-semi text-xl font-semibold text-board-ink">{d.view.name}</p>}
    </div>
  )

  return (
    <AppShell board={board}>
      <div className="space-y-6">
        {current && current.views.length > 1 && (
          <nav aria-label={`${current.name} views`} className="tabs-scroll -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
            <ul className="flex min-w-max gap-5 border-b border-line">
              {current.views.map(v => (
                <li key={v.code}>
                  <Link
                    href={`/dashboard/${programme}/${v.code}`}
                    aria-current={v.code === view ? 'page' : undefined}
                    className={cn(
                      '-mb-px block border-b-2 py-2.5 text-sm',
                      v.code === view ? 'border-board font-semibold text-action' : 'border-transparent text-muted hover:text-ink',
                    )}
                  >
                    {v.name}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        )}

        {!notStarted && (
        <div className="flex flex-wrap items-end gap-3" role="group" aria-label="Filters">
          <SelectField label="Period" value={period} onChange={e => setPeriod(e.target.value as PeriodKey)} className="w-44">
            {PERIODS.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
          </SelectField>
          {blocks.length > 1 && (
            <SelectField label="Block" value={block} onChange={e => setArea({ block: e.target.value })} className="w-44">
              <option value="">All blocks</option>
              {blocks.map(b => <option key={b.code} value={b.code}>{b.name}</option>)}
            </SelectField>
          )}
          {showClusters && (
            <SelectField label="Cluster" value={cluster} onChange={e => setArea({ block, cluster: e.target.value })} className="w-44">
              <option value="">All clusters</option>
              {clusters.map(c => <option key={c.code} value={c.code}>{c.name}</option>)}
            </SelectField>
          )}
          <div className="flex h-10 items-center gap-3">
            {d?.sample_data && <Tag tone="sample">Sample data</Tag>}
            <Link href={`/ask?programme=${programme}`} className="text-sm font-semibold text-action underline underline-offset-4">Ask a question</Link>
            <span aria-live="polite" className="text-xs text-muted">{stale ? 'Updating…' : ''}</span>
          </div>
        </div>
        )}

        {dash.error && (
          <Notice tone="bad" title="This dashboard could not load" action={<Button variant="secondary" size="sm" onClick={() => dash.refetch()}>Try again</Button>}>
            {(dash.error as Error).message}
          </Notice>
        )}
        {d?.message && <Notice title={d.message} />}

        {dash.isLoading && (
          <div className="space-y-6" aria-label="Loading dashboard">
            <Skeleton className="h-24 w-full" />
            <div className="grid gap-6 lg:grid-cols-2"><Skeleton className="h-72" /><Skeleton className="h-72" /></div>
          </div>
        )}

        {notStarted && <NotStarted d={d} />}

        {d && !notStarted && (
          <>
            <StatStrip cards={d.cards.filter(c => c.key !== d.headline?.card_key)} stale={stale} />

            {d.charts.length > 0 && (
              <div className={cn('grid gap-6', d.charts.length > 1 && 'lg:grid-cols-2')}>
                {d.charts.map(c => <ChartPanel key={c.key} chart={c} stale={stale} />)}
              </div>
            )}

            {(d.table || d.alerts.length > 0 || d.attention) && (
              // A tab with a follow-up list has a wide table: give it the full width and list the schools below it.
              <div className={cn('grid items-start gap-6', !d.attention && 'lg:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)]')}>
                {d.table && (
                  <AreaTable
                    table={d.table}
                    onDrill={
                      d.table.rows.some(r => r.programme_code)
                        ? row => goProgramme(String(row.programme_code))
                        : d.table.level === 'block'
                          ? row => setArea({ block: String(row.area_code) })
                          : d.table.level === 'cluster'
                            ? row => setArea({ block, cluster: String(row.area_code) })
                            : undefined
                    }
                    drillLabel={row => (row.programme_code ? `Open the ${row.programme} dashboard` : `Show only ${row.area}`)}
                  />
                )}
                {d.attention
                  ? <FollowUpList key={`${view}-${block}-${cluster}`} list={d.attention} />
                  : (d.view.kind === 'overview' || d.alerts.length > 0) && <AlertsList alerts={d.alerts} />}
              </div>
            )}

            <FieldReports rows={d.latest} limit={6} />

            {d.templates.length > 0 && (
              <p className="text-sm text-muted">
                {`Reports here come from the ${d.templates.map(t => t.name).join(' and ')} ${d.templates.length > 1 ? 'templates' : 'template'}. `}
                <Link href="/report" className="font-semibold text-action underline underline-offset-4">Add a report</Link>
              </p>
            )}

            <p className="border-t border-line pt-4 text-xs text-muted">
              {`Showing ${shortDate(d.period.from, true)} to ${shortDate(d.period.to, true)}${clusterName ? `, ${clusterName} only` : blockName ? `, ${blockName} only` : ''}.`}
              {d.sample_data && ' Sample data: these are not real schools or people.'}
            </p>
          </>
        )}
      </div>
    </AppShell>
  )
}
