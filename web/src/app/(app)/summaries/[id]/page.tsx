'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import { useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { api } from '@/lib/api'
import { shortDate } from '@/lib/format'
import { useSummary } from '@/lib/queries'
import type { Summary, SummarySection } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Skeleton, StatusText, Tag } from '@/shared/ui/feedback'
import { TextArea } from '@/shared/ui/field'

/** Paragraphs, and lines starting "- " as a list. Rendered as text, never as HTML. */
function SummaryBody({ text }: { text: string }) {
  // Runs of "- " lines become a list and other lines a paragraph, with or without a blank line between.
  const groups: { list: boolean, lines: string[] }[] = []
  for (const raw of text.split('\n')) {
    const line = raw.trim()
    const last = groups.at(-1)
    if (!line) {
      if (last?.lines.length)
        groups.push({ list: false, lines: [] })
      continue
    }
    const list = line.startsWith('- ')
    if (last && last.list === list && (list || last.lines.length))
      last.lines.push(list ? line.slice(2) : line)
    else
      groups.push({ list, lines: [list ? line.slice(2) : line] })
  }
  return (
    <div className="space-y-3 text-base leading-relaxed">
      {groups.filter(g => g.lines.length).map((g, i) => g.list
        ? <ul key={i} className="list-disc space-y-1 pl-5">{g.lines.map((l, j) => <li key={j}>{l}</li>)}</ul>
        : <p key={i}>{g.lines.join(' ')}</p>)}
    </div>
  )
}

function Section({ s, summaryId, editable }: { s: SummarySection, summaryId: number, editable: boolean }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(s.body)
  const save = useMutation({
    mutationFn: () => api<Summary>(`/summaries/${summaryId}`, { method: 'PATCH', json: { sections: [{ key: s.key, body: draft }] } }),
    onSuccess: (data) => {
      qc.setQueryData(['summary', summaryId], data)
      setEditing(false)
    },
  })
  const headingId = `section-${s.key}`

  return (
    <section aria-labelledby={headingId} className="space-y-3 border-t border-line pt-6 first:border-0 first:pt-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h2 id={headingId} className="text-xl">{s.heading}</h2>
        <div className="flex items-center gap-2 print:hidden">
          <Tag tone="neutral">{s.edited ? 'Edited by you' : s.source === 'ai' ? 'Written by AI' : 'From the figures'}</Tag>
          {editable && !editing && (
            <Button
              variant="quiet"
              size="sm"
              onClick={() => {
                setDraft(s.body)
                setEditing(true)
              }}
              aria-label={`Edit ${s.heading}`}
            >
              Edit
            </Button>
          )}
        </div>
      </div>
      {s.note && <p className="text-sm print:hidden"><StatusText tone="warn" className="items-start [&>svg]:mt-0.5">{s.note}</StatusText></p>}
      {editing
        ? (
            <div className="space-y-2">
              <label htmlFor={`${headingId}-text`} className="sr-only">{`${s.heading} text`}</label>
              <TextArea id={`${headingId}-text`} value={draft} onChange={e => setDraft(e.target.value)} rows={Math.min(18, draft.split('\n').length + 3)} maxLength={4000} />
              {save.error && <Notice tone="bad" title="Not saved">{(save.error as Error).message}</Notice>}
              <div className="flex gap-2">
                <Button size="sm" busy={save.isPending} onClick={() => save.mutate()}>Save section</Button>
                <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>Cancel</Button>
              </div>
            </div>
          )
        : <SummaryBody text={s.body} />}
      <details className="text-sm print:hidden">
        <summary className="cursor-pointer font-semibold text-action">{`Figures used (${s.facts.length})`}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-muted">
          {s.facts.map(f => <li key={f}>{f}</li>)}
        </ul>
        <Link href={s.link} className="mt-2 inline-block font-semibold text-action underline underline-offset-4">Open this on the dashboard</Link>
      </details>
    </section>
  )
}

export default function SummaryPage() {
  const { id } = useParams<{ id: string }>()
  const summaryId = Number(id)
  const router = useRouter()
  const qc = useQueryClient()
  const q = useSummary(summaryId)
  const s = q.data

  const act = useMutation({
    mutationFn: (path: 'check' | 'reopen') => api<Summary>(`/summaries/${summaryId}/${path}`, { method: 'POST' }),
    onSuccess: (data) => {
      qc.setQueryData(['summary', summaryId], data)
      void qc.invalidateQueries({ queryKey: ['summaries'] })
    },
  })
  const remove = useMutation({
    mutationFn: () => fetch(`/api/v1/summaries/${summaryId}`, { method: 'DELETE' }).then((r) => {
      if (!r.ok)
        throw new Error('The summary could not be deleted.')
    }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['summaries'] })
      router.push('/summaries')
    },
  })

  const who = s?.writer === 'ai' ? 'Drafted by AI from the dashboard figures' : 'Written from the dashboard figures'
  const board = (
    <div className="space-y-2">
      <Link href="/summaries" className="text-sm font-semibold text-board-muted underline underline-offset-4 hover:text-board-ink print:hidden">All summaries</Link>
      {s
        ? (
            <>
              <h1 className="stretch-semi max-w-3xl text-2xl font-bold text-board-ink">{s.title}</h1>
              <p className="text-board-muted">
                {`${who}${s.created_at ? ` on ${shortDate(s.created_at.slice(0, 10), true)}` : ''}. `}
                {s.status === 'checked' && s.checked_at ? `Checked by you on ${shortDate(s.checked_at.slice(0, 10), true)}.` : 'Not checked by a person yet.'}
              </p>
            </>
          )
        : <Skeleton className="h-9 w-2/3 bg-board-line" />}
    </div>
  )

  return (
    <AppShell board={board}>
      {q.error && <Notice tone="bad" title="This summary could not load">{(q.error as Error).message}</Notice>}
      {!s && !q.error && <Skeleton className="h-64 w-full" />}
      {s && (
        <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_16rem]">
          <article className="max-w-prose space-y-6">
            {s.sample_data && <Notice title="Sample data">These figures come from made-up schools and people, for the demo.</Notice>}
            {s.sections.map(sec => <Section key={`${sec.key}-${sec.body.length}`} s={sec} summaryId={s.id} editable={s.status === 'draft'} />)}
          </article>
          <aside aria-label="Summary actions" className="space-y-3 lg:sticky lg:top-6 print:hidden">
            {s.status === 'draft'
              ? (
                  <>
                    <Button className="w-full" busy={act.isPending} onClick={() => act.mutate('check')}>Mark as checked</Button>
                    <p className="text-xs text-muted">Read each section against its figures first. Checked summaries cannot be edited until you choose Edit again.</p>
                  </>
                )
              : <Button className="w-full" variant="secondary" busy={act.isPending} onClick={() => act.mutate('reopen')}>Edit again</Button>}
            <a href={`/api/v1/summaries/${s.id}/markdown`} download className="flex h-11 w-full items-center justify-center rounded border border-line-strong bg-surface text-sm font-semibold text-ink hover:border-ink">
              Download as text (.md)
            </a>
            <Button className="w-full" variant="secondary" onClick={() => window.print()}>Print or save as PDF</Button>
            <Button
              className="w-full"
              variant="quiet"
              busy={remove.isPending}
              onClick={() => {
                if (window.confirm('Delete this summary? This cannot be undone.'))
                  remove.mutate()
              }}
            >
              Delete summary
            </Button>
            {(act.error || remove.error) && <Notice tone="bad">{((act.error || remove.error) as Error).message}</Notice>}
          </aside>
        </div>
      )}
    </AppShell>
  )
}
