'use client'

import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '@/lib/api'
import { clock, useRecorder } from '@/lib/use-recorder'
import type { FlowState, HeardState, Lang, Template } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice } from '@/shared/ui/feedback'
import { CameraIcon, MicIcon } from '@/shared/ui/icons'

const BAR_SHAPE = [0.45, 0.75, 1, 0.65, 0.4]

/** The Awaaz mark's five bars, moving with the speaker's voice while recording. */
export function LevelMark({ level, active, className }: { level: React.RefObject<number>, active: boolean, className?: string }) {
  const bars = useRef<(SVGLineElement | null)[]>([])
  useEffect(() => {
    if (!active)
      return
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    let id = 0
    const draw = () => {
      const l = still ? 0.5 : level.current ?? 0
      bars.current.forEach((b, i) => {
        if (!b)
          return
        const h = 6 + BAR_SHAPE[i] * (10 + l * 38)
        b.setAttribute('y1', String(28 - h / 2))
        b.setAttribute('y2', String(28 + h / 2))
      })
      id = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(id)
  }, [active, level])
  return (
    <svg viewBox="0 0 64 56" width="64" height="56" aria-hidden className={className}>
      {BAR_SHAPE.map((s, i) => {
        const h = 6 + s * 14
        return <line key={i} ref={el => void (bars.current[i] = el)} x1={8 + i * 12} x2={8 + i * 12} y1={28 - h / 2} y2={28 + h / 2} stroke="currentColor" strokeWidth="6" strokeLinecap="round" />
      })}
    </svg>
  )
}

const fileFor = (blob: Blob) => (blob.type.includes('mp4') ? 'note.mp4' : blob.type.includes('ogg') ? 'note.ogg' : 'note.webm')

function message(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : 'Something went wrong. Try again.'
}

/** Record a voice note, listen back, send it to Awaaz. */
export function VoiceNoteDoor({ template, lang, onHeard }: { template: Template, lang: Lang, onHeard: (s: HeardState) => void }) {
  const r = useRecorder(300)
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!r.blob)
      return
    const u = URL.createObjectURL(r.blob)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [r.blob])

  const send = async () => {
    if (!r.blob)
      return
    setBusy(true)
    setError('')
    const form = new FormData()
    form.set('template_code', template.code)
    form.set('language', lang)
    form.set('audio', r.blob, fileFor(r.blob))
    try {
      onHeard(await api<HeardState>('/voice-notes/read', { method: 'POST', body: form }))
    }
    catch (e) {
      setError(message(e))
    }
    finally {
      setBusy(false)
    }
  }

  const recording = r.state === 'recording'
  return (
    <section aria-labelledby="voice-title" className="rounded-lg border border-line bg-surface p-5 sm:p-6">
      <h2 id="voice-title" className="text-lg">Record a voice note</h2>
      <p className="mt-1 max-w-prose text-sm text-muted" lang={lang}>{template.opening}</p>

      <div className="mt-6 flex flex-col items-center gap-3 rounded-lg bg-board-deep px-4 py-8 text-center text-board-ink on-board">
        <LevelMark level={r.level} active={recording} className={recording ? 'text-chalk' : 'text-line-strong'} />
        <p className="stretch-condensed text-2xl font-bold tabular" aria-live="off">{clock(r.seconds)}</p>
        {r.state === 'done'
          ? <p className="text-sm text-board-muted">Listen back, then send it. Or record again.</p>
          : (
              <Button
                variant="chalk"
                size="lg"
                className="min-w-48"
                onClick={recording ? r.stop : r.start}
                busy={r.state === 'asking'}
                aria-pressed={recording}
              >
                {recording ? <span className="h-3.5 w-3.5 rounded-sm bg-ink" aria-hidden /> : <MicIcon />}
                {recording ? 'Stop recording' : 'Start recording'}
              </Button>
            )}
        <p className="text-xs text-board-muted" aria-live="polite">
          {recording ? 'Recording. Speak naturally; up to 5 minutes.' : r.state === 'asking' ? 'Allow the microphone when the browser asks.' : ''}
        </p>
      </div>

      {r.error && <Notice tone="bad" title={r.error} className="mt-4" />}

      {r.state === 'done' && url && (
        <div className="mt-4 space-y-4">
          <audio controls src={url} className="w-full" aria-label="Your recording" />
          {error && <Notice tone="bad" title="The voice note was not read">{error}</Notice>}
          <div className="flex flex-wrap gap-3">
            <Button onClick={send} busy={busy}>{busy ? 'Listening to your note…' : 'Send to Awaaz'}</Button>
            <Button variant="secondary" onClick={r.reset} disabled={busy}>Record again</Button>
          </div>
          <p className="text-xs text-muted">The recording is turned into text and then deleted. It is not stored.</p>
        </div>
      )}
    </section>
  )
}

