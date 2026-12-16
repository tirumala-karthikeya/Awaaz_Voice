export type Lang = 'en' | 'hi' | 'kn' | 'te'

export type Me = {
  id: number
  name: string
  role: string
  language: Lang
  scope_level: string
  scope_code: string
  scope_label: string
  demo_label: string
  programmes: string[]
  /** Admins and programme leads: they see the Team page. */
  can_manage_team: boolean
}

export type ViewRef = { code: string, name: string, kind: 'overview' | 'templates' | 'module' }
export type ProgrammeNavItem = { code: string, name: string, status: string, description: string, views: ViewRef[] }
export type Nav = { show_programme_tabs: boolean, programmes: ProgrammeNavItem[] }

export type Status = 'good' | 'warn' | 'bad' | 'neutral'
export type Card = { key: string, label: string, value: unknown, display: string, sub: string, status: Status }
/** Area tables drill block -> cluster -> school; `level` says which one the rows are. */
export type AreaLevel = 'block' | 'cluster' | 'school' | 'district'
export type Table = { title: string, level?: AreaLevel, columns: { key: string, label: string }[], rows: Record<string, string | number>[] }
/** Schools to follow up: one row per school, the most serious first, linked to the report that raised it. */
export type FollowUp = {
  title: string
  total: number
  rows: { school: string, place: string, level: Status, reasons: string[], report_id: number | null, date: string | null }[]
}
export type Chart = {
  key: string
  type: 'bar' | 'line' | 'stacked'
  title: string
  subtitle: string
  x: string[]
  series: { name: string, data: number[] }[]
  target?: number | null
  unit?: string
}
export type LatestRow = {
  id: number
  date: string
  channel: 'voice' | 'call' | 'form' | 'photo'
  status: string
  template: string
  role: string
  school: string
  block: string
  summary: string
}
export type Dashboard = {
  programme: { code: string, name: string, status: string }
  view: ViewRef
  period: { from: string, to: string }
  sample_data: boolean
  cards: Card[]
  table: Table | null
  charts: Chart[]
  alerts: { level: Status, text: string }[]
  attention: FollowUp | null
  latest: LatestRow[]
  templates: { code: string, name: string, roles: string[] }[]
  message: string
  headline: { card_key: string, figure: string, text: string, note: string } | null
  /** False when nothing has ever been reported here (in any period): a programme that is just set up. */
  has_reports: boolean
  report_types: string[]
  school_count: number
}

export type GeoOption = { code: string, name: string }
export type Geography = { states: GeoOption[], districts: GeoOption[], blocks: GeoOption[], clusters: (GeoOption & { block: string })[] }

export type FieldType = 'text' | 'integer' | 'number' | 'boolean' | 'date' | 'month' | 'choice' | 'multi_choice' | 'photo'
export type TemplateField = {
  key: string
  type: FieldType
  required?: boolean
  options?: (string | number)[]
  min?: number
  max?: number
  default?: string
  show_if?: { field: string, op: string, value: unknown }
  label_text: string
  ask_text: string
  /** Choice labels in the requested language, keyed by option value. */
  option_texts?: Record<string, string>
}
export type Template = {
  code: string
  name: string
  programmes: string[]
  view: string
  roles: string[]
  channels: string[]
  description: string
  opening: string
  fields: TemplateField[]
}
export type School = { id: number, imis_code: string, name: string, block: string, cluster: string }
export type FlowState = {
  data: Record<string, unknown>
  errors: Record<string, string>
  missing: string[]
  optional_open: string[]
  next_field: string | null
  next_question: string
  complete: boolean
  readback: string
  /** The person said yes to the read-back, so send the report. */
  confirmed?: boolean
}

export type Channel = 'voice' | 'call' | 'form' | 'photo'
export type ReportStatus = 'submitted' | 'needs_review' | 'approved' | 'rejected' | 'draft'

/** What came back from reading a voice note or one spoken turn of the call. */
/** `recording_id`: the voice note kept for the reviewer (null when keeping is off). Send it with the report. */
export type HeardState = FlowState & { transcript: string, recording_id?: number | null }

