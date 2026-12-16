'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

export type RecorderState = 'idle' | 'asking' | 'recording' | 'done' | 'error'

// Android Chrome records webm/opus; iPhone Safari records mp4/aac. The API converts both.
const TYPES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']

function pickType(): string {
  if (typeof MediaRecorder === 'undefined')
    return ''
  return TYPES.find(t => MediaRecorder.isTypeSupported(t)) ?? ''
}

function explain(e: unknown): string {
  const name = (e as { name?: string })?.name
  if (typeof window !== 'undefined' && !window.isSecureContext)
    return 'Recording needs a secure (https) connection.'
  if (name === 'NotAllowedError' || name === 'SecurityError')
    return 'The microphone is blocked for this site. Allow it in the browser’s site settings, then try again.'
  if (name === 'NotFoundError' || name === 'OverconstrainedError')
    return 'No microphone was found on this device.'
  if (name === 'NotReadableError')
    return 'Another app is using the microphone. Close it and try again.'
  return 'Recording could not start on this browser.'
}

/**
 * Microphone recording for voice notes and the call.
 * `level` is a 0..1 loudness reading, updated every frame without re-rendering;
 * read it from a requestAnimationFrame loop.
 */
export function useRecorder(maxSeconds = 300) {
  const [state, setState] = useState<RecorderState>('idle')
  const [seconds, setSeconds] = useState(0)
  const [blob, setBlob] = useState<Blob | null>(null)
  const [error, setError] = useState('')
  const level = useRef(0)

  const rec = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const audioCtx = useRef<AudioContext | null>(null)
  const timer = useRef<ReturnType<typeof setInterval> | null>(null)
  const frame = useRef<number | null>(null)

  const release = useCallback(() => {
    if (timer.current)
      clearInterval(timer.current)
    if (frame.current)
      cancelAnimationFrame(frame.current)
    stream.current?.getTracks().forEach(t => t.stop())
    audioCtx.current?.close().catch(() => {})
    timer.current = frame.current = null
    stream.current = audioCtx.current = null
    level.current = 0
  }, [])

  useEffect(() => release, [release])

  const stop = useCallback(() => {
    if (rec.current?.state === 'recording')
      rec.current.stop()
  }, [])

  const start = useCallback(async () => {
    setError('')
    setBlob(null)
    setSeconds(0)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setState('error')
      setError(explain(new Error('unsupported')))
      return
    }
    setState('asking')
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
    }
    catch (e) {
      setState('error')
      setError(explain(e))
      return
    }

    const type = pickType()
    const r = new MediaRecorder(stream.current, type ? { mimeType: type } : undefined)
    const chunks: Blob[] = []
    r.ondataavailable = e => e.data.size && chunks.push(e.data)
    r.onstop = () => {
      setBlob(new Blob(chunks, { type: r.mimeType || type || 'audio/webm' }))
      setState('done')
      release()
    }
    rec.current = r
    r.start(250)
    setState('recording')

    const began = Date.now()
    timer.current = setInterval(() => {
      const s = Math.floor((Date.now() - began) / 1000)
      setSeconds(s)
      if (s >= maxSeconds)
        stop()
    }, 250)

    // Loudness for the level bars.
    try {
      const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext
      audioCtx.current = new Ctx()
      const analyser = audioCtx.current.createAnalyser()
      analyser.fftSize = 512
      audioCtx.current.createMediaStreamSource(stream.current).connect(analyser)
      const buf = new Uint8Array(analyser.fftSize)
      const tick = () => {
        analyser.getByteTimeDomainData(buf)
        let sum = 0
        for (const v of buf) sum += ((v - 128) / 128) ** 2
        level.current = Math.min(1, Math.sqrt(sum / buf.length) * 4)
        frame.current = requestAnimationFrame(tick)
      }
      tick()
    }
    catch {
      // The level display is a nicety; recording works without it.
    }
  }, [maxSeconds, release, stop])

  const reset = useCallback(() => {
    release()
    setBlob(null)
    setSeconds(0)
    setError('')
    setState('idle')
  }, [release])

  return { state, seconds, blob, error, level, start, stop, reset }
}

export const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
