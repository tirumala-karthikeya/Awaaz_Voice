'use client'

import { useMutation } from '@tanstack/react-query'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useId, useRef, useState } from 'react'
import { api } from '@/lib/api'
import { useFeatures, useMe, useNav, useSuggestions } from '@/lib/queries'
import type { AskAnswer, AskPlan } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { AskIcon, CallIcon, CloseIcon, SendIcon } from '@/shared/ui/icons'
import { VoiceMark } from '@/shared/ui/voice-loader'
import type { AskCallAgent, AskCallMsg } from './ask-call'
import { useAskCall } from './ask-call'
import { LevelMark } from './capture'

/** One exchange in the chat. A question asked by voice has `voice`; a line Awaaz says on the call by itself
 * (its greeting, "Are you still there?") has no question, only `said`. */
type Turn = { key: number, question?: string, answer?: AskAnswer, error?: string, said?: string, voice?: boolean }

const CALL_STATUS: Record<AskCallAgent, string> = {
  listening: 'Listening. Ask your question.',
  thinking: 'Working it out…',
  speaking: 'Awaaz is answering. Talk over it to ask something else.',
  '': 'Waiting for Awaaz to join…',
}

// Pages where the corner chat would get in the way: Ask itself, and the report form people are filling in.
const HIDDEN = [/^\/ask(\/|$)/, /^\/report(\/|$)/]

