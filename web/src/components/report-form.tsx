'use client'

import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type ApiError } from '@/lib/api'
import { isActive } from '@/lib/flow'
import { humanize } from '@/lib/format'
import type { Channel, Lang, Template, TemplateField } from '@/lib/types'
import { Button } from '@/shared/ui/button'
import { Notice, Tag } from '@/shared/ui/feedback'
import { CheckGroup, ChoiceGroup, Field, TextArea, TextInput } from '@/shared/ui/field'

const YES_NO: Record<Lang, [string, string]> = { en: ['Yes', 'No'], hi: ['हाँ', 'नहीं'], kn: ['ಹೌದು', 'ಇಲ್ಲ'], te: ['అవును', 'కాదు'] }
const SAVE: Record<Lang, string> = { en: 'Save report', hi: 'रिपोर्ट सेव करें', kn: 'ವರದಿ ಉಳಿಸಿ', te: 'నివేదిక సేవ్ చేయండి' }
const SEND: Record<Lang, string> = { en: 'Send for review', hi: 'जाँच के लिए भेजें', kn: 'ಪರಿಶೀಲನೆಗೆ ಕಳುಹಿಸಿ', te: 'పరిశీలనకు పంపండి' }
const FILLED: Record<Exclude<Channel, 'form'>, Record<Lang, string>> = {
  voice: { en: 'Heard in your voice note', hi: 'आपके वॉइस नोट से', kn: 'ನಿಮ್ಮ ಧ್ವನಿ ಸಂದೇಶದಿಂದ', te: 'మీ వాయిస్ నోట్ నుంచి' },
  call: { en: 'From the call', hi: 'कॉल से', kn: 'ಕರೆಯಿಂದ', te: 'కాల్ నుంచి' },
  photo: { en: 'Read from the photo', hi: 'फ़ोटो से पढ़ा गया', kn: 'ಫೋಟೋದಿಂದ ಓದಲಾಗಿದೆ', te: 'ఫోటో నుంచి చదివింది' },
}
const CHECK: Record<Lang, (filled: number, missing: number) => string> = {
  en: (f, m) => `Awaaz filled ${f} ${f === 1 ? 'answer' : 'answers'}. Check them${m ? `, then answer the ${m} ${m === 1 ? 'question' : 'questions'} left` : ''}.`,
  hi: (f, m) => `Awaaz ने ${f} जवाब भरे। उन्हें जाँचें${m ? `, फिर बचे हुए ${m} सवालों के जवाब दें` : ''}।`,
  kn: (f, m) => `Awaaz ${f} ಉತ್ತರಗಳನ್ನು ತುಂಬಿದೆ. ಅವುಗಳನ್ನು ಪರಿಶೀಲಿಸಿ${m ? `, ನಂತರ ಉಳಿದ ${m} ಪ್ರಶ್ನೆಗಳಿಗೆ ಉತ್ತರಿಸಿ` : ''}.`,
  te: (f, m) => `Awaaz ${f} ${f === 1 ? 'సమాధానం' : 'సమాధానాలు'} నింపింది. వాటిని సరిచూడండి${m ? `, తర్వాత మిగిలిన ${m} ${m === 1 ? 'ప్రశ్నకు' : 'ప్రశ్నలకు'} సమాధానం ఇవ్వండి` : ''}.`,
}
const MISSING: Record<Lang, string> = { en: 'Answer this question.', hi: 'इस सवाल का जवाब दें।', kn: 'ಈ ಪ್ರಶ್ನೆಗೆ ಉತ್ತರಿಸಿ.', te: 'ఈ ప్రశ్నకు సమాధానం ఇవ్వండి.' }
const SUMMARY: Record<Lang, (n: number) => [string, string]> = {
  en: n => [`${n} ${n === 1 ? 'question needs' : 'questions need'} an answer`, 'They are marked below.'],
  hi: n => [`${n} ${n === 1 ? 'सवाल का' : 'सवालों के'} जवाब चाहिए`, 'वे नीचे चिह्नित हैं।'],
  kn: n => [`${n} ${n === 1 ? 'ಪ್ರಶ್ನೆಗೆ' : 'ಪ್ರಶ್ನೆಗಳಿಗೆ'} ಉತ್ತರ ಬೇಕು`, 'ಅವುಗಳನ್ನು ಕೆಳಗೆ ಗುರುತಿಸಲಾಗಿದೆ.'],
  te: n => [`${n} ${n === 1 ? 'ప్రశ్నకు' : 'ప్రశ్నలకు'} సమాధానం కావాలి`, 'అవి కింద గుర్తించబడ్డాయి.'],
}

const todayIso = () => new Date().toISOString().slice(0, 10)

function initialData(t: Template): Record<string, unknown> {
  const d: Record<string, unknown> = {}
  for (const f of t.fields) {
    if (f.default === 'today')
      d[f.key] = todayIso()
    if (f.default === 'this_month')
      d[f.key] = todayIso().slice(0, 7)
  }
  return d
}

type Props = {
  template: Template
  programme: string
  schoolId: number
  lang: Lang
  onSaved: (id: number) => void
  /** Answers Awaaz already filled (voice note, call, photo). The person checks them before saving. */
  initialData?: Record<string, unknown>
  channel?: Channel
  transcript?: string
  /** The voice note's kept audio, so the reviewer can listen to it. */
  recordingId?: number | null
  /** Replace the default save (POST /submissions), e.g. a reviewer approving with corrections. */
  submit?: (data: Record<string, unknown>) => Promise<{ id: number }>
  submitLabel?: string
}

