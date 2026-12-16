'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/lib/api'
import { fieldAnswer } from '@/lib/format'
import { clock, useRecorder } from '@/lib/use-recorder'
import type { FlowState, HeardState, Lang, Template } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice } from '@/shared/ui/feedback'
import { MicIcon, SendIcon } from '@/shared/ui/icons'
import { LevelMark } from './capture'

type Msg = { from: 'ai' | 'user', text: string }
type Props = {
  template: Template
  programme: string
  schoolId: number
  lang: Lang
  /** Whether the server can hear and speak this language (GET /system/features). */
  canHear: boolean
  canSpeak: boolean
  onSaved: (id: number) => void
  /** Open the full form with what the call collected, to check before sending. */
  onCheck: (data: Record<string, unknown>, transcript: string) => void
}

async function playSpeech(text: string, lang: Lang, audioEl: HTMLAudioElement): Promise<void> {
  const res = await fetch('/api/v1/speech', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: text.slice(0, 600), language: lang }),
  })
  if (!res.ok)
    return
  const url = URL.createObjectURL(await res.blob())
  audioEl.src = url
  audioEl.onended = () => URL.revokeObjectURL(url)
  await audioEl.play().catch(() => {}) // some phones block sound until the next tap; the text is on screen anyway
}

/**
 * "Talk to Awaaz": one question at a time. Tap to answer, tap again to send.
 * Awaaz fills what it heard, asks only for what is missing, then reads the report back.
 * The same steps run over a streaming LiveKit call later; this version works on any phone browser.
 */
