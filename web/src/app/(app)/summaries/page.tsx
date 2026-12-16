'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { api } from '@/lib/api'
import { shortDate } from '@/lib/format'
import { useFeatures, useGeography, useNav, useSummaries } from '@/lib/queries'
import type { AskPeriod, Summary } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Skeleton, Tag } from '@/shared/ui/feedback'
import { SelectField } from '@/shared/ui/field'

const PERIODS: { key: AskPeriod, label: string }[] = [
  { key: 'last_month', label: 'Last month' },
  { key: 'month', label: 'This month so far' },
  { key: '30d', label: 'Last 30 days' },
  { key: '90d', label: 'Last 90 days' },
]

export default function SummariesPage() {
  const router = useRouter()
  const qc = useQueryClient()
  const nav = useNav()
  const features = useFeatures()
  const list = useSummaries()
  const programmes = (nav.data?.programmes ?? []).filter(p => p.code !== 'all')
  const [chosen, setChosen] = useState('')
  const programme = programmes.some(p => p.code === chosen) ? chosen : programmes[0]?.code ?? ''
  const [period, setPeriod] = useState<AskPeriod>('last_month')
  const [area, setArea] = useState('')
  const geo = useGeography(programme)
  const blocks = geo.data?.blocks ?? []
  const clusters = geo.data?.clusters ?? []
  const aiOn = !!features.data?.summary_ai

  const create = useMutation({
    mutationFn: () => api<Summary>('/summaries', { method: 'POST', json: { programme, period, area } }),
    onSuccess: (s) => {
      void qc.invalidateQueries({ queryKey: ['summaries'] })
      router.push(`/summaries/${s.id}`)
    },
  })

  const board = (
    <div className="space-y-2">
      <h1 className="stretch-semi text-2xl font-bold text-board-ink">Summaries</h1>
      <p className="max-w-prose text-board-muted">
        A write-up of a programme for a period, drafted from the dashboard figures for your area. Check it before you share it.
      </p>
    </div>
  )

  return (
    <AppShell board={board}>
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <section aria-labelledby="new-title" className="space-y-4 rounded-lg border border-line bg-surface p-5">
          <h2 id="new-title" className="text-lg">Draft a summary</h2>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              create.mutate()
            }}
          >
            {programmes.length > 1 && (
              <SelectField
                label="Programme"
                value={programme}
                onChange={(e) => {
                  setChosen(e.target.value)
                  setArea('')
                }}
              >
                {programmes.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}
              </SelectField>
            )}
            <SelectField label="Period" value={period} onChange={e => setPeriod(e.target.value as AskPeriod)}>
              {PERIODS.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
            </SelectField>
            <SelectField label="Area" value={area} onChange={e => setArea(e.target.value)}>
              <option value="">All your schools</option>
              {blocks.length > 1 && (
                <optgroup label="Blocks">
                  {blocks.map(b => <option key={b.code} value={b.name}>{b.name}</option>)}
                </optgroup>
              )}
              {clusters.length > 1 && (
                <optgroup label="Clusters">
                  {clusters.map(c => <option key={c.code} value={c.name}>{c.name}</option>)}
                </optgroup>
              )}
            </SelectField>
            <p className="text-sm text-muted">
              {aiOn
                ? 'The AI writes each section from the dashboard figures only. A section with a number that is not in the figures is written from the figures instead.'
                : 'The AI service is not set up on this server, so the summary is written from the figures only. You can edit every section.'}
            </p>
            {create.error && <Notice tone="bad" title="The summary could not be drafted">{(create.error as Error).message}</Notice>}
            <Button type="submit" busy={create.isPending} disabled={!programme}>
              {create.isPending ? 'Drafting the summary…' : 'Draft a summary'}
            </Button>
          </form>
        </section>

        <section aria-labelledby="mine-title" className="space-y-3">
          <h2 id="mine-title" className="text-lg">Your summaries</h2>
          {list.isLoading && <Skeleton className="h-24 w-full" />}
          {list.error && <Notice tone="bad" title="Your summaries could not load">{(list.error as Error).message}</Notice>}
          {list.data && !list.data.length && <p className="text-sm text-muted">No summaries yet. Draft one to see it here.</p>}
          {!!list.data?.length && (
            <ul className="divide-y divide-line rounded-lg border border-line bg-surface">
              {list.data.map(s => (
                <li key={s.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 py-3.5">
                  <div className="min-w-0">
                    <Link href={`/summaries/${s.id}`} className="font-semibold text-action underline decoration-line-strong underline-offset-4 hover:decoration-action">
                      {s.title}
                    </Link>
                    <p className="text-xs text-muted">
                      {`${s.writer === 'ai' ? 'Drafted by AI' : 'Written from the figures'}${s.created_at ? ` on ${shortDate(s.created_at.slice(0, 10))}` : ''}`}
                    </p>
                  </div>
                  <Tag tone={s.status === 'checked' ? 'good' : 'warn'}>{s.status === 'checked' ? 'Checked' : 'Not checked yet'}</Tag>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </AppShell>
  )
}
