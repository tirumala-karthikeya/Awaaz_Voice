'use client'

import type { Room } from 'livekit-client'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/lib/api'
import type { AskAnswer, Lang } from '@/lib/types'
import { watchLevel } from './live-call'

export type AskCallPhase = 'idle' | 'connecting' | 'waiting' | 'live' | 'ended'
export type AskCallAgent = 'listening' | 'thinking' | 'speaking' | ''
export type AskCallMsg = { n: number } & (
  | { type: 'thinking', heard: string }
  | { type: 'answer', heard: string, say: string, answer: AskAnswer | null, ok: boolean, ended: boolean }
  | { type: 'ended' }
)

const TOPIC = 'awaaz.call'
const LAST_TURN = 'awaaz.turn'
const AGENT_WAIT_MS = 15_000

/**
 * Asking by voice from the corner chat: a LiveKit call with the Awaaz agent in "ask" mode.
 * You speak a question, Awaaz reads the answer's sentence aloud, and `onMessage` gets each
 * turn so the chat can show the full answer. Nothing is recorded.
 */
export function useAskCall(onMessage: (m: AskCallMsg) => void) {
  const [phase, setPhase] = useState<AskCallPhase>('idle')
  const [agent, setAgent] = useState<AskCallAgent>('')
  const [hearing, setHearing] = useState('')
  const [muted, setMuted] = useState(false)
  const [blocked, setBlocked] = useState(false)
  const [error, setError] = useState('')
  const room = useRef<Room | null>(null)
  const lastN = useRef(0)
  const level = useRef(0)
  const speaker = useRef<HTMLDivElement | null>(null)
  const stopLevel = useRef<() => void>(() => {})
  const handler = useRef(onMessage)
  useEffect(() => {
    handler.current = onMessage
  })

  useEffect(() => () => {
    stopLevel.current()
    void room.current?.disconnect()
  }, [])

  const take = (raw: string | undefined) => {
    if (!raw)
      return
    let m: AskCallMsg
    try {
      m = JSON.parse(raw) as AskCallMsg
    }
    catch {
      return
    }
    // Updates come by data packet and by attribute; take each once, in order.
    if (m.n <= lastN.current)
      return
    lastN.current = m.n
    if (m.type === 'thinking')
      setHearing('')
    if (m.type === 'ended') {
      void room.current?.disconnect()
      return
    }
    setPhase('live')
    handler.current(m)
  }

  const start = async (programme: string, language: Lang) => {
    setPhase('connecting')
    setError('')
    setAgent('')
    lastN.current = 0
    try {
      const call = await api<{ url: string, token: string }>('/calls/ask', { method: 'POST', json: { programme, language } })
      const { Room, RoomEvent, Track } = await import('livekit-client')
      const r = new Room({ audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      room.current = r
      r.on(RoomEvent.DataReceived, (payload, participant, _kind, topic) => {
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
          setAgent(s === 'initializing' ? '' : s as AskCallAgent)
        take(changed[LAST_TURN])
      })
      r.on(RoomEvent.AudioPlaybackStatusChanged, () => setBlocked(!r.canPlaybackAudio))
      r.on(RoomEvent.Disconnected, () => {
        stopLevel.current()
        setPhase('ended')
        setAgent('')
        setHearing('')
        setMuted(false)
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
      const mic = await r.localParticipant.setMicrophoneEnabled(true)
      if (mic?.track?.mediaStreamTrack)
        stopLevel.current = watchLevel(mic.track.mediaStreamTrack, level)
      await r.startAudio().catch(() => setBlocked(true))

      setTimeout(() => {
        if (![...r.remoteParticipants.values()].some(p => p.isAgent) && r.state === 'connected') {
          setError('Awaaz did not join the call. It may be busy; type your question instead.')
          void r.disconnect()
        }
      }, AGENT_WAIT_MS)
    }
    catch (e) {
      stopLevel.current()
      void room.current?.disconnect()
      setPhase('idle')
      setError(e instanceof ApiError
        ? e.message
        : /permission|denied|NotAllowed/i.test(String(e))
          ? 'The browser blocked the microphone. Allow it for this site, or type your question.'
          : 'The call could not connect. Check the internet connection and try again.')
    }
  }

  const end = () => void room.current?.disconnect()

  const toggleMute = async () => {
    const next = !muted
    await room.current?.localParticipant.setMicrophoneEnabled(!next)
    setMuted(next)
  }

  /** A typed question during the call goes to Awaaz the same way, and is answered aloud. */
  const sendText = async (text: string) => {
    await room.current?.localParticipant.sendText(text, { topic: 'lk.chat' })
  }

  const unblock = () => void room.current?.startAudio().then(() => setBlocked(false))

  return {
    phase,
    agent,
    hearing,
    muted,
    blocked,
    error,
    level,
    speaker,
    live: phase === 'waiting' || phase === 'live',
    start,
    end,
    toggleMute,
    sendText,
    unblock,
  }
}