/** Form door. Questions come from the template; follow-ups appear only when they apply. The server checks everything again. */
export function ReportForm({ template, programme, schoolId, lang, onSaved, initialData: filled, channel = 'form', transcript = '', recordingId, submit, submitLabel }: Props) {
  const [data, setData] = useState<Record<string, unknown>>(() => ({ ...initialData(template), ...filled }))
  // Fields the AI filled (not defaults like today's date), so the person knows what to check.
  const [aiKeys] = useState(() => new Set(Object.keys(filled ?? {}).filter(k => !template.fields.find(f => f.key === k)?.default)))
  const [problems, setProblems] = useState<{ errors: Record<string, string>, missing: string[] }>({ errors: {}, missing: [] })
  const set = (key: string, value: unknown) => setData(d => ({ ...d, [key]: value }))

  const save = useMutation({
    mutationFn: () => submit ? submit(data) : api<{ id: number }>('/submissions', {
      method: 'POST',
      json: { template_code: template.code, programme_code: programme, school_id: schoolId, data, channel, language: lang, transcript, recording_id: recordingId ?? null },
    }),
    onSuccess: r => onSaved(r.id),
    onError: (e) => {
      const detail = (e as ApiError).detail as { errors?: Record<string, string>, missing?: string[] }
      setProblems({ errors: detail?.errors ?? {}, missing: detail?.missing ?? [] })
    },
  })

  const active = template.fields.filter(f => isActive(f, data))
  const problemCount = Object.keys(problems.errors).length + problems.missing.length
  const unanswered = active.filter(f => f.required && (data[f.key] === undefined || data[f.key] === '' || data[f.key] === null)).length

  return (
    <form
      noValidate
      lang={lang}
      className="space-y-6"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      {channel !== 'form' && aiKeys.size > 0 && problemCount === 0 && (
        <Notice title={CHECK[lang](aiKeys.size, unanswered)} />
      )}
      {problemCount > 0 && (
        <Notice tone="bad" title={SUMMARY[lang](problemCount)[0]}>
          {SUMMARY[lang](problemCount)[1]}
        </Notice>
      )}
      {active.map((f) => {
        const error = problems.errors[f.key] ?? (problems.missing.includes(f.key) ? MISSING[lang] : undefined)
        return (
          <div key={f.key} className="space-y-1.5">
            {channel !== 'form' && aiKeys.has(f.key) && <Tag className="font-normal">{FILLED[channel][lang]}</Tag>}
            <FieldInput field={f} value={data[f.key]} lang={lang} error={error} onChange={v => set(f.key, v)} />
          </div>
        )
      })}
      {save.error && problemCount === 0 && <Notice tone="bad" title="The report was not saved">{(save.error as Error).message}</Notice>}
      <Button type="submit" size="lg" busy={save.isPending} className="w-full sm:w-auto">{submitLabel ?? (channel === 'form' ? SAVE[lang] : SEND[lang])}</Button>
    </form>
  )
}

function FieldInput({ field: f, value, lang, error, onChange }: { field: TemplateField, value: unknown, lang: Lang, error?: string, onChange: (v: unknown) => void }) {
  const common = { label: f.label_text, hint: f.ask_text, error, required: f.required }
  switch (f.type) {
    case 'boolean':
      return <ChoiceGroup {...common} legend={f.label_text} value={value} onChange={onChange} options={[{ value: true, label: YES_NO[lang][0] }, { value: false, label: YES_NO[lang][1] }]} />
    case 'choice':
      return <ChoiceGroup {...common} legend={f.label_text} value={value} onChange={onChange} options={f.options!.map(o => ({ value: o, label: f.option_texts?.[String(o)] ?? humanize(o) }))} />
    case 'multi_choice':
      return <CheckGroup {...common} legend={f.label_text} value={(value as (string | number)[]) ?? []} onChange={onChange} options={f.options!.map(o => ({ value: o, label: f.option_texts?.[String(o)] ?? humanize(o) }))} />
    case 'photo':
      return (
        <div className="space-y-1">
          <p className="text-sm font-semibold">
            {f.label_text}
            <span className="font-normal text-muted"> (optional)</span>
          </p>
          <p className="text-xs text-muted">Photo upload is being built. You can save the report without it.</p>
        </div>
      )
    default:
      return (
        <Field {...common}>
          {({ id, describedBy }) => {
            const a11y = { 'id': id, 'aria-describedby': describedBy, 'aria-invalid': !!error || undefined, 'aria-required': f.required || undefined }
            if (f.type === 'integer' || f.type === 'number') {
              return (
                <TextInput
                  {...a11y}
                  type="number"
                  inputMode={f.type === 'integer' ? 'numeric' : 'decimal'}
                  min={f.min}
                  max={f.max}
                  step={f.type === 'integer' ? 1 : 'any'}
                  className="max-w-[12rem]"
                  value={value === undefined || value === null ? '' : String(value)}
                  onChange={e => onChange(e.target.value === '' ? undefined : Number(e.target.value))}
                />
              )
            }
            if (f.type === 'date')
              return <TextInput {...a11y} type="date" className="max-w-[14rem]" value={(value as string) ?? ''} onChange={e => onChange(e.target.value)} />
            if (f.type === 'month')
              return <TextInput {...a11y} type="month" className="max-w-[14rem]" value={(value as string) ?? ''} onChange={e => onChange(e.target.value)} />
            return <TextArea {...a11y} rows={2} className="max-w-xl" value={(value as string) ?? ''} onChange={e => onChange(e.target.value)} />
          }}
        </Field>
      )
  }
}
