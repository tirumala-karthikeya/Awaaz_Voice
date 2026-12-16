'use client'

import { useMutation } from '@tanstack/react-query'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Suspense, useId, useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { ChartPanel } from '@/components/charts'
import { AreaTable, FollowUpList } from '@/components/dashboard-sections'
import { api } from '@/lib/api'
import { useFeatures, useNav, useSuggestions } from '@/lib/queries'
import type { AskAnswer, AskPeriod, AskPlan } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Skeleton, Tag } from '@/shared/ui/feedback'
import { SelectField, TextInput } from '@/shared/ui/field'
import { VoiceMark } from '@/shared/ui/voice-loader'

const PERIODS: { key: AskPeriod, label: string }[] = [
  { key: '90d', label: 'Last 90 days' },
  { key: '30d', label: 'Last 30 days' },
  { key: 'month', label: 'This month' },
  { key: 'last_month', label: 'Last month' },
]

type Asked = { key: number, question: string, suggested: boolean, answer?: AskAnswer, error?: string }

/** One answer: the sentence first, then the figure, ranking, chart or list it came from, and how it was found. */
function AnswerCard({ item }: { item: Asked }) {
  const uid = useId().replace(/:/g, '')
  const a = item.answer
  return (
    <article className="space-y-4 rounded-lg border border-line bg-surface p-5" aria-busy={!a && !item.error}>
      <p className="text-sm text-muted">
        {item.suggested ? 'Suggested question: ' : 'You asked: '}
        <q className="text-ink">{item.question}</q>
      </p>
      {item.error && <Notice tone="bad" title="That question could not be answered">{item.error}</Notice>}
      {!a && !item.error && (
        <div className="space-y-2" aria-label="Working it out">
          <p className="flex items-center gap-2 text-sm text-muted"><VoiceMark size="sm" />Working it out…</p>
          <Skeleton className="h-6 w-3/4" />
          <Skeleton className="h-6 w-1/2" />
        </div>
      )}
      {a && (
        <>
          <p className="stretch-semi max-w-prose text-xl font-semibold leading-snug" aria-live="polite" lang={a.language ?? 'en'}>{a.sentence}</p>
          {a.table && <AreaTable table={a.table} id={`${uid}-table`} />}
          {a.chart && <ChartPanel chart={a.chart} id={`${uid}-chart`} />}
          {a.follow_up && <FollowUpList list={a.follow_up} id={`${uid}-follow`} />}
          {a.kind !== 'none' && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-3 text-sm">
              <p className="text-muted">
                {'How this was answered: '}
                <span className="text-ink">{a.how}</span>
                .
              </p>
              {a.ai && <Tag tone="neutral">AI picked the measure</Tag>}
              {a.link && <Link href={a.link} className="font-semibold text-action underline underline-offset-4">Open this on the dashboard</Link>}
            </div>
          )}
        </>
      )}
    </article>
  )
}

function AskPage() {
  const search = useSearchParams()
  const nav = useNav()
  const features = useFeatures()
  const programmes = nav.data?.programmes ?? []
  const [chosen, setChosen] = useState(search.get('programme') ?? '')
  const programme = programmes.some(p => p.code === chosen) ? chosen : programmes[0]?.code ?? ''
  const [period, setPeriod] = useState<AskPeriod>('90d')
  const [question, setQuestion] = useState('')
  const [asked, setAsked] = useState<Asked[]>([])
  const suggestions = useSuggestions(programme)
  const aiOn = !!features.data?.ask_ai
  const hintId = useId()

  const run = useMutation({
    mutationFn: (v: { key: number, question: string, plan?: AskPlan }) =>
      api<AskAnswer>('/ask', { method: 'POST', json: { programme, period, question: v.question, plan: v.plan } }),
    onSuccess: (answer, v) => setAsked(list => list.map(i => (i.key === v.key ? { ...i, answer } : i))),
    onError: (e, v) => setAsked(list => list.map(i => (i.key === v.key ? { ...i, error: (e as Error).message } : i))),
  })

  const send = (text: string, plan?: AskPlan) => {
    const key = Date.now()
    setAsked(list => [{ key, question: text, suggested: !!plan }, ...list])
    run.mutate({ key, question: text, plan: plan && { ...plan, period } })
  }

  const board = (
    <div className="space-y-2">
      <h1 className="stretch-semi text-2xl font-bold text-board-ink">Ask about your programmes</h1>
      <p className="max-w-prose text-board-muted">
        Answers come from the same figures as the dashboards, for the schools in your own area. Each one says how it was found.
      </p>
    </div>
  )

  if (nav.data && !programmes.length) {
    return (
      <AppShell board={board}>
        <Notice title="You are not linked to a programme yet">
          Ask answers from a programme’s dashboards. Once your school is added to a programme, its questions appear here.
        </Notice>
      </AppShell>
    )
  }

  return (
    <AppShell board={board}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-end gap-3" role="group" aria-label="Ask about">
          {programmes.length > 1 && (
            <SelectField label="Programme" value={programme} onChange={e => setChosen(e.target.value)} className="w-52">
              {programmes.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}
            </SelectField>
          )}
          <SelectField label="Period" value={period} onChange={e => setPeriod(e.target.value as AskPeriod)} className="w-44">
            {PERIODS.map(p => <option key={p.key} value={p.key}>{p.label}</option>)}
          </SelectField>
        </div>

        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (question.trim()) {
              send(question.trim())
              setQuestion('')
            }
          }}
        >
          <label htmlFor="question" className="block text-sm font-semibold">Your question</label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <TextInput
              id="question"
              value={question}
              onChange={e => setQuestion(e.target.value)}
              maxLength={300}
              placeholder="For example: which blocks have the fewest BRP visits?"
              disabled={!aiOn}
              aria-describedby={hintId}
              className="sm:max-w-xl"
            />
            <Button type="submit" disabled={!aiOn || !question.trim()} className="shrink-0">Ask</Button>
          </div>
          <p id={hintId} className="text-xs text-muted">
            {aiOn
              ? 'In English, Hindi, Kannada or Telugu. The AI only picks which figure answers it; it never sees the data.'
              : 'Typing your own question needs the AI service, which is not set up on this server. The suggested questions below work without it.'}
          </p>
        </form>

        <section aria-labelledby="suggested-title" className="space-y-2">
          <h2 id="suggested-title" className="text-base">Suggested questions</h2>
          {suggestions.isLoading && <Skeleton className="h-9 w-full max-w-xl" />}
          <ul className="flex flex-wrap gap-2">
            {suggestions.data?.suggestions.map(s => (
              <li key={s.question}>
                <Button type="button" variant="secondary" size="sm" className="h-auto min-h-9 py-1.5 text-left" onClick={() => send(s.question, s.plan)}>
                  {s.question}
                </Button>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="answers-title" className="space-y-4">
          <h2 id="answers-title" className={asked.length ? 'text-lg' : 'sr-only'}>Answers</h2>
          {asked.map(item => <AnswerCard key={item.key} item={item} />)}
        </section>
      </div>
    </AppShell>
  )
}

export default function Page() {
  return <Suspense><AskPage /></Suspense>
}
