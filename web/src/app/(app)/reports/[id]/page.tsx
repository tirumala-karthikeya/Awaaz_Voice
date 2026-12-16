'use client'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useParams } from 'next/navigation'
import { useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { ReportForm } from '@/components/report-form'
import { api } from '@/lib/api'
import { isActive } from '@/lib/flow'
import { CHANNEL_LABEL, LANG_LABEL, ROLE_LABEL, STATUS_LABEL, fieldAnswer, humanize, shortDate } from '@/lib/format'
import { useMe, useReport } from '@/lib/queries'
import type { ReportDetail } from '@/lib/types'
import { Button, ButtonLink } from '@/shared/ui/button'
import { Notice, Skeleton, StatusText, type Tone } from '@/shared/ui/feedback'
import { Field, TextArea } from '@/shared/ui/field'

const STATUS_TONE: Record<string, Tone> = { needs_review: 'warn', approved: 'good', rejected: 'bad', submitted: 'good', draft: 'neutral' }

function clock(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** The voice note itself, so the reviewer can hear what the transcript may have misheard. Loads only on play. */
function VoiceNote({ id, recording }: { id: number, recording: NonNullable<ReportDetail['recording']> }) {
  return (
    <div className="mt-4 border-t border-line pt-3">
      {/* The transcript above is its caption. */}
      <audio controls preload="none" src={`/api/v1/submissions/${id}/recording`} className="w-full" aria-label="Voice note" />
      <p className="mt-1.5 text-xs text-muted">
        {recording.seconds ? `Voice note, ${clock(recording.seconds)}. ` : 'Voice note. '}
        {`Kept until ${shortDate(recording.kept_until, true)}, then deleted. Each listen is logged.`}
      </p>
    </div>
  )
}

function Answers({ r }: { r: ReportDetail }) {
  const fields = (r.template_detail?.fields ?? []).filter(f => f.type !== 'photo' && isActive(f, r.data))
  return (
    <dl className="divide-y divide-line">
      {fields.map(f => (
        <div key={f.key} className="grid gap-1 py-2.5 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] sm:gap-4">
          <dt className="text-sm text-muted">{f.label_text}</dt>
          <dd className="font-semibold">{fieldAnswer(f, r.data[f.key])}</dd>
        </div>
      ))}
    </dl>
  )
}

function SendBack({ id, onDone }: { id: number, onDone: () => void }) {
  const [note, setNote] = useState('')
  const reject = useMutation({
    mutationFn: () => api(`/submissions/${id}/review`, { method: 'POST', json: { decision: 'reject', note } }),
    onSuccess: onDone,
  })
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        reject.mutate()
      }}
    >
      <Field label="What needs fixing?" hint="The sender sees this note. Be specific, for example which number looks wrong." required error={reject.error ? (reject.error as Error).message : undefined}>
        {({ id: fid, describedBy }) => <TextArea id={fid} aria-describedby={describedBy} rows={3} value={note} onChange={e => setNote(e.target.value)} />}
      </Field>
      <Button type="submit" variant="secondary" busy={reject.isPending} disabled={!note.trim()}>Send back</Button>
    </form>
  )
}

