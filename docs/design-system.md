# Awaaz design system

The idea: **Awaaz inside ShikshaGraha**. The colours follow shikshagraha.org (its stylesheet and logo): a light page, a white header bar with the deep indigo of the logo's wordmark, plum buttons, and purple and orange from the logo's sunburst as accents. The token names still say `board` and `chalk` from the first, blackboard theme: `board` is now the light band at the top of every page, and `chalk` is its one plum highlight. (Changed 14 Dec 2026; the previous green theme is described at the end.)

The tokens live in `web/src/app/globals.css` (CSS variables) and `web/tailwind.config.ts`. The Tailwind palette is replaced, not extended, so default Tailwind colours cannot creep in.

## Colour

| Token | Value | Use |
|---|---|---|
| `board` | #ffffff | The header bar (with a `board-line` hairline under it) |
| `board-deep` | #f3eef9 | Soft lavender: hero bands on public pages, the login panel, the current nav item, call and recording bars, the Ask panel's header |
| `board-ink` / `board-muted` | #382280 / #5c5670 | Text on the band: indigo headings, muted secondary text |
| `board-line` | #e6e1ee | The band's bottom edge and dividers |
| `chalk` / `chalk-ink` | #7f3289 / #ffffff | The one highlight on the band: headline figure, wordmark, selected tab underline, the band's main button (white text) |
| `action` / `action-deep` | #7f3289 / #572e91 | Plum, ShikshaGraha's button colour: primary buttons, links, selected segments, the caller's chat bubbles; purple on hover and press |
| `paper` | #f7f6f9 | Page background |
| `surface` | #ffffff | Tables, panels, inputs |
| `ink` / `muted` | #211a33 / #5c5670 | Text |
| `line` / `line-strong` | #e6e1ee / #8a839c | Hairlines; input borders (3.6:1 against surface) |
| `focus` | #d01f44 | Keyboard focus ring, ShikshaGraha's crimson |
| `good` / `warn` / `bad` (+ `-wash`) | #1d7a46 / #9a5b00 / #b3261e | Status only, always with an icon and a word |

Every text pair meets WCAG 2.2 AA (4.5:1 body, 3:1 large text and controls): indigo on white 12.3:1, plum on white 7.7:1, white on plum 7.7:1, muted on paper 6.5:1, muted on lavender 6.1:1.

**Charts** use their own series colours so status colours are never reused as "series 3": purple `#572e91` then orange `#d4680a`, and a one-hue purple ramp (`#c3b4e8`, `#8a69c9`, `#382280`) for ordered stages like Started, In progress, Submitted. Every mark is at least 3:1 against white.

**The app icon** is a white waveform on plum; the share card is indigo and plum on lavender; the mobile browser bar is white.

## Type

**Anek** (Ek Type), self-hosted through `next/font`: Anek Latin, Anek Devanagari, Anek Kannada and Anek Telugu. One family draws all four scripts, so a Kannada report looks like the same product as an English one. The Kannada and Devanagari files download only when those characters are on the page.

Anek has a width axis. Headings use it: the headline figure is condensed (`stretch-condensed`), page headings semi-condensed, the wordmark wide. Body text stays at normal width.

| Step | Size | Use |
|---|---|---|
| `text-hero` | 64px | The headline figure on a dashboard; the home page H1 |
| `text-2xl` | 40px | Page titles |
| `text-xl` | 28px | Section titles on public pages, stat values |
| `text-lg` | 21px | Card and step titles |
| `text-base` | 17px | Body |
| `text-sm` | 15px | Secondary text, table cells |
| `text-xs` | 13px | Labels, notes |

Numbers in tables and stats use tabular figures. Lines are kept under about 70 characters (`max-w-prose`).

## Space, shape and layout

- 4px spacing grid; page width 84rem; 16px side margins on phones, 32px on desktop.
- Radii follow hierarchy: 4px for marks and tags, 6px for controls, 10px for containers.
- No drop shadows except two on the home page: the example slip in the hero and the dashboard picture. Both are soft and tinted indigo, not grey.
- Dashboard order: headline on the board, then view tabs, filters (one row), a stat strip, at most two charts, the area table with alerts beside it, and the latest reports. On a tab with a "to follow up" list the table takes the full width (so its Status column is never cut off) and the list sits under it in up to three columns.
- Area tables: a column is right-aligned (header and cells) only when every value in it is a number; yes/no and status columns are left-aligned. The table's scroll area is focusable so a wide table can be scrolled from the keyboard.

## The speaking logo (loader)

The Awaaz mark is five bars of a voice waveform. When something is loading, the bars rise and fall like a voice, each at its own rhythm (`voice-loader.tsx`, CSS in `globals.css`). The brand version colours the bars along the ShikshaGraha sunburst: `--wave-1` to `--wave-5`, indigo #382280, purple #572e91, plum #7f3289, crimson #d01f44, orange #fa830b.