/** The short version of an answer: the sentence, the top of its table or list, how it was found. */
function Reply({ a, onNavigate }: { a: AskAnswer, onNavigate: () => void }) {
  const table = a.table
  const valueKey = table?.columns[1]?.key
  return (
    <div className="space-y-2">
      <p className="font-semibold leading-snug" lang={a.language ?? 'en'}>{a.sentence}</p>
      {table && valueKey && (
        <table className="w-full text-sm">
          <caption className="sr-only">{table.title}</caption>
          <thead className="sr-only">
            <tr>{table.columns.map(c => <th key={c.key} scope="col">{c.label}</th>)}</tr>
          </thead>
          <tbody>
            {table.rows.slice(0, 5).map(r => (
              <tr key={String(r.area)} className="border-t border-line">
                <th scope="row" className="py-1 pr-2 text-left font-normal">{r.area}</th>
                <td className="py-1 pr-2 text-right tabular-nums">{r[valueKey]}</td>
                {'status' in r && <td className="py-1 text-right text-muted">{r.status}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {a.follow_up && (
        <ul className="space-y-1.5 text-sm">
          {a.follow_up.rows.slice(0, 3).map(r => (
            <li key={r.school} className="border-t border-line pt-1.5">
              <span className="font-semibold">{r.school}</span>
              <span className="block text-muted">{r.reasons[0]}</span>
            </li>
          ))}
        </ul>
      )}
      {a.kind !== 'none' && <p className="text-xs text-muted">{`How this was answered: ${a.how}.`}</p>}
      {a.link && (
        <Link href={a.link} onClick={onNavigate} className="inline-block text-sm font-semibold text-action underline underline-offset-4">
          {a.follow_up && a.follow_up.total > 3 ? `See all ${a.follow_up.total} on the dashboard` : 'Open this on the dashboard'}
        </Link>
      )}
    </div>
  )
}

/** "Ask" in the bottom-right corner of every signed-in page: the same answers as /ask, in a small panel. */
export function AskWidget() {
  const pathname = usePathname()
  const nav = useNav()
  const features = useFeatures()
  const programmes = nav.data?.programmes ?? []
  const onDashboard = pathname.match(/^\/dashboard\/([^/]+)/)?.[1]
  const [chosen, setChosen] = useState('')
  // Off a dashboard, start on a real programme: "All programmes" only has the overview figures to answer from.
  const firstProgramme = programmes.find(p => p.code !== 'all')?.code
  const pick = [chosen, onDashboard, firstProgramme, programmes[0]?.code].find(c => c && programmes.some(p => p.code === c)) ?? ''
  const [open, setOpen] = useState(false)
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<Turn[]>([])
  const suggestions = useSuggestions(open ? pick : '')
  const aiOn = !!features.data?.ask_ai
  const lang = useMe().data?.language ?? 'en'
  const canTalk = aiOn && !!features.data?.ask_call?.[lang]
  const asked = new Set(turns.map(t => t.question))
  const offered = (suggestions.data?.suggestions ?? []).filter(s => !asked.has(s.question))
  const launcher = useRef<HTMLButtonElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  const log = useRef<HTMLDivElement>(null)
  const titleId = useId()
  const hintId = useId()

  // The programme follows the dashboard you are on, until you pick one here.
  useEffect(() => setChosen(''), [onDashboard])

  // Focus moves into the panel when it opens, and back to the Ask button when it closes.
  const wasOpen = useRef(false)
  useEffect(() => {
    if (open)
      (aiOn ? input.current : panel.current?.querySelector<HTMLElement>('button[data-suggestion]') ?? panel.current?.querySelector<HTMLElement>('select, button'))?.focus()
    else if (wasOpen.current)
      launcher.current?.focus()
    wasOpen.current = open
  }, [open, aiOn])

  useEffect(() => {
    if (!open)
      return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape')
        setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight, behavior: 'smooth' })
  }, [turns])

  // Turns from the voice call: the question as Awaaz heard it, then the answer it read aloud.
  const onCall = (m: AskCallMsg) => {
    if (m.type === 'thinking') {
      if (m.heard)
        setTurns(t => [...t, { key: Date.now(), question: m.heard, voice: true }])
      return
    }
    if (m.type !== 'answer')
      return
    const reply: Partial<Turn> = m.answer ? { answer: m.answer } : { said: m.say }
    setTurns((t) => {
      const last = t.at(-1)
      if (m.heard && last?.voice && last.question === m.heard && !last.answer && !last.said)
        return [...t.slice(0, -1), { ...last, ...reply }]
      return [...t, { key: Date.now(), question: m.heard || undefined, voice: !!m.heard, ...reply }]
    })
  }
  const call = useAskCall(onCall)
  const onCallNow = call.live || call.phase === 'connecting'
  const hidden = HIDDEN.some(r => r.test(pathname))
  const endCall = call.end
  // The call does not follow you onto Ask or the report form, where the corner chat is hidden.
  useEffect(() => {
    if (hidden)
      endCall()
  }, [hidden, endCall])

  const run = useMutation({
    mutationFn: (v: { key: number, question: string, plan?: AskPlan }) =>
      api<AskAnswer>('/ask', { method: 'POST', json: { programme: pick, period: '90d', question: v.question, plan: v.plan } }),
    onSuccess: (answer, v) => setTurns(t => t.map(i => (i.key === v.key ? { ...i, answer } : i))),
    onError: (e, v) => setTurns(t => t.map(i => (i.key === v.key ? { ...i, error: (e as Error).message } : i))),
  })

  const send = (text: string, plan?: AskPlan) => {
    const key = Date.now()
    setTurns(t => [...t, { key, question: text }])
    run.mutate({ key, question: text, plan })
    // A used suggestion disappears; keep focus in the panel rather than losing it to the page.
    if (plan)
      (aiOn ? input.current : log.current)?.focus()
  }

  const close = () => setOpen(false)
  // On a phone the panel covers the page, so following a link closes it.
  const onNavigate = () => {
    if (window.matchMedia('(max-width: 639px)').matches)
      setOpen(false)
  }

  if (hidden || (nav.data && !programmes.length))
    return null

  return (
    <div className="print:hidden">
      {!open && (
        <button
          ref={launcher}
          type="button"
          onClick={() => setOpen(true)}
          aria-expanded={false}
          aria-haspopup="dialog"
          className="fixed bottom-4 right-4 z-40 inline-flex h-12 items-center gap-2 rounded-full bg-action pl-4 pr-5 font-semibold text-white shadow-lg shadow-action/25 hover:bg-action-deep sm:bottom-6 sm:right-6"
        >
          <AskIcon />
          {onCallNow ? 'Ask: on a call' : 'Ask'}
        </button>
      )}
      {open && (
        <div
          ref={panel}
          role="dialog"
          aria-labelledby={titleId}
          className="fixed inset-0 z-40 flex flex-col bg-paper sm:inset-auto sm:bottom-6 sm:right-6 sm:h-[min(38rem,calc(100dvh-3rem))] sm:w-[25rem] sm:rounded-lg sm:border sm:border-line-strong sm:shadow-xl"
        >
          <div className="on-board flex items-center gap-3 border-b border-board-line bg-board-deep px-4 py-3 text-board-ink sm:rounded-t-lg">
            <h2 id={titleId} className="text-base font-semibold">Ask about</h2>
            {programmes.length > 1
              ? (
                  <select
                    aria-label="Programme"
                    disabled={onCallNow}
                    value={pick}
                    onChange={e => setChosen(e.target.value)}
                    className="h-9 min-w-0 flex-1 rounded border border-line-strong bg-surface px-2 text-sm font-semibold text-board-ink"
                  >
                    {programmes.map(p => <option key={p.code} value={p.code}>{p.name}</option>)}
                  </select>
                )
              : <span className="flex-1 text-base font-semibold">{programmes[0]?.name}</span>}
            <button type="button" onClick={close} className="-mr-1 rounded p-1.5 text-board-muted hover:text-board-ink" aria-label="Close">
              <CloseIcon />
            </button>
          </div>

          <div ref={log} tabIndex={-1} className="flex-1 space-y-4 overflow-y-auto px-4 py-4 focus:outline-none" aria-live="polite">
            {!turns.length && (
              <p className="text-sm text-muted">
                Answers come from the dashboards, for the schools in your area, and say how they were found.
              </p>
            )}
            {turns.map(t => (
              <div key={t.key} className="space-y-2">
                {t.question && (
                  <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-action px-3 py-2 text-sm text-white">
                    {t.voice && <span className="sr-only">Said: </span>}
                    {t.question}
                  </p>
                )}
                <div className="max-w-[92%] rounded-lg border border-line bg-surface px-3 py-2.5" aria-busy={!t.answer && !t.error && !t.said}>
                  {t.answer && <Reply a={t.answer} onNavigate={onNavigate} />}
                  {t.said && <p className="text-sm">{t.said}</p>}
                  {t.error && <p className="text-sm text-bad">{t.error}</p>}
                  {!t.answer && !t.error && !t.said && <p className="flex items-center gap-2 text-sm text-muted"><VoiceMark size="sm" />Working it out…</p>}
                </div>
              </div>
            ))}
            {call.hearing && (
              <p className="ml-auto w-fit max-w-[85%] rounded-lg border border-dashed border-line-strong px-3 py-2 text-sm text-muted" aria-hidden>
                {call.hearing}
              </p>
            )}
            {!!offered.length && (
              <div className="space-y-2">
                <p className="text-xs font-semibold text-muted">{turns.length ? 'Try also' : 'Suggested questions'}</p>
                <ul className="flex flex-wrap gap-2">
                  {offered.map(s => (
                    <li key={s.question}>
                      <button
                        type="button"
                        data-suggestion
                        onClick={() => send(s.question, s.plan)}
                        className="rounded-lg border border-line-strong bg-surface px-3 py-1.5 text-left text-sm hover:border-ink"
                      >
                        {s.question}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {call.error && <p className="border-t border-line px-4 py-2 text-sm text-bad" role="alert">{call.error}</p>}
          {onCallNow && (
            <div className="on-board flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-board-line bg-board-deep px-3 py-2.5 text-board-ink">
              {call.agent === 'thinking' || call.agent === 'speaking'
                ? <span className="grid h-8 w-10 place-items-center"><VoiceMark /></span>
                : <LevelMark level={call.level} active={!call.muted && call.agent === 'listening'} className={cn('h-8 w-10', call.muted ? 'text-line-strong' : 'text-chalk')} />}
              <p className="min-w-0 flex-1 text-sm" role="status">
                {call.phase === 'connecting'
                  ? 'Connecting the call…'
                  : call.muted ? 'Microphone off. Awaaz cannot hear you.' : CALL_STATUS[call.agent]}
              </p>
              <Button variant="chalk" size="sm" onClick={call.toggleMute} aria-pressed={call.muted} disabled={!call.live}>
                {call.muted ? 'Unmute' : 'Mute'}
              </Button>
              <Button variant="secondary" size="sm" onClick={call.end}>End call</Button>
              {call.blocked && call.live && (
                <button type="button" onClick={call.unblock} className="basis-full text-left text-sm font-semibold underline underline-offset-4">
                  The browser paused the sound. Turn sound on
                </button>
              )}
            </div>
          )}
          {/* Awaaz's voice on the call. The answers are also written above. */}
          <div ref={call.speaker} className="hidden" />

          <form
            className="border-t border-line bg-surface px-3 pb-3 pt-2"
            onSubmit={(e) => {
              e.preventDefault()
              const text = question.trim()
              if (!text)
                return
              setQuestion('')
              if (call.live)
                void call.sendText(text) // answered on the call, aloud and in the chat
              else
                send(text)
            }}
          >
            <div className="flex items-center gap-2">
              <input
                ref={input}
                value={question}
                onChange={e => setQuestion(e.target.value)}
                maxLength={300}
                disabled={!aiOn}
                aria-label="Your question"
                aria-describedby={hintId}
                placeholder={aiOn ? 'Ask in English, Hindi, Kannada or Telugu' : 'Typing needs the AI service'}
                className="h-11 min-w-0 flex-1 rounded border border-line-strong bg-surface px-3 text-base placeholder:text-muted disabled:bg-paper"
              />
              <button
                type="submit"
                disabled={!aiOn || !question.trim() || run.isPending}
                aria-label="Ask"
                className={cn('grid size-11 shrink-0 place-items-center rounded bg-action text-white hover:bg-action-deep', 'disabled:bg-line disabled:text-muted')}
              >
                <SendIcon />
              </button>
              {canTalk && !onCallNow && (
                <button
                  type="button"
                  onClick={() => void call.start(pick, lang)}
                  className="inline-flex h-11 shrink-0 items-center gap-1.5 rounded border border-line-strong px-3 text-sm font-semibold hover:border-ink"
                >
                  <CallIcon />
                  Talk
                </button>
              )}
            </div>
            <p id={hintId} className="mt-1.5 text-xs text-muted">
              {!aiOn
                ? 'The AI service is not set up on this server. The suggested questions work without it.'
                : onCallNow
                  ? 'Ask in English, Hindi, Kannada or Telugu, or type here. Awaaz answers aloud in the language you ask in, or say “talk in Telugu” to switch. The call is not recorded.'
                  : 'The AI only picks which figure answers it; it never sees the data.'}
            </p>
          </form>
        </div>
      )}
    </div>
  )
}
