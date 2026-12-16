import type { Metadata } from 'next'
import Image from 'next/image'
import dashboardShot from '@/assets/dashboard-pbl.png'
import { PublicFooter, PublicHeader } from '@/components/public-chrome'
import { serverFeatures } from '@/lib/server-features'
import { ButtonLink } from '@/shared/ui/button'
import { Tag } from '@/shared/ui/feedback'
import { CHANNEL_ICON, CheckIcon, LanguagesIcon, PhoneIcon, ShieldIcon } from '@/shared/ui/icons'
import { VoiceMark } from '@/shared/ui/voice-loader'

export const metadata: Metadata = {
  title: { absolute: 'Awaaz: speak a school report' },
  alternates: { canonical: '/' },
}

const ROWS: { label: string, value?: string }[] = [
  { label: 'Visit date', value: 'Today' },
  { label: 'Classrooms observed', value: '3' },
  { label: 'Observation score (1 to 4)' },
  { label: 'Discussion with head teacher', value: 'Yes' },
  { label: 'Agreed next steps', value: 'Start a daily reading period' },
]

const LANGUAGES = [
  { name: 'हिन्दी', lang: 'hi', en: 'Hindi' },
  { name: 'ಕನ್ನಡ', lang: 'kn', en: 'Kannada' },
  { name: 'తెలుగు', lang: 'te', en: 'Telugu' },
  { name: 'English', lang: 'en', en: 'English' },
]

const STEPS = [
  { title: 'Speak or type the visit', text: 'In Hindi, Kannada, Telugu or English, in your own words. No form to scroll through on a small screen.' },
  { title: 'Awaaz fills the report', text: 'It matches what you said to the programme’s report questions and leaves the rest blank. It does not guess.' },
  { title: 'It asks only what is missing', text: 'One short question at a time, in the language you used. Then it reads the report back for you to confirm.' },
  { title: 'A person checks it', text: 'Reports filled by AI show on the dashboard straight away, marked for review until a CRP, BRP or programme lead checks them.' },
]

const DOORS = [
  { key: 'form', title: 'Fill the form', text: 'The programme’s questions, with follow-ups that appear only when they apply.' },
  { key: 'voice', title: 'Record a voice note', text: 'Speak after the visit; Awaaz turns it into the form for you to check.' },
  { key: 'call', title: 'Talk to Awaaz', text: 'Answer a few questions out loud in the browser. It asks only for what is missing.' },
  { key: 'photo', title: 'Send a photo', text: 'A register page or a filled paper sheet, read into the form. Children’s names are never copied.' },
] as const

const PROGRAMMES = [
  { name: 'STEP', views: 'Overview, indicators, school improvement plans, cluster and CRP visits, STEM labs' },
  { name: 'PBL', views: 'Overview, sessions, BRP visits and observations, assessments' },
  { name: 'Shikshagraha', views: 'Overview, school improvement plans, districts' },
  { name: 'Missing Millions', views: 'Overview; report types are being designed with the programme team' },
]

const FIELD = [
  { icon: PhoneIcon, title: 'Runs in the phone’s browser', text: 'Nothing to install. The pages are light enough for a patchy connection.' },
  { icon: LanguagesIcon, title: 'Works in the field’s languages', text: 'Questions and read-backs in Hindi, Kannada, Telugu and English, with more Indian languages to come.' },
  { icon: ShieldIcon, title: 'Counts, not children’s names', text: 'Reports carry numbers and observations about schools. A person reviews every report the AI filled.' },
]

/** Seconds into the page-load sequence: the note plays, then the report fills in row by row. */
const at = (s: number) => ({ '--d': `${s}s` }) as React.CSSProperties

/**
 * The hero's one moment: a CRP's Kannada voice note becoming the programme's
 * report. It plays once on load; with reduced motion it shows the end state.
 */
