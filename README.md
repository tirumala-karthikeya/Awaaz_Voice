# Awaaz: programme reporting for Mantra4Change (Phases 1 to 4)

Field users report in four ways (voice note, AI call, form, photo). Every programme gets its own dashboard.
Phase 2 adds the AI ways to report and the review step; see "Phase 2 status" below. Phase 1 is the base the other phases build on. It includes programme setup stored in the database, IMIS-format import, sample data, role-based logins, the question flow, the Form channel, dashboards, AI provider clients, and the speech accuracy test.

![PBL dashboard](docs/screenshots/pbl_overview.png)

The site has a public part (the home page at `/` and `/privacy`) and a signed-in part (`/dashboard`, `/report`, `/review`, `/ask`, `/summaries`). **Sign out** in the header ends the session and opens the home page; **Switch user** goes back to the demo sign-in list. More detail:

- [docs/product-brief.md](docs/product-brief.md): who it is for, journeys, pages, requirements, open questions
- [docs/design-system.md](docs/design-system.md): colours, type, components and the reasons behind them
- [docs/deployment.md](docs/deployment.md): going live (HTTPS, environment, backups, rollback, monitoring)
- [docs/qa-report.md](docs/qa-report.md): test, accessibility, performance and security results

## Run it

**Docker (Postgres, the API and the web app):**

```bash
cp .env.example .env          # works without AI keys; add keys to switch on the AI parts
docker compose up --build
# open http://localhost:3000 and pick a demo user
```

The first start creates the tables. It also loads the programme setup and imports the mock IMIS export. The dashboards start empty and show "No reports yet" until the first report comes in. For a demo copy with about 3 months of made-up reports, set `SAMPLE_REPORTS=true` in `.env`. Set it back to `false` and the next start removes them again, keeping any report people sent.

**Without Docker (for development):**

```bash
# API: needs uv, Python 3.12 and ffmpeg
cd api
uv sync
uv run python -m app.scripts.bootstrap --reset   # SQLite file awaaz-dev.db
uv run uvicorn app.main:app --reload --port 8000
uv run --group dev pytest -q                     # 26 tests, no API keys needed

# Web: needs pnpm
cd web
pnpm install
AWAAZ_API_URL=http://localhost:8000 pnpm dev     # http://localhost:3000
```

## Checks

Run these before a pull request. CI (`.github/workflows/ci.yml`) runs the same ones.

```bash
cd api && uv run pytest -q                      # API: flow engine, extraction, scoping, rate limits, errors
cd web && pnpm typecheck && pnpm lint && pnpm test   # types, ESLint, unit tests (Vitest)
cd web && pnpm build && pnpm e2e                # Playwright + axe: journeys, accessibility, 8 screen widths
```

`pnpm e2e` starts its own API (fresh SQLite database) on port 8100 and web app on port 3217. The first run needs `pnpm exec playwright install chromium`.

## Signing in and teams

People sign in with their **phone number and a 6-digit PIN**. Nobody signs up on their own:

1. **The first admin** gets a link from the command line:
   `docker compose exec api python -m app.scripts.invite_admin --name "Asha Rao" --phone 9845012345`
   (without Docker: `cd api && uv run python -m app.scripts.invite_admin ...`). Set `AWAAZ_PUBLIC_URL` so the printed link has the right address.
2. **Admins** invite programme leads (and anyone else) from the **Team** page.
3. **Programme leads** invite their own team (BRPs, CRPs, head teachers, teachers) into their programmes, for areas inside their own. Awaaz gives a link to share on WhatsApp or copy; it works once, for `INVITE_DAYS` (7).
4. The person opens the link, sees who invited them and for what, and sets a PIN. Weak PINs (111111, 123456) are refused.
5. **Forgot PIN:** the lead sends a new link from the Team page. Setting the new PIN signs the person out everywhere else.

Five wrong PINs lock an account for 15 minutes. PINs are stored as salted scrypt hashes; invite links are stored only as hashes. Sessions last `SESSION_DAYS` (30) so people working without signal stay signed in. Taking someone out of their last programme ends their sessions and stops them signing in.