export type ReportRow = {
  id: number
  template_code: string
  template: string
  programme_code: string
  school: string
  block: string
  role: string
  channel: Channel
  language: Lang
  status: ReportStatus
  report_date: string
  created_at: string | null
  data: Record<string, unknown>
}

export type ReviewEntry = {
  decision: 'approve' | 'reject'
  note: string
  changes: Record<string, [unknown, unknown]>
  at: string | null
  by: string
  by_role: string
}

export type ReportDetail = ReportRow & {
  transcript: string
  /** The voice note behind the report, while it is kept (GET /submissions/{id}/recording). */
  recording: { seconds: number, kept_until: string } | null
  is_sample: boolean
  reporter: string
  mine: boolean
  can_review: boolean
  template_detail: Template | null
  reviews: ReviewEntry[]
}

/** Which ways of reporting work on this server (GET /system/features). */
export type Features = {
  form: boolean
  photo: boolean
  voice: Record<Lang, boolean>
  call: Record<Lang, boolean>
  call_speaks: Record<Lang, boolean>
  /** A streaming call over LiveKit (no tapping) is set up for this language. */
  call_live: Record<Lang, boolean>
  /** Typed questions in Ask need the AI; suggested questions do not. */
  ask_ai: boolean
  /** Asking by voice from the corner chat, per language it listens in (answers are spoken in English). */
  ask_call: Record<Lang, boolean>
  /** Summaries are written by the AI from the figures; without it, from the figures only. */
  summary_ai: boolean
}

/** Ask your data (POST /ask). The AI only picks the measure; the answer is computed from the dashboards. */
export type AskPeriod = '30d' | '90d' | 'month' | 'last_month'
export type AskPlan = { measure: string, order?: 'lowest' | 'highest' | 'none', period?: AskPeriod, area?: string }
export type Suggestion = { question: string, plan: AskPlan }
/** Who sends each report type in a programme, and (in the demo) people to try it as. */
export type Senders = { report_types: { name: string, roles: string[] }[], try_as: { id: number, label: string, role: string }[] }

export type AskAnswer = {
  question: string
  ai: boolean
  kind: 'figure' | 'ranking' | 'trend' | 'list' | 'none'
  sentence: string
  /** The answer's language; when not English, sentence_en keeps the English. */
  language?: string
  sentence_en?: string
  how: string
  link: string | null
  plan: AskPlan
  period: { from: string, to: string, label: string }
  figure: Card | null
  table: Table | null
  chart: Chart | null
  follow_up: FollowUp | null
}

/** A programme summary drafted from the dashboard figures. */
export type SummarySection = {
  key: string
  heading: string
  body: string
  facts: string[]
  source: 'ai' | 'figures'
  note: string
  edited: boolean
  link: string
}
export type SummaryItem = {
  id: number
  title: string
  programme: string
  area: string
  period: { from: string, to: string }
  writer: 'ai' | 'figures'
  status: 'draft' | 'checked'
  sample_data: boolean
  checked_at: string | null
  created_at: string | null
}
export type Summary = SummaryItem & { sections: SummarySection[], model: string }

/** An invite or PIN-reset link, as the person opening it (or the lead) sees it. */
export type InviteInfo = {
  id?: number
  kind: 'join' | 'reset'
  name: string
  phone: string
  role: string
  scope_level: string
  area: string
  programmes: { code: string, name: string }[]
  invited_by: string
  created_at: string | null
  expires_at: string
  status: 'pending' | 'expired' | 'used' | 'revoked'
  has_pin?: boolean
}
export type TeamMember = {
  id: number
  name: string
  role: string
  language: Lang
  scope_level: string
  area: string
  phone: string
  status: 'active' | 'invited' | 'not_signed_up' | 'inactive'
}
export type TeamOptions = {
  programmes: { code: string, name: string }[]
  roles: { role: string, levels: string[] }[]
  languages: Lang[]
  invite_days: number
}
export type AreaOption = { code: string, name: string, within: string }
/** A new or renewed link: `token` goes into /join/<token>. `added` instead when the person already signs in. */
export type InviteResult = { invite?: InviteInfo, token?: string, added?: TeamMember }