function ExampleSlip() {
  return (
    <figure className="relative">
      <div className="overflow-hidden rounded-lg border border-line bg-surface text-ink shadow-[0_1px_0_var(--line),0_24px_48px_-24px_rgb(56_34_128/0.35)]">
        <div className="flex items-center gap-3 border-b border-line px-5 py-3.5">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-board-deep">
            <VoiceMark size="sm" className="hero-speak" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-action">What the CRP said</p>
            <p className="text-xs text-muted">Voice note, Kannada, after a school visit</p>
          </div>
          <span className="tabular text-xs text-muted">0:18</span>
        </div>

        <div className="space-y-2 px-5 pb-4 pt-4">
          <blockquote lang="kn" className="hero-reveal text-lg leading-snug" style={at(0.5)}>
            ಇಂದು ನಾನು ಶಾಲೆಗೆ ಭೇಟಿ ನೀಡಿದೆ. ಮೂರು ತರಗತಿಗಳನ್ನು ವೀಕ್ಷಿಸಿದೆ. ಮುಖ್ಯ ಶಿಕ್ಷಕರೊಂದಿಗೆ ಚರ್ಚೆ ಮಾಡಿದೆ, ಪ್ರತಿದಿನ ಓದುವ ಅವಧಿ ಆರಂಭಿಸಲು ಒಪ್ಪಿಕೊಂಡೆವು.
          </blockquote>
          <p className="hero-reveal text-sm text-muted" style={at(0.9)}>
            “I visited the school today. I observed three classrooms. I talked with the head teacher; we agreed to start a daily reading period.”
          </p>
        </div>

        <p className="hero-reveal border-t border-line bg-paper px-5 py-2 text-xs font-semibold text-muted" style={at(1.3)}>
          The CRP visit report, as Awaaz filled it
        </p>
        <dl className="text-sm">
          {ROWS.map((r, i) => (
            <div
              key={r.label}
              style={at(1.55 + i * 0.22)}
              className={r.value
                ? 'hero-reveal grid grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] items-center gap-3 border-t border-line px-5 py-2.5'
                : 'hero-reveal border-t border-line bg-warn-wash px-5 py-3'}
            >
              <dt className={r.value ? 'text-muted' : 'font-semibold text-warn'}>
                {r.label}
                {!r.value && <span className="font-normal">: missing, so Awaaz asks</span>}
              </dt>
              {r.value
                ? (
                    <dd className="flex items-center gap-2 font-semibold">
                      <CheckIcon width={16} height={16} className="shrink-0 text-good" />
                      {r.value}
                    </dd>
                  )
                : (
                    <dd className="mt-1">
                      <span lang="kn" className="block text-base">ನೀವು ನೋಡಿದ ಬೋಧನೆಗೆ ಸರಾಸರಿ 1 ರಿಂದ 4 ರಲ್ಲಿ ಎಷ್ಟು ಅಂಕ ಕೊಡುತ್ತೀರಿ?</span>
                      <span className="block text-muted">“On average, what score from 1 to 4 would you give the teaching you saw?”</span>
                    </dd>
                  )}
            </div>
          ))}
        </dl>
      </div>
      <figcaption className="mt-3 text-xs text-board-muted">An example using the demo’s CRP visit template.</figcaption>
    </figure>
  )
}