| Where | What shows |
|---|---|
| A signed-in page loading (`app/(app)/loading.tsx`) | `PageLoader`: the large mark and "Loading Awaaz". It fades in after 200ms, so fast pages never flash it |
| Ask, while an answer is worked out | The small mark next to "Working it out…" |
| Live calls and the Ask voice call, while Awaaz thinks or talks | The mark speaks in the bar; while the caller talks, the bar shows their microphone level instead |
| A busy button | The small mark in the button's text colour, in place of a spinner |

Data views still use skeletons, because a skeleton keeps the layout from jumping. With reduced motion the mark stands still in the logo's shape.

## The home page

The hero is the product's one animated moment. On load, the voice note "plays" (the mark speaks three times), the Kannada words and their translation appear, then the report's answers fill in one row at a time with a tick, and the missing score is asked for last. It runs once, and with reduced motion the page shows the finished slip. Under the call to action, the four languages are written in their own scripts. Below the hero: the four steps joined by a line, the four ways to report in a hairline grid, the dashboard picture on a lavender mat, the field-team points, and a footer with the wordmark and two link groups. The header stays at the top of the page while scrolling.

## Components

All in `web/src/shared/ui` and `web/src/components`.

| Component | Notes |
|---|---|
| `Button`, `ButtonLink` | primary (board), secondary, quiet, chalk (on the board), boardGhost. 44px tall by default. `busy` shows a spinner and sets `aria-busy` |
| `Field`, `TextInput`, `TextArea`, `SelectField` | Visible label, hint and error joined with `aria-describedby`; "(optional)" written out |
| `ChoiceGroup`, `CheckGroup` | Real radio and checkbox inputs in a `fieldset` with a `legend`, styled as segments |
| `StatusText` | Icon plus word (On track / Watch / Needs support), never colour alone |
| `Notice` | Errors use `role="alert"`, others `role="status"` |
| `Tag` | Outline tags: "Sample data", "Waiting for review", "Being built" |
| `Skeleton` | Same shape as the content it stands for, so nothing jumps when data arrives |
| `Headline`, `StatStrip`, `AreaTable`, `AlertsList`, `FollowUpList`, `FieldReport` | Dashboard sections |
| `ChartPanel` | Bars, lines (one or two series on one scale) and stacked rows drawn in SVG. Hover and keyboard tooltips, a legend for two or more series, and a "Show table" switch on every chart. Row charts put labels above the bars below 480px |
| `VoiceMark`, `VoiceLoader`, `PageLoader` | The speaking logo, see above |
| Icons | Drawn for Awaaz on a 20px grid (`icons.tsx`); no icon library and no emoji |

## States

Every data view has loading (skeletons), empty (a sentence that says what to do), error (what went wrong and a "Try again" button) and stale (the old data stays, slightly faded, while new data loads) states.

## What we avoided on purpose, and why

| Common generated-site pattern | What Awaaz does instead | Why |
|---|---|---|
| Rows of identical rounded KPI cards | One hairline-divided stat strip, and a single headline figure | The headline answers the programme's main question first |
| Gradient hero with a big stat and vague copy | The hero shows a real example: a Kannada voice note becoming a form, with the follow-up question it asks | It shows what the product does instead of claiming it |
| ALL-CAPS labels, "A · B · C" meta strings, "→" on links | Sentence case; bylines written as sentences ("Voice note from a teacher in Block F") | Easier to read, and translates well |
| Emoji and stock icon sets | A small icon set drawn for this product | Consistent stroke and size; no platform differences |
| Status by colour | Icon plus word | Readable for colour-blind users and in print |
| Placeholder buttons ("Ask your data", "Generate report") | Removed until they worked; Ask and Summaries arrived in Phase 4 working without an AI key (suggested questions, figures-only summaries) | No dummy functionality |
| A chatbot that talks back | A chat panel in the corner (asked for by the team), but every reply is an answer card in small: the answer as one sentence, the top of the table or list it came from, "How this was answered", and a link to the dashboard view | The answer can be checked against its source; the panel never writes free text about the data |
| AI text presented as finished | Summaries are drafts until a person marks them checked; each section says whether it came from the figures or the AI and shows the figures it used | People share what they have read, not what a model wrote |
| Invented numbers and testimonials | None; demo data is labelled as sample data everywhere | No fake statistics |

## The previous theme

Until 14 Dec 2026 Awaaz used a "blackboard and chalk" theme: a green board band (`#1f4a3a`, pressed `#183c2f`, text `#f3f6f1` / `#b9cbbf`) with turmeric chalk (`#f2c14e`), paper `#f2f4f1`, indigo focus and charts (`#3451c7`, turmeric `#bd7a0f`, ramp `#8faaea` / `#4d6fd4` / `#24378c`).

