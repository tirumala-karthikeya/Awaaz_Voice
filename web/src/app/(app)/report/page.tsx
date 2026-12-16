'use client'

import { useSearchParams } from 'next/navigation'
import { Suspense, useEffect, useState } from 'react'
import { AppShell } from '@/components/app-shell'
import { PhotoDoor, VoiceNoteDoor } from '@/components/capture'
import { ReportForm } from '@/components/report-form'
import { LiveCall } from '@/components/live-call'
import { VoiceCall } from '@/components/voice-call'
import { api } from '@/lib/api'
import { LANG_LABEL, ROLE_LABEL } from '@/lib/format'
import { useFeatures, useMe, useNav, useSchools, useSenders, useTemplates } from '@/lib/queries'
import type { Channel, Features, Lang, Template } from '@/lib/types'
import { Button, ButtonLink } from '@/shared/ui/button'
import { cn } from '@/shared/ui/cn'
import { Notice, Skeleton } from '@/shared/ui/feedback'
import { CHANNEL_ICON } from '@/shared/ui/icons'

const DOORS: { key: Channel, title: string, sub: string }[] = [
  { key: 'voice', title: 'Record a voice note', sub: 'Speak; Awaaz fills the form for you to check.' },
  { key: 'call', title: 'Talk to Awaaz', sub: 'Answer a few questions out loud. It asks only what is missing.' },
  { key: 'form', title: 'Fill the form', sub: 'Type the answers yourself.' },
  { key: 'photo', title: 'Send a photo', sub: 'A filled paper sheet or a register page.' },
]
const LANGS: Lang[] = ['en', 'hi', 'kn', 'te']

/** Why a way of reporting is not available, or '' when it is. */
function unavailable(door: Channel, template: Template | undefined, f: Features | undefined, lang: Lang): string {
  if (template && !template.channels.includes(door))
    return 'Not used for this report type.'
  if (door === 'form')
    return ''
  if (!f)
    return 'Checking…'
  const on = door === 'voice' ? f.voice[lang] : f.photo // the call can always be typed once the AI is on
  return on ? '' : 'Not switched on for this demo yet: the AI service keys are not set up.'
}

type Checked = { channel: Exclude<Channel, 'form'>, data: Record<string, unknown>, transcript: string, recordingId?: number | null }

function Step({ n, title, children }: { n: number, title: string, children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 border-t border-line pt-5 first:border-0 first:pt-0">
      <span className="stretch-condensed text-xl font-bold leading-none text-action" aria-hidden>{n}</span>
      <div className="space-y-3">
        <h2 className="text-base">{title}</h2>
        {children}
      </div>
    </li>
  )
}

/** For someone whose role sends no reports in a programme: who does, and (in the demo) a way to try as them. */
function NoReportTypes({ programme, programmeName, role }: { programme: string, programmeName: string, role: string }) {
  const senders = useSenders(programme, true)
  const [switching, setSwitching] = useState<number | null>(null)
  const [error, setError] = useState('')
  const tryAs = async (id: number) => {
    setSwitching(id)
    try {
      await api('/auth/demo-login', { method: 'POST', json: { user_id: id } })
      window.location.assign(`/report?programme=${programme}`)
    }
    catch (e) {
      setError((e as Error).message)
      setSwitching(null)
    }
  }
  const roles = (codes: string[]) => codes.map(r => ROLE_LABEL[r] ?? r).join(', ')
  return (
    <div className="space-y-4 rounded-lg border border-line bg-surface p-4">
      <p>{`${ROLE_LABEL[role] ?? 'Your role'} does not send reports in ${programmeName}. They come from the people who visit and run the schools:`}</p>
      {senders.isLoading && <Skeleton className="h-20" />}
      {!!senders.data?.report_types.length && (
        <ul className="space-y-1 text-sm">
          {senders.data.report_types.map(t => (
            <li key={t.name}>
              <span className="font-semibold">{t.name}</span>
              <span className="text-muted">{`: ${roles(t.roles)}`}</span>
            </li>
          ))}
        </ul>
      )}
      {!!senders.data?.try_as.length && (
        <div className="space-y-2 border-t border-line pt-3">
          <p className="text-sm font-semibold">Try sending one as</p>
          <div className="flex flex-wrap gap-2">
            {senders.data.try_as.slice(0, 4).map(u => (
              <Button key={u.id} variant="secondary" size="sm" className="h-auto min-h-9 py-1.5 text-left" busy={switching === u.id} disabled={switching !== null} onClick={() => void tryAs(u.id)}>
                {u.label}
              </Button>
            ))}
          </div>
          <p className="text-xs text-muted">This signs you in as that demo person. Use Switch user to come back.</p>
        </div>
      )}
      {error && <Notice tone="bad" title="Could not switch">{error}</Notice>}
    </div>
  )
}