export default async function Landing() {
  const f = await serverFeatures()
  const on = { form: true, voice: Object.values(f.voice).some(Boolean), call: f.photo, photo: f.photo }
  const allOn = Object.values(on).every(Boolean)
  return (
    <>
      <PublicHeader home />
      <div className="bg-board-deep">
        <section className="on-board mx-auto grid max-w-page gap-12 px-4 pb-16 pt-10 text-board-ink sm:px-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:items-center lg:gap-16 lg:pb-24 lg:pt-16">
          <div>
            <h1 className="stretch-condensed text-[2.75rem] font-bold leading-[0.95] sm:text-hero">
              Report a school visit by speaking, in Hindi, Kannada, Telugu or English.
            </h1>
            <p className="mt-6 max-w-prose text-lg text-board-muted">
              Awaaz turns a CRP’s or BRP’s voice note into the programme’s report form, asks for whatever is missing, and adds the report to that programme’s dashboard.
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
              <ButtonLink href="/login" variant="chalk" size="lg">Open the demo</ButtonLink>
              <a href="#how" className="text-sm font-semibold text-board-ink underline underline-offset-4 hover:text-chalk">See how a report moves</a>
            </div>
            <div className="mt-10 border-t border-board-line pt-5">
              <p className="text-sm text-board-muted">Field staff can speak in</p>
              <ul className="mt-3 flex flex-wrap gap-2" aria-label="Languages">
                {LANGUAGES.map(l => (
                  <li key={l.lang} lang={l.lang} className="rounded-full border border-board-line bg-surface px-4 py-1.5 text-base font-semibold text-board-ink">
                    {l.name}
                    {l.lang !== 'en' && <span lang="en" className="sr-only">{` (${l.en})`}</span>}
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <ExampleSlip />
        </section>
      </div>

      <main id="main">
        <section id="how" aria-labelledby="how-title" className="mx-auto max-w-page scroll-mt-20 px-4 py-20 sm:px-6">
          <div className="max-w-prose">
            <h2 id="how-title" className="stretch-semi text-2xl font-bold text-board-ink">How a report moves</h2>
            <p className="mt-3 text-muted">From the school gate to the programme’s dashboard, with a person checking anything the AI filled.</p>
          </div>
          <ol className="mt-12 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((s, i) => (
              <li key={s.title}>
                <div className="flex items-center gap-3" aria-hidden>
                  <span className="stretch-condensed grid size-11 shrink-0 place-items-center rounded-full bg-action text-lg font-bold text-white">{i + 1}</span>
                  {i < STEPS.length - 1 && <span className="hidden h-0.5 flex-1 rounded-full bg-line lg:block" />}
                </div>
                <h3 className="mt-5 text-lg text-board-ink">{s.title}</h3>
                <p className="mt-2 text-muted">{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="doors-title" className="border-y border-line bg-surface">
          <div className="mx-auto grid max-w-page gap-10 px-4 py-20 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] lg:gap-16">
            <div>
              <h2 id="doors-title" className="stretch-semi text-2xl font-bold text-board-ink">Four ways to send a report</h2>
              <p className="mt-3 max-w-prose text-muted">
                {allOn
                  ? 'Every way fills the same report, so the dashboard counts them together.'
                  : 'Every way fills the same report, so the dashboard counts them together. All four are built; the AI ones work once this server’s AI keys are set up.'}
              </p>
            </div>
            <ul className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2">
              {DOORS.map((d) => {
                const Icon = CHANNEL_ICON[d.key]
                return (
                  <li key={d.key} className="flex flex-col gap-4 bg-surface p-6">
                    <span className="grid size-11 place-items-center rounded-lg bg-board-deep text-action"><Icon /></span>
                    <div className="flex-1">
                      <h3 className="text-lg text-board-ink">{d.title}</h3>
                      <p className="mt-1 text-muted">{d.text}</p>
                    </div>
                    <div>{on[d.key] ? <Tag tone="good">Works in the demo</Tag> : <Tag>Built, switched off here</Tag>}</div>
                  </li>
                )
              })}
            </ul>
          </div>
        </section>

        <section id="programmes" aria-labelledby="prog-title" className="mx-auto max-w-page scroll-mt-20 px-4 py-20 sm:px-6">
          <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)] lg:items-center lg:gap-16">
            <div>
              <h2 id="prog-title" className="stretch-semi text-2xl font-bold text-board-ink">Each programme keeps its own dashboard</h2>
              <p className="mt-3 max-w-prose text-muted">People see the programmes they work on, and only the schools in their block, district or cluster.</p>
              <dl className="mt-8 divide-y divide-line border-y border-line">
                {PROGRAMMES.map(p => (
                  <div key={p.name} className="grid gap-1 py-4 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4">
                    <dt className="font-semibold text-board-ink">{p.name}</dt>
                    <dd className="text-sm text-muted">{p.views}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <figure>
              <div className="rounded-xl bg-board-deep p-3 sm:p-5">
                <Image
                  src={dashboardShot}
                  alt="The PBL overview dashboard in the demo: a headline figure, a row of counts, two charts, a table of blocks and recent field reports."
                  sizes="(min-width: 1024px) 60vw, 100vw"
                  className="h-auto w-full rounded-lg border border-line shadow-[0_24px_48px_-28px_rgb(56_34_128/0.45)]"
                  placeholder="blur"
                />
              </div>
              <figcaption className="mt-3 text-sm text-muted">The PBL overview in the demo, with sample data.</figcaption>
            </figure>
          </div>
        </section>

        <section aria-labelledby="field-title" className="bg-board-deep text-board-ink">
          <div className="on-board mx-auto max-w-page px-4 py-20 sm:px-6">
            <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
              <h2 id="field-title" className="stretch-semi text-2xl font-bold">Made for field teams</h2>
              <ButtonLink href="/login" variant="chalk" size="lg">Open the demo</ButtonLink>
            </div>
            <div className="mt-10 grid gap-x-10 gap-y-8 border-t border-board-line pt-10 md:grid-cols-3">
              {FIELD.map(({ icon: Icon, title, text }) => (
                <div key={title}>
                  <span className="grid size-11 place-items-center rounded-lg bg-surface text-chalk"><Icon /></span>
                  <h3 className="mt-4 text-lg text-board-ink">{title}</h3>
                  <p className="mt-2 text-board-muted">{text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>
      <PublicFooter />
    </>
  )
}
