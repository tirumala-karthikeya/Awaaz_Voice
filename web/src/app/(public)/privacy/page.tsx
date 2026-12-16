import type { Metadata } from 'next'
import { PublicFooter, PublicHeader } from '@/components/public-chrome'
import { Notice } from '@/shared/ui/feedback'

export const metadata: Metadata = {
  title: 'Privacy',
  description: 'What the Awaaz demo stores, which cookie it sets, and which AI services process report text and audio.',
  alternates: { canonical: '/privacy' },
}

const PROCESSORS = [
  { name: 'OpenRouter', use: 'Reads the words of a report, or a photo of a paper sheet, and fills in the form fields. Phone numbers are masked before text is sent. For Ask, it gets only your question and the names of the dashboard measures, never the figures. For Summaries, it gets the dashboard figures for the area you chose, including school names and why a school needs follow-up, but no names of children or staff.' },
  { name: 'Deepgram', use: 'Turns English and Hindi speech into text.' },
  { name: 'Sarvam AI', use: 'Turns Kannada and Telugu speech into text and reads questions aloud in Kannada and Telugu.' },
  { name: 'ElevenLabs', use: 'Reads questions aloud in English and Hindi.' },
  { name: 'LiveKit', use: 'Carries the audio of a live call between your browser and Awaaz, where the server is set up for it. Calls are not recorded.' },
]

function Section({ id, title, children }: { id: string, title: string, children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-line pt-8">
      <h2 id={id} className="stretch-semi text-xl font-bold">{title}</h2>
      <div className="mt-3 space-y-3 text-ink">{children}</div>
    </section>
  )
}

export default function Privacy() {
  return (
    <>
      <PublicHeader />
      <div className="bg-board-deep">
        <div className="on-board mx-auto max-w-page px-4 pb-12 pt-6 text-board-ink sm:px-6">
          <h1 className="stretch-condensed text-2xl font-bold sm:text-[3rem] sm:leading-none">Privacy</h1>
          <p className="mt-4 max-w-prose text-lg text-board-muted">What this demo stores, the one cookie it sets, and where report text and audio go.</p>
        </div>
      </div>
      <main id="main" className="mx-auto max-w-page px-4 py-12 sm:px-6">
        <div className="max-w-prose space-y-8">
          <Notice tone="warn" title="Draft for Mantra4Change to review">
            This page describes how the demo works today. It is not yet a reviewed privacy policy. It will be checked before Awaaz is used with real schools.
          </Notice>

          <Section id="data" title="The demo uses made-up data">
            <p>Every school, block, person and report in the demo is generated sample data. When Awaaz is connected to real programmes, school and staff details will come from IMIS, Mantra4Change’s school information system.</p>
            <p>Reports hold counts and observations about a school, such as how many classrooms were observed. Report forms do not ask for children’s names.</p>
          </Section>

          <Section id="cookie" title="One cookie, needed to sign in">
            <p>
              When you sign in, Awaaz sets a cookie called
              {' '}
              <code className="rounded-sm bg-surface px-1 text-sm">awaaz_session</code>
              . It keeps you signed in for up to 12 hours. Scripts on the page cannot read it, and it is sent only to this site.
            </p>
            <p>There are no analytics, advertising or tracking cookies.</p>
          </Section>

          <Section id="stored" title="What is stored">
            <ul className="list-disc space-y-2 pl-5">
              <li>Reports you save: the answers, the school, the programme, when you sent it, how you sent it and in which language.</li>
              <li>For reports made by talking to Awaaz, the text of what you said, so a reviewer can check the answers against it.</li>
              <li>A record of each sign-in, each report saved, each review decision and each time a voice note is played, so the programme team can see who sent, checked and heard what.</li>
              <li>Summaries you draft, until you delete them. Only you can see them. Questions you type into Ask are not stored; only which figure answered them is logged.</li>
            </ul>
            <p>A voice note is turned into text, and its audio is kept for 30 days so the person who checks the report can listen to it; then it is deleted. A voice note that is never sent is deleted after a day. Every time someone plays one, it is logged. Call answers are turned into text and their audio is not kept. A live call streams your voice to Awaaz while you talk; it is not recorded, and the call room is deleted when you hang up. Photos of paper sheets are read and then deleted; names of children on the page are never copied.</p>
          </Section>

          <Section id="processors" title="AI services that process reports">
            <p>Report text and speech are sent to these services to fill in forms, transcribe speech and read questions aloud. Each is used only for that purpose.</p>
            <dl className="divide-y divide-line border-y border-line">
              {PROCESSORS.map(p => (
                <div key={p.name} className="grid gap-1 py-3 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4">
                  <dt className="font-semibold">{p.name}</dt>
                  <dd className="text-muted">{p.use}</dd>
                </div>
              ))}
            </dl>
            <p>A person reviews every report that AI filled in before it is treated as checked.</p>
          </Section>

          <Section id="contact" title="Questions">
            <p>Ask the Mantra4Change tech team. A contact address will be added here when the policy is reviewed.</p>
          </Section>

          <p className="text-sm text-muted">Last updated 8 December 2026.</p>
        </div>
      </main>
      <PublicFooter />
    </>
  )
}
