'use client'

import type { Room } from 'livekit-client'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/lib/api'
import type { FlowState, Lang, Template } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice } from '@/shared/ui/feedback'
import { CallIcon, SendIcon } from '@/shared/ui/icons'
import { VoiceMark } from '@/shared/ui/voice-loader'
import { LevelMark } from './capture'
import { FilledPanel } from './voice-call'

type Line = { from: 'ai' | 'user', text: string }
type Phase = 'idle' | 'connecting' | 'waiting' | 'live' | 'ended'
type AgentState = 'listening' | 'thinking' | 'speaking' | ''
type CallMsg = { n: number } & (
  | { type: 'turn', heard: string, say: string, ok: boolean, ended: boolean, send?: boolean, state: FlowState }
  | { type: 'thinking', heard: string }
  | { type: 'ended' }
)

const TOPIC = 'awaaz.call'
const LAST_TURN = 'awaaz.turn' // the agent's attribute with its latest turn (survives a lost packet)
const AGENT_WAIT_MS = 15_000

const STATUS: Record<AgentState, string> = {
  listening: 'Listening. Speak when you are ready.',
  thinking: 'Filling in the report…',
  speaking: 'Awaaz is speaking. You can talk over it to answer.',
  '': 'Connecting…',
}

/** The microphone level, for the moving mark. */
export function watchLevel(track: MediaStreamTrack, level: React.RefObject<number>): () => void {
  const ctx = new AudioContext()
  const analyser = ctx.createAnalyser()
  analyser.fftSize = 512
  ctx.createMediaStreamSource(new MediaStream([track])).connect(analyser)
  const buf = new Uint8Array(analyser.fftSize)
  let id = 0
  const tick = () => {
    analyser.getByteTimeDomainData(buf)
    let peak = 0
    for (const v of buf) peak = Math.max(peak, Math.abs(v - 128) / 128)
    level.current = Math.min(1, peak * 2.2)
    id = requestAnimationFrame(tick)
  }
  tick()
  return () => {
    cancelAnimationFrame(id)
    void ctx.close()
  }
}

/**
 * "Talk to Awaaz" as a real call: no tapping. LiveKit streams the audio to the Awaaz
 * agent, which hears when you stop, fills the report and asks only what is missing.
 * Typed answers go the same way. Nothing is saved until you say yes to the read-back
 * or tap "Send for review".
 */