/** Shrink a phone photo (often 3 to 5 MB) to a sharp-enough JPEG before upload. */
async function shrink(file: File, max = 1800): Promise<Blob> {
  try {
    const bmp = await createImageBitmap(file)
    const scale = Math.min(1, max / Math.max(bmp.width, bmp.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bmp.width * scale)
    canvas.height = Math.round(bmp.height * scale)
    canvas.getContext('2d')!.drawImage(bmp, 0, 0, canvas.width, canvas.height)
    return await new Promise<Blob>((ok, fail) => canvas.toBlob(b => (b ? ok(b) : fail(new Error('encode'))), 'image/jpeg', 0.85))
  }
  catch {
    return file // the server says clearly if it cannot use the format
  }
}

/** Take or choose a photo of a filled sheet or register page. */
export function PhotoDoor({ template, lang, onRead }: { template: Template, lang: Lang, onRead: (s: FlowState) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!file)
      return
    const u = URL.createObjectURL(file)
    setUrl(u)
    return () => URL.revokeObjectURL(u)
  }, [file])

  const pick = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError('')
    setFile(e.target.files?.[0] ?? null)
    e.target.value = ''
  }

  const read = async () => {
    if (!file)
      return
    setBusy(true)
    setError('')
    try {
      const img = await shrink(file)
      const form = new FormData()
      form.set('template_code', template.code)
      form.set('language', lang)
      form.set('photo', img, img === file ? file.name : 'sheet.jpg')
      onRead(await api<FlowState>('/photos/read', { method: 'POST', body: form }))
    }
    catch (e) {
      setError(message(e))
    }
    finally {
      setBusy(false)
    }
  }

  const pickerClass = 'inline-flex h-11 cursor-pointer items-center gap-2 rounded px-4 text-sm font-semibold has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus'
  return (
    <section aria-labelledby="photo-title" className="rounded-lg border border-line bg-surface p-5 sm:p-6">
      <h2 id="photo-title" className="text-lg">Send a photo</h2>
      <p className="mt-1 max-w-prose text-sm text-muted">
        A paper copy of this report, filled in, or a register page. Hold the phone flat over the page, in good light.
      </p>

      <div className="mt-5 flex flex-wrap gap-3">
        <label className={cn(pickerClass, 'bg-action text-white hover:bg-action-deep')}>
          <CameraIcon />
          Take a photo
          <input type="file" accept="image/*" capture="environment" className="sr-only" onChange={pick} />
        </label>
        <label className={cn(pickerClass, 'border border-line-strong bg-surface text-ink hover:border-ink')}>
          Choose from the phone
          <input type="file" accept="image/jpeg,image/png,image/webp,image/heic" className="sr-only" onChange={pick} />
        </label>
      </div>

      {file && url && (
        <div className="mt-5 space-y-4">
          {/* A local preview of the person's own photo (blob: URL), so next/image does not apply. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt="The photo you chose" className="max-h-80 w-auto rounded border border-line" />
          {error && <Notice tone="bad" title="The photo was not read">{error}</Notice>}
          <Button onClick={read} busy={busy}>{busy ? 'Reading the page…' : 'Read this photo'}</Button>
        </div>
      )}
      <p className="mt-4 text-xs text-muted">The photo is read and then deleted. Names of children on the page are never copied.</p>
    </section>
  )
}