export default function ReportPage() {
  const { id } = useParams<{ id: string }>()
  const reportId = Number(id)
  const { data: me } = useMe()
  const report = useReport(reportId)
  const qc = useQueryClient()
  const [done, setDone] = useState<'' | 'approved' | 'rejected'>('')
  const r = report.data

  const refresh = (what: 'approved' | 'rejected') => {
    setDone(what)
    void qc.invalidateQueries({ queryKey: ['report', reportId] })
    void qc.invalidateQueries({ queryKey: ['area-reports'] })
    void qc.invalidateQueries({ queryKey: ['dashboard'] })
  }

  const board = r
    ? (
        <div className="max-w-prose">
          <p className="text-sm font-semibold text-board-muted">{r.template}</p>
          <h1 className="stretch-semi mt-1 text-2xl font-bold">{r.school}</h1>
          <p className="mt-2 text-base text-board-muted">
            {`${CHANNEL_LABEL[r.channel]} from ${r.reporter || 'a field user'} (${ROLE_LABEL[r.role] ?? r.role}${r.block ? `, ${r.block}` : ''}), for ${shortDate(r.report_date, true)}.`}
          </p>
        </div>
      )
    : <Skeleton className="h-24 max-w-md bg-board-line" />

  return (
    <AppShell board={board}>
      {report.isLoading && <Skeleton className="h-96 max-w-3xl" />}
      {report.error && (
        <Notice tone="bad" title="This report could not be opened" action={<ButtonLink href="/dashboard" variant="secondary" size="sm">Go to dashboards</ButtonLink>}>
          It may be outside your area, or the link may be wrong.
        </Notice>
      )}

      {r && (
        <div className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div className="min-w-0 space-y-6">
            {done === 'approved' && <Notice tone="good" title="Approved">The report now counts as checked on the dashboard.</Notice>}
            {done === 'rejected' && <Notice tone="good" title="Sent back">The sender can see your note.</Notice>}

            {r.transcript && (
              <figure className="rounded-lg border-l-4 border-board bg-surface px-5 py-4">
                <figcaption className="text-xs font-semibold text-muted">{r.channel === 'call' ? 'What was said in the call' : 'What was said'}</figcaption>
                <blockquote lang={r.language} className="mt-1 whitespace-pre-line text-base">{r.transcript}</blockquote>
                {r.recording && <VoiceNote id={r.id} recording={r.recording} />}
              </figure>
            )}

            <section aria-labelledby="answers-title" className="rounded-lg border border-line bg-surface p-5 sm:p-6">
              <h2 id="answers-title" className="text-lg">{r.can_review ? 'Check the answers' : 'Answers'}</h2>
              {r.can_review && r.template_detail
                ? (
                    <>
                      <p className="mb-6 mt-1 text-sm text-muted">Correct anything that does not match what was said, then approve.</p>
                      <ReportForm
                        template={r.template_detail}
                        programme={r.programme_code}
                        schoolId={0}
                        lang={me?.language ?? 'en'}
                        initialData={r.data}
                        submitLabel="Approve"
                        submit={data => api<{ id: number }>(`/submissions/${r.id}/review`, { method: 'POST', json: { decision: 'approve', data } })}
                        onSaved={() => refresh('approved')}
                      />
                    </>
                  )
                : <Answers r={r} />}
            </section>

            {r.can_review && (
              <section aria-labelledby="sendback-title" className="rounded-lg border border-line bg-surface p-5 sm:p-6">
                <h2 id="sendback-title" className="text-lg">Or send it back</h2>
                <p className="mb-4 mt-1 text-sm text-muted">If the report cannot be fixed here, send it back to the person who sent it.</p>
                <SendBack id={r.id} onDone={() => refresh('rejected')} />
              </section>
            )}
          </div>

          <aside className="space-y-6">
            <section aria-labelledby="about-title" className="rounded-lg border border-line bg-surface p-5">
              <h2 id="about-title" className="text-base">About this report</h2>
              <dl className="mt-3 space-y-3 text-sm">
                <div><dt className="text-muted">Status</dt><dd className="mt-0.5"><StatusText tone={STATUS_TONE[r.status] ?? 'neutral'} className="font-semibold">{STATUS_LABEL[r.status] ?? r.status}</StatusText></dd></div>
                <div><dt className="text-muted">Sent by</dt><dd className="mt-0.5 font-semibold">{r.mine ? 'You' : `${r.reporter} (${ROLE_LABEL[r.role] ?? r.role})`}</dd></div>
                <div><dt className="text-muted">How</dt><dd className="mt-0.5 font-semibold">{`${CHANNEL_LABEL[r.channel]}, in ${LANG_LABEL[r.language] ?? r.language}`}</dd></div>
                <div><dt className="text-muted">Reference</dt><dd className="mt-0.5 font-semibold tabular">{r.id}</dd></div>
              </dl>
              {r.is_sample && <p className="mt-4 text-xs text-muted">Sample data: this school and person are made up.</p>}
              {r.mine && r.status === 'needs_review' && <p className="mt-4 text-sm">Someone else in your area will check this report.</p>}
            </section>

            {r.reviews.length > 0 && (
              <section aria-labelledby="history-title" className="rounded-lg border border-line bg-surface p-5">
                <h2 id="history-title" className="text-base">Review</h2>
                <ol className="mt-3 space-y-4 text-sm">
                  {r.reviews.map((v, i) => (
                    <li key={i}>
                      <p className="font-semibold">{`${v.decision === 'approve' ? 'Approved' : 'Sent back'} by ${v.by} (${ROLE_LABEL[v.by_role] ?? v.by_role})`}</p>
                      {v.at && <p className="text-xs text-muted"><time dateTime={v.at}>{shortDate(v.at.slice(0, 10), true)}</time></p>}
                      {v.note && <p className="mt-1">{v.note}</p>}
                      {Object.keys(v.changes).length > 0 && (
                        <p className="mt-1 text-muted">{`Corrected: ${Object.keys(v.changes).map(k => r.template_detail?.fields.find(f => f.key === k)?.label_text ?? humanize(k)).join(', ')}`}</p>
                      )}
                    </li>
                  ))}
                </ol>
              </section>
            )}
          </aside>
        </div>
      )}
    </AppShell>
  )
}
