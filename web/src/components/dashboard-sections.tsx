'use client'

import Link from 'next/link'
import { useState } from 'react'
import { CHANNEL_LABEL, reportByline, shortDate } from '@/lib/format'
import type { Card, Dashboard, FollowUp, LatestRow, Status, Table } from '@/lib/types'
import { cn } from '@/shared/ui/cn'
import { StatusText, Tag, type Tone } from '@/shared/ui/feedback'
import { ButtonLink } from '@/shared/ui/button'
import { CHANNEL_ICON } from '@/shared/ui/icons'
import { VoiceMark } from '@/shared/ui/voice-loader'

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

/** Table and stat values: "-" from the API becomes a dash a screen reader says as "none"; ISO dates read as "8 Dec 2026". */
function CellValue({ v }: { v: unknown }) {
  if (v === '-' || v === null || v === undefined || v === '')
    return <><span aria-hidden>—</span><span className="sr-only">None</span></>
  if (typeof v === 'number')
    return <>{v.toLocaleString('en-IN')}</>
  if (typeof v === 'string' && ISO_DATE.test(v))
    return <>{shortDate(v, true)}</>
  return <>{String(v)}</>
}


/** The one sentence on the board: figure in chalk, then what it means. */
export function Headline({ headline }: { headline: NonNullable<Dashboard['headline']> }) {
  return (
    <div className="flex flex-col gap-x-6 gap-y-1 md:flex-row md:items-end">
      <p className="stretch-condensed text-hero font-bold leading-none tracking-tight text-chalk">{headline.figure}</p>
      <div className="max-w-prose pb-1">
        <p className="stretch-semi text-xl font-semibold text-board-ink">{headline.text}</p>
        {headline.note && <p className="mt-1 text-sm text-board-muted">{headline.note}</p>}
      </div>
    </div>
  )
}

const toneOf = (s: Status): Tone => s

/** Secondary figures: one hairline-divided strip, not a wall of cards. */
export function StatStrip({ cards, stale }: { cards: Card[], stale?: boolean }) {
  if (!cards.length)
    return null
  return (
    <dl className={cn('flex flex-wrap gap-px overflow-hidden rounded-lg border border-line bg-line', stale && 'opacity-60')}>
      {cards.map(c => (
        <div key={c.key} className="flex min-w-0 flex-[1_1_10rem] flex-col bg-surface px-4 py-3.5">
          <dt className="order-1 text-xs text-muted">{c.label}</dt>
          <dd className="order-2 mt-1 stretch-semi text-xl font-semibold"><CellValue v={c.display} /></dd>
          {c.sub && (
            <dd className="order-3 mt-1 text-xs">
              {c.status === 'neutral' || c.status === 'good'
                ? <span className="text-muted">{c.sub}</span>
                : <StatusText tone={toneOf(c.status)}>{c.sub}</StatusText>}
            </dd>
          )}
        </div>
      ))}
    </dl>
  )
}

const STATUS_WORDS: Record<string, Tone> = {
  'On track': 'good',
  'Watch': 'warn',
  'Needs support': 'bad',
  'No check-in': 'neutral',
  'No assessment': 'neutral',
}
const NUMERIC = /^[\d,.\-%]+(?: of [\d,]+)?%?$/