## Demo logins

With `DEMO_LOGIN=true` the login page also lists these people (below the phone and PIN form):


| Login | Sees |
|---|---|
| Leadership | All programmes, both states. The "All programmes" view counts each school once |
| Programme lead, Karnataka | STEP and Shikshagraha in Karnataka |
| Programme lead, Bihar | PBL and Shikshagraha in Bihar |
| BRP, Block A (Hindi) | PBL and Shikshagraha, Block A only |
| CRP, Cluster G1 (Kannada) | STEP and Shikshagraha, Cluster G1 only |
| CRP, Cluster G2 (Telugu) | The same, for a Telugu-speaking border cluster: questions, read-backs and calls in Telugu |
| Head teacher, Karnataka / Bihar | Their own school |
| Teacher, Bihar | PBL only, so no programme tabs are shown |

All schools and people are made up (`api/data/imis_mock/`, generated) until the real IMIS import and sign-in replace them. With `SAMPLE_REPORTS=true`, pages showing made-up reports carry a "Sample data" badge.

## How it fits together

```
Browser ──> Next.js (web/)  ──BFF /api/v1/*──>  FastAPI (api/)  ──>  Postgres
            session in httpOnly cookie          routes/ business_logic/ services/ models/
                                                                          │
                                         OpenRouter (LLM, batch STT) · Deepgram · Sarvam · ElevenLabs
```

- The browser only calls the Next.js BFF at `web/src/app/api/v1`, which works the same way as Xpectrum's `proxy.ts`. Keys and tokens stay on the server.
- `api/app/business_logic/flow_engine.py` is the question flow. It decides which question comes next, handles conditional follow-ups, validates answers, and builds the read-back in English, Hindi, Kannada and Telugu. The form, the voice note, the photo and both calls use it.
- `api/app/business_logic/extraction.py` turns a transcript into template fields through OpenRouter. It sends a strict JSON schema, masks phone numbers first, and runs the result through the flow engine before trusting it.
- `api/app/business_logic/scoping.py` decides access from role, geography from IMIS and programme membership. Dashboard filters can narrow what a user sees but never widen it.
- `api/app/business_logic/dashboard.py` provides the programme dashboards. Each programme's view config lists metric codes, and this file implements them.

## Programme setup (no code changes needed)

- `api/app/seed/programmes.yaml` defines programmes (level-1 tabs), their views (level-2 tabs), indicators and dashboard cards. A view's `builder` names the code in `app/business_logic/dashboard_views.py` that draws that tab.
- `api/app/seed/templates/*.yaml` holds one file per report type. Each defines its fields, the roles that can use it, the questions in each language, `show_if` conditional questions, cross-field rules, and the opening question for the AI call.
- After editing, run `uv run python -m app.scripts.load_config`. A template's version number goes up whenever it changes.

The seven templates are **mocks**, to be reviewed with the programme teams:

| Template | Programme / view |
|---|---|
| `pbl_brp_visit` | PBL / BRP visits & observations |
| `pbl_session_log` | PBL / Sessions |
| `pbl_assessment` | PBL / Assessments (counts and a class average, no student names or marks) |
| `step_indicator_checkin` | STEP / Indicators (all 4 areas) |
| `step_crp_visit` | STEP / Cluster & CRP visits |
| `step_stem_lab_log` | STEP / STEM labs |
| `mip_progress_update` | Shared MIP module (STEP and Shikshagraha) |

Field languages are Hindi, Kannada and Telugu; English is the interface language. Every template question, choice and rule message exists in all four (a test fails if one is missing). The Hindi, Kannada and Telugu text is a draft and needs a native speaker to review it. To add a language: the template text, `LANGS` and the phrases in `flow_engine.py`, `live_call.LINES`, speech routing, and the web's `Lang` type and form phrases.

## IMIS

`api/app/scripts/import_imis.py` imports schools, geography, users, roles and programme membership. It reads column names from `api/app/seed/imis_mapping.yaml`. **Those column names are a guess**: replace them with the real IMIS column names, or with API fields if IMIS has an API. Phone numbers are stored masked.

## AI providers and languages

