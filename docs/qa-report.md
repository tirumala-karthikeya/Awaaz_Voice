# Awaaz QA report

Build checked: Phase 4 (Ask and Summaries), 9 December 2026. Next.js 15.5.29, FastAPI, sample data for 840 schools. All runs were local against a production build (`next build` + `next start`).

## Summary

| Area | Result |
|---|---|
| API tests (pytest) | 166 passed |
| Web unit tests (Vitest) | 15 passed |
| End-to-end tests (Playwright) | 40 passed |
| Accessibility (axe, WCAG 2.2 A/AA rules) | 0 serious or critical issues on home, privacy, sign-in, dashboard, the filled report form, review, Ask and Summaries |
| Screen widths | No sideways scrolling on 13 pages at 375, 390, 430, 768, 1024, 1280, 1440 and 1920px |
| Type check, ESLint | Clean |
| Dependency audit | `pnpm audit --prod`: none. `pip-audit`: none |
| Lighthouse | See below. Accessibility and best practices 100 on every page tested |

## What the end-to-end tests cover

- Home page: heading, the Kannada example marked `lang="kn"`, honest channel status, "Open the demo" leads to sign-in.
- Security headers: Content-Security-Policy with a per-request nonce, `frame-ancestors 'none'`, `nosniff`, `X-Frame-Options: DENY`.
- Privacy page reachable from the footer; 404 page with status 404; robots.txt keeps signed-in pages out of search.
- Signed-out visitors to a dashboard are sent to sign-in.
- A BRP sees only Block A.
- Leadership switches programme, view and period; the page title names the view ("STEP: Improvement projects | Awaaz").
- Every chart can switch to a table.
- A CRP saves a visit report; follow-up questions appear only when they apply (score after classrooms > 0, next steps after "Yes").
- Saving with missing answers shows a summary and marks each field (`aria-invalid`).
- A Telugu-speaking CRP gets the questions, choices and save button in Telugu, follow-ups still appear only when they apply, the report saves, and axe finds no serious issues. API tests check every template text exists in Hindi, Kannada and Telugu, Telugu read-backs, and that Telugu speech goes to Sarvam even with an older `.env`.
- Phase 2: a BRP opens the review tab, opens a report, approves it, and sees "Approved by … (BRP)" in the history; sending back is disabled until there is a note; the list filters by how reports came in; a teacher is told who checks their reports; a dashboard field report opens the full report; a report outside your area does not open; with no AI keys the voice, call and photo doors say why they are off and the form still works. Axe runs on the review tab and the report page.
- No page scrolls sideways at 375 to 1920 px, now including the review tab, a report page and three Phase 3 tabs.
- Phase 3: every programme tab has its own table, two charts and a follow-up list (axe clean); leadership drills block → cluster → school and Back climbs out; a lab to follow up opens the report that raised it; a BRP starts at the clusters of Block A and only sees Block A schools; the signed-in app links back to the home page. API tests check every builder in the config exists, each tab's content, the drill levels and titles, that follow-up rows link to the right report and stay inside the area, partial-month labels, the assessment template, and that the bootstrap adds sample data for a new template without touching the rest.
- Phase 4: a suggested question is answered with no AI key (ranking with its table, then a follow-up list), says how it was answered and opens the dashboard view; the typed-question box is off with a reason; the dashboard links to Ask for its programme; a BRP drafts a summary (title names Block A), edits a section, sees the edit in the Markdown download, marks it checked (editing locks), and deletes it; a head teacher sees Ask but not Summaries and gets 403 drafting one; a teacher can ask about their own school; Sign out opens the home page and the dashboard then needs sign-in. API tests cover plans and rankings, answers staying inside the area, unknown measures, a typed question sending names but no data (AI faked), summaries from the figures, the number check that rejects AI sections with invented figures, the AI-failure fallback, ownership, and edit/check/reopen rules.
- Corner Ask panel: opens from a dashboard on that programme, answers a suggested question (axe clean with the panel open), Escape closes it and returns focus to the button, the conversation survives moving to another dashboard and follows its programme; hidden on `/ask` and the report form.
- Voice check with real keys (Sarvam and Deepgram, 9 Dec 2026, sample data): Sarvam read a CRP visit answer aloud in English, Hindi, Kannada and Telugu (about 3 s each), and each recording went through `POST /voice-notes/read`. All four transcripts were right (Deepgram for English and Hindi, Sarvam for Kannada and Telugu) and every field was filled correctly: classrooms 3, score 3, talked with the head teacher, the action point, teacher training. 3 to 5 s per note. This was clean synthetic speech; the week-1 accuracy test with real field recordings is still needed.
- Voice notes for the reviewer: API tests check a read voice note is kept and returned with an id, attaches only to its own person's voice report (once), the reviewer in the area hears it as MP3 with no caching and the listen is audited, people outside the area get 404, nothing is kept with `RECORDING_DAYS=0`, unsent notes go after a day and sent ones after `RECORDING_DAYS` (not offered past their time even before clean-up), and the browser's own file is kept if it cannot be converted. End-to-end: the report page shows the player with its length and deletion date, loads nothing until played, then plays (axe clean).
- Real-AI check (OpenRouter, sample data only): see the README's Phase 4 section for what was asked, timings, and the problems found and fixed. Each fix has an API test named after what went wrong.
- API (Phase 2): voice note, photo and call turns with the AI services faked (no network); limits on size, length and type; area scoping of other people's reports; review rules (no self-review, note required to send back, only waiting reports); Kannada choice labels.

