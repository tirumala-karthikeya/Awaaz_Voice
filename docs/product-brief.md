# Awaaz product brief

Status: working draft for the Mantra4Change tech team and programme leads. Last updated 8 December 2026.

## Purpose

Field staff (CRPs, BRPs, head teachers, teachers) spend a lot of time filling long forms on small phones, often in a language that is not their first. Programme teams then wait for data and chase missing reports.

Awaaz lets field staff report a school visit by speaking, in Hindi, Kannada, Telugu or English. It fills the programme's report form from what they said, asks only for what is missing, and adds the report to that programme's dashboard after a person checks it.

The demo is for the Manthan showcase. It runs on generated sample data. Real school and staff data will come from IMIS.

## Who uses it

| Person | Needs | Uses |
|---|---|---|
| CRP / BRP | Report a visit quickly between schools, in their language | New report (voice, call, form, photo); their own area's dashboard |
| Head teacher / teacher | Send monthly numbers and project updates without a long form | New report; their own school |
| Programme lead | See which schools and blocks need support, without waiting for spreadsheets | Their programme's dashboards for their state |
| Leadership | One honest picture across programmes, each school counted once | All programmes view |
| Programme team (reviewer) | Check reports that AI filled before they count | Review tab (built in Phase 2) |

## Main journeys

1. **Report a visit.** Sign in, choose the programme, report type and school, then choose how to send it. The form asks follow-up questions only when they apply. A missing answer is explained next to the question. A saved report shows a reference number.
2. **Report by talking (being built).** Speak freely. Awaaz fills the fields it heard, asks one question at a time for the rest, reads the report back, then saves it for review. A typed version of this flow works in the demo today.
3. **Find schools that need support.** Open the programme, read the headline figure, scan the blocks table (status shown as an icon plus a word), then open a block to see its clusters.
4. **Check a programme view.** Switch view tabs (for example STEP: Overview, Indicators, Improvement projects, Cluster and CRP visits, STEM labs) and narrow the dates or block. Every chart can be read as a table.

## Pages

| Path | Who | Indexed |
|---|---|---|
| `/` | Anyone: what Awaaz is, how a report moves, the four ways to send one, programmes | Yes |
| `/privacy` | Anyone: data, cookie, AI processors (draft) | Yes |
| `/login` | Phone number + PIN (and, in the demo, pick a person) | No |
| `/join/{token}` | Someone with an invite or PIN-reset link sets their PIN | No |
| `/team` | Admins and programme leads: invite people, reset PINs, remove people | No |
| `/dashboard/{programme}/{view}` | Signed in, scoped by role and area | No |
| `/report` | Signed in | No |
| `/review`, `/reports/{id}` | BRPs, CRPs, leads, leadership: check AI-filled reports | No |
| `/ask` | Signed in: questions answered from the dashboards | No |
| `/summaries`, `/summaries/{id}` | BRPs, CRPs, leads, leadership: write-ups they draft, check and share | No |

Main action on public pages: **Open the demo**. Main action on the report page: **Save report**.

## Functional requirements (Phase 1)

- Programmes, views and report templates come from configuration in the database, not code.
- A person sees only their programmes and their own area (state, district, block, cluster or school). Filters can narrow that, never widen it.
- Report templates support required fields, conditional follow-ups, value ranges and cross-field rules, in English, Hindi, Kannada and Telugu.
- The same rules check a report in the browser and on the server; the server is the authority.
- Reports filled by AI are marked for review.
- Every sign-in and saved report is logged.
- Sample data is labelled as sample data on every screen that shows it.

## Built in Phase 2

- Voice notes, a press-to-talk spoken call, photo reports, and the review tab with approve-with-corrections or send back. They need AI keys; without them they are switched off with a reason.

## Built in Phase 2b

- A live call over LiveKit: no tapping, the same questions and checks. Needs a LiveKit server and speech keys; otherwise the tap-to-answer call is used.

## Built in Phase 3

- A view for every programme tab, built from its report's questions: its own figures, two charts, a table that drills from block to cluster to school, and the schools to follow up, each linked to the report behind it. A PBL assessment template (mock) feeds the Assessments tab. Shikshagraha's "Partners & districts" tab is now "Districts" until partner data exists.

## Built in Phase 4

- **Ask:** a question in plain words is answered with one figure, ranking, trend or list from the dashboards, inside the person's area, saying how it was found. The AI only picks the measure (it never sees data). Suggested questions work without AI.
- **Summaries:** a programme write-up for a period and area, one section per tab, drafted from the dashboard figures (by AI when it is set up, checked number by number). The author edits, marks it checked, downloads or prints it.
- **Sign out** returns to the home page, for demos that start there.

## Not yet built

- Database migrations beyond adding columns (Alembic), background jobs
- Bulk invites from the IMIS staff list (today each person is invited one at a time)

## Open questions

1. Which report templates does each programme actually use? The six in the demo are mocks.
2. Real IMIS column names, or an IMIS API.
3. ~~Which sign-in method will field staff use?~~ Decided: phone number + 6-digit PIN, set from an invite link.
4. Hindi, Kannada and Telugu text needs a native speaker's review, including choice labels.
5. Data processing agreements and India hosting for the AI providers, before any real data.
6. Production domain, and whether the public home page is needed outside the Manthan showcase.
7. Analytics: none today. If wanted, pick a privacy-friendly option and update the privacy page first.