Keys go in `.env`; see `.env.example`. `GET /api/v1/system/providers` shows which providers are configured without exposing the keys.

| Job | Default | Why |
|---|---|---|
| LLM (extraction, reports, call agent) | OpenRouter | The same setup as IMIS and DIQ; models are chosen in `.env` |
| Speech-to-text, Hindi / English | Deepgram Nova-3 | $200 free credit; streams for the live call |
| Speech-to-text, Kannada and Telugu | Sarvam Saaras | Built for Indian languages; free signup credit |
| Text-to-speech, Hindi / English | ElevenLabs Flash v2.5 | Low delay; 10k free credits per month |
| Text-to-speech, Kannada and Telugu | Sarvam Bulbul | ElevenLabs does not offer Kannada or Telugu |
| Reading photos | OpenRouter, `MODEL_VISION` (default `openai/gpt-4o-mini`) | Any vision model on OpenRouter works |

Which provider handles which language is set in `.env` (`STT_ROUTING`, `TTS_ROUTING`). After the accuracy test, switching a language to another provider is a one-line change.

### Week-1 accuracy test

```bash
cd api
# 1. Record clips: eval/scripts.md has scripts to read aloud (draft Kannada/Hindi, fix before recording)
# 2. List them in eval/manifest.csv (copy eval/manifest.example.csv)
uv run python -m app.tools.model_eval --manifest eval/manifest.csv \
    --providers deepgram,sarvam,openrouter:openai/gpt-4o-transcribe --out eval/results
# -> eval/results/summary.md: character error rate, latency and field accuracy per language and provider
```

Use consenting adult volunteers and mock reports only. Never use real children's names or real school data.

## Phase 1 status

Done:
- programme setup in the database
- 6 mock templates
- IMIS-format import with column mapping
- sample data for 840 schools over 90 days
- 8 demo logins with role and area scoping
- two-level programme dashboards
- Form channel
- typed preview of the AI call (replaced in Phase 2 by "Talk to Awaaz")
- clients for OpenRouter, Deepgram, Sarvam and ElevenLabs
- ffmpeg conversion
- accuracy test tool
- audit log
- Docker setup with health checks
- public home page, privacy page (draft), 404 and error pages, robots.txt, sitemap and share image
- design system (ShikshaGraha light colours: white header, plum buttons, indigo and lavender; Anek type in Latin, Devanagari, Kannada and Telugu), see docs/design-system.md
- security headers with a per-request Content-Security-Policy nonce; same-origin and rate-limit checks on the BFF; AI-turn rate limit and size limit on the API
- automated checks: unit, API, end-to-end, accessibility (axe) and screen-width tests in CI

## Phase 2 status

Done:
- **Voice note**: record in the browser, listen back, send. ffmpeg converts it, speech-to-text runs for the chosen language, and the LLM fills the form for the person to check. The audio is kept so the reviewer can listen (see below).
- **Talk to Awaaz**: a press-to-talk spoken call in the browser. Awaaz reads each question aloud (when text-to-speech is set up for that language), you answer, and it asks only for what is still missing, then reads the report back. You can type instead at any point.
- **Photo**: take or choose a photo of a filled paper sheet; the phone shrinks it, a vision model reads it into the form. Children's names are never copied, only counts.
- **Review**: CRPs, BRPs, programme leads and leadership get a "Review" tab with a count of reports waiting from their area, grouped by day and filterable by how they came in. A reviewer corrects answers and approves, or sends the report back with a note. Nobody reviews their own report. Every decision is stored with what was changed.
- **Report page**: every field report on a dashboard opens its full report, transcript and review history.
- Choice answers show in the person's language (`option_labels` in the templates).
- A security fix: listing other people's reports is limited to the viewer's programmes and area.
- Doors that need an AI key the server does not have are switched off with a reason, on the home page and the report page.

New API endpoints: `POST /voice-notes/read`, `POST /photos/read`, `POST /flow/{code}/voice-turn`, `POST /speech`, `GET /submissions/{id}`, `POST /submissions/{id}/review`, `GET /submissions?mine=false&status=needs_review`, and the public `GET /system/features`.