export function LiveCall({ template, programme, schoolId, lang, checking, onSaved, onCheck, onFallback }: {
  template: Template
  programme: string
  schoolId: number
  lang: Lang
  /** The answers are open in the form: a "yes" the call hears must not send the unedited ones. */
  checking: boolean
  onSaved: (id: number) => void
  onCheck: (data: Record<string, unknown>, transcript: string) => void
  /** Switch to the tap-to-answer call (no LiveKit). */
  onFallback: () => void
}) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [lines, setLines] = useState<Line[]>([])
  const [state, setState] = useState<FlowState | null>(null)
  const [agent, setAgent] = useState<AgentState>('')
  const [hearing, setHearing] = useState('')
  const [muted, setMuted] = useState(false)
  const [typing, setTyping] = useState(false)
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [blocked, setBlocked] = useState(false)
  const room = useRef<Room | null>(null)
  const heard = useRef<string[]>([])
  const lastN = useRef(0)
  const sending = useRef(false)
  const agentNow = useRef<AgentState>('')
  const checkingNow = useRef(checking)
  const level = useRef(0)
  const speaker = useRef<HTMLDivElement>(null)
  const log = useRef<HTMLOListElement>(null)
  const stopLevel = useRef<() => void>(() => {})

  useEffect(() => () => {
    stopLevel.current()
    void room.current?.disconnect()
  }, [])

  useEffect(() => {
    agentNow.current = agent
    checkingNow.current = checking
  }, [agent, checking])

  useEffect(() => {
    log.current?.lastElementChild?.scrollIntoView({ block: 'nearest' })
  }, [lines, hearing])

  const onMessage = (m: CallMsg) => {
    // Updates come by data packet and by attribute; take each once, in order.
    if (m.n <= lastN.current)
      return
    const missedThinking = m.n > lastN.current + 1
    lastN.current = m.n
    if (m.type === 'thinking') {
      setAgent('thinking')
      setHearing('')
      if (m.heard)
        setLines(l => [...l, { from: 'user', text: m.heard }])
      return
    }
    if (m.type === 'ended') {
      void room.current?.disconnect()
      return
    }
    if (m.heard) {
      heard.current.push(m.heard)
      if (missedThinking)
        setLines(l => [...l, { from: 'user', text: m.heard }])
    }
    setState(m.state)
    setLines(l => [...l, { from: 'ai', text: m.say }])
    setPhase('live')
    if (m.send && !checkingNow.current)
      void save(m.state, true)
  }

  const start = async () => {
    setPhase('connecting')
    setError('')
    lastN.current = 0 // a new call counts its messages from 1 again
    heard.current = []
    try {
      const call = await api<{ url: string, token: string }>('/calls', {
        method: 'POST',
        json: { template_code: template.code, programme_code: programme, school_id: schoolId, language: lang },
      })
      const { Room, RoomEvent, Track } = await import('livekit-client')
      const r = new Room({ audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      room.current = r

      const take = (raw: string | undefined) => {
        try {
          if (raw)
            onMessage(JSON.parse(raw) as CallMsg)
        }
        catch { /* not ours */ }
      }
      r.on(RoomEvent.DataReceived, (payload, participant, _kind, topic) => {
        // Only the agent speaks on this topic. A packet can arrive just before the agent is listed in the room.
        if (topic === TOPIC && (!participant || participant.isAgent))
          take(new TextDecoder().decode(payload))
      })
      r.on(RoomEvent.ParticipantConnected, (p) => {
        if (p.isAgent)
          take(p.attributes[LAST_TURN])
      })
      r.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio)
          speaker.current?.appendChild(track.attach())
      })
      r.on(RoomEvent.ParticipantAttributesChanged, (changed, p) => {
        if (!p.isAgent)
          return
        const s = changed['lk.agent.state']
        if (s)
          setAgent(s === 'initializing' ? '' : s as AgentState)
        take(changed[LAST_TURN])
      })
      r.on(RoomEvent.AudioPlaybackStatusChanged, () => setBlocked(!r.canPlaybackAudio))
      r.on(RoomEvent.Disconnected, () => {
        stopLevel.current()
        setPhase('ended')
        setAgent('')
      })
      // The words Awaaz is hearing, as you speak.
      r.registerTextStreamHandler('lk.transcription', async (reader, from) => {
        if (from.identity !== r.localParticipant.identity)
          return
        const words = await reader.readAll()
        setHearing(reader.info.attributes?.['lk.transcription_final'] === 'true' ? '' : words)
      })

      await r.connect(call.url, call.token)
      setPhase(p => (p === 'connecting' ? 'waiting' : p))
      for (const p of r.remoteParticipants.values()) {
        if (p.isAgent)
          take(p.attributes[LAST_TURN]) // already in the room before we joined (a reconnect)
      }
      const mic = await r.localParticipant.setMicrophoneEnabled(true)
      if (mic?.track?.mediaStreamTrack)
        stopLevel.current = watchLevel(mic.track.mediaStreamTrack, level)
      await r.startAudio().catch(() => setBlocked(true))

      setTimeout(() => {
        if (![...r.remoteParticipants.values()].some(p => p.isAgent) && r.state === 'connected') {
          setError('Awaaz did not join the call. The live call may be busy; use the tap-to-answer call instead.')
          void r.disconnect()
        }
      }, AGENT_WAIT_MS)
    }
    catch (e) {
      stopLevel.current()
      void room.current?.disconnect()
      const err = e as ApiError
      setPhase('idle')
      setError(err instanceof ApiError
        ? err.message
        : /permission|denied|NotAllowed/i.test(String(e))
          ? 'The browser blocked the microphone. Allow it for this site, or type your answers in the tap-to-answer call.'
          : 'The call could not connect. Check the internet connection and try again.')
    }
  }

  const toggleMute = async () => {
    const next = !muted
    await room.current?.localParticipant.setMicrophoneEnabled(!next)
    setMuted(next)
  }

  /** Open the answers in the form, with the microphone off so the call does not act on what it overhears. */
  const check = () => {
    if (!state)
      return
    if (room.current?.state === 'connected') {
      setMuted(true)
      void room.current.localParticipant.setMicrophoneEnabled(false)
    }
    onCheck(state.data, heard.current.join('\n'))
  }

  const sendText = async (e: React.FormEvent) => {
    e.preventDefault()
    const said = text.trim()
    if (!said || !room.current)
      return
    setText('')
    await room.current.localParticipant.sendText(said, { topic: 'lk.chat' })
  }

  /** Let Awaaz finish "Sending it for review" before the page moves on (at most 4 seconds). */
  const lineSpoken = async () => {
    const started = Date.now()
    let spoke = false
    while (Date.now() - started < 4000 && room.current?.state === 'connected') {
      spoke ||= agentNow.current === 'speaking'
      if (agentNow.current !== 'speaking' && (spoke || Date.now() - started > 1500))
        return
      await new Promise(done => setTimeout(done, 100))
    }
  }

  const save = async (report: FlowState, bySpeech = false) => {
    if (sending.current)
      return
    sending.current = true
    setSaving(true)
    setError('')
    try {
      const res = await api<{ id: number }>('/submissions', {
        method: 'POST',
        json: { template_code: template.code, programme_code: programme, school_id: schoolId, data: report.data, channel: 'call', language: lang, transcript: heard.current.join('\n') },
      })
      if (bySpeech)
        await lineSpoken()
      void room.current?.disconnect()
      onSaved(res.id)
    }
    catch (err) {
      setError((err as Error).message)
    }
    finally {
      sending.current = false
      setSaving(false)
    }
  }

  const live = phase === 'waiting' || phase === 'live'

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <section aria-label="Call with Awaaz" className="flex min-h-[24rem] flex-col overflow-hidden rounded-lg border border-line bg-surface">
        {phase === 'idle'
          ? (
              <div className="flex flex-1 flex-col items-start justify-center gap-4 p-6">
                <p className="max-w-prose text-base">
                  Awaaz asks the questions out loud and listens. Answer in your own words, and pause when you are done; there is nothing to tap.
                </p>
                <p className="max-w-prose text-sm text-muted">Use headphones if you can. The call is not recorded, and it ends after 10 minutes.</p>
                <Button size="lg" onClick={start}>
                  <CallIcon />
                  Start the call
                </Button>
              </div>
            )
          : (
              <ol ref={log} className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite" lang={lang}>
                {lines.map((m, i) => (
                  <li key={i} className={cn('max-w-[85%] rounded-lg px-4 py-2.5 text-base', m.from === 'ai' ? 'bg-paper' : 'ml-auto bg-action text-white')}>
                    <span className="sr-only">{m.from === 'ai' ? 'Awaaz: ' : 'You: '}</span>
                    {m.text}
                  </li>
                ))}
                {hearing && (
                  <li className="ml-auto max-w-[85%] rounded-lg border border-dashed border-line-strong px-4 py-2.5 text-base text-muted" aria-hidden>
                    {hearing}
                  </li>
                )}
                {phase === 'connecting' && <li className="text-sm text-muted">Connecting the call…</li>}
                {phase === 'waiting' && <li className="text-sm text-muted">Waiting for Awaaz to join…</li>}
                {phase === 'ended' && <li className="text-sm text-muted">The call has ended.</li>}
              </ol>
            )}

        {error && <div className="px-4 pb-3"><Notice tone="bad" title={error} /></div>}
        {blocked && live && (
          <div className="px-4 pb-3">
            <Notice title="The browser has paused the sound" action={<Button size="sm" variant="secondary" onClick={() => room.current?.startAudio().then(() => setBlocked(false))}>Turn sound on</Button>}>
              Tap to hear Awaaz. The questions are also written above.
            </Notice>
          </div>
        )}

        {live && (typing
          ? (
              <form onSubmit={sendText} className="flex gap-2 border-t border-line p-3">
                <label htmlFor="live-utterance" className="sr-only">Your answer</label>
                <input
                  id="live-utterance"
                  className="h-11 min-w-0 flex-1 rounded border border-line-strong px-3 text-base focus:border-focus focus:outline-none"
                  placeholder={state?.complete ? 'Type a correction, or yes to send' : 'Type your answer'}
                  value={text}
                  onChange={e => setText(e.target.value)}
                  lang={lang}
                />
                <Button type="submit" disabled={!text.trim()} aria-label="Send">
                  <SendIcon width={18} height={18} />
                </Button>
              </form>
            )
          : (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-board-line bg-board-deep p-3 text-board-ink on-board">
                {agent === 'thinking' || agent === 'speaking'
                  ? <span className="grid h-10 w-12 place-items-center"><VoiceMark /></span>
                  : <LevelMark level={level} active={!muted && agent === 'listening'} className={cn('h-10 w-12', muted ? 'text-line-strong' : 'text-chalk')} />}
                <p className="min-w-0 flex-1 text-sm" role="status">{muted ? 'Microphone off. Awaaz cannot hear you.' : STATUS[agent]}</p>
                <Button variant="chalk" size="sm" onClick={toggleMute} aria-pressed={muted}>{muted ? 'Unmute' : 'Mute'}</Button>
                <Button variant="secondary" size="sm" onClick={() => void room.current?.disconnect()}>End call</Button>
              </div>
            ))}

        <div className="flex flex-wrap gap-x-5 border-t border-line px-4 py-2 text-sm">
          {live && (
            <button type="button" className="font-semibold text-action underline underline-offset-4" onClick={() => setTyping(t => !t)}>
              {typing ? 'Speak instead' : 'Type instead'}
            </button>
          )}
          {(phase === 'idle' || phase === 'ended') && (
            <button type="button" className="font-semibold text-action underline underline-offset-4" onClick={onFallback}>
              Use the tap-to-answer call
            </button>
          )}
          {phase === 'ended' && (
            <button type="button" className="font-semibold text-action underline underline-offset-4" onClick={start}>
              Call again
            </button>
          )}
        </div>
        {/* Awaaz's voice. Captions are the conversation above. */}
        <div ref={speaker} className="hidden" />
      </section>

      <FilledPanel
        template={template}
        lang={lang}
        state={state}
        busy={saving}
        onSave={() => state && void save(state)}
        onCheck={check}
      />
    </div>
  )
}