## Live call (LiveKit), checked locally

Run against a real LiveKit server (Docker, dev mode), the real agent worker and a stand-in LLM on 127.0.0.1, with no speech keys (the agent then runs text-only, so nothing left the machine):

- A participant joins with a dispatch token; LiveKit sends the agent in within about 3 s; the agent says the opening question, reads a typed answer ("I saw three classrooms"), fills `classrooms_observed = 3` and asks the follow-up score question.
- The same in Chrome at 1440 and 390 px: Start the call, the opening appears, "Type instead", answer, the panel fills in and highlights the next question, End call. No console errors.
- Found and fixed: the first message could be lost while the browser was still joining. Turns now carry a sequence number and the latest turn is also in the agent's attributes, which LiveKit syncs on join.
- Found: LiveKit's worker turns calls away when the machine's CPU is above 70%. On a busy laptop that blocks every call; the threshold is now a setting (`AGENT_LOAD_THRESHOLD`). When no agent joins within 15 s the page says so and offers the tap-to-answer call.
- Unit tests: turn logic (follow-ups, read-back, a plain "yes" after the read-back, corrections, unreadable turns, silence, the turn cap), the call token (one room, microphone only, 5-minute join window, signed dispatch metadata), school and report-type checks, the rate limit, and which streaming provider serves each language.
- Nudges and asking by voice (unit tests): the first check-in repeats the question (or points to Send for review after the read-back), the second asks if anyone is there, the third ends the call with what was filled in; every fixed line exists in all four languages; a spoken question gets the typed answer read aloud, with "The details are in the chat" when there is a table or list; refused, failed or empty questions get a fixed line; the ask-call token carries mode "ask", is microphone-only, and is refused outside the person's programmes, without the AI, or without LiveKit. End-to-end: the corner panel shows Talk only when the live call is set up, and says why when the server refuses one.
- 2026-12-09, real services, sample data only (LiveKit dev server in Docker, the agent with Deepgram, Sarvam and OpenRouter, answers typed into the call with `app.tools.call_smoke`):
  - Report call (English): opening question, then each typed answer answered in 1.6 to 2.0 s; the read-back came after the second answer. Staying silent: "Take your time" plus the Send-for-review line 10 s after the read-back finished, then "Are you still there?".
  - Voice Ask (demo BRP, PBL; a Hindi question among English ones): answers in 1.3 to 2.1 s (a follow-up list, a figure, a month-by-month trend), each read aloud with "The details are in the chat" when there was more to see. Staying silent: two check-ins, then "I cannot hear anyone…" and the call ended at 40 s.
  - Interruptions (a recorded answer streamed into the call 4 s into Awaaz's opening): Awaaz stopped 0.73 s after the voice started with LiveKit's defaults, 1.09 s with Xpectrum's Deepgram-driven setting, and 0.55 s with the VAD at 0.3 s (English; Telugu 0.73 s), which is what Awaaz now uses. The answer given over Awaaz was then filled in and read back. A second question asked while Awaaz worked out the first: the first answer reached the chat without being spoken, then the second was answered aloud.
  - Telugu in the voice Ask, as the Karnataka programme lead (English profile): a spoken Telugu question was heard in Telugu and answered ("40 schools to follow up") 2.7 s after it ended. Before, the call listened in English only, so Telugu came out garbled, and the reply then broke off because Sarvam refused a lone closing quote mark (fixed: spoken text drops quote marks).
  - A programme the person cannot see is refused with a fixed line (and `POST /calls/ask` refuses it before any call starts).
- Not yet tested: real speech in and out (needs Deepgram, Sarvam and ElevenLabs keys), echo on a phone speaker without headphones, and calls on a 3G connection.

Language and short answers (real calls, 9 Dec 2026, `turns_check.py` streaming recorded speech into the room):

- Report call in English, note without a score: Awaaz asked "what score from 1 to 4…", the answer "3." filled Observation score (before: the question repeated).
- "Can you talk in Telugu?" mid-call: switched, readback spoken in Telugu; a Telugu sentence after that was heard correctly and answered in Telugu. The STT once heard "Katak in Telugu?"; short utterances naming one language now count as a request.
- Voice Ask: the Telugu remark "…నేను తెలుగులో మాట్లాడాలనుకుంటున్నాను" got "సరే, నేను తెలుగులో సమాధానం ఇస్తాను" (before: "Waiting for review: 201"); a Telugu question got the follow-up answer in Telugu with the same figures (40 schools, 39%).
- Typed Ask: Telugu and Kannada questions answered in Telugu and Kannada; English unchanged.

Sending by voice (real calls, 11 Dec 2026):

- In Chromium with recorded speech as the microphone: visit described, "three", then "Yes, certainly." Awaaz said "Okay, sending it for review", one report was saved (reference 8551) and the page showed "Sent for review" (before: "tap Send for review" was repeated).
- "Okay." five seconds into the read-back did not send; Awaaz asked again, and "Yes, certainly." then did. In Telugu, "అవును, పంపండి." sent it.

## Lighthouse (production build, local)

Mobile is Lighthouse's default: a mid-range phone on throttled 4G. Scores vary by a few points between runs; one report-page run out of five was much slower with the same build, which is simulation noise.

| Page | Device | Performance | Accessibility | Best practices | SEO | LCP | CLS | TBT |
|---|---|---|---|---|---|---|---|---|
| Home `/` | Mobile | 97 | 100 | 100 | 100 | 2.6 s | 0 | 0 ms |
| Home `/` | Desktop | 100 | 100 | 100 | 100 | 0.7 s | 0 | 0 ms |
| PBL overview | Mobile | 93 | 100 | 100 | 63* | 3.2 s | 0.044 | 0 ms |
| PBL overview | Desktop | 100 | 100 | 100 | 63* | 0.7 s | 0.029 | 0 ms |
| New report | Mobile | 96 to 97 | 100 | 100 | 63* | 2.6 to 2.7 s | 0.002 | 0 ms |

\* Signed-in pages are marked `noindex` on purpose, which Lighthouse scores down.

Against the targets (LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1):

- **CLS:** met on every page.
- **INP:** Lighthouse cannot measure INP in a lab run. Total blocking time is 0 ms everywhere, which is the lab stand-in for it.
- **LCP on desktop:** met.
- **LCP on throttled mobile:** 2.6 to 3.2 s, so not yet met. Nearly all of it is render delay while the web font and the JavaScript framework load. To measure real phones, add field monitoring (for example Vercel Speed Insights or `web-vitals` sent to your own endpoint) once there is a privacy decision on analytics. Next levers: `font-display: optional` for the Latin face, and server-rendering the dashboard's first data.

## Fixes made during this QA pass

| Found | Fix |
|---|---|
| A bar (815) drew above the chart's top gridline (750) | The y-axis now always reaches the largest value; unit test added |
| Stat strip left an empty grey cell when the number of stats was odd | Stats now fill each row |
| A single chart sat in half the width with nothing beside it | One chart spans the full width |
| Table cells showed "2026-12-08" and a bare "-" | Dates read "8 Dec 2026"; empty cells show a dash that screen readers announce as "None" |
| The error summary in Kannada and Hindi showed only a number | Translated summary sentence |
| Yes/no answers showed as "true" / "false" in the AI-call summary | Shown as Yes / No |
| Chart hit areas had `aria-label` without a role (axe: aria-prohibited-attr) | Marks are labelled images; the line chart's keyboard control is a slider with a readable value |
| Every dashboard view had the same browser title | Each view has its own title (WCAG 2.4.2) |
| Title and meta description were streamed into the body, so some tools missed them | Metadata is always in `<head>` |
| Headings jumped from h1 to h3 on dashboards | Chart titles are h2 |
| Dashboard moved when the programme tabs and headline arrived (CLS 0.205) | Placeholders match the final shape (CLS 0.044) |
| Report page moved while it loaded (CLS 0.151) | Steps appear together once their data is in (CLS 0.002) |
| Kannada font was 726 KB | Width axis dropped for Indic faces: 257 KB (Devanagari 310 KB to 113 KB) |
| Next.js 15.5.28 and PostCSS had published advisories; zod was unused but flagged | Next 15.5.29, PostCSS pinned to a fixed version, zod removed |
| No favicon (404 on every page) | Icon added |
| Privacy draft said audio is deleted and changes are logged | Corrected to what the demo does: no audio yet; sign-ins and saved reports are logged |

## Security checks

- Content-Security-Policy with a fresh nonce per request; scripts without the nonce do not run. Styles allow inline (needed by `next/font` and `next/image`).
- `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` (microphone and camera for this site only), `Cross-Origin-Opener-Policy`. HSTS when `AWAAZ_HTTPS=true`.
- Session token in an `httpOnly`, `SameSite=Lax` cookie (`Secure` in production); never readable by page scripts.
- Requests that change data must come from the site's own origin (checked: a cross-site sign-in attempt gets 403).
- Per-IP limits on the BFF (sign-in 10/min, API 240/min); 20 AI turns per user per minute on the API; utterances over 4,000 characters refused.
- Unexpected API errors return a generic message; details go to the server log only (tested).

## Not covered yet

- Real-device testing (Android Chrome on a low-end phone, iOS Safari) and a screen reader pass with TalkBack and VoiceOver. The automated checks catch about a third of accessibility issues; a manual pass is still needed.
- Load testing, and a penetration test before real data.
- Native-speaker review of Hindi, Kannada and Telugu text.