Needs keys to work: OpenRouter (all three AI ways), Deepgram (Hindi and English speech-to-text), Sarvam (Kannada and Telugu speech-to-text and speech), ElevenLabs API key **and** voice ID (Hindi and English speech). Without a speech key the call still works by typing.

## Phase 2b: the live call (LiveKit)

"Talk to Awaaz" becomes a real call: no tapping. Awaaz asks out loud, hears when you stop, fills the report and asks only what is missing. Typed answers work in the same call. Where the live call is not set up, the page uses the tap-to-answer call instead, and people can switch to it at any time.

How it works:
- `POST /api/v1/calls` checks the template, school and language, then returns a 5-minute LiveKit token for one new room. The token's signed dispatch metadata tells LiveKit to send the Awaaz agent in, and says which report it is.
- The agent (`app/agent/call_agent.py`, a LiveKit Agents worker) streams speech-to-text (Sarvam, which works out which of the four languages it hears; Deepgram is the English and Hindi backup) and speech (the routed voice: Sarvam, or ElevenLabs where set up), with Silero voice activity detection.
- Every finished turn goes to `app/business_logic/live_call.py`: the same extraction and flow engine as the other doors. The agent only ever says the template's questions, the read-back, or a few fixed lines, so there is no free-form LLM reply in the call.
- Each turn reaches the browser on the `awaaz.call` data topic and in the agent's `awaaz.turn` attribute (in case a packet is lost while joining). The browser shows what is filled in. After the read-back Awaaz asks "Shall I send this for review?": a spoken or typed yes, in any of the four languages, or the **Send for review** button, sends it through `POST /submissions` as that person, marked for review. The yes is matched against word lists (`business_logic/confirm.py`), not judged by the AI; a yes with a correction in it is read back again, and an "okay" said over the read-back only makes Awaaz ask once more. A yes works in the tap-to-answer call too (`confirmed` in the turn's reply).
- Nothing is recorded (`record=False`), the room is deleted when the call ends, and a call ends after `CALL_MAX_MINUTES` (10) or 40 turns. Starting calls is limited to 6 a minute per person.
- Speed (after Xpectrum's voice agents): Silero loads once per process and one process waits ready; the speech connections open while the call loads, before joining; a turn ends after 0.5 s of silence and the speech-to-text's final words, or allows a 1.2 s pause after an open question (see below); the fixed lines ("Okay.", "Please say it again", "Are you still there?") are made into audio once at the start and play at once; and when a turn takes more than 0.6 s to read, Awaaz says "Okay." first so the line is never silent.
- Interruptions: talking over Awaaz pauses it after 0.3 s of speech (LiveKit's default is 0.5 s); measured with a recorded answer streamed into a call, it stops 0.55 s after you start (0.73 s before). If no words follow within 2 s (a cough), it carries on with its sentence. Xpectrum's newest agent lets Deepgram's first words interrupt instead (`turn_detection="stt"`, no VAD); measured here that took 1.1 s, and Sarvam sends no words until you stop, so Awaaz keeps the VAD. Switching language: in a report call, saying "can you talk in Telugu?" (or just "in Telugu?", which survives a misheard "can you") switches the call; answering in Hindi, Kannada or Telugu switches it too, and the questions and readback follow in that language's voice. A short reply such as "three." is read against the question Awaaz just asked, so it fills that field. Talking while Awaaz works out a reply also counts: the screen updates, but the stale reply is not spoken, and the answer to the new words comes next.
- Spoken text drops quote marks, asterisks and line breaks first: Sarvam's live voice refused a lone closing quote after a question mark, which cut answers short.
- Nudges: after 10 s with nobody speaking, Awaaz checks in. The first check-in repeats the question ("Take your time. …"), the second asks "Are you still there?", and after that it ends the call, leaving what was filled in on the screen. Speaking resets the count. The lines are in English, Hindi, Kannada and Telugu.

Backups and timing (14 Dec 2026):
- Each direction has a backup where one exists (`Settings.live_stt_chain` / `live_tts_chain`, LiveKit's `FallbackAdapter`). Listening: Sarvam first, because it works out the language, then Deepgram for English and Hindi. Speaking: the routed voice first, then any other set-up voice for that language. With the current `.env`, Sarvam hears and speaks all four languages, and Deepgram and ElevenLabs (its free default voice) take over English and Hindi if Sarvam fails. Kannada and Telugu have no backup yet. A switch is logged as "stt/tts provider failed, using the next one".
- The start check (`live_call_ready`) now asks for exactly the providers the agent uses. Before, English and Hindi calls needed a Deepgram key although Sarvam did the listening.
- `ELEVENLABS_VOICES` sets a voice per language (`hi:ID,en:ID`). Library voices need a paid ElevenLabs plan; on the free plan they answer 402 `paid_plan_required`.
- Every turn logs "turn timing" (stopped talking -> turn decided, final words, reading the turn), "first sound" (stopped talking -> Awaaz makes a sound) and "voice timing" (first audio of each line). Sum them up with `docker logs awaaz-agent-1 2>&1 | uv run python -m app.tools.call_timings`.
- Short answers skip the LLM (`app/business_logic/short_answers.py`). When the whole answer is a number, a yes or no, or one of the options for the question just asked ("three", "हाँ हुई", "ಮೂರು ತರಗತಿಗಳು", "class 7", "science"), it is read directly. Every other word must be a filler or a word from the question. Corrections, hedges, two numbers or any extra detail ("three, no four", "about 3", "3 and the HM was absent") still go to the LLM, and so do free text, dates and multiple choice. Measured in a Hindi test call: 1–3 ms against 2.8 s for the LLM. The tap-to-answer call uses the same reader. Number words are read up to 20, plus the tens and 100, in English, Hindi, Kannada and Telugu; larger numbers said as words go to the LLM.
- Free-text answers (next steps, notes) are summed up in the report's language, in its own script, keeping English terms such as TLM or SDMC. Before, they were always English, so a Hindi call read back one English sentence. Dashboards and summaries show them as written; each report stores its language.
- Dates only when a day is named. The AI fills a date for "15 January", "tomorrow" or "next Monday", but not for "next month", "next week" or "soon". Before, "अगले महीने फिर आएँगे" (we'll come again next month) became a follow-up date. As a check, a date the AI fills or changes is dropped when the answer has no number and no day word in any of the four languages (`extraction.drop_unsaid_dates`). The check is per answer: one that names a day for one field and says "next month" for another relies on the AI's instructions alone.
- End of turn, timed per question (`live_call.expects`, `call_agent.PAUSES`). After the opening question or one asking for free text, a pause of up to 1.2 s mid-answer does not end the turn: tested with a 0.9 s pause in spoken Hindi, both answers arrived whole, while the same pause after the read-back split the answer. Other questions end after 0.5 s of silence and the final words, which Sarvam sends 0.77–0.86 s after the person stops. A shorter silence for numbers and yes/no was tried and made them slower (Sarvam's final words came 0.77–1.73 s late), so short answers wait like the rest. Earlier docs said "0.5 s plus 0.4 s", but LiveKit counts that 0.4 s from the last speech, so it never added anything. LiveKit's end-of-turn model, which LiveKit turns on by default, is now off (`TURN_DETECTION=rules`). It knows English and Hindi but not Kannada or Telugu, timed out twice in one call on a busy laptop, and used about 260 MB (agent memory 691 MB → 432 MB without it). `TURN_DETECTION=model` turns it back on. To time spoken turns without a microphone: `call_smoke --speak` (see the tool's help; `||` adds a 0.9 s pause).

Run it locally:

```bash
# .env: the LIVEKIT_* local values from .env.example, plus speech keys for the language
docker compose --profile live-call up --build
# without a microphone:
cd api && uv run python -m app.tools.call_smoke "I observed three classrooms"
```

For production, use LiveKit Cloud (or a configured LiveKit server) with `wss://`, set `LIVEKIT_URL`, `LIVEKIT_PUBLIC_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and run the agent image (`api/Dockerfile`, target `agent`) next to the API. See docs/deployment.md.

## Phase 3: a view for every tab

Every tab now has its own view built from its report's questions, not just report counts:

| Tab | Headline | What it shows |
|---|---|---|
| STEP / Indicators | Learning (latest assessment average) | The four indicator areas by month (learning and attendance; leadership goals and SDMC meetings), indicators by area |
| STEP / Cluster & CRP visits | CRP visit coverage, 30 days | Observation score by month against the 3.0 target, support schools asked for, overdue follow-ups (agreed date passed, no visit since) |
| STEP / STEM labs | Sessions in the period | Sessions by grade, sessions by month split by whether equipment worked, labs with a problem at their latest session |
| STEP and Shikshagraha / Improvement projects | Schools with a project | Projects by status, average progress by month, projects that are stuck (with the blocker) |
| PBL / Sessions | Sessions in the period | Sessions by project stage and subject, students taking part by month, schools with no session in 3 weeks, challenges |
| PBL / BRP visits & observations | BRP visit coverage, 30 days | Observation score by month, support asked for, low scores and missing materials at the latest visit |
| PBL / Assessments | Average score (weighted by students) | New `pbl_assessment` template. Score by grade and subject and by month, share of students below 40% |
| Shikshagraha / Districts | Districts running projects | Project status and progress by district. (Was "Partners & districts"; there is no partner field in the data yet.) |
| All programmes | Schools, each counted once | Adds reports by month, spoken and written |

Shared pieces:
- **Area tables drill down:** block, then cluster, then school. Someone whose area is one block starts at its clusters, a CRP at their schools. Block and cluster are in the address, so Back climbs out and a view can be shared.
- **Schools to follow up:** one row per school, most serious first, each reason written out and linked to the report that raised it. Limited to the person's area like everything else.
- Charts keep to one scale and at most two colours; a month cut short by the period is labelled with its dates ("1–8 Dec") so it does not read as a drop.
- Thresholds (attendance below 70%, score 2 or lower, more than half below 40%) are working numbers for the demo, to agree with each programme team.
- The bootstrap adds sample reports for a template that has none yet, so an existing demo database gets assessment data without being reset.

## Phase 4: Ask and Summaries

**Ask** (`/ask`, everyone signed in). A question in plain words gets one figure, ranking, trend or list from the dashboards, for the person's own area.
- The AI only picks *which* measure answers the question. It gets the question and the names of the measures (no values, no schools) and returns a small plan: measure, order, period, area. The answer is then worked out by the same code as the dashboards, inside the person's area.
- Every answer says how it was found ("Sessions: Session in 3 weeks by area, the last 90 days, your area, lowest first") and links to the dashboard view it came from.
- Suggested questions carry their plan with them, so **they work without an AI key**. Typing a question needs OpenRouter; without it the box is switched off with a reason.
- A question about something the dashboards do not count (a single person, a student) gets "the dashboards do not count that" rather than a guess.
- The question text is not stored; the audit log records only which measure answered it. 20 typed questions a minute per person.

**Summaries** (`/summaries`, BRPs, CRPs, programme leads and leadership). A write-up of a programme for a period and area: one section per dashboard tab.
- The facts come from each tab's dashboard; a fact already given in an earlier section is not repeated.
- With an AI key, the AI writes each section from those facts only. Each section is checked before it is kept, and replaced by the figures-only version (with a note) if:
  - it has a number that is not in its facts (spelled-out numbers like "four" count),
  - it gives a real number a different meaning ("76 schools" when the facts say 76 *assessments*),
  - or it lists anything other than a school named in that section's facts (a block, or a school borrowed from another section).
  If the AI service fails, every section is written from the figures.
- **Without an AI key, every section is written from the figures** (a headline sentence and a list), so the feature works in the demo as it is.
- A summary is a draft until its author marks it checked. Drafts can be edited section by section; checked ones are locked until "Edit again". Download as Markdown, print or save as PDF (the print view drops the header and buttons), delete. Only the author can see a summary.
- Named "Summaries" in the app rather than "AI reports", so they are not confused with the field reports people send.

**Checked with a real model** (OpenRouter, `openai/gpt-4o-mini`, sample data only, 9 Dec 2026):
- Ask: 16 typed questions in English, Hindi, Kannada and Telugu. Answers in 1–4 seconds. Questions about a person, the weather, or "ignore your instructions" were declined. Three problems found and fixed: a Hindi "which schools had no session" question picked the wrong measure (follow-up lists now say what they cover), "each month" questions came back for one month (month-by-month answers now span 90 days), and a trend lost its % sign.
- Summaries: three drafts (BRP, programme lead, CRP), 4–10 seconds each. Problems found and fixed: a real number with the wrong meaning, blocks listed as schools, lists run into one line, monthly figures without units. In the last run 13 of 14 sections were the AI's text and passed every check; the other was rightly replaced by the figures.

**Greetings and "what can you do?"** get a short explanation with two example questions, not a refusal. The AI marks each question as data, help or other; ambiguous measure names carry a short description for the AI only (people still see the dashboard's own label).

**Report page for people who send no reports** (leadership, or a programme someone only oversees): it lists who sends each report type in that programme and, while demo sign-in is on, offers "Try sending one as" buttons for the matching demo people (`GET /templates/senders`).

**Voice notes for the reviewer.** A report sent as a voice note keeps its audio, so whoever checks it can play it on the report page (the transcript can mishear words, like "maths" as "max"). The API stores a small MP3 (mono, 32 kbit/s, about 240 KB a minute) made by ffmpeg when the note is read (`POST /voice-notes/read` returns `recording_id`), links it when the report is sent (`POST /submissions` with `recording_id`), and serves it at `GET /submissions/{id}/recording` to anyone who can see the report; each play is in the audit log. It is deleted `RECORDING_DAYS` (30) after recording, or after a day if the note was never sent; `RECORDING_DAYS=0` keeps nothing. Call audio (live or tap-to-answer) is never kept.

**Ask in the corner.** Every signed-in page has an "Ask" button in the bottom-right corner that opens a small chat panel (full screen on a phone). It uses the same answers as `/ask`, starts on the programme of the dashboard you are on, and keeps the conversation as you move between pages (until you sign out). It is hidden on `/ask` and on the report form. Escape closes it.

**Ask by voice, beside the chat.** Where the live call is set up, the corner panel has a **Talk** button. It starts a LiveKit call with the same agent in "ask" mode (`POST /api/v1/calls/ask`): you speak a question, the words appear in the chat as you talk, Awaaz reads the answer's sentence aloud, and the full answer (table, follow-up list, dashboard link) appears in the chat as for a typed question. Typing during the call sends the question through the call too. The answer is exactly what typing gives (`ask.ask_question`); the AI only picks the measure. It listens in any of the four languages, whatever the person's profile says: Sarvam works out the language (`language="unknown"`); without a Sarvam key it listens in the profile language. A question asked in Hindi, Kannada or Telugu is answered in that language, typed or spoken: the English sentence is translated and kept only if every figure in it survives (`ask.translate`), otherwise the English is shown. Saying "can you talk in Telugu?" switches the call's answers to Telugu; remarks like that are never read as a question about a measure. Closing the panel keeps the call going (the button reads "Ask: on a call"); it ends on End call, after the nudges, or when you open `/ask` or the report form. Nothing is recorded.

Also: dashboards link to Ask for their programme, and overview headlines name the level the table shows ("Every cluster is on track" for a BRP).

Not yet:
- **Later:** real login (OTP or IMIS/ShikshaLokam), Alembic migrations (Phase 1 uses `create_all`), and a background job queue

## Privacy (set up for the DPDP Act)

- Templates collect counts and observations, never students' names.
- Phone numbers are masked before any text goes to an AI provider, and stored masked.
- AI-filled reports are marked "needs review" until a person checks them. Voice recordings and photos are deleted once read.
- An audit log records logins and reports.
- Ask sends OpenRouter only the question and measure names. Summaries send the dashboard figures for the chosen area, including school names and the reasons they need follow-up; no children's or staff names.
- Only sample data should go to OpenRouter, Deepgram, Sarvam or ElevenLabs until the data agreements and hosting in India are sorted.