function ReportPage() {
  const { data: me } = useMe()
  const nav = useNav()
  const search = useSearchParams()
  const programmes = (nav.data?.programmes ?? []).filter(p => p.code !== 'all')
  const [programme, setProgramme] = useState(search.get('programme') ?? '')
  const prog = programmes.some(p => p.code === programme) ? programme : programmes[0]?.code || ''
  const progName = programmes.find(p => p.code === prog)?.name ?? ''
  const [lang, setLang] = useState<Lang | ''>('')
  const language: Lang = lang || me?.language || 'en'

  const templates = useTemplates(prog, language)
  const schools = useSchools(prog)
  const [templateCode, setTemplateCode] = useState('')
  const [schoolId, setSchoolId] = useState<number | null>(null)
  const [door, setDoor] = useState<Channel | null>(null)
  const [checked, setChecked] = useState<Checked | null>(null)
  const [tapCall, setTapCall] = useState(false) // the person chose tap-to-answer over the live call
  const [saved, setSaved] = useState<{ id: number, review: boolean } | null>(null)
  const features = useFeatures()

  const template = templates.data?.find(t => t.code === templateCode) ?? (templates.data?.length === 1 ? templates.data[0] : undefined)
  const school = schoolId ?? (schools.data?.length === 1 ? schools.data[0].id : null)
  const schoolName = schools.data?.find(s => s.id === school)?.name
  const reset = () => {
    setDoor(null)
    setChecked(null)
    setSaved(null)
  }
  const onSaved = (id: number) => setSaved({ id, review: door !== 'form' })
  // Show the steps only once programmes and report types are in, then keep them: the list's
  // height depends on the person's role, so a placeholder per step would make the page jump.
  const [ready, setReady] = useState(false)
  useEffect(() => {
    if (!nav.isLoading && !templates.isLoading)
      setReady(true)
  }, [nav.isLoading, templates.isLoading])
  let n = 0

  const board = (
    <div className="max-w-prose">
      <h1 className="stretch-semi text-2xl font-bold">New report</h1>
      <p className="mt-2 text-base text-board-muted">Choose what you are reporting and the school. Then send it the way that suits you.</p>
    </div>
  )

  if (saved) {
    return (
      <AppShell board={board}>
        <Notice
          tone="good"
          title={saved.review ? 'Sent for review' : 'Report saved'}
          action={(
            <div className="flex flex-wrap gap-3">
              <Button onClick={reset}>Add another report</Button>
              <ButtonLink href="/dashboard" variant="secondary">Go to dashboards</ButtonLink>
            </div>
          )}
        >
          {saved.review
            ? `Reference number ${saved.id}${schoolName ? ` for ${schoolName}` : ''}. It shows on the programme dashboard now, marked as waiting for review until someone in your area checks it.`
            : `Reference number ${saved.id}${schoolName ? ` for ${schoolName}` : ''}. It shows on the programme dashboard now.`}
        </Notice>
      </AppShell>
    )
  }

  return (
    <AppShell board={board}>
      <div className="max-w-3xl">
        {nav.error && <Notice tone="bad" title="Could not load your programmes">{(nav.error as Error).message}</Notice>}

        {!ready && !nav.error && <Skeleton className="h-[32rem]" />}
        <ol className={cn('space-y-6', !ready && 'hidden')}>
          {programmes.length > 1 && (
            <Step n={++n} title="Programme">
              <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Programme">
                {programmes.map(p => (
                  <label key={p.code} className={cn('inline-flex h-11 cursor-pointer items-center rounded border px-4 text-sm has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus', prog === p.code ? 'border-action bg-action font-semibold text-white' : 'border-line-strong bg-surface hover:border-ink')}>
                    <input
                      type="radio"
                      name="programme"
                      className="sr-only"
                      checked={prog === p.code}
                      onChange={() => {
                        setProgramme(p.code)
                        setTemplateCode('')
                        setSchoolId(null)
                        reset()
                      }}
                    />
                    {p.name}
                  </label>
                ))}
              </div>
            </Step>
          )}

          <Step n={++n} title="What are you reporting?">
            {templates.isLoading && <Skeleton className="h-52" />}
            {templates.data?.length === 0 && <NoReportTypes programme={prog} programmeName={progName} role={me?.role ?? ''} />}
            <fieldset>
              <legend className="sr-only">Report type</legend>
              <div className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
                {templates.data?.map(t => (
                  <label key={t.code} className="flex cursor-pointer items-start gap-3 px-4 py-3 hover:bg-paper has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-focus">
                    <input
                      type="radio"
                      name="template"
                      className="mt-1 h-4 w-4 accent-[var(--board)]"
                      checked={template?.code === t.code}
                      onChange={() => {
                        setTemplateCode(t.code)
                        reset()
                      }}
                    />
                    <span>
                      <span className="block font-semibold">{t.name}</span>
                      <span className="block text-sm text-muted">{t.description}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
          </Step>

          {templates.data?.length !== 0 && (
          <Step n={++n} title="School">
            <label htmlFor="school" className="sr-only">School</label>
            <select
              id="school"
              className="h-11 w-full max-w-md rounded border border-line-strong bg-surface px-3 text-base hover:border-ink"
              value={school ?? ''}
              onChange={e => setSchoolId(Number(e.target.value) || null)}
            >
              <option value="">Choose a school</option>
              {schools.data?.map(s => <option key={s.id} value={s.id}>{`${s.name} (${s.cluster})`}</option>)}
            </select>
          </Step>

          )}

          {templates.data?.length !== 0 && (
          <Step n={++n} title="How do you want to send it?">
            <fieldset disabled={!template || !school} className="space-y-3 disabled:opacity-60">
              <legend className="sr-only">Way to report</legend>
              {(!template || !school) && <p className="text-sm text-muted">Choose a report type and a school first.</p>}
              <div className="grid gap-2 sm:grid-cols-2">
                {DOORS.map((d) => {
                  const Icon = CHANNEL_ICON[d.key]
                  const why = unavailable(d.key, template, features.data, language)
                  const ready = !why
                  return (
                    <label
                      key={d.key}
                      className={cn(
                        'flex items-start gap-3 rounded-lg border bg-surface p-3.5 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus',
                        door === d.key ? 'border-board ring-1 ring-action' : 'border-line',
                        ready ? 'cursor-pointer hover:border-ink' : 'cursor-not-allowed',
                      )}
                    >
                      <input
                        type="radio"
                        name="door"
                        className="sr-only"
                        disabled={!ready}
                        checked={door === d.key}
                        onChange={() => {
                          setDoor(d.key)
                          setChecked(null)
                        }}
                      />
                      <Icon className={cn('mt-0.5 shrink-0', ready ? 'text-action' : 'text-muted')} />
                      <span>
                        <span className={cn('block font-semibold', !ready && 'text-muted')}>{d.title}</span>
                        <span className="block text-sm text-muted">{ready ? d.sub : why}</span>
                      </span>
                    </label>
                  )
                })}
              </div>
              <div className="flex flex-wrap items-end justify-end gap-3 pt-1">
                <div className="flex items-center gap-2 text-sm">
                  <label htmlFor="lang" className="text-muted">Questions in</label>
                  <select id="lang" value={language} onChange={e => setLang(e.target.value as Lang)} className="h-9 rounded border border-line-strong bg-surface px-2 font-semibold">
                    {LANGS.map(l => <option key={l} value={l} lang={l}>{LANG_LABEL[l]}</option>)}
                  </select>
                </div>
              </div>
            </fieldset>
          </Step>
          )}
        </ol>

        {template && school && door === 'voice' && !checked && (
          <div className="mt-8">
            <VoiceNoteDoor key={`${template.code}-${language}`} template={template} lang={language} onHeard={h => setChecked({ channel: 'voice', data: h.data, transcript: h.transcript, recordingId: h.recording_id })} />
          </div>
        )}
        {template && school && door === 'photo' && !checked && (
          <div className="mt-8">
            <PhotoDoor key={`${template.code}-${language}`} template={template} lang={language} onRead={s => setChecked({ channel: 'photo', data: s.data, transcript: '' })} />
          </div>
        )}

        {template && school && (door === 'form' || checked) && (
          <section aria-labelledby="form-title" className="mt-8 rounded-lg border border-line bg-surface p-5 sm:p-6">
            <h2 id="form-title" className="text-lg">{checked ? `Check your ${template.name.toLowerCase()}` : template.name}</h2>
            <p className="mb-6 text-sm text-muted">{schoolName}</p>
            {checked?.transcript && (
              <figure className="mb-6 rounded border-l-4 border-board bg-paper px-4 py-3">
                <figcaption className="text-xs font-semibold text-muted">{checked.channel === 'call' ? 'What you said in the call' : 'What Awaaz heard'}</figcaption>
                <blockquote lang={language} className="mt-1 whitespace-pre-line">{checked.transcript}</blockquote>
              </figure>
            )}
            <ReportForm
              key={`${template.code}-${language}-${school}-${checked?.channel ?? 'form'}`}
              template={template}
              programme={prog}
              schoolId={school}
              lang={language}
              onSaved={onSaved}
              initialData={checked?.data}
              channel={checked?.channel ?? 'form'}
              transcript={checked?.transcript}
              recordingId={checked?.recordingId}
            />
            {checked && (
              <Button variant="quiet" className="mt-4 px-0" onClick={() => setChecked(null)}>
                {checked.channel === 'photo' ? 'Take another photo' : checked.channel === 'call' ? 'Back to the call' : 'Record again'}
              </Button>
            )}
          </section>
        )}
      </div>
      {template && school && door === 'call' && (
        // Stays mounted while the answers are checked, so "Back to the call" keeps the conversation.
        <div className={checked ? 'hidden' : 'mt-8'}>
          {features.data?.call_live?.[language] && !tapCall
            ? (
                <LiveCall
                  key={`live-${template.code}-${language}-${school}`}
                  template={template}
                  programme={prog}
                  schoolId={school}
                  lang={language}
                  checking={!!checked}
                  onSaved={onSaved}
                  onCheck={(data, transcript) => setChecked({ channel: 'call', data, transcript })}
                  onFallback={() => setTapCall(true)}
                />
              )
            : (
              <VoiceCall
                key={`${template.code}-${language}-${school}`}
                template={template}
                programme={prog}
                schoolId={school}
                lang={language}
                canHear={!!features.data?.call[language]}
                canSpeak={!!features.data?.call_speaks[language]}
                onSaved={onSaved}
                onCheck={(data, transcript) => setChecked({ channel: 'call', data, transcript })}
              />
              )}
        </div>
      )}
    </AppShell>
  )
}

export default function Page() {
  return <Suspense><ReportPage /></Suspense>
}