export function VoiceCall({ template, programme, schoolId, lang, canHear, canSpeak, onSaved, onCheck }: Props) {
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [state, setState] = useState<FlowState | null>(null)
  const [typing, setTyping] = useState(!canHear)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const transcript = useRef<string[]>([])
  const sending = useRef(false)
  const log = useRef<HTMLOListElement>(null)
  const voice = useRef<HTMLAudioElement>(null)
  const r = useRecorder(120)

  const say = useCallback((line: string) => {
    setMsgs(m => [...m, { from: 'ai', text: line }])
    if (canSpeak && voice.current)
      void playSpeech(line, lang, voice.current)
  }, [canSpeak, lang])

  useEffect(() => {
    api<FlowState>(`/flow/${template.code}/turn`, { method: 'POST', json: { language: lang } })
      .then((s) => {
        setState(s)
        say(s.next_question)
      })
      .catch(e => setError((e as Error).message))
  }, [template.code, lang, say])

  useEffect(() => {
    log.current?.lastElementChild?.scrollIntoView({ block: 'nearest' })
  }, [msgs])

  const handle = (s: FlowState, said: string) => {
    transcript.current.push(said)
    setMsgs(m => [...m, { from: 'user', text: said }])
    setState(s)
    if (s.confirmed) // "yes" to the read-back: send it, as the button does
      void save(s)
    else
      say(s.complete ? s.readback : s.next_question)
  }

  const fail = (e: unknown) => {
    const err = e as ApiError
    setError(err.status === 503 ? `${err.message} You can type your answers instead.` : err.message)
    if (err.status === 503)
      setTyping(true)
  }

  // A finished recording is sent straight away: tap, speak, tap.
  useEffect(() => {
    if (r.state !== 'done' || !r.blob)
      return
    const blob = r.blob
    r.reset()
    setBusy(true)
    setError('')
    const form = new FormData()
    form.set('language', lang)
    form.set('data', JSON.stringify(state?.data ?? {}))
    form.set('audio', blob, blob.type.includes('mp4') ? 'turn.mp4' : 'turn.webm')
    api<HeardState>(`/flow/${template.code}/voice-turn`, { method: 'POST', body: form })
      .then(s => handle(s, s.transcript))
      .catch(fail)
      .finally(() => setBusy(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [r.state, r.blob])

  const sendText = async (e: React.FormEvent) => {
    e.preventDefault()
    const said = text.trim()
    if (!said || busy)
      return
    setText('')
    setBusy(true)
    setError('')
    try {
      handle(await api<FlowState>(`/flow/${template.code}/turn`, { method: 'POST', json: { data: state?.data ?? {}, utterance: said, language: lang } }), said)
    }
    catch (err) {
      fail(err)
    }
    finally {
      setBusy(false)
    }
  }

  const save = async (report: FlowState) => {
    if (sending.current)
      return
    sending.current = true
    setBusy(true)
    setError('')
    try {
      const res = await api<{ id: number }>('/submissions', {
        method: 'POST',
        json: { template_code: template.code, programme_code: programme, school_id: schoolId, data: report.data, channel: 'call', language: lang, transcript: transcript.current.join('\n') },
      })
      onSaved(res.id)
    }
    catch (err) {
      setError((err as Error).message)
    }
    finally {
      sending.current = false
      setBusy(false)
    }
  }

  const recording = r.state === 'recording'
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <section aria-label="Call with Awaaz" className="flex min-h-[24rem] flex-col overflow-hidden rounded-lg border border-line bg-surface">
        <ol ref={log} className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite" lang={lang}>
          {msgs.map((m, i) => (
            <li key={i} className={cn('max-w-[85%] rounded-lg px-4 py-2.5 text-base', m.from === 'ai' ? 'bg-paper' : 'ml-auto bg-action text-white')}>
              <span className="sr-only">{m.from === 'ai' ? 'Awaaz: ' : 'You: '}</span>
              {m.text}
            </li>
          ))}
          {busy && <li className="text-sm text-muted">Awaaz is listening to your answer…</li>}
        </ol>
        {error && <div className="px-4 pb-3"><Notice tone="bad" title={error} /></div>}
        {r.error && <div className="px-4 pb-3"><Notice tone="bad" title={r.error} /></div>}

        {typing
          ? (
              <form onSubmit={sendText} className="flex gap-2 border-t border-line p-3">
                <label htmlFor="utterance" className="sr-only">Your answer</label>
                <input
                  id="utterance"
                  className="h-11 min-w-0 flex-1 rounded border border-line-strong px-3 text-base focus:border-focus focus:outline-none"
                  placeholder={state?.complete ? 'Type a correction, or yes to send' : 'Type your answer'}
                  value={text}
                  onChange={e => setText(e.target.value)}
                  lang={lang}
                />
                <Button type="submit" disabled={!text.trim()} busy={busy} aria-label="Send">
                  <SendIcon width={18} height={18} />
                </Button>
              </form>
            )
          : (
              <div className="flex items-center gap-4 border-t border-board-line bg-board-deep p-3 text-board-ink on-board">
                <Button variant="chalk" size="lg" onClick={recording ? r.stop : r.start} disabled={busy} busy={r.state === 'asking'} aria-pressed={recording}>
                  {recording ? <span className="h-3.5 w-3.5 rounded-sm bg-ink" aria-hidden /> : <MicIcon />}
                  {recording ? 'Send answer' : 'Answer'}
                </Button>
                {recording
                  ? <><LevelMark level={r.level} active className="h-10 w-12 text-chalk" /><span className="tabular text-sm">{clock(r.seconds)}</span></>
                  : <span className="text-sm text-board-muted">Tap, speak, tap again.</span>}
              </div>
            )}
        {canHear && (
          <button type="button" className="border-t border-line px-4 py-2 text-left text-sm font-semibold text-action underline underline-offset-4" onClick={() => setTyping(t => !t)}>
            {typing ? 'Speak instead' : 'Type instead'}
          </button>
        )}
        {/* Questions read aloud. Captions are the conversation above. */}
        <audio ref={voice} className="hidden" />
      </section>

      <FilledPanel template={template} lang={lang} state={state} busy={busy} onSave={() => state && void save(state)} onCheck={() => state && onCheck(state.data, transcript.current.join('\n'))} />
    </div>
  )
}

/** "What Awaaz has filled in": the report as it stands, beside the conversation. Shared by both kinds of call. */
export function FilledPanel({ template, lang, state, busy, onSave, onCheck }: {
  template: Template
  lang: Lang
  state: FlowState | null
  busy: boolean
  onSave: () => void
  onCheck: () => void
}) {
  return (
    <section aria-labelledby="understood" className="rounded-lg border border-line bg-surface p-4">
      <h2 id="understood" className="text-base">What Awaaz has filled in</h2>
      <dl className="mt-3 divide-y divide-line text-sm" lang={lang}>
        {template.fields.filter(f => f.type !== 'photo').map(f => (
          <div key={f.key} className={cn('flex gap-3 py-2', state?.next_field === f.key && 'bg-paper -mx-2 rounded px-2')}>
            <dt className="w-1/2 text-muted">{f.label_text}</dt>
            <dd className={cn('w-1/2 font-semibold', state?.errors[f.key] && 'text-bad')}>
              {state?.data[f.key] !== undefined
                ? fieldAnswer(f, state.data[f.key])
                : <span className="font-normal text-muted">{state?.missing.includes(f.key) ? 'Still needed' : 'Not asked'}</span>}
            </dd>
          </div>
        ))}
      </dl>
      {state?.complete && (
        <div className="mt-4 flex flex-col gap-2">
          <Button onClick={onSave} busy={busy}>Send for review</Button>
          <Button variant="secondary" onClick={onCheck}>Check the answers first</Button>
        </div>
      )}
    </section>
  )
}