/** One row per block, cluster or school; the first column opens the level below when `onDrill` is given. */
export function AreaTable({ table, onDrill, drillLabel, id = 'table' }: {
  table: Table
  /** Makes the heading id unique when several tables share a page. */
  id?: string
  onDrill?: (row: Record<string, string | number>) => void
  drillLabel?: (row: Record<string, string | number>) => string
}) {
  // A column is right-aligned (header and cells together) only when every value in it is a number.
  const numeric = Object.fromEntries(table.columns.map(c => [c.key, table.rows.every(r => {
    const v = r[c.key]
    return v === '-' || v === undefined || NUMERIC.test(String(v))
  })]))
  return (
    <section aria-labelledby={`${id}-title`} className="min-w-0 rounded-lg border border-line bg-surface">
      <div className="px-5 pt-4">
        <h2 id={`${id}-title`} className="text-lg">{table.title}</h2>
        {onDrill && <p className="text-xs text-muted">Select a name to look inside it.</p>}
      </div>
      {/* Focusable, so a wide table can be scrolled sideways from the keyboard too. */}
      <div className="mt-3 overflow-x-auto focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus" tabIndex={0} role="group" aria-labelledby={`${id}-title`}>
        <table className="w-full text-sm">
          <thead>
            <tr className="border-y border-line bg-paper text-xs text-muted">
              {table.columns.map((c, i) => (
                <th key={c.key} scope="col" className={cn('whitespace-nowrap px-5 py-2.5 font-semibold', i === 0 ? 'sticky left-0 bg-paper text-left' : numeric[c.key] ? 'text-right' : 'text-left')}>
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, ri) => (
              <tr key={ri} className="border-b border-line last:border-0">
                {table.columns.map((c, i) => {
                  const v = row[c.key]
                  const tone = typeof v === 'string' ? STATUS_WORDS[v] : undefined
                  if (i === 0) {
                    return (
                      <th key={c.key} scope="row" className="sticky left-0 whitespace-nowrap bg-surface px-5 py-2.5 text-left font-semibold">
                        {onDrill
                          ? (
                              <button type="button" onClick={() => onDrill(row)} className="text-action underline decoration-line-strong underline-offset-4 hover:decoration-action" aria-label={drillLabel?.(row)}>
                                {v}
                              </button>
                            )
                          : v}
                      </th>
                    )
                  }
                  return (
                    <td key={c.key} className={cn('whitespace-nowrap px-5 py-2.5', !tone && numeric[c.key] ? 'text-right' : 'text-left')}>
                      {tone ? <StatusText tone={tone} className="font-semibold">{v}</StatusText> : <CellValue v={v} />}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {!table.rows.length && <p className="px-5 py-8 text-sm text-muted">No schools match these filters. Try a different block or a longer period.</p>}
      </div>
    </section>
  )
}

export function AlertsList({ alerts }: { alerts: Dashboard['alerts'] }) {
  return (
    <section aria-labelledby="alerts-title" className="rounded-lg border border-line bg-surface px-5 py-4">
      <h2 id="alerts-title" className="text-lg">Needs attention</h2>
      {alerts.length
        ? (
            <ul className="mt-3 space-y-3">
              {alerts.map((a, i) => (
                <li key={i} className="text-sm">
                  <StatusText tone={toneOf(a.level)} className="items-start [&>span]:text-ink [&>svg]:mt-0.5">{a.text}</StatusText>
                </li>
              ))}
            </ul>
          )
        : <p className="mt-2 text-sm text-muted">Nothing needs attention in this period.</p>}
    </section>
  )
}

const SHOWN = 6

/** Schools to follow up, by name, each with why and a link to the report that raised it. */
export function FollowUpList({ list, id = 'follow-up' }: { list: FollowUp, id?: string }) {
  const [all, setAll] = useState(false)
  const rows = all ? list.rows : list.rows.slice(0, SHOWN)
  const what = list.title.startsWith('Projects') ? 'project' : list.title.startsWith('Labs') ? 'lab' : 'school'
  return (
    <section aria-labelledby={`${id}-title`} className="rounded-lg border border-line bg-surface px-5 py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h2 id={`${id}-title`} className="text-lg">{list.title}</h2>
        <p className="text-xs text-muted">{list.total ? `${list.total.toLocaleString('en-IN')} ${what === 'project' ? 'school' : what}${list.total === 1 ? '' : 's'}` : ''}</p>
      </div>
      {rows.length
        ? (
            <ul className="mt-3 grid gap-x-8 md:grid-cols-2 xl:grid-cols-3">
              {rows.map(r => (
                <li key={r.school} className="border-t border-line py-3 text-sm">
                  <StatusText tone={toneOf(r.level)} className="items-start [&>span]:text-ink [&>svg]:mt-0.5">
                    {r.report_id
                      ? <Link href={`/reports/${r.report_id}`} className="font-semibold text-action underline decoration-line-strong underline-offset-4 hover:decoration-action">{r.school}</Link>
                      : <span className="font-semibold">{r.school}</span>}
                    <span className="block text-xs text-muted">{r.place}</span>
                    {r.reasons.map(reason => <span key={reason} className="mt-1 block">{reason}</span>)}
                  </StatusText>
                </li>
              ))}
            </ul>
          )
        : <p className="mt-2 text-sm text-muted">{`No ${what}s to follow up in this period.`}</p>}
      {list.rows.length > SHOWN && (
        <button type="button" onClick={() => setAll(a => !a)} aria-expanded={all} className="mt-1 text-sm font-semibold text-action underline underline-offset-4">
          {all ? 'Show fewer' : `Show ${list.rows.length - SHOWN} more`}
        </button>
      )}
      {all && list.total > list.rows.length && (
        <p className="mt-2 text-xs text-muted">{`These are the first ${list.rows.length} of ${list.total.toLocaleString('en-IN')}. Choose a block or cluster to see the rest.`}</p>
      )}
    </section>
  )
}

/** A report as it arrived from the field, written as a sentence, not a meta string. */
export function FieldReport({ r }: { r: LatestRow }) {
  const Icon = CHANNEL_ICON[r.channel]
  return (
    <article className="relative rounded-lg border border-line bg-surface px-4 py-3.5 hover:border-line-strong has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-focus">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 rounded bg-paper p-1.5 text-action" title={CHANNEL_LABEL[r.channel]}><Icon width={18} height={18} /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <p className="text-xs text-muted">{reportByline(r)}</p>
            <time dateTime={r.date} className="text-xs text-muted">{shortDate(r.date)}</time>
          </div>
          <h3 className="mt-0.5 text-sm font-semibold stretch-normal">
            {/* The whole card opens the report; the link text is the school. */}
            <Link href={`/reports/${r.id}`} className="after:absolute after:inset-0 focus-visible:outline-none">{r.school}</Link>
          </h3>
          <p className="text-xs font-semibold text-action">{r.template}</p>
          <p className="mt-1.5 text-sm text-ink">{r.summary}</p>
          {r.status === 'needs_review' && <Tag tone="warn" className="mt-2">Waiting for review</Tag>}
        </div>
      </div>
    </article>
  )
}

export function FieldReports({ rows, limit }: { rows: LatestRow[], limit?: number }) {
  const shown = limit ? rows.slice(0, limit) : rows
  return (
    <section aria-labelledby="latest-title">
      <h2 id="latest-title" className="text-lg">Latest from the field</h2>
      {shown.length
        ? <div className="mt-3 grid gap-3 md:grid-cols-2">{shown.map(r => <FieldReport key={r.id} r={r} />)}</div>
        : <p className="mt-2 text-sm text-muted">No reports in this period yet.</p>}
    </section>
  )
}

/** The board's line for a programme or tab that has never had a report. */
export function NotStartedHeadline({ d }: { d: Dashboard }) {
  const schools = `${d.school_count.toLocaleString('en-IN')} ${d.school_count === 1 ? 'school is' : 'schools are'}`
  const where = d.programme.code === 'all' ? 'across your programmes' : `in ${d.programme.name}`
  return (
    <div className="max-w-prose">
      <p className="stretch-semi text-2xl font-semibold text-board-ink">No reports yet</p>
      <p className="mt-1 text-sm text-board-muted">{`${schools} set up ${where}. Their figures will show here once field staff send reports.`}</p>
    </div>
  )
}

/** In place of empty charts and zeros: what will fill this dashboard, and how to send the first report. */
export function NotStarted({ d }: { d: Dashboard }) {
  const tab = d.view.kind !== 'overview'
  return (
    <section aria-labelledby="not-started-title" className="rounded-lg border border-line bg-surface px-5 py-8 sm:px-8">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-start sm:gap-6">
        <span aria-hidden className="grid size-14 shrink-0 place-items-center rounded-full bg-board-deep">
          <VoiceMark size="md" speaking={false} />
        </span>
        <div className="max-w-prose">
          <h2 id="not-started-title" className="stretch-semi text-xl font-semibold text-ink">Waiting for the first report</h2>
          <p className="mt-2 text-muted">
            {`When someone sends a report, by voice note, AI call or form, it lands here and ${tab ? 'the figures for this tab fill in' : 'the dashboard fills in'}.`}
          </p>
          <h3 className="mt-6 text-sm font-semibold text-ink">{tab ? 'Reports that feed this tab' : 'Reports that feed this dashboard'}</h3>
          <ul className="mt-2 grid gap-x-8 gap-y-1.5 text-sm text-ink sm:grid-cols-2">
            {d.report_types.map(t => <li key={t} className="flex gap-2"><span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-chalk" />{t}</li>)}
          </ul>
          <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-3">
            <ButtonLink href="/report">Add a report</ButtonLink>
            <Link href="/#how" className="text-sm font-semibold text-action underline underline-offset-4">See how a report moves</Link>
          </div>
        </div>
      </div>
    </section>
  )
}
